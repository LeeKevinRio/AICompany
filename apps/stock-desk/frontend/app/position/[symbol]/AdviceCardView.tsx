import type { AdviceCard } from "../../lib/types";
import type { BarsPresentation } from "../../lib/dailyBarsUsability";
import { actionRawLabel, formatNumber, formatPercent, ruleDirectionLabel } from "../../lib/format";
import { directionShares, hasDirectionShareBar, ruleDirection } from "../../lib/ruleDirection";
import { buildFooterGuidance } from "../../lib/footerDisclosureWording";
import { buildDataAsOfBadge } from "../../lib/oneLinerWording";
import { ADVICE_CARD_TITLE } from "../../lib/sectionTitles";
import { LimitsCheckList } from "./LimitsCheckList";
import {
  ADVICE_CARD_GAP_TOP_NOTE,
  ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE,
  ADVICE_EVALUATION_ROW_GAP,
  ADVICE_EVALUATION_ROW_UNUSABLE_BARS,
  ADVICE_OPPOSING_DIRECTIONS_NOTE,
  MATCHED_RULES_EMPTY_GAP,
  MATCHED_RULES_EMPTY_UNUSABLE_BARS,
  MATCHED_RULES_HEADING_GAP,
  MATCHED_RULES_HEADING_UNUSABLE_BARS,
} from "../../lib/adviceWording";

/**
 * 圖形化 item 3 (CEO 2026-09-06): each matched rule carries a direction chip
 * (the existing `ruleDirectionLabel` word) and the 命中規則方向 section leads
 * with a 100% stacked bar of the direction weights. The direction per rule is
 * read back from `direction_weights[].actions` (`app/lib/ruleDirection.ts`),
 * never re-derived client-side.
 *
 * 風控 2026-09-06 圖形化審查 R1 / R5 / S-d 落地：
 * - R1: no glyph on the chip at all — a triangle beside 建設性 (= `add`) is an
 *   up-arrow next to an add rule; `componentWordingScan.test.ts` rejects
 *   arrow/triangle glyphs in this file.
 * - S-d: the chip is fully neutral (word only); the bar segments are three
 *   NEUTRAL greys told apart by the legend + labels, never a hue that the
 *   page already uses for a conclusion (sky = 進場評估 badge) or a warning.
 * - R5: the bar is a new derived number, so it carries its own standing
 *   qualifier (`DIRECTION_SHARE_QUALIFIER`) saying what the share is and that
 *   it is not a probability. Since CEO 第二次裁定 2026-09-06 the qualifier lives
 *   in the 頁尾揭露區 (`buildAdviceFooterItems`, same gate as the bar) and the
 *   bar carries a pointer sentence instead.
 */
const DIRECTION_CHIP_CLASS = "border-neutral-700 bg-neutral-900 text-neutral-300";

const DIRECTION_BAR_CLASS: Record<string, string> = {
  constructive: "bg-neutral-300",
  defensive: "bg-neutral-500",
  neutral: "bg-neutral-700",
};

export const DIRECTION_BAR_ARIA_LABEL = "命中規則方向權重占比";

/** creative-lead 起草（候選 A）→ risk-compliance-officer 逐字審；字面（含標點）不得再改動。 */
export const DIRECTION_SHARE_QUALIFIER =
  "占比為各方向命中規則權重佔全部命中規則權重總和的比例，不代表機率、達成率或建議強度。";

