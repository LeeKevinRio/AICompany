"""Download official TWSE monthly JSON pages (public data) into a raw cache dir.

Usage:
  python -I fetch_twse.py <raw_dir> taiex <yyyymm_from> <yyyymm_to>
  python -I fetch_twse.py <raw_dir> taiex_tr <yyyymm_from> <yyyymm_to>
  python -I fetch_twse.py <raw_dir> stock <symbol> <yyyymm_from> <yyyymm_to>

Each month is saved verbatim as <raw_dir>/<kind>/<key>/<yyyymm>.json and is never
re-downloaded once a file with stat == "OK" exists. Requests are spaced to stay
well under the TWSE rate limit. Nothing is parsed or interpreted here.
"""
from __future__ import annotations

import json
import sys
import time
import urllib.request
from pathlib import Path

URLS = {
    "taiex": "https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST?date={ym}01&response=json",
    "taiex_tr": "https://www.twse.com.tw/rwd/zh/TAIEX/MFI94U?date={ym}01&response=json",
    "stock": "https://www.twse.com.tw/exchangeReport/STOCK_DAY?response=json&date={ym}01&stockNo={sym}",
}
SPACING_S = 15.0


def months(a: str, b: str):
    """Months from a to b inclusive; newest first (so an interrupted run still
    leaves one contiguous recent block)."""
    out = []
    y, m = int(a[:4]), int(a[4:])
    y2, m2 = int(b[:4]), int(b[4:])
    while (y, m) <= (y2, m2):
        out.append(f"{y:04d}{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return reversed(out)


def fetch(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 research-client"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.read()


def main() -> None:
    raw = Path(sys.argv[1])
    kind = sys.argv[2]
    if kind == "stock":
        sym, a, b = sys.argv[3], sys.argv[4], sys.argv[5]
    else:
        sym, a, b = kind, sys.argv[3], sys.argv[4]
    out_dir = raw / kind / sym
    out_dir.mkdir(parents=True, exist_ok=True)
    for ym in months(a, b):
        path = out_dir / f"{ym}.json"
        if path.exists():
            try:
                if json.loads(path.read_bytes()).get("stat") == "OK":
                    continue
            except Exception:
                pass
        url = URLS[kind].format(ym=ym, sym=sym)
        for attempt in range(40):
            try:
                body = fetch(url)
                doc = json.loads(body)
                path.write_bytes(body)
                print(ym, doc.get("stat"), len(doc.get("data") or []), flush=True)
                break
            except Exception as exc:  # WAF page / timeout: back off and retry
                print(ym, "retry", attempt, type(exc).__name__, getattr(exc, "code", ""), flush=True)
                time.sleep(90)
        time.sleep(SPACING_S)


if __name__ == "__main__":
    main()
