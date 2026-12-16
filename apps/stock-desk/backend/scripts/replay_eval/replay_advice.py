"""Day-by-day replay of the product's advice card (target ``advice_card``).

Ported from the research ``advice_card_eval.py`` and the Phase 0 prototype.
For every decision day ``t`` whose observation window is full, the product's
own ``compute_signals`` + ``build_advice`` run on exactly the bars dated
``[t - OBSERVATION_LOOKBACK_DAYS, t]`` (ADR-0020; the constant is imported, not
restated -- constraint C3), in the candidate (not held) context.

Gate V1 is asserted inside the loop: every bar handed to the product is dated
``<= t`` and every corporate-action event used, and every input date of its
factor, is ``<= t``. A violation raises :class:`V1Violation` and stops the run.

Variants differ only in the price path (see ``paths.py``) and, optionally, the
rule set; the cap-4 ATR of a dividend-adjusted variant is taken from the raw
(split-adjusted) path of the variant named in ``atr_from`` (spec 2.2, V7).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from scripts.replay_eval import twse_raw
from scripts.replay_eval.factors import Event, FactorSource, OfficialEvent, compute_factors

if TYPE_CHECKING:
    from app.advice.loader import RuleSet

DEFENSIVE = frozenset({"reduce", "stop_loss", "take_profit"})
ACTIONS = ("add", "hold", "reduce", "take_profit", "stop_loss", "insufficient_data")


class V1Violation(AssertionError):
    """A bar, event or factor input dated after the decision day reached the product."""


def lookback_days() -> int:
    """The product's observation window (ADR-0020), imported, never restated."""
    from app.signals.window import OBSERVATION_LOOKBACK_DAYS

    return int(OBSERVATION_LOOKBACK_DAYS)


def backend_dir() -> Path:
    """``apps/stock-desk/backend`` of the code being run."""
    return Path(__file__).resolve().parents[2]


def assert_app_is_local() -> Path:
    """Refuse to run against an ``app`` package outside this backend (G3 spirit).

    An editable install's ``.pth`` could otherwise load another checkout's
    ``app`` while the manifest records this one's commit.
    """
    import app

    location = Path(app.__file__).resolve().parent
    expected = backend_dir() / "app"
    if location != expected:
        raise RuntimeError(f"app imported from {location}, expected {expected}")
    return location


def default_rules_path() -> Path:
    from app.advice.loader import DEFAULT_RULES_PATH

    return Path(DEFAULT_RULES_PATH)


def load_ruleset(path: Path | None) -> RuleSet | None:
    """``None`` keeps the product default; otherwise ``load_rules(path)`` (spec 1.3)."""
    if path is None:
        return None
    from app.advice.loader import load_rules

    return load_rules(path)


def ruleset_version(ruleset: RuleSet | None) -> str:
    if ruleset is None:
        from app.advice.loader import load_default_rules

        return load_default_rules().version
    return ruleset.version


@dataclass(frozen=True)
class ReplaySpec:
    """How one variant turns the raw span into the bars the engine sees."""

    name: str
    #: Event kinds folded into the prices: ``{"split"}``, ``{"split", "div"}`` or empty.
    kinds: frozenset[str]
    split_volume: bool
    #: Variant whose raw-path ATR feeds this variant's cap 4 (V7); ``None`` = own.
    atr_from: str | None = None
    ruleset: Any = None
    #: ``"main"`` = the run's factor source; ``"approx"`` = market-model sensitivity.
    events_key: str = "main"


@dataclass
class ReplayResult:
    cards: dict[str, pd.DataFrame]
    events: list[Event]
    approx_events: list[Event]
    st: pd.DataFrame
    v1_checked: int = 0
    extra: dict[str, Any] = field(default_factory=dict)


