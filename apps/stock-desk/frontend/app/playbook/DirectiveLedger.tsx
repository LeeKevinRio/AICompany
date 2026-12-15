import { DataMetaStatusBadge } from "../components/DataMetaStatusBadge";
import { dataStatusLabel } from "../lib/dataStatusLabel";
import { withNoBreakDates } from "../lib/noBreakDates";
import { REBALANCE_ROW_DISCLOSURE } from "../lib/rebalanceDisclosureWording";
import { collectRowNotes } from "../lib/rowNotes";
import type { PlaybookDirectiveLine } from "../lib/types";
import {
  directiveStatusLabel,
  ruleFamilyVisual,
  sortDirectiveLines,
  splitDirectiveLine,
} from "../lib/playbookView";

/** The status line's prefix, one source for every row kind (ADR-0048 M-6, RC-1851). */
const DATA_STATUS_PREFIX = "資料狀態";

/**
 * One 帳冊列 (視覺規範 §3): `border-l-4 border-y rounded-none` — deliberately
 * not `AdviceCardView`'s `rounded-lg border p-5` (§3.2/§5 R8: the two
 * containers must be visually distinguishable at a glance).
 *
 * `parts` is `directive.line` (the backend-rendered one-line 動作／股數／
 * 規則／依據資料日／預定執行日／參考價 sentence) split on its own `｜`
 * separator into segments — see `splitDirectiveLine`'s doc comment. Nothing
 * here recomposes a word of that sentence; the segments are only laid out
 * vertically instead of the backend's horizontal pipe-joined form, per §3.3's
 * wireframe, which requires 依據資料日／預定執行日／參考價 to be separately
 * always-visible rather than buried inside one long line (R1/R5).
 */
function DirectiveRow({ item }: { item: PlaybookDirectiveLine }) {
  const { directive } = item;
  const parts = splitDirectiveLine(item.line);
  const visual = ruleFamilyVisual(directive.rule_id);
  const notes = collectRowNotes(item);

  return (
    <li
      className={`rounded-none border-y border-neutral-800 border-l-4 px-4 py-3 ${visual.borderClass}`}
    >
      <div className="flex flex-wrap items-center gap-2">
        <span className={`rounded px-1.5 py-0.5 text-xs ${visual.chipClass}`}>
          規則 {directive.rule_id}
        </span>
        <span className="text-sm font-medium text-neutral-100">
          {parts[0]}・{parts[1]}・{parts[2]}
        </span>
        <span className="rounded bg-neutral-800 px-1.5 py-0.5 text-xs text-neutral-300">
          {directiveStatusLabel(directive.status)}
        </span>
      </div>

      {/* 觸發條件：公式與輸入來源逐字可見（R1），backend-rendered as-is. */}
      <p className="mt-2 text-sm text-neutral-400">{directive.rule_summary}</p>

      <div className="mt-2 grid grid-cols-1 gap-x-4 gap-y-1 text-xs text-neutral-400 sm:grid-cols-3">
        <span>{parts[4]}</span>
        <span>{parts[5]}</span>
        <span>{parts[6]}</span>
      </div>

      {/*
        N-168 same-row notes (art spec 2026-11-04 1.3): right after `line`'s last
        segment, before `limit_note`. Separate <p>s, never spliced into `line`.
        No container at all when there is nothing to show.
      */}
      {notes.length > 0 && (
        <div data-testid="row-notes" className="mt-2 space-y-1">
          {notes.map((note, i) => (
            <p key={i} className="break-words text-sm text-neutral-300">
              {withNoBreakDates(note)}
            </p>
          ))}
        </div>
      )}

      {/*
        排程台頁面審查 (suggested)：限價帶說明句（含「停損不設滑價帶」與市價單
        可能不成交）是揭露句，不是註腳，對比度提到 neutral-400。
      */}
      <p className="mt-2 text-xs text-neutral-400">{directive.limit_note}</p>

      {/*
        R5: 資料新鮮度不採沉默慣例，整列狀態行恆常顯示一行純文字（RC-1804）。
        `DataMetaStatusBadge` only overlays *additionally* on a non-fresh status:
        it is the badge alone that returns `null` on `fresh`, matching §3.3's
        "只有在非 fresh 時額外疊加既有徽章樣式"; the status line itself is never hidden.
        `stalenessMinutes`/`isWithinTtl` are `null` because `Directive` carries
        no per-line staleness-minute field — known limitation, noted in the
        hand-off report. `data_reason` (風控 2026-09-15 R3) is the data layer's
        sentence persisted with the line — a spliced series is served as
        `fresh`, so this is the only way the ledger can say so.

        ADR-0048 Decision 8 / M-6: a REBALANCE row (decided by `rule_id` only, Z-12)
        sums many symbols' closes, so no row-level label or 來源 applies. Same
        <p>, same prefix, then the generic disclosure, then `data_reason`; never
        truncated, clamped, tooltipped or collapsed (RC-1851).
      */}
      {directive.rule_id === "REBALANCE" ? (
        <p
          data-testid="rebalance-status-line"
          className="mt-1 whitespace-pre-line break-words text-xs text-neutral-400"
        >
          {DATA_STATUS_PREFIX} {REBALANCE_ROW_DISCLOSURE}
          {directive.data_reason ? `\n${directive.data_reason}` : null}
        </p>
      ) : (
        <p className="mt-1 flex flex-wrap items-center text-xs text-neutral-400">
          {DATA_STATUS_PREFIX} {dataStatusLabel(directive.data_status)}・來源 {directive.source}
          <DataMetaStatusBadge
            status={directive.data_status}
            stalenessMinutes={null}
            isWithinTtl={null}
            reason={directive.data_reason}
          />
        </p>
      )}
    </li>
  );
}

/**
 * `noDirectiveNote` is the backend's own sentence for an empty ledger on a day
 * every rule really was evaluated (四輪收斂裁決 題 12), or `null` on every other
 * day. `null` keeps the bare 「無。」: without the completeness flag the page
 * cannot tell 未命中 from 未評估, and 「無。」 is the honest answer to that
 * uncertainty. The 資料基準日 line stays either way (裁決: 資料基準日行保留).
 */
export function DirectiveLedger({
  directives,
  dataDate,
  noDirectiveNote,
}: {
  directives: PlaybookDirectiveLine[];
  dataDate: string;
  noDirectiveNote: string | null;
}) {
  const sorted = sortDirectiveLines(directives);

  return (
    <section className="mt-6">
      <h2 className="text-lg font-semibold text-neutral-100">今日指令帳冊</h2>
      {sorted.length === 0 ? (
        <div className="mt-3 rounded-none border-y border-neutral-800 border-l-4 border-l-neutral-600 px-4 py-3">
          <p className="text-sm text-neutral-300">{noDirectiveNote ?? "無。"}</p>
          <p className="mt-1 text-xs text-neutral-500">資料基準日 {dataDate}</p>
        </div>
      ) : (
        <ul className="mt-3 space-y-3">
          {sorted.map((item, index) => (
            <DirectiveRow
              key={`${item.directive.symbol}-${item.directive.batch_no ?? "—"}-${item.directive.rule_id}-${index}`}
              item={item}
            />
          ))}
        </ul>
      )}
    </section>
  );
}
