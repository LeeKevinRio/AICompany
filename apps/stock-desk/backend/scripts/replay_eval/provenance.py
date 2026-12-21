"""RC-2128: checks (a) and (e) of the official ex-dividend table, done in code.

Revision 1 R1-1 item 2 has five conditions for "official factors verified".
:func:`factors.verify_official` computes (b)-(d); this module covers the two
that used to be process checks only, from a provenance record given with
``--official-provenance`` (YAML or JSON, format in ``README.md``):

* (a) every raw official response is archived with its sha256, byte count, URL
  and fetch time. At run time each file's sha256 and size are recomputed and
  compared with the record. A symbol is (a)-clean only when at least one
  recorded file covers it and every file covering it passes; otherwise its
  official data is unusable -- the existing ``official_factors_unusable``
  exclusion (RC-2120 G2 / G3, RC-2127), never a new path.
* (e) the parser that turned the raw responses into the ``--official-events``
  CSV was reviewed by qa: the parser's current sha256 must equal both the
  recorded sha256 and the sha256 the review was made against; the review file
  must be unchanged, name that sha256 and end with a ``PASS`` verdict
  (``BLOCKING_ISSUES=false``); and the events CSV in use must be the recorded
  one. Anything else fails gate ``RC2128`` and voids the whole run, exactly like
  any other failed gate (RC-2128 item 3).

Structural problems of the record itself (not a mapping, a missing or mistyped
field) raise :class:`ProvenanceError`; ``run.py`` refuses such a record before
anything runs (exit code 3); so does a repeated key anywhere in the record.
Relative paths in the record are resolved against the record's own directory;
they are not confined to it -- what is trusted is the sha256, not the path.

Never imports ``app``; never touches the network.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

SCHEMA = "replay_eval.official_provenance/1"
#: Hosts accepted as "TWSE official page" for check (a) (R1-1 item 2 (a)).
OFFICIAL_HOST = "twse.com.tw"
#: Verdict tokens of the qa-reviewer output contract (``## Verdict`` section).
VERDICT_HEADING = "## Verdict"
PASS_TOKENS = frozenset({"PASS", "BLOCKING_ISSUES=false"})
FAIL_TOKENS = frozenset({"NEEDS_CHANGES", "BLOCKING_ISSUES=true"})
GATE_RULE = (
    "RC-2128 (e): the official-events parser is the version qa reviewed and passed, "
    "and the events CSV is the recorded one"
)

_SHA256 = re.compile(r"[0-9a-f]{64}")
_TOP_KEYS = {"schema", "raw_files", "events_csv", "parser", "review"}
_RAW_KEYS = {"path", "sha256", "bytes", "url", "fetched_utc", "http_status", "symbols"}
_FILE_KEYS = {"path", "sha256"}
_REVIEW_KEYS = {"path", "sha256", "parser_sha256", "conclusion"}


class ProvenanceError(ValueError):
    """The provenance record is malformed (refused before the run)."""


@dataclass(frozen=True)
class RawFile:
    """One archived official response, as recorded."""

    path: str
    sha256: str
    bytes: int
    url: str
    fetched_utc: str
    http_status: int
    symbols: tuple[str, ...]


@dataclass(frozen=True)
class HashedFile:
    path: str
    sha256: str


@dataclass(frozen=True)
class Review:
    """The qa review of the parser (RC-2128 item 1 (e))."""

    path: str
    sha256: str
    parser_sha256: str
    conclusion: str


@dataclass(frozen=True)
class Provenance:
    source: Path
    source_sha256: str
    raw_files: tuple[RawFile, ...]
    events_csv: HashedFile
    parser: HashedFile
    review: Review

    def resolve(self, path: str) -> Path:
        """``path`` as recorded, relative ones taken from the record's directory."""
        p = Path(path)
        return p if p.is_absolute() else self.source.parent / p


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# --------------------------------------------------------------------------- parsing
def _mapping(doc: Any, keys: set[str], where: str) -> Mapping[str, Any]:
    if not isinstance(doc, dict):
        raise ProvenanceError(f"{where}: must be a mapping")
    missing, unknown = keys - set(doc), set(doc) - keys
    if missing:
        raise ProvenanceError(f"{where}: missing {sorted(missing)}")
    if unknown:
        raise ProvenanceError(f"{where}: unknown keys {sorted(unknown)}")
    return doc


