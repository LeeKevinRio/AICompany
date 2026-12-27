"""Build one throwaway DB for one scenario: seed.py <scenario> <db path> <last bar date>."""
import sqlite3
import sys
from contextlib import closing
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

from app.data.cache import PriceBarCache
from app.playbook.store import PlaybookStore
from tests.api_helpers import recent_bars
from tests.cash_floor_helpers import insert_buy
from tests.playbook_helpers import confirm_rule_set
from tests.same_day_helpers import hold

name, db, last = sys.argv[1], Path(sys.argv[2]), date.fromisoformat(sys.argv[3])
store = PlaybookStore(db_path=db)
cache = PriceBarCache(db)


def series(symbol, price, source="twse"):
    bars = recent_bars([price] * 120, symbol=symbol, end=last, source=source)
    cache.put(bars, source=source)
    cache.record_fetch(symbol, "TW", start=last - timedelta(days=500), end=last)


series("^TWII", 20000.0, "yfinance")
T = date(2026, 12, 24)
EXEC = date(2026, 12, 25)
STAMP = "2026-12-24T06:00:00+00:00"


def setup(symbols=("2330",), cash="1000000", priced=None):
    confirm_rule_set(store)
    store.ensure_batches(list(symbols), batches_per_target=3)
    store.set_capital(cash=Decimal(cash), total_deploy=Decimal("1000000"), source="initial")
    for s in symbols if priced is None else priced:
        series(s, 100.0)


def buy(symbol, batch_no=1, data=date(2026, 12, 22), execution=date(2026, 12, 23), **kw):
    """A raw pending buy row. Default: past due, symbol has no bars -> stays unsettled (class B)."""
    return insert_buy(db, symbol=symbol, batch_no=batch_no, data_date=data,
                      execution_date=execution, created_at=STAMP, **kw)


def today_buy(symbol, batch_no=1, **kw):
    """A buy issued earlier today: same execution date as this run."""
    return buy(symbol, batch_no, data=T, execution=EXEC, **kw)


def drop_cost(symbol, batch_no):
    b = store.get_batch(symbol, batch_no)
    store.save_batch(b.model_copy(update={"cost": None, "peak_close": None}))


def sell(symbol, batch_no, shares, execution, rule="S1", data=date(2026, 12, 22)):
    with closing(sqlite3.connect(db)) as c, c:
        c.execute(
            "INSERT INTO playbook_directives (created_at, rules_version, symbol, batch_no, action, shares,"
            " rule_id, rule_summary, data_date, execution_date, reference_price, limit_low, limit_high,"
            " data_status, source, status, settled) VALUES (?,1,?,?,'sell',?,?,?,?,?,'100','98','102',"
            " 'fresh','twse','pending',0)",
            (STAMP, symbol, batch_no, shares, rule, f"{rule} 合成舊列", data.isoformat(), execution.isoformat()))


if name == "s01_normal":
    setup(("2317", "2330"))
elif name == "s02_shrink":
    setup(cash="150000"); buy("1101")
elif name == "s03_insufficient":
    setup(cash="50000"); buy("1101")
elif name == "s04_negative":
    setup(("2317", "2330"), cash="-12345"); hold(store, "2317", 1, shares=1000)
elif name == "s04b_negative_noassets":
    setup(cash="-5000")
elif name == "s05_unvalued":
    setup(); hold(store, "9999", 1, shares=300); drop_cost("9999", 1)
elif name == "s06_ruleset":
    store.ensure_batches(["2330"], batches_per_target=3); series("2330", 100.0)
elif name == "s07_nonschedule":
    setup()
elif name == "s07b_nonschedule_reasons":
    setup(cash="50000"); buy("1101")
elif name == "s08_frozen":
    setup(cash="150000"); hold(store, "2330", 1, shares=300); buy("1101")
elif name == "s08b_frozen_reasons":
    setup(cash="50000"); hold(store, "2330", 1, shares=300); buy("1101")
elif name == "s09_refresh_shrink":
    setup(cash="150000"); buy("1101")
elif name == "s10a_multi_1_4_short":
    setup(cash="-5000"); hold(store, "9999", 1, shares=300); hold(store, "8888", 1, shares=100)
    buy("1101", low=None); buy("1216", None, high=None)
elif name == "s10b_multi_long_then_perline":
    setup(("2317", "2330"), cash="120000"); hold(store, "9999", 1, shares=300)
elif name == "s10c_multi_1_3_4":
    setup(cash="-1"); hold(store, "9999", 1, shares=300); drop_cost("9999", 1); buy("1216", low=None)
elif name == "s10d_multi_1_2_short":
    setup(cash="-50000"); hold(store, "9999", 1, shares=100)
elif name == "s10e_rules_changed":
    setup(cash="50000"); buy("1101"); hold(store, "9999", 1, shares=100)
elif name == "s11a_estimate_long":
    setup(); hold(store, "9999", 1, shares=300); hold(store, "8888", 1, shares=100)
elif name == "s11b_estimate_short":
    setup(); hold(store, "9999", 1, shares=300); hold(store, "8888", 1, shares=100); buy("1216", high=None)
elif name in ("s12a_nobatch_normal", "s12bc_nobatch_exit"):
    setup(cash="1000000")
    if name == "s12bc_nobatch_exit":
        hold(store, "2330", 2, shares=300)
    today_buy("1101", None, low=None); today_buy("1216", None); today_buy("2454", 1)
elif name == "s14_long_unbounded":
    setup()
    for i, s in enumerate(["1101", "1216", "1301", "1303", "2002", "2303", "2412", "2454", "2881", "2882"]):
        buy(s, None if i % 3 == 0 else 1, low=None)
elif name == "s15_pending_sell":
    setup(("2317", "2330"))
    hold(store, "2330", 1, shares=300, cost="200"); hold(store, "2317", 2, shares=400)
    sell("2317", 2, 400, date(2026, 12, 23))
    series("2317", 100.0)
    with closing(sqlite3.connect(db)) as c, c:
        c.execute("DELETE FROM price_bars_cache WHERE symbol='2317' AND trade_date>='2026-12-23'")
elif name == "s16_settlement":
    setup(("2317", "2330", "2454"), cash="1000000")
    hold(store, "2317", 1, shares=500)
    buy("2330", 1, data=date(2026, 12, 23), execution=T)                       # executes inside band
    buy("2454", 1, data=date(2026, 12, 23), execution=T, low="90", high="95")  # open outside band
    buy("1101", 1)                                                             # no bar: unsettled
    buy("1216", None, data=date(2026, 12, 23), execution=T); series("1216", 100.0)
    sell("2317", 1, 200, T, rule="P1", data=date(2026, 12, 23))
else:
    raise SystemExit(f"unknown scenario {name}")
print("seeded", name)