function DirectionChip({ direction }: { direction: string }) {
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-medium ${DIRECTION_CHIP_CLASS}`}>
      {ruleDirectionLabel(direction)}
    </span>
  );
}

/** 100% stacked bar of the direction weights; 2px surface gaps, ≤24px thick, legend + qualifier beneath. */
function DirectionWeightBar({ advice }: { advice: AdviceCard }) {
  const shares = directionShares(advice.direction_weights);
  if (!hasDirectionShareBar(advice)) return null;
  return (
    <div className="mb-3">
      <div role="img" aria-label={DIRECTION_BAR_ARIA_LABEL} className="flex h-3 w-full gap-0.5 overflow-hidden rounded-full">
        {shares
          .filter((s) => s.sharePct > 0)
          .map((s) => (
            <div
              key={s.direction}
              className={`h-full ${DIRECTION_BAR_CLASS[s.direction] ?? DIRECTION_BAR_CLASS.neutral}`}
              style={{ width: `${s.sharePct}%` }}
            />
          ))}
      </div>
      <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-neutral-400">
        {shares.map((s) => (
          <li key={s.direction} className="flex items-center gap-1.5">
            <span
              aria-hidden="true"
              className={`inline-block h-2.5 w-2.5 rounded-full ${DIRECTION_BAR_CLASS[s.direction] ?? DIRECTION_BAR_CLASS.neutral}`}
            />
            {ruleDirectionLabel(s.direction)} {s.sharePct.toFixed(0)}%
          </li>
        ))}
      </ul>
      {/*
        R5 qualifier (`DIRECTION_SHARE_QUALIFIER`)：CEO 第二次裁定 2026-09-06 推翻風控 A+4，
        下沉頁尾（`buildAdviceFooterItems`）；原位留指引句（L5）。
      */}
      <p className="mt-2 text-sm text-neutral-300">{buildFooterGuidance(ADVICE_CARD_TITLE)}</p>
    </div>
  );
}

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="mt-6">
      <h3 className="text-sm font-semibold text-neutral-200">{title}</h3>
      <div className="mt-2">{children}</div>
    </section>
  );
}

/**
 * True only when the matched rules really point opposite ways.
 *
 * The backend's directions are `constructive` / `defensive` / `neutral`
 * (`ACTION_DIRECTION` in `app/advice/engine.py`); only the first two are
 * opposed. `neutral` (the `hold` actions) is a third category, not a side, so
 * a defensive + neutral mix is *not* an opposition and must not claim one —
 * counting `direction_weights.length > 1` would have made that claim.
 */
export function hasOpposingDirections(advice: AdviceCard): boolean {
  const directions = new Set(advice.direction_weights.map((dw) => dw.direction));
  return directions.has("defensive") && directions.has("constructive");
}

export function AdviceCardView({
  advice,
  lastBarDate,
  cap1MigrationNotice = null,
  settingsFallbackNotice = null,
  barsPresentation,
  held = null,
}: {
  advice: AdviceCard;
  /**
   * L-8 (RC-1085 ~ RC-1087): `AdviceResponse.held`, passed through from the page, never inferred here.
   * Only `true` renders the held-mode action labels in the direction rows; anything else
   * (`false`, `null`, `undefined`) is treated as a candidate card (fail-closed).
   */
  held?: boolean | null;
  /**
   * ADR-delta F-1 / ADR-0045 F-3: how the page's ONE shared daily-bar verdict is presented (`null` = today's
   * output, "unusable" = F-1 wording, "gap" = the gap wording; W-8, W-12, W-13, W-14). Required, no default.
   */
  barsPresentation: BarsPresentation;
  lastBarDate: string | null;
  /** `AdviceResponse.settings_fallback_notice`, passed through to `LimitsCheckList` (list level). */
  settingsFallbackNotice?: string | null;
  /** `AdviceResponse.cap1_migration_notice`, passed through to `LimitsCheckList`. */
  cap1MigrationNotice?: string | null;
}) {
  const isHeldCard = held === true;
  const hasBlockedNotices = advice.blocked_notices.length > 0;
  // 風控 D-1 裁示 (b) 2026-10-04: same badge text as DecisionCard / OperationSummaryPanel, from the
  // same `/api/advice` DataMeta.last_bar_date; never `as_of` or `observation_window.end`.
  const dataAsOfBadge = buildDataAsOfBadge(lastBarDate);
  // ADR-0045 F-3: "gap" hides what "unusable" hides, with the gap wording (5.1 gap column).
  const barsHidden = barsPresentation !== null;
  const isGap = barsPresentation === "gap";

  return (
    <div className="rounded-lg border border-neutral-800 p-5">
      {/* ADR-delta F-1 W-13: top of the card body, never inside a details element. */}
      {barsHidden && (
        <p className="mb-2 text-sm text-neutral-300">{isGap ? ADVICE_CARD_GAP_TOP_NOTE : ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE}</p>
      )}
      {/*
        個股頁減負 FR-4 方向 A（風控預審 C5–C7；逐字審第一輪）：headline／信心等級／
        confidenceMeaning／disclaimer／建議數量區間／反面論點／失效條件 同進同退，
        全部移出本卡——它們在上方「操作摘要」完整且唯一呈現（C5/C6）。本卡收斂為
        純規則明細。

        The cross-reference line is the first child of the outer details element's expanded content in
        `page.tsx` (CEO 2026-09-19 moved it there from the summary); this card never renders it. The page
        picks its wording by card kind and by the daily-bar verdict (W-19, W-21).
      */}
      {dataAsOfBadge !== null && <p className="mb-1 text-xs text-neutral-400">{dataAsOfBadge}</p>}
      <p className="text-xs text-neutral-400">
        規則版本 {advice.rules_version}｜觀察區間：
        {advice.observation_window.start ?? "—"} ~ {advice.observation_window.end ?? "—"}
        （{advice.observation_window.bars ?? "—"} 根日線）
      </p>

      {hasBlockedNotices && (
        <div
          role="alert"
          className="mt-4 rounded-md border border-rose-800 bg-rose-950/50 px-4 py-3 text-sm text-rose-300"
        >
          <p className="font-semibold">加碼建議被風險上限擋下</p>
          <ul className="mt-1 list-disc pl-5">
            {advice.blocked_notices.map((notice, i) => (
              <li key={i}>{notice}</li>
            ))}
          </ul>
        </div>
      )}

      {advice.downgrade_notices.length > 0 && (
        <div className="mt-4 rounded-md border border-amber-800 bg-amber-950/40 px-4 py-3 text-sm text-amber-300">
          <ul className="list-disc pl-5">
            {advice.downgrade_notices.map((notice, i) => (
              <li key={i}>{notice}</li>
            ))}
          </ul>
        </div>
      )}

      <Section
        title={
          barsHidden
            ? isGap
              ? MATCHED_RULES_HEADING_GAP
              : MATCHED_RULES_HEADING_UNUSABLE_BARS
            : `命中規則（${advice.matched_rules.length} 條）`
        }
      >
        {advice.matched_rules.length === 0 ? (
          <p className="text-sm text-neutral-400">
            {barsHidden
              ? isGap
                ? MATCHED_RULES_EMPTY_GAP
                : MATCHED_RULES_EMPTY_UNUSABLE_BARS
              : "目前沒有規則命中。"}
          </p>
        ) : (
          <ul className="space-y-2">
            {advice.matched_rules.map((rule) => {
              const direction = ruleDirection(advice, rule.action);
              return (
              <li key={rule.id} className="rounded-md border border-neutral-800 p-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="flex flex-wrap items-center gap-2">
                    {direction !== null && <DirectionChip direction={direction} />}
                    <span className="font-medium text-neutral-100">{rule.name}</span>
                  </span>
                  <span className="text-xs text-neutral-400">
                    權重 {formatNumber(rule.weight, 2)}
                  </span>
                </div>
                <p className="mt-1 text-neutral-400">{rule.explanation}</p>
                <p className="mt-1 text-xs text-neutral-400">{rule.weight_meaning}</p>
              </li>
              );
            })}
          </ul>
        )}
      </Section>

      {/*
        D2 item 3 (限制清單 #10 / 機會清單 D2): the backend returns `direction_weights` and `has_conflict`
        with every card (`app/advice/engine.py`; not re-checked in this change), and this section shows them as returned, with no
        client-side re-derivation. `direction_weights` is the per-direction breakdown of the matched rules.
        `has_conflict` means that more than one action type matched, which is not necessarily a different
        *direction* (see the backend's own `_direction_weights`), so, on the held card only (`isHeldCard && advice.has_conflict`), it is shown as its own factual note and
        not folded into a claim of conflict.
      */}
      {advice.direction_weights.length > 0 && (
        <Section title="命中規則方向">
          <DirectionWeightBar advice={advice} />
          <ul className="space-y-1 text-sm text-neutral-300">
            {advice.direction_weights.map((dw) => (
              <li key={dw.direction}>
                {ruleDirectionLabel(dw.direction)}：權重 {formatNumber(dw.weight, 2)}
                {isHeldCard ? (
                  <>
                    （命中動作：
                    {dw.actions.map(actionRawLabel).join("、")}）
                  </>
                ) : null}
              </li>
            ))}
          </ul>
          {isHeldCard && advice.has_conflict && (
            <p className="mt-2 text-xs text-amber-300">本次命中規則涵蓋一種以上動作，方向分布如上列所示。</p>
          )}
          {/*
            W-20 (RC-995, RC-1000): shown whenever `hasOpposingDirections` is true.
            `has_conflict` only means "more than one matched action type", not
            necessarily an opposing *direction*; a real opposition is constructive
            and defensive both present. The sentence is shown regardless of the
            daily-bar verdict (`barsPresentation`) and deliberately does not describe
            how the action in the operation summary above was chosen.
          */}
          {hasOpposingDirections(advice) && (
            <p className="mt-2 text-xs text-amber-300">{ADVICE_OPPOSING_DIRECTIONS_NOTE}</p>
          )}
        </Section>
      )}

      <Section title="風險上限檢查">
        <LimitsCheckList
          limits={advice.limits_check}
          cap1MigrationNotice={cap1MigrationNotice}
          settingsFallbackNotice={settingsFallbackNotice}
          barsPresentation={barsPresentation}
        />
      </Section>

      <Section title="資料完整度">
        {barsHidden ? (
          // ADR-delta F-1 W-8: the whole line is replaced (it held only the rule counts and the completeness).
          <p className="text-sm text-neutral-400">{isGap ? ADVICE_EVALUATION_ROW_GAP : ADVICE_EVALUATION_ROW_UNUSABLE_BARS}</p>
        ) : (
          <p className="text-sm text-neutral-400">
            規則共 {advice.evaluation.total_rules} 條，可評估 {advice.evaluation.evaluated_rules}{" "}
            條，命中 {advice.evaluation.matched_rules} 條，資料完整度{" "}
            {formatPercent(advice.evaluation.data_completeness)}。
          </p>
        )}
        {advice.evaluation.skipped_rules.length > 0 && (
          <details className="mt-2 text-sm text-neutral-400">
            <summary className="cursor-pointer text-neutral-400">
              因資料不足被跳過的規則（{advice.evaluation.skipped_rules.length} 條）
            </summary>
            <ul className="mt-2 list-disc space-y-1 pl-5">
              {advice.evaluation.skipped_rules.map((skipped) => (
                <li key={skipped.id}>
                  {skipped.name}：{skipped.reason}
                </li>
              ))}
            </ul>
          </details>
        )}
      </Section>
    </div>
  );
}

/**
 * The 建議卡 group of `PageFooterDisclosures` (CEO 第二次裁定 2026-09-06): the
 * R5 qualifier, exactly when the direction-share bar it qualifies is drawn —
 * same gate (`hasDirectionShareBar`) as `DirectionWeightBar`, so the pointer
 * sentence in the card never points at an empty group and vice versa.
 */
export function buildAdviceFooterItems(advice: AdviceCard): string[] {
  return hasDirectionShareBar(advice) ? [DIRECTION_SHARE_QUALIFIER] : [];
}
