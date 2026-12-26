import { withNoBreakDates } from "../lib/noBreakDates";
import type { PlaybookCashFloorGapNotice } from "../lib/types";

/**
 * Standing disclosure of the cash-floor gap (風控 RC-2287): one always-expanded
 * block on every mode, including an empty book. Every string comes from the
 * backend and is rendered verbatim, one paragraph each, in the order sent. The
 * step strings carry their own numbering, so they are never put in a list
 * element. Renders nothing when an older backend does not send the field.
 */
export function CashFloorGapNotice({ notice }: { notice: PlaybookCashFloorGapNotice | undefined }) {
  if (!notice) return null;

  return (
    <div
      data-testid="cash-floor-gap-notice"
      role="note"
      className="mt-4 space-y-2 break-words rounded-md border border-neutral-500 bg-neutral-900/80 px-3 py-3 text-sm text-neutral-200"
    >
      <p>{withNoBreakDates(notice.lead)}</p>
      {notice.steps.map((step, i) => (
        <p key={i}>{withNoBreakDates(step)}</p>
      ))}
      {notice.footnotes.map((footnote, i) => (
        <p key={i}>{withNoBreakDates(footnote)}</p>
      ))}
    </div>
  );
}
