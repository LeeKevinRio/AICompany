"""Resumable, rate-adaptive downloader for TWSE STOCK_DAY monthly pages.

Usage: python -I fetch_twse_polite.py <raw_dir> <yyyymm_from> <yyyymm_to> <max_seconds> <sym> [<sym> ...]

Saves each month verbatim to <raw_dir>/stock/<sym>/<yyyymm>.json (same layout as
fetch_twse.py); months already saved with stat == "OK" are skipped. Symbols are
processed in the given order, months newest first. On HTTP 307 (rate limit) it
backs off exponentially and widens the spacing (55s start, +5s per 307, cap 75s; observed sustainable rate is about 1 request per minute).
Stops cleanly when max_seconds is reached.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

URL = "https://www.twse.com.tw/exchangeReport/STOCK_DAY?response=json&date={ym}01&stockNo={sym}"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(NoRedirect)


def months(a, b):
    out, (y, m), (y2, m2) = [], (int(a[:4]), int(a[4:])), (int(b[:4]), int(b[4:]))
    while (y, m) <= (y2, m2):
        out.append(f"{y:04d}{m:02d}")
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out[::-1]


def main():
    raw, a, b, budget = Path(sys.argv[1]), sys.argv[2], sys.argv[3], float(sys.argv[4])
    syms = sys.argv[5:]
    t0 = time.time()
    spacing, backoff = 55.0, 60.0
    for sym in syms:
        d = raw / "stock" / sym
        d.mkdir(parents=True, exist_ok=True)
        for ym in months(a, b):
            p = d / f"{ym}.json"
            if p.exists():
                try:
                    if json.loads(p.read_bytes()).get("stat") == "OK":
                        continue
                except Exception:
                    pass
            while True:
                if time.time() - t0 > budget:
                    print("BUDGET_REACHED", sym, ym, flush=True)
                    return
                req = urllib.request.Request(URL.format(ym=ym, sym=sym), headers={"User-Agent": "Mozilla/5.0 research-client"})
                try:
                    with OPENER.open(req, timeout=30) as r:
                        body = r.read()
                    doc = json.loads(body)
                    if doc.get("stat") == "OK":
                        p.write_bytes(body)
                    print(sym, ym, doc.get("stat"), len(doc.get("data") or []), "spacing", spacing, flush=True)
                    backoff = 60.0
                    time.sleep(spacing)
                    break
                except urllib.error.HTTPError as e:
                    print(sym, ym, "HTTP", e.code, "backoff", backoff, flush=True)
                    spacing = min(spacing + 5.0, 75.0)
                    time.sleep(backoff)
                    backoff = min(backoff * 1.5, 300.0)
                except Exception as e:
                    print(sym, ym, "ERR", type(e).__name__, flush=True)
                    time.sleep(backoff)
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
