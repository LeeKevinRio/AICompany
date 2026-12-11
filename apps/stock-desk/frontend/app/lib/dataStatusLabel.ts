/**
 * RC-1655' / RC-1671-L: the single mapping from a persisted directive
 * `data_status` to the label the 帳冊 row shows after "資料狀態".
 *
 * Only the four values of the approved L table are mapped. Anything else
 * (including the engine literal `insufficient_data`, `""` and unknown values)
 * is returned unchanged on purpose: an unexpected value must stay visible as a
 * tripwire, never be hidden or guessed (RC-1655 point 3, RC-1662).
 */
const DATA_STATUS_LABELS: Readonly<Record<string, string>> = {
  fresh: "主要源",
  backup: "備援源",
  cached_stale: "快取資料",
  unavailable: "資料不足",
};

export function dataStatusLabel(status: string): string {
  return Object.hasOwn(DATA_STATUS_LABELS, status) ? (DATA_STATUS_LABELS[status] as string) : status;
}
