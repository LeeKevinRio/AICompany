"""Fetch TAIEX monthly pages 2002-12..2015-12, newest first; stop on the first anomaly."""
import json, sys, time, urllib.error, urllib.request
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = Path(sys.argv[1])
BUDGET = float(sys.argv[2])
URL = "https://www.twse.com.tw/rwd/zh/TAIEX/MI_5MINS_HIST?date={ym}01&response=json"
SPACING = 61.0
STOP = HERE / "STOPPED"
LAST = HERE / "last_request"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


OPENER = urllib.request.build_opener(NoRedirect)
FIELDS = json.loads((OUT / "200211.json").read_bytes())["fields"]


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(*a):
    print(now(), *a, flush=True)


def months():
    y, m = 2015, 12
    while (y, m) >= (2002, 12):
        yield f"{y:04d}{m:02d}"
        m -= 1
        if m == 0:
            y, m = y - 1, 12


def valid(body, ym):
    d = json.loads(body)
    return (d.get("stat") == "OK" and d.get("date") == ym + "01"
            and d.get("fields") == FIELDS and bool(d.get("data")))


def stop(ym, why):
    STOP.write_text(f"{now()} {ym} {why}\n")
    log("STOP", ym, why)
    sys.exit(2)


if STOP.exists():
    sys.exit("previously stopped: " + STOP.read_text())
t0 = time.time()
for ym in months():
    p = OUT / f"{ym}.json"
    if p.exists():
        try:
            if valid(p.read_bytes(), ym):
                continue
        except Exception:
            pass
        stop(ym, "existing file is not valid; not overwritten")
    wait = SPACING - (time.time() - float(LAST.read_text())) if LAST.exists() else 0
    if time.time() - t0 + max(wait, 0) > BUDGET:
        log("BUDGET_REACHED", ym)
        sys.exit(0)
    time.sleep(max(wait, 0))
    req = urllib.request.Request(URL.format(ym=ym), headers={"User-Agent": "Mozilla/5.0 research-client"})
    try:
        with OPENER.open(req, timeout=30) as r:
            status, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        stop(ym, f"HTTP {e.code} length {len(e.read())}")
    except Exception as e:
        stop(ym, f"{type(e).__name__}: {e}")
    finally:
        LAST.write_text(str(time.time()))
    if status != 200:
        stop(ym, f"HTTP {status} length {len(body)}")
    try:
        ok = valid(body, ym)
    except Exception:
        stop(ym, f"not JSON, length {len(body)}")
    if not ok:
        d = json.loads(body)
        stop(ym, f"unexpected content: stat={str(d.get('stat'))[:80]!r} date={str(d.get('date'))[:20]!r}")
    p.write_bytes(body)
    log("OK", ym, "rows", len(json.loads(body)["data"]))
log("DONE")