def _text(doc: Mapping[str, Any], key: str, where: str) -> str:
    value = doc[key]
    if not isinstance(value, str) or not value.strip():
        # YAML turns unquoted dates and 0050-like codes into other types: quote them
        raise ProvenanceError(f"{where}.{key}: must be a non-empty quoted string")
    return value.strip()


def _sha(doc: Mapping[str, Any], key: str, where: str) -> str:
    value = _text(doc, key, where)
    if not _SHA256.fullmatch(value):
        raise ProvenanceError(f"{where}.{key}: must be 64 lowercase hex digits")
    return value


def _int(doc: Mapping[str, Any], key: str, where: str) -> int:
    value = doc[key]
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise ProvenanceError(f"{where}.{key}: must be a non-negative integer")
    return value


def _hashed(doc: Any, where: str) -> HashedFile:
    m = _mapping(doc, _FILE_KEYS, where)
    return HashedFile(_text(m, "path", where), _sha(m, "sha256", where))


def _raw(doc: Any, where: str) -> RawFile:
    m = _mapping(doc, _RAW_KEYS, where)
    symbols = m["symbols"]
    if not isinstance(symbols, list) or not symbols:
        raise ProvenanceError(f"{where}.symbols: must be a non-empty list")
    if not all(isinstance(s, str) and s.strip() for s in symbols):
        raise ProvenanceError(f"{where}.symbols: every symbol must be a quoted string")
    return RawFile(
        path=_text(m, "path", where),
        sha256=_sha(m, "sha256", where),
        bytes=_int(m, "bytes", where),
        url=_text(m, "url", where),
        fetched_utc=_text(m, "fetched_utc", where),
        http_status=_int(m, "http_status", where),
        symbols=tuple(s.strip() for s in symbols),
    )


class _UniqueKeyLoader(yaml.SafeLoader):
    """``SafeLoader`` that refuses a mapping with a repeated key (qa L4).

    Plain ``safe_load`` silently keeps the last value, so a record could show
    one sha256 to a reader and use another.
    """

    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
        self.flatten_mapping(node)  # "<<" merges count too: a merged key may not be overridden
        seen: set[Any] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            if key in seen:
                raise yaml.constructor.ConstructorError(
                    "while constructing a mapping",
                    node.start_mark,
                    f"found duplicate key {key!r}",
                    key_node.start_mark,
                )
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def load_provenance(path: Path) -> Provenance:
    """Parse a provenance record (raises :class:`ProvenanceError`)."""
    if not path.is_file():
        raise ProvenanceError(f"provenance record not found: {path}")
    data = path.read_bytes()
    try:
        doc = yaml.load(data.decode("utf-8"), Loader=_UniqueKeyLoader)
    except (UnicodeDecodeError, yaml.YAMLError) as exc:
        raise ProvenanceError(f"{path.name}: not valid YAML / JSON: {exc}") from exc
    top = _mapping(doc, _TOP_KEYS, path.name)
    if top["schema"] != SCHEMA:
        raise ProvenanceError(f"{path.name}.schema: must be {SCHEMA!r}")
    raws = top["raw_files"]
    if not isinstance(raws, list) or not raws:
        raise ProvenanceError(f"{path.name}.raw_files: must be a non-empty list")
    review = _mapping(top["review"], _REVIEW_KEYS, "review")
    return Provenance(
        source=path.resolve(),
        source_sha256=sha256_bytes(data),
        raw_files=tuple(_raw(r, f"raw_files[{i}]") for i, r in enumerate(raws)),
        events_csv=_hashed(top["events_csv"], "events_csv"),
        parser=_hashed(top["parser"], "parser"),
        review=Review(
            path=_text(review, "path", "review"),
            sha256=_sha(review, "sha256", "review"),
            parser_sha256=_sha(review, "parser_sha256", "review"),
            conclusion=_text(review, "conclusion", "review"),
        ),
    )


