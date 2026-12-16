"""Variant files (spec 1.3): pure configuration parsing, nothing is executed.

A variant file is YAML::

    name: advice_1.1.0_div_asof
    product_ref: HEAD          # git ref of the product backend; first version: HEAD only
    rules_file: null           # optional; loaded with app.advice.loader.load_rules
    dividend_adjust: asof      # none | asof
    split_adjust: true
    volume: split_adjusted     # split_adjusted | raw
    cap4_atr: raw_path         # own | raw_path (B takes A's raw-path ATR, spec 2.2 / V7)
    notes: free text

Cross-version execution (``product_ref`` other than HEAD) is deliberately not
here: the tech-architect review moves it to a later ``ref_runner.py`` behind an
ADR. ``run.py`` refuses such a variant with exit code 3.

Never imports ``app``.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

DIVIDEND_MODES = ("none", "asof")
VOLUME_MODES = ("split_adjusted", "raw")
ATR_MODES = ("own", "raw_path")
_KEYS = {
    "name",
    "product_ref",
    "rules_file",
    "dividend_adjust",
    "split_adjust",
    "volume",
    "cap4_atr",
    "notes",
}


class VariantError(ValueError):
    """A variant file is malformed."""


@dataclass(frozen=True)
class Variant:
    name: str
    product_ref: str
    rules_file: Path | None
    dividend_adjust: str
    split_adjust: bool
    volume: str
    cap4_atr: str
    notes: str
    source_path: Path
    source_text: str

    @property
    def kinds(self) -> frozenset[str]:
        """Event kinds folded into the prices the engine sees."""
        kinds = set()
        if self.split_adjust:
            kinds.add("split")
        if self.dividend_adjust == "asof":
            kinds.add("div")
        return frozenset(kinds)

    @property
    def split_volume(self) -> bool:
        return self.split_adjust and self.volume == "split_adjusted"

    def describe(self, product_sha: str, rules: str, factor_source: str) -> dict[str, Any]:
        """The ``variants`` block of ``result.json``."""
        out: dict[str, Any] = {
            "name": self.name,
            "product_ref": product_sha,
            "rules": rules,
            "dividend_adjust": (
                f"asof ({factor_source} factors)" if self.dividend_adjust == "asof" else "none"
            ),
            "split_adjust": self.split_adjust,
            "volume": self.volume,
        }
        if self.cap4_atr == "raw_path":
            out["cap4_atr"] = "taken from A (raw split-adjusted path)"
        return out


def parse_variant(path: Path) -> Variant:
    """Read and validate one variant file."""
    text = path.read_text(encoding="utf-8")
    raw = yaml.safe_load(text)
    if not isinstance(raw, dict):
        raise VariantError(f"{path.name}: top level must be a mapping")
    unknown = set(raw) - _KEYS
    if unknown:
        raise VariantError(f"{path.name}: unknown keys {sorted(unknown)}")
    name = raw.get("name")
    if not isinstance(name, str) or not name.strip():
        raise VariantError(f"{path.name}: name is required")
    product_ref = str(raw.get("product_ref") or "HEAD")
    if product_ref.startswith("-"):
        raise VariantError(f"{path.name}: product_ref must not start with '-'")
    dividend = str(raw.get("dividend_adjust", "none"))
    if dividend not in DIVIDEND_MODES:
        raise VariantError(f"{path.name}: dividend_adjust must be one of {DIVIDEND_MODES}")
    split = raw.get("split_adjust", True)
    if not isinstance(split, bool):
        raise VariantError(f"{path.name}: split_adjust must be true or false")
    volume = str(raw.get("volume", "split_adjusted" if split else "raw"))
    if volume not in VOLUME_MODES:
        raise VariantError(f"{path.name}: volume must be one of {VOLUME_MODES}")
    if volume == "split_adjusted" and not split:
        raise VariantError(f"{path.name}: volume split_adjusted needs split_adjust: true")
    atr = str(raw.get("cap4_atr", "own"))
    if atr not in ATR_MODES:
        raise VariantError(f"{path.name}: cap4_atr must be one of {ATR_MODES}")
    rules = raw.get("rules_file")
    rules_path = None
    if rules is not None:
        rules_path = Path(str(rules))
        if not rules_path.is_absolute():
            rules_path = (path.parent / rules_path).resolve()
    return Variant(
        name=name.strip(),
        product_ref=product_ref,
        rules_file=rules_path,
        dividend_adjust=dividend,
        split_adjust=split,
        volume=volume,
        cap4_atr=atr,
        notes=str(raw.get("notes") or ""),
        source_path=path,
        source_text=text,
    )


def check_pair(a: Variant, b: Variant | None) -> None:
    """Pair-level rules: B's ``raw_path`` ATR needs an A on the raw (undivided) path."""
    if b is None:
        if a.cap4_atr == "raw_path":
            raise VariantError("cap4_atr: raw_path needs a variant A to take the ATR from")
        return
    if a.cap4_atr == "raw_path":
        raise VariantError(f"{a.name}: variant A cannot take its ATR from itself")
    if b.cap4_atr == "raw_path" and a.dividend_adjust != "none":
        raise VariantError(f"{b.name}: cap4_atr raw_path needs A with dividend_adjust: none")
