/**
 * RC-1630 / RC-1634: the single decision on whether the "資料來源：{source}"
 * prefix is drawn next to a `DataMeta` badge.
 *
 * The prefix is omitted ONLY when the source is the backend's "no source"
 * placeholder AND the data status is `unavailable` (nothing was obtained, so
 * there is no source to name). Any other combination keeps the prefix, so a
 * "none" source beside a status that claims data would still surface and be
 * caught by the e2e internal-name scan instead of being silently hidden.
 *
 * `status` is `DataMeta.status` (a plain string in `lib/types.ts`), shared by
 * the bars, signals and advice envelopes.
 */
export function shouldShowDataSourcePrefix(source: string, status: string): boolean {
  return !(source === "none" && status === "unavailable");
}
