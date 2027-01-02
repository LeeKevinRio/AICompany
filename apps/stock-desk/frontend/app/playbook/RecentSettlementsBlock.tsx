import { withNoBreakDates } from "../lib/noBreakDates";
import type { PlaybookRecentSettlementRow, PlaybookRecentSettlementsBlock } from "../lib/types";

/**
 * Standing list of recently judged lines (ADR-0051), on every mode and in every
 * `state`. Only the backend's own strings are rendered, in the order sent:
 * `heading`, `notes`, `rows`, `undated_note`, `undated_rows`. No other field is
 * read for wording, so the outcome is always stated in words, never by colour.
 * Always expanded: nothing is collapsed, truncated or paged. Renders nothing
 * when an older backend does not send the field.
 */
export function RecentSettlementsBlock({ block }: { block: PlaybookRecentSettlementsBlock | undefined }) {
  if (!block) return null;

  return (
    <section data-testid="recent-settlements" className="mt-6">
      <h2 className="text-lg font-semibold text-neutral-100">{block.heading}</h2>
      <div className="mt-3 space-y-2 break-words rounded-md border border-neutral-800 p-4 text-sm text-neutral-200">
        {block.notes.map((note, i) => (
          <p key={i}>{withNoBreakDates(note)}</p>
        ))}
        <Rows rows={block.rows} />
        {block.undated_note !== null && <p className="pt-2">{withNoBreakDates(block.undated_note)}</p>}
        <Rows rows={block.undated_rows} />
      </div>
    </section>
  );
}

function Rows({ rows }: { rows: PlaybookRecentSettlementRow[] }) {
  if (rows.length === 0) return null;

  return (
    <ul className="divide-y divide-neutral-800 border-y border-neutral-800">
      {rows.map((row) => (
        <li key={row.directive_id} className="space-y-1 py-3">
          <p className="font-medium text-neutral-100">{withNoBreakDates(row.text)}</p>
          {row.notes.map((note, i) => (
            <p key={i}>{withNoBreakDates(note)}</p>
          ))}
        </li>
      ))}
    </ul>
  );
}