class Replayer:
    """Runs the advice engine day by day for a set of :class:`ReplaySpec`."""

    def __init__(
        self,
        symbol: str,
        *,
        as_of: datetime,
        factor_source: FactorSource = "mkt_approx",
        official: list[OfficialEvent] | None = None,
    ) -> None:
        from app.advice.context import build_context
        from app.advice.engine import build_advice
        from app.advice.limits import PortfolioContext
        from app.signals.service import compute_signals

        self.symbol = symbol
        self.as_of = as_of
        self.factor_source: FactorSource = factor_source
        self.official = official
        self.lookback = lookback_days()
        self._build_context = build_context
        self._build_advice = build_advice
        self._portfolio = PortfolioContext
        self._compute_signals = compute_signals

    def factors(
        self, st: pd.DataFrame, tx_close: pd.Series, *, leaky: bool = False
    ) -> tuple[list[Event], list[Event]]:
        """``(main events, approximate events)`` for the contiguous span ``st``."""
        main = compute_factors(
            st,
            tx_close,
            source=self.factor_source,
            official=self.official,
            symbol=self.symbol,
            leaky_next_day=leaky,
        )
        if self.factor_source == "official":
            approx = compute_factors(st, tx_close, source="mkt_approx", leaky_next_day=leaky)
        else:
            approx = main
        return main, approx

    def run(
        self,
        st_raw: pd.DataFrame,
        tx: pd.DataFrame,
        specs: tuple[ReplaySpec, ...],
        *,
        only: set[pd.Timestamp] | None = None,
        until: pd.Timestamp | None = None,
        leaky: bool = False,
        check_v1: bool = True,
    ) -> ReplayResult:
        """Replay every decision day (or only ``only``) using data up to ``until``."""
        from scripts.replay_eval.paths import WindowBuilder

        st = st_raw if until is None else st_raw[st_raw["date"] <= until]
        st = twse_raw.longest_contiguous(st.reset_index(drop=True))
        txc = (tx if until is None else tx[tx["date"] <= until]).set_index("date")["close"]
        events, approx = self.factors(st, txc, leaky=leaky)
        recs: list[Any] = st.to_dict("records")
        builders = {}
        used: dict[str, list[Event]] = {}
        for spec in specs:
            pool = approx if spec.events_key == "approx" else events
            used[spec.name] = [e for e in pool if e.usable and e.kind in spec.kinds]
            builders[spec.name] = WindowBuilder(
                recs,
                used[spec.name],
                symbol=self.symbol,
                as_of=self.as_of,
                split_volume=spec.split_volume,
            )
        dates = st["date"]
        first_full = dates.iloc[0] + timedelta(days=self.lookback)
        out: dict[str, list[dict[str, Any]]] = {s.name: [] for s in specs}
        v1_checked = 0
        lo = 0
        for t in range(len(st)):
            d = dates.iloc[t]
            if d < first_full:
                continue
            while dates.iloc[lo] < d - timedelta(days=self.lookback):
                lo += 1
            if only is not None and d not in only:
                continue
            close_raw = float(recs[t]["close"])
            atr_by_name: dict[str, float | None] = {}
            for spec in specs:
                window = builders[spec.name].window(lo, t)
                if check_v1:
                    self._check_v1(window, builders[spec.name].events_up_to(d), d)
                    v1_checked += 1
                signals = self._compute_signals(self.symbol, window)
                kwargs: dict[str, Any] = {}
                if spec.atr_from is not None:
                    kwargs["atr"] = atr_by_name[spec.atr_from]
                pf = self._portfolio(
                    symbol=self.symbol,
                    close=close_raw,
                    position_market_value_twd=0.0,
                    quantity=0.0,
                    **kwargs,
                )
                card = self._build_advice(
                    symbol=self.symbol,
                    signals=signals,
                    portfolio=pf,
                    budget_from_default=False,
                    ruleset=spec.ruleset,
                )
                ctx = self._build_context(signals, pf)
                atr_by_name[spec.name] = ctx["atr14.last"]
                eff_atr = pf.atr if pf.atr is not None else ctx["atr14.last"]
                out[spec.name].append(
                    {
                        "date": d,
                        "action": card["action"],
                        "aggregated": card["aggregated_action"],
                        "confidence": card["confidence"],
                        "rules": ",".join(sorted(m["id"] for m in card["matched_rules"])),
                        "ctx": ctx,
                        "cap_close": close_raw,
                        "cap_atr": eff_atr,
                    }
                )
        frames = {}
        for spec in specs:
            df = pd.DataFrame(out[spec.name])
            frames[spec.name] = df.set_index("date") if len(df) else df
        return ReplayResult(
            cards=frames, events=events, approx_events=approx, st=st, v1_checked=v1_checked
        )

    @staticmethod
    def _check_v1(window: list[Any], used: list[Event], d: pd.Timestamp) -> None:
        day = d.date()
        if not window or window[-1].date != day or any(b.date > day for b in window):
            raise V1Violation(f"V1: bar after t at {day}")
        if any(e.date > d for e in used) or any(x > d for e in used for x in e.input_dates):
            raise V1Violation(f"V1: event or factor input after t at {day}")
