/**
 * Usability audit small fixes (2026-12-16): B-5 currency default, C-1 alert
 * rules anchor, C-4 market picker dismissed on route change.
 */

import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { describe, expect, it } from "vitest";
import { AlertStatusStripView } from "../../components/AlertStatusStrip";
import { AlertRulesSection } from "../../settings/AlertRulesSection";
import { ALERT_RULES_ANCHOR_ID, ALERT_RULES_HREF, shouldScrollToAlertRules } from "../alertRulesAnchor";
import { visiblePendingSymbol } from "../directorySearch";
import { currencyAfterMarketChange } from "../positionFormDefaults";
import type { AlertEvent, AlertRule } from "../types";

describe("B-5 currencyAfterMarketChange", () => {
  it("defaults TW to TWD and US to USD when the user has not chosen a currency", () => {
    expect(currencyAfterMarketChange({ nextMarket: "TW", currentCurrency: "", currencyChosenByUser: false })).toBe("TWD");
    expect(currencyAfterMarketChange({ nextMarket: "US", currentCurrency: "", currencyChosenByUser: false })).toBe("USD");
  });

  it("follows a corrected market while the currency was only a default", () => {
    expect(currencyAfterMarketChange({ nextMarket: "US", currentCurrency: "TWD", currencyChosenByUser: false })).toBe("USD");
  });

  it("keeps a currency the user picked by hand", () => {
    expect(currencyAfterMarketChange({ nextMarket: "US", currentCurrency: "TWD", currencyChosenByUser: true })).toBe("TWD");
  });
});

const RULE: AlertRule = {
  id: 1,
  type: "price_above",
  symbol: "2330",
  market: "TW",
  params: { threshold: 600 },
  enabled: true,
  note: null,
  created_at: "2026-09-01T00:00:00Z",
  updated_at: "2026-09-01T00:00:00Z",
};

const EVENT: AlertEvent = {
  id: 1,
  rule_id: 1,
  rule_type: "price_above",
  symbol: "2330",
  market: "TW",
  message: "m",
  observed: { close: 605 },
  triggered_at: "2026-09-19T01:00:00Z",
  acknowledged: false,
  acknowledged_at: null,
};

describe("C-1 alert rules anchor", () => {
  it("every manage-rules link of the strip targets the anchor", () => {
    const states = [
      { rules: [RULE], events: [EVENT], schedulerEnabled: true },
      { rules: [RULE], events: [], schedulerEnabled: false },
      { rules: [], events: [], schedulerEnabled: true },
    ];
    for (const state of states) {
      const html = renderToStaticMarkup(
        createElement(AlertStatusStripView, { ...state, onAck: () => {}, ackPending: false }),
      );
      expect(html).toContain(`href="${ALERT_RULES_HREF}"`);
      expect(html).not.toContain('href="/settings"');
    }
    expect(ALERT_RULES_HREF).toBe("/settings#alert-rules");
  });

  it("the rules section carries the anchor id", () => {
    const client = new QueryClient();
    const html = renderToStaticMarkup(
      createElement(QueryClientProvider, { client }, createElement(AlertRulesSection)),
    );
    expect(html).toContain(`id="${ALERT_RULES_ANCHOR_ID}"`);
  });

  it("re-scrolls only for the anchor hash and once settings have loaded", () => {
    expect(shouldScrollToAlertRules("#alert-rules", true)).toBe(true);
    expect(shouldScrollToAlertRules("#alert-rules", false)).toBe(false);
    expect(shouldScrollToAlertRules("", true)).toBe(false);
    expect(shouldScrollToAlertRules("#other", true)).toBe(false);
  });
});

describe("C-4 market picker lifetime", () => {
  it("shows on the page it was opened on", () => {
    expect(visiblePendingSymbol({ symbol: "9998", pathname: "/" }, "/")).toBe("9998");
  });

  it("is hidden after a route change", () => {
    expect(visiblePendingSymbol({ symbol: "9998", pathname: "/" }, "/playbook")).toBeNull();
    expect(visiblePendingSymbol({ symbol: "9998", pathname: "/playbook" }, "/positions")).toBeNull();
  });

  it("is hidden when nothing is pending", () => {
    expect(visiblePendingSymbol(null, "/")).toBeNull();
  });
});
