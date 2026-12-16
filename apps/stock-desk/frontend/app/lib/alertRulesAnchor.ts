/**
 * Anchor for the alert-rules section at the bottom of the settings page.
 * The "manage alert rules" links jump straight to it instead of the page top.
 */
export const ALERT_RULES_ANCHOR_ID = "alert-rules";
export const ALERT_RULES_HREF = `/settings#${ALERT_RULES_ANCHOR_ID}`;

/**
 * Whether the settings page should scroll the alert-rules section into view.
 * The sections above it render a skeleton first and grow when settings load,
 * which pushes the section down after the browser already honoured the hash —
 * so the page re-scrolls once, when loading has finished.
 */
export function shouldScrollToAlertRules(hash: string, settingsLoaded: boolean): boolean {
  return settingsLoaded && hash === `#${ALERT_RULES_ANCHOR_ID}`;
}
