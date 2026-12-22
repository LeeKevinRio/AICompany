"""Parse archived TWSE TWT49U (ex-rights / ex-dividend) JSON responses.

Usage: python3 -I parse_twt49u.py --raw-dir raw --out official_factors.csv

Reads every ``*.json`` file in --raw-dir (non-JSON files such as the archived
HTTP 307 block pages end in ``.html`` and are never read), keeps symbols
0050 and 2330, and writes ``symbol,ex_date,previous_close,reference_price``.

Rules (any violation aborts with a non-zero exit code; nothing is skipped):
  * every file must have stat == "OK" and the exact expected field list;
  * every row must have 15 cells and a parsable ROC date inside the file's
    own strDate..endDate window;
  * for target symbols the previous close and the reference price must be
    positive decimals (thousands separators removed);
  * ROC year + 1911 = Gregorian year; ex_date is ISO YYYY-MM-DD;
  * previous_close = column "除權息前收盤價", reference_price = column
    "除權息參考價" (strings, as published, e.g. "159.00");
  * two events of the same symbol on the same ex-date (within or across
    files) cannot be represented unambiguously -> abort, never merge;
  * output is sorted by (symbol, ex_date); newline is "\\n"; deterministic.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

TARGETS = ("0050", "2330")
EXPECTED_FIELDS = [
    "資料日期", "股票代號", "股票名稱", "除權息前收盤價", "除權息參考價", "權值+息值",
    "權/息", "漲停價格", "跌停價格", "開盤競價基準", "減除股利參考價", "詳細資料",
    "最近一次申報資料 季別/日期", "最近一次申報每股 (單位)淨值", "最近一次申報每股 (單位)盈餘",
]
KINDS = {"權", "息", "權息"}
ROC_DATE = re.compile(r"(\d{2,3})年(\d{2})月(\d{2})日")
YMD = re.compile(r"\d{8}")


class ParseError(Exception):
    pass


def roc_to_date(text: str, where: str) -> date:
    m = ROC_DATE.fullmatch(text.strip())
    if not m:
        raise ParseError(f"{where}: bad ROC date {text!r}")
    try:
        return date(int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3)))
    except ValueError as exc:
        raise ParseError(f"{where}: invalid date {text!r}: {exc}") from exc


def price(text: object, where: str) -> str:
    if not isinstance(text, str):
        raise ParseError(f"{where}: price is not a string: {text!r}")
    cleaned = text.replace(",", "").strip()
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ParseError(f"{where}: bad number {text!r}") from exc
    if not value.is_finite() or value <= 0:
        raise ParseError(f"{where}: non-positive number {text!r}")
    return cleaned


def parse_file(path: Path) -> tuple[list[tuple[str, date, str, str, str]], tuple[date, date]]:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ParseError(f"{path.name}: not valid JSON: {exc}") from exc
    if not isinstance(doc, dict):
        raise ParseError(f"{path.name}: top level is not an object")
    if doc.get("stat") != "OK":
        raise ParseError(f"{path.name}: stat is {doc.get('stat')!r}, expected 'OK'")
    if doc.get("fields") != EXPECTED_FIELDS:
        raise ParseError(f"{path.name}: unexpected field list {doc.get('fields')!r}")
    lo_s, hi_s = str(doc.get("strDate")), str(doc.get("endDate"))
    if not (YMD.fullmatch(lo_s) and YMD.fullmatch(hi_s)):
        raise ParseError(f"{path.name}: bad strDate/endDate {lo_s!r}/{hi_s!r}")
    lo = date(int(lo_s[:4]), int(lo_s[4:6]), int(lo_s[6:]))
    hi = date(int(hi_s[:4]), int(hi_s[4:6]), int(hi_s[6:]))
    data = doc.get("data")
    if not isinstance(data, list):
        raise ParseError(f"{path.name}: 'data' is not a list")
    out = []
    for i, row in enumerate(data):
        where = f"{path.name} row {i}"
        if not isinstance(row, list) or len(row) != len(EXPECTED_FIELDS):
            raise ParseError(f"{where}: expected {len(EXPECTED_FIELDS)} cells")
        ex = roc_to_date(row[0], where)
        if not lo <= ex <= hi:
            raise ParseError(f"{where}: ex-date {ex} outside {lo}..{hi}")
        symbol = str(row[1]).strip()
        if symbol not in TARGETS:
            continue
        prev = price(row[3], f"{where} previous_close")
        ref = price(row[4], f"{where} reference_price")
        kind = str(row[6]).strip()
        if kind not in KINDS:
            raise ParseError(f"{where}: unknown event kind {kind!r}")
        out.append((symbol, ex, prev, ref, kind))
    return out, (lo, hi)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw-dir", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    args = ap.parse_args()
    files = sorted(args.raw_dir.glob("*.json"))
    if not files:
        print("error: no .json files in raw dir", file=sys.stderr)
        return 1
    events: dict[tuple[str, date], tuple[str, str, str, str]] = {}
    windows = []
    try:
        for f in files:
            rows, window = parse_file(f)
            windows.append((f.name, window))
            for symbol, ex, prev, ref, kind in rows:
                key = (symbol, ex)
                if key in events:
                    raise ParseError(f"{f.name}: duplicate event for {symbol} on {ex}; refusing to merge")
                events[key] = (prev, ref, kind, f.name)
    except ParseError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    with args.out.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["symbol", "ex_date", "previous_close", "reference_price"])
        for (symbol, ex), (prev, ref, _kind, _src) in sorted(events.items()):
            w.writerow([symbol, ex.isoformat(), prev, ref])
    for name, (lo, hi) in windows:
        print(f"file {name}: window {lo}..{hi}")
    for symbol in TARGETS:
        mine = [(ex, v[2]) for (s, ex), v in sorted(events.items()) if s == symbol]
        kinds = sorted({k for _, k in mine})
        print(f"{symbol}: {len(mine)} events, kinds={kinds}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
