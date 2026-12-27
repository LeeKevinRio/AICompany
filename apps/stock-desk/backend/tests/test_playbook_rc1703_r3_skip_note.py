"""RC-1703: an R3 skip on the M1-1 path no longer reads 「。，」 (風控 2026-12-11).

Ruling: ``work/reviews/2026-12-11-RC1672結算句逐字審-RC1700至RC1706-風控.md`` RC-1703.
Only the R3 branch of ``_defer_for_index_gap`` drops the full stop of T9 before
``R3_SKIP_AFTER_LIMIT_NOTE``; the M1 deferral keeps it, and the R2 chase path,
whose detail has none, is untouched. ``wording.py`` is unchanged.
"""

from __future__ import annotations

from app.playbook.engine import evaluate
from app.playbook.models import BatchState, IndexSnapshot, MarketSnapshot, PlaybookEvaluation
from tests import playbook_helpers as helper

R3_RULE = "R3 順延上限：同一批順延累計 3 次後跳過該批。"


def _run(
    *, index: IndexSnapshot | None, market: MarketSnapshot, batch: BatchState
) -> PlaybookEvaluation:
    return evaluate(
        data_date=helper.TUESDAY,
        calendar=helper.calendar(),
        params=helper.params(),
        index=index,
        markets={"2330": market},
        batches=[batch],
        symbols={},
        portfolio=helper.portfolio(),
        pending_buys=(),
        previous_fast_market=None,
    )


def test_the_m1_1_skip_reads_one_comma() -> None:
    evaluation = _run(
        index=None,
        market=helper.market(close="100"),
        batch=helper.planned("2330", defer_count=2),
    )
    (skip,) = evaluation.directives
    assert (skip.rule_id, skip.action) == ("R3", "skip")
    assert skip.rule_summary == (
        f"{R3_RULE}｜M1 今日未評估（加權指數資料「資料不足」），"
        "本批順延第 3 次，累計達 3 次，跳過本批"
    )
    assert "。，" not in skip.rule_summary


def test_the_m1_deferral_keeps_its_full_stop() -> None:
    evaluation = _run(
        index=None,
        market=helper.market(close="100"),
        batch=helper.planned("2330", defer_count=0),
    )
    (deferral,) = evaluation.directives
    assert (deferral.rule_id, deferral.action) == ("M1", "defer")
    assert deferral.rule_summary.endswith(
        "｜M1 今日未評估（加權指數資料「資料不足」），本批順延第 1 次。"
    )


def test_the_r2_chase_skip_is_unchanged() -> None:
    evaluation = _run(
        index=helper.index(),
        market=helper.market(close="100", change_pct="9", bias25="0"),
        batch=helper.planned("2330", defer_count=2),
    )
    (skip,) = evaluation.directives
    assert (skip.rule_id, skip.action) == ("R3", "skip")
    assert skip.rule_summary == (
        f"{R3_RULE}｜漲幅 +9.00%、BIAS25 +0.00%；順延第 3 次，累計達 3 次，跳過本批"
    )