# --------------------------------------------------------------------------- (a)
def _official_url(url: str) -> bool:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    return parts.scheme == "https" and (host == OFFICIAL_HOST or host.endswith("." + OFFICIAL_HOST))


def _aware_timestamp(text: str) -> bool:
    try:
        stamp = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return False
    return stamp.tzinfo is not None


def check_raw_file(prov: Provenance, raw: RawFile) -> dict[str, Any]:
    """Recompute one archived response's sha256 and size against the record."""
    resolved = prov.resolve(raw.path)
    problems: list[str] = []
    actual_sha: str | None = None
    actual_bytes: int | None = None
    if resolved.is_file():
        data = resolved.read_bytes()
        actual_sha, actual_bytes = sha256_bytes(data), len(data)
        if actual_sha != raw.sha256:
            problems.append("sha256_mismatch")
        if actual_bytes != raw.bytes:
            problems.append("bytes_mismatch")
    else:
        problems.append("file_missing")
    if not _official_url(raw.url):
        problems.append("url_not_twse_official")
    if not _aware_timestamp(raw.fetched_utc):
        problems.append("fetched_utc_not_iso8601_with_zone")
    if raw.http_status != 200:
        problems.append("http_status_not_200")
    return {
        "path": raw.path,
        "resolved_path": str(resolved),
        "url": raw.url,
        "fetched_utc": raw.fetched_utc,
        "http_status": raw.http_status,
        "symbols": list(raw.symbols),
        "recorded_sha256": raw.sha256,
        "actual_sha256": actual_sha,
        "recorded_bytes": raw.bytes,
        "actual_bytes": actual_bytes,
        "problems": problems,
        "passed": not problems,
    }


def check_a(prov: Provenance | None, symbols: Sequence[str]) -> dict[str, Any]:
    """RC-2128 (a) per symbol: every recorded raw file covering it is intact."""
    files = [check_raw_file(prov, r) for r in prov.raw_files] if prov is not None else []
    per_symbol: dict[str, Any] = {}
    for sym in symbols:
        mine = [f for f in files if sym in f["symbols"]]
        problems: list[str] = []
        if prov is None:
            problems.append("no_valid_provenance_record")
        elif not mine:
            problems.append("no_recorded_raw_file_for_symbol")
        problems += [f"{f['path']}: {p}" for f in mine for p in f["problems"]]
        per_symbol[sym] = {
            "raw_files": [f["path"] for f in mine],
            "problems": problems,
            "passed": not problems,
        }
    return {"raw_files": files, "symbols": per_symbol}


# --------------------------------------------------------------------------- (e)
def _token(line: str) -> str:
    return line.strip().strip("*`").strip()


def review_verdict(text: str) -> str:
    """``PASS`` / ``NEEDS_CHANGES`` / ``unknown`` from the last ``## Verdict`` section.

    ``PASS`` needs both ``PASS`` and ``BLOCKING_ISSUES=false`` on lines of their
    own and neither ``NEEDS_CHANGES`` nor ``BLOCKING_ISSUES=true``; anything
    else is not a pass (fail closed).
    """
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == VERDICT_HEADING]
    if not starts:
        return "unknown"
    tokens: set[str] = set()
    for line in lines[starts[-1] + 1 :]:
        if line.startswith("## "):
            break
        tokens.add(_token(line))
    if tokens & FAIL_TOKENS:
        return "NEEDS_CHANGES"
    return "PASS" if PASS_TOKENS <= tokens else "unknown"


def _file_sha(path: Path) -> str | None:
    return sha256_bytes(path.read_bytes()) if path.is_file() else None


def check_e(prov: Provenance | None, events_csv: Path | None) -> dict[str, Any]:
    """RC-2128 (e): the gate block ``RC2128`` (``passed`` False voids the run)."""
    if prov is None:
        return {
            "rule": GATE_RULE,
            "problems": ["no_valid_provenance_record"],
            "passed": False,
        }
    problems: list[str] = []
    parser_path = prov.resolve(prov.parser.path)
    parser_sha = _file_sha(parser_path)
    if parser_sha is None:
        problems.append("parser_missing")
    else:
        if parser_sha != prov.parser.sha256:
            problems.append("parser_sha256_differs_from_record")
        if parser_sha != prov.review.parser_sha256:
            problems.append("parser_is_not_the_reviewed_version")
    review_path = prov.resolve(prov.review.path)
    review_sha: str | None = None
    verdict = "unknown"
    names_parser = False
    if review_path.is_file():
        data = review_path.read_bytes()
        review_sha = sha256_bytes(data)
        text = data.decode("utf-8", errors="replace")
        verdict = review_verdict(text)
        names_parser = prov.review.parser_sha256 in text
        if review_sha != prov.review.sha256:
            problems.append("review_file_sha256_mismatch")
        if verdict != "PASS":
            problems.append("review_file_verdict_not_pass")
        if not names_parser:
            problems.append("review_file_does_not_name_parser_sha256")
    else:
        problems.append("review_file_missing")
    if prov.review.conclusion != "PASS":
        problems.append("recorded_review_conclusion_not_pass")
    csv_sha = _file_sha(events_csv) if events_csv is not None else None
    if csv_sha is None:
        problems.append("events_csv_missing")
    elif csv_sha != prov.events_csv.sha256:
        problems.append("events_csv_sha256_mismatch")
    return {
        "rule": GATE_RULE,
        "parser": {
            "path": prov.parser.path,
            "resolved_path": str(parser_path),
            "recorded_sha256": prov.parser.sha256,
            "reviewed_sha256": prov.review.parser_sha256,
            "actual_sha256": parser_sha,
        },
        "review": {
            "path": prov.review.path,
            "resolved_path": str(review_path),
            "recorded_sha256": prov.review.sha256,
            "actual_sha256": review_sha,
            "recorded_conclusion": prov.review.conclusion,
            "verdict_in_file": verdict,
            "names_parser_sha256": names_parser,
        },
        "events_csv": {
            "recorded_path": prov.events_csv.path,
            "used_path": str(events_csv) if events_csv is not None else None,
            "recorded_sha256": prov.events_csv.sha256,
            "actual_sha256": csv_sha,
        },
        "problems": problems,
        "passed": not problems,
    }


# --------------------------------------------------------------------------- run
def verify(record: Path | None, events_csv: Path | None, symbols: Sequence[str]) -> dict[str, Any]:
    """Both checks for one run: the ``official_provenance`` block of ``result.json``.

    A missing or malformed record fails (a) for every symbol and (e) for the
    run; ``run.py`` refuses those up front, so this only happens when
    ``execute`` is called directly.
    """
    prov: Provenance | None = None
    error: str | None = None
    if record is None:
        error = "no --official-provenance record given"
    else:
        try:
            prov = load_provenance(record)
        except ProvenanceError as exc:
            error = str(exc)
    a = check_a(prov, symbols)
    e = check_e(prov, events_csv)
    if error is not None:
        e["record_error"] = error
    return {
        "record": {
            "path": str(record) if record is not None else None,
            "sha256": prov.source_sha256 if prov is not None else None,
            "schema": SCHEMA,
            "error": error,
        },
        "a_raw_files": a["raw_files"],
        "a_symbols": a["symbols"],
        "e_parser_review": e,
    }
