/**
 * 決策卡（`work/stock-desk-一眼一句簡化-派工單.md` §5.4／視覺規範 B.7）DOM 驗證。
 * 比照 `operationSummary.test.ts` 的作法：render `DecisionCardBody` 直接透過
 * `renderToStaticMarkup`，覆蓋 held（cost anchor）、not-held、close-unknown、
 * no_action、no_price、bars 為 null 六種狀態；並針對風控 required 條件 1／2
 * （距離小字前綴與符號、0.0% 邊界、「距現價」VETO）與條件 4／9／10（aria-label、
 * 股數＋alert 同層、StaleDataAlert）各自補一則專屬斷言。
 */

import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import type { AdviceCard, AdviceResponse, Bar } from "../types";
import { DecisionCardBody } from "../../position/[symbol]/DecisionCard";
import { computeKeyLevels } from "../keyLevels";
import { KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE } from "../../position/[symbol]/KeyLevelsPanel";
import {
  DECISION_CARD_ARIA_LABEL,
  DECISION_CARD_INVALIDATION_PREFIX,
  DECISION_CARD_INVALIDATION_PREFIX_ONE_OF,
  DECISION_CARD_QUANTITY_LABEL,
} from "../decisionCardWording";
import {
  CANDIDATE_CONFIDENCE_NOT_COMPARABLE_NOTE,
  CONFIDENCE_PREFIX,
  HELD_ACTION_LABELS,
  INSUFFICIENT_DATA_NO_EVALUATION,
  NOT_HELD_BADGE,
  QUANTITY_RANGE_ABSENT_SHORT,
  RULE_SOURCE_CHIP,
} from "../adviceWording";
import { UNVALIDATED_EXPLANATION, UNVALIDATED_LABEL } from "../riskRemediationWording";
import { evaluateDailyBarsUsability } from "../dailyBarsUsability";

function makeBars(
  n: number,
  closeOf: (i: number) => number = (i) => 100 + (i % 7),
): Bar[] {
  return Array.from({ length: n }, (_, i) => ({
    date: `2026-0${1 + Math.floor(i / 28)}-${String(1 + (i % 28)).padStart(2, "0")}`,
    open: "100",
    // bars-verdict-v1 V-3: open and close must lie within [low, high], so the range widens to fit the close.
    high: String(Math.max(106, closeOf(i))),
    low: String(Math.min(95, closeOf(i))),
    close: String(closeOf(i)),
    volume: 1000,
    currency: "TWD",
    source: "demo",
  }));
}

function makeCard(overrides: Partial<AdviceCard> = {}): AdviceCard {
  return {
    symbol: "2330",
    action: "add",
    quantity_range: {
      min_shares: 500,
      max_shares: 1000,
      restores_compliance: true,
      basis: "以「單一標的佔比上限」為最小可用額度換算，最多可再買進 1000 股。",
    },
    matched_rules: [
      {
        id: "uptrend_ma_stack",
        name: "均線多頭排列",
        action: "add",
        weight: 0.5,
        weight_meaning: "權重為規則優先序，非機率、勝率或預期報酬",
        explanation: "5 日、20 日、60 日均線由上而下排列。",
        invalidation: null,
      },
    ],
    counterarguments: [],
    invalidation_conditions: [],
    confidence: "medium",
    confidence_meaning: "信心等級反映規則一致性與資料完整度，非勝率或機率",
    rules_version: "1.0.2",
    as_of: "2026-09-18T09:00:00+08:00",
    observation_window: { start: "2025-05-01", end: "2026-09-18", bars: 300 },
    disclaimer: "依固定規則產生的操作參考，規則與價位未經歷史驗證；可能有誤，照做也可能虧損，是否採用由你決定。日線收盤資料，非即時。",
    limits_check: [],
    action_weights: [],
    direction_weights: [],
    has_conflict: false,
    aggregated_action: "add",
    blocked_action: null,
    blocked_notices: [],
    downgrade_notices: [],
    evaluation: {
      total_rules: 1,
      evaluated_rules: 1,
      matched_rules: 1,
      data_completeness: 1,
      skipped_rules: [],
    },
    ...overrides,
  };
}

function makeResponse(overrides: Partial<AdviceResponse> = {}): AdviceResponse {
  return {
    symbol: "2330",
    market: "TW",
    status: "ok",
    reason: null,
    as_of: "2026-09-18T09:00:00+08:00",
    held: true,
    position_ids: [1],
    portfolio_context: {} as unknown as AdviceResponse["portfolio_context"],
    context_notes: [],
    cap1_migration_notice: null,
    settings_fallback_notice: null,
    advice: makeCard(),
    data: {
      status: "fresh",
      source: "twse",
      staleness_minutes: 5,
      is_within_ttl: null,
      bar_count: 300,
      first_bar_date: "2025-05-01",
      last_bar_date: "2026-09-18",
      trading_days_behind: null,
      reason: null,
    },
    ...overrides,
  };
}

// X-4 (ADR-0045 5.3): `barsUsability` is required; the helper hands in the page's one verdict for the same bars.
function renderCard(
  props: Omit<Parameters<typeof DecisionCardBody>[0], "barsUsability"> &
    Partial<Pick<Parameters<typeof DecisionCardBody>[0], "barsUsability">>,
): string {
  return renderToStaticMarkup(
    createElement(DecisionCardBody, {
      barsUsability: props.bars !== null ? evaluateDailyBarsUsability(props.bars, "TW") : null,
      ...props,
    }),
  );
}

describe("DecisionCardBody — held（R-6：以最新收盤為基準）", () => {
  it("動作大字＋RULE_SOURCE_CHIP、四格數字（含距離前綴「距最新收盤 」）、股數、aria-label 皆存在；無「距現價」", () => {
    const bars = makeBars(80);
    const html = renderCard({
      response: makeResponse(),
      bars,
      anchorSource: "cost",
      avgCost: 120,
    });
    expect(html).toContain(HELD_ACTION_LABELS.add);
    expect(html).toContain(RULE_SOURCE_CHIP);
    expect(html).toContain("距最新收盤");
    expect(html).not.toContain("距現價");
    expect(html).toContain("500 ~ 1,000 股");
  });

  it("restores_compliance=false 且防禦型動作：role=alert 的 basis 出現在卡內，與股數同層（required 條件 9）", () => {
    const BASIS_ALERT =
      "目前部位超出「單一產業佔比上限」，建議量 200 股已為持股全數；該上限由其他部位驅動，賣出後仍為違反。";
    const bars = makeBars(80);
    const response = makeResponse({
      advice: makeCard({
        action: "reduce",
        quantity_range: {
          min_shares: 200,
          max_shares: 200,
          restores_compliance: false,
          basis: BASIS_ALERT,
        },
      }),
    });
    const html = renderCard({
      response,
      bars,
      anchorSource: "cost",
      avgCost: 120,
    });
    expect(html).toContain('role="alert"');
    expect(html).toContain(BASIS_ALERT);
    expect(html).toContain("200 ~ 200 股");
  });

  // 字面更新（風控 2026-10-26 定稿 C-11）：停利格已移出決策卡，原「停利距離為正號」斷言換成
  // 「卡內不再有任何正號距離」（停損距離仍為負號）。
  it("符號由算式動態決定（風控 required 條件 2）：R-6 後錨點恆為最新收盤，即使 avgCost 遠高於收盤，停損距離仍為負號；停利格已移出，卡內沒有正號距離", () => {
    // close 落在 100~106 之間（見 makeBars 預設）；舊制以成本為錨時停損會高於收盤（距離為正），
    // 現在停損 <= 收盤 <= 停利，與 avgCost 無關。
    const bars = makeBars(80);
    const html = renderCard({
      response: makeResponse(),
      bars,
      anchorSource: "cost",
      avgCost: 100000,
    });
    expect(html).toMatch(/距最新收盤 -\d+(\.\d)?%/);
    expect(html).not.toMatch(/距最新收盤 \+/);
  });
});

describe("DecisionCardBody — not-held（候選模式，anchorSource=close-not-held）", () => {
  it("支持分支：CANDIDATE_HEADING_LABEL＋compositionText 與 supportiveDisclaimer 同層、NOT_HELD_BADGE 徽章與 buildStopBasisConfirmedNotHeld 全句常駐", () => {
    const bars = makeBars(80);
    const response = makeResponse({
      held: false,
      advice: makeCard({
        action: "add",
        matched_rules: [makeCard().matched_rules[0]!],
      }),
    });
    const html = renderCard({
      response,
      bars,
      anchorSource: "close-not-held",
      avgCost: null,
    });
    expect(html).toContain("進場評估");
    expect(html).toContain("這不構成進場理由。");
    expect(html).toContain(NOT_HELD_BADGE);
    expect(html).toContain("未持有此標的，以最新收盤");
    expect(html).toContain("試算；此數字不是任何進場暗示。");
  });

  it("不支持分支：CANDIDATE_NOT_SUPPORTIVE_TEXT 常駐，且不含支持分支的 compositionText", () => {
    const bars = makeBars(80);
    const response = makeResponse({
      held: false,
      advice: makeCard({ action: "hold", matched_rules: [] }),
    });
    const html = renderCard({
      response,
      bars,
      anchorSource: "close-not-held",
      avgCost: null,
    });
    expect(html).toContain("本次未支持進場");
  });
});

describe("DecisionCardBody — close-unknown（持倉狀態未知）", () => {
  it("不得顯示「未持有」；停損／停利兩格「—」、不畫距離、不印基準標籤", () => {
    const bars = makeBars(80);
    const html = renderCard({
      response: makeResponse(),
      bars,
      anchorSource: "close-unknown",
      avgCost: null,
    });
    expect(html).not.toContain(NOT_HELD_BADGE);
    expect(html).not.toContain("距最新收盤");
    expect(html).not.toContain("基準價（");
    // 收盤仍照常顯示（不受 anchorSource 影響）——最後一根日線（index 79）收盤
    // 依 `makeBars` 預設公式 100 + (79 % 7) = 102。
    const levelsClose = (102).toLocaleString("zh-TW", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    });
    expect(html).toContain(levelsClose);
  });

  // Q1（qa high，決策卡第二輪修正）：徽章與 buildStopBasisConfirmedNotHeld 全句
  // 必須同一個閘門，`levels === null`（bars 不可用）時全句仍常駐，價格印「—」。
  it("Q1：bars 為 null 且 anchorSource=close-not-held 時，NOT_HELD_BADGE 徽章與全句仍同時常駐，價格代入「—」", () => {
    const html = renderCard({
      response: makeResponse({
        held: false,
        advice: makeCard({ action: "hold" }),
      }),
      bars: null,
      anchorSource: "close-not-held",
      avgCost: null,
    });
    expect(html).toContain(NOT_HELD_BADGE);
    expect(html).toContain(
      "未持有此標的，以最新收盤 — 試算；此數字不是任何進場暗示。",
    );
  });
});

describe("DecisionCardBody — R2（決策卡第二輪修正）：兩來源矛盾時降級為 close-unknown", () => {
  it('model.kind === "held" 但 anchorSource === "close-not-held"：視同 close-unknown，不顯示未持有徽章／全句／基準標籤，停損停利「—」不畫距離', () => {
    const bars = makeBars(80);
    const html = renderCard({
      response: makeResponse(), // held: true, action: "add"
      bars,
      anchorSource: "close-not-held",
      avgCost: 120,
    });
    expect(html).not.toContain(NOT_HELD_BADGE);
    expect(html).not.toContain("未持有此標的，以最新收盤");
    expect(html).not.toContain("基準價（");
    expect(html).not.toContain("距最新收盤");
    // 動作大字仍照 held 分支正常顯示（矛盾只影響「持有狀態」相關的徽章/標籤/水位，不影響主字）。
    expect(html).toContain(HELD_ACTION_LABELS.add);
    expect(html).toContain(RULE_SOURCE_CHIP);
  });

  it('model.kind === "candidate" 但 anchorSource === "cost"：視同 close-unknown，不顯示未持有徽章／全句／基準標籤，停損停利「—」不畫距離', () => {
    const bars = makeBars(80);
    const html = renderCard({
      response: makeResponse({
        held: false,
        advice: makeCard({ action: "add" }),
      }),
      bars,
      anchorSource: "cost",
      avgCost: 120,
    });
    expect(html).not.toContain(NOT_HELD_BADGE);
    expect(html).not.toContain("未持有此標的，以最新收盤");
    expect(html).not.toContain("基準價（");
    expect(html).not.toContain("距最新收盤");
    // 主字仍照 candidate 分支正常顯示。
    expect(html).toContain("進場評估");
  });

  it("no_price／no_action 不受 R2 影響：即使 anchorSource=close-not-held，仍照 anchorSource 本身的規則常駐未持有徽章與全句", () => {
    const bars = makeBars(80);
    const noActionResponse = makeResponse({
      advice: makeCard({ action: "insufficient_data", quantity_range: null }),
    });
    const html = renderCard({
      response: noActionResponse,
      bars,
      anchorSource: "close-not-held",
      avgCost: null,
    });
    expect(html).toContain(NOT_HELD_BADGE);
    // ADR-0025 supplement 1 (RC-1344): no_action with a usable close uses the insufficient-data variant, same gate.
    expect(html).toContain("未持有此標的；最新收盤為");
    expect(html).not.toContain("未持有此標的，以最新收盤");
  });
});

describe("DecisionCardBody — no_action（規則引擎回報資料不足）", () => {
  it("主字「資料不足」＋常駐小字 INSUFFICIENT_DATA_NO_EVALUATION，不掛 RULE_SOURCE_CHIP", () => {
    const bars = makeBars(80);
    const response = makeResponse({
      advice: makeCard({ action: "insufficient_data", quantity_range: null }),
    });
    const html = renderCard({
      response,
      bars,
      anchorSource: "cost",
      avgCost: 120,
    });
    expect(html).toContain(HELD_ACTION_LABELS.insufficient_data);
    expect(html).toContain(INSUFFICIENT_DATA_NO_EVALUATION);
    expect(html).not.toContain(RULE_SOURCE_CHIP);
  });

  // Q2（qa medium，決策卡第二輪修正）：no_action 沒有 quantity_range 這個欄位
  // 可言，股數格印「—」，不得借用 held／candidate 專屬的 QUANTITY_RANGE_ABSENT_SHORT。
  it("股數格印「—」，不印 QUANTITY_RANGE_ABSENT_SHORT（Q2）", () => {
    const bars = makeBars(80);
    const response = makeResponse({
      advice: makeCard({ action: "insufficient_data", quantity_range: null }),
    });
    const html = renderCard({
      response,
      bars,
      anchorSource: "cost",
      avgCost: 120,
    });
    expect(html).not.toContain(QUANTITY_RANGE_ABSENT_SHORT);
    expect(html).toContain(
      `${DECISION_CARD_QUANTITY_LABEL}</p><p class="mt-1 break-words font-mono text-xl font-bold text-neutral-100">—</p>`,
    );
  });
});

describe("DecisionCardBody — no_price（連收盤價都沒有）", () => {
  it("主字位為 InsufficientPanel（既有元件），不渲染任何動作大字或 RULE_SOURCE_CHIP", () => {
    const response = makeResponse({
      status: "insufficient_data",
      reason: "資料不足，無法計算。",
      advice: null,
    });
    const html = renderCard({
      response,
      bars: null,
      anchorSource: "close-unknown",
      avgCost: null,
    });
    expect(html).toContain("資料不足，無法計算。");
    expect(html).not.toContain(RULE_SOURCE_CHIP);
  });

  // Q2（qa medium）：no_price 同樣沒有 quantity_range，股數格印「—」。
  it("股數格印「—」，不印 QUANTITY_RANGE_ABSENT_SHORT（Q2）", () => {
    const response = makeResponse({
      status: "insufficient_data",
      reason: "資料不足，無法計算。",
      advice: null,
    });
    const html = renderCard({
      response,
      bars: null,
      anchorSource: "close-unknown",
      avgCost: null,
    });
    expect(html).not.toContain(QUANTITY_RANGE_ABSENT_SHORT);
    expect(html).toContain(
      `${DECISION_CARD_QUANTITY_LABEL}</p><p class="mt-1 break-words font-mono text-xl font-bold text-neutral-100">—</p>`,
    );
  });
});

describe("DecisionCardBody — bars 為 null（日線不可用，與 advice 狀態無關）", () => {
  it("收盤／停損兩格印「—」，不畫距離；停利格已移出（C-11）", () => {
    const html = renderCard({
      response: makeResponse(),
      bars: null,
      anchorSource: "cost",
      avgCost: 120,
    });
    expect(html).not.toContain("距最新收盤");
    // 三格數字骨架仍完整掛載（B.7.5：缺席態不拿掉整卡骨架），收盤、停損兩格數值印「—」。
    expect(html).toContain("最新收盤");
    expect(html).toContain("停損參考");
    expect(html).not.toContain("停利參考");
    const dashCount = html.split(">—<").length - 1;
    expect(dashCount).toBeGreaterThanOrEqual(2);
  });

  it("V1／風控 S-新1：距離槽在水位缺席時為不可見佔位（aria-hidden 的 &nbsp;），全卡「—」恰為兩個數值格（收盤、停損），距離槽不印「—」", () => {
    const html = renderCard({
      response: makeResponse(),
      bars: null,
      anchorSource: "cost",
      avgCost: 120,
    });
    // 收盤／停損兩格數值「—」；股數格有值（makeResponse 的 quantity_range）→ 恰兩個。
    expect(html.split(">—<").length - 1).toBe(2);
    // 三個距離槽全部是 aria-hidden 佔位（收盤、股數無距離概念；停損水位缺席）。
    // renderToStaticMarkup 會把 &nbsp; 輸出成 U+00A0 或實體，兩種都接受。
    const placeholders = html.match(/<p class="[^"]*" aria-hidden="true">(?:&nbsp;|\u00a0)<\/p>/g) ?? [];
    expect(placeholders).toHaveLength(3);
  });
});

describe("DecisionCardBody — 股數格版面（qa-e2e 第四輪：長字串溢位／貼合）", () => {
  const LONG_RANGES: Array<[number, number, string]> = [
    [3168, 5000, "3,168 ~ 5,000 股"],
    [10000, 12500, "10,000 ~ 12,500 股"],
  ];

  function renderLong(min: number, max: number): string {
    return renderCard({
      response: makeResponse({
        advice: makeCard({
          quantity_range: {
            min_shares: min,
            max_shares: max,
            restores_compliance: true,
            basis: "以「單一標的佔比上限」為最小可用額度換算。",
          },
        }),
      }),
      bars: makeBars(80),
      anchorSource: "cost",
      avgCost: 120,
    });
  }

  for (const [min, max, text] of LONG_RANGES) {
    it(`「${text}」：字面逐字保留，股數格 <p> 不含 whitespace-nowrap、可折行（break-words），字級不小於 text-xl`, () => {
      const html = renderLong(min, max);
      const m = html.match(
        new RegExp(`<p class="([^"]*)">${text}</p>`),
      );
      expect(m).not.toBeNull();
      const cls = m![1]!;
      expect(cls).not.toContain("whitespace-nowrap");
      expect(cls).toContain("break-words");
      expect(cls).toContain("text-xl");
      expect(cls).not.toMatch(/\btext-(xs|sm|base)\b/);
      expect(cls).not.toMatch(/\b(truncate|line-clamp|overflow-hidden)/);
    });

    it(`「${text}」：整張卡不再出現任何 whitespace-nowrap`, () => {
      expect(renderLong(min, max)).not.toContain("whitespace-nowrap");
    });
  }

  // 字面更新（風控 2026-10-26 定稿 C-11）：停利格移出後四格變三格，lg 欄數 4 -> 3。
  it("三格容器有 gap（欄距 gap-x 與列距 gap-y），相鄰數字不貼合；<md 為 2 欄、md+ 為 2 欄、lg 為三欄", () => {
    const html = renderLong(3168, 5000);
    const m = html.match(/<div class="(grid [^"]*)">/);
    expect(m).not.toBeNull();
    const cls = m![1]!;
    expect(cls).toMatch(/\bgap-x-\d+\b/);
    expect(cls).toMatch(/\bgap-y-\d+\b/);
    expect(cls).toMatch(/\bgrid-cols-2\b/);
    expect(cls).toMatch(/\bmd:grid-cols-2\b/);
    expect(cls).toMatch(/\blg:grid-cols-3\b/);
    expect(cls).not.toMatch(/\b(md|lg):grid-cols-4\b/);
  });

  it("格子本身 min-w-0（讓長字串能在 grid 欄內折行而非撐出頁面）", () => {
    expect(renderLong(10000, 12500)).toMatch(
      /<div class="[^"]*\bmin-w-0\b[^"]*"><p class="text-sm text-neutral-400">/,
    );
  });
});

describe("DecisionCardBody — 0.0% 邊界與 aria-label", () => {
  it("停損距離四捨五入為 0 時印 0.0%，不得印 -0.0%", () => {
    // anchorPrice = 最新收盤。全平序列（high=low=close）ATR(14)=0，stopAtr = close，
    // 建議停損恰等於收盤，距離為 0（相等不印負號）。
    const flat: Bar[] = Array.from({ length: 30 }, (_, i) => ({
      date: `2026-02-${String(1 + i).padStart(2, "0")}`,
      open: "100",
      high: "100",
      low: "100",
      close: "100",
      volume: 1000,
      currency: "TWD",
      source: "demo",
    }));
    const html = renderCard({
      response: makeResponse(),
      bars: flat,
      anchorSource: "cost",
      avgCost: 100,
    });
    expect(html).toContain("距最新收盤 0.0%");
    expect(html).not.toContain("-0.0%");
  });

  it("<section aria-label={DECISION_CARD_ARIA_LABEL}> 存在，卡片不另外渲染 <h2> 可見標題", () => {
    const bars = makeBars(80);
    const html = renderToStaticMarkup(
      createElement(
        "section",
        { "aria-label": DECISION_CARD_ARIA_LABEL },
        createElement(DecisionCardBody, {
          response: makeResponse(),
          bars,
          anchorSource: "cost",
          avgCost: 120,
          barsUsability: evaluateDailyBarsUsability(bars, "TW"),
        }),
      ),
    );
    expect(html).toContain(`aria-label="${DECISION_CARD_ARIA_LABEL}"`);
    expect(html).not.toContain("<h2");
  });
});

describe("DecisionCardBody — StaleDataAlert 渲染在卡片內", () => {
  it("data.trading_days_behind 達過舊門檻時，StaleDataAlert 的 role=alert 通知句出現在卡片輸出中", () => {
    const bars = makeBars(80);
    const response = makeResponse({
      data: {
        status: "fresh",
        source: "twse",
        staleness_minutes: 5,
        is_within_ttl: null,
        bar_count: 300,
        first_bar_date: "2025-05-01",
        last_bar_date: "2026-09-10",
        trading_days_behind: 5,
        reason: null,
      },
    });
    const html = renderCard({
      response,
      bars,
      anchorSource: "cost",
      avgCost: 120,
    });
    expect(html).toMatch(
      /role="alert"[^>]*>[^<]*本評估所依據的收盤資料為 2026-09-10/,
    );
  });
});

// ---------------------------------------------------------------------------
// 決策卡「信心」與「一條失效條件」（風控 2026-10-03 審查 BLOCKING 1～5；CEO 選 K2）
// ---------------------------------------------------------------------------

const RSI_INVALIDATION = "RSI 回落至 50 與 70 之間，且收盤價維持在 20 日均線之上。";
const MA_INVALIDATION = "收盤價跌破 60 日均線，或 5 日均線下彎並跌破 20 日均線。";
const KD_INVALIDATION = "K 值重新向上穿越 D 值，或 K 值回落至 50 以下後止跌。";

function rule(
  id: string,
  action: string,
  weight: number,
  invalidation: string | null,
): AdviceCard["matched_rules"][number] {
  return {
    id,
    name: id,
    action,
    weight,
    weight_meaning: "權重為規則優先序，非機率、勝率或預期報酬",
    explanation: `${id} 的說明。`,
    invalidation,
  };
}

/** The review's counter-example: reduce wins on summed weight, MA stack is the heaviest single rule. */
function counterExampleCard(overrides: Partial<AdviceCard> = {}): AdviceCard {
  return makeCard({
    action: "reduce",
    aggregated_action: "reduce",
    matched_rules: [
      rule("uptrend_ma_stack", "add", 0.5, MA_INVALIDATION),
      rule("rsi_overbought", "reduce", 0.4, RSI_INVALIDATION),
      rule("kd_high_level_weakening", "reduce", 0.35, KD_INVALIDATION),
    ],
    // Deliberately in a different order than matched_rules: the body must come
    // from the picked rule, never from an index into this list.
    invalidation_conditions: [KD_INVALIDATION, MA_INVALIDATION, RSI_INVALIDATION],
    ...overrides,
  });
}

function renderHeld(card: AdviceCard, held = true, anchorSource: "cost" | "close-not-held" = "cost"): string {
  return renderCard({
    response: makeResponse({ held, advice: card }),
    bars: makeBars(80),
    anchorSource,
    avgCost: anchorSource === "cost" ? 120 : null,
  });
}

/** The MainSlot flex row (the first flex row of the card body that holds the action headline). */
function mainSlot(html: string): string {
  const m = html.match(/<div class="flex min-h-\[3\.5rem\][^"]*">([\s\S]*?)<\/div><div class="grid/);
  if (m === null) throw new Error("MainSlot not found");
  return m[1]!;
}

function invalidationParagraph(html: string): string | null {
  const m = html.match(/<p class="[^"]*">失效條件[^<]*<\/p>/);
  return m === null ? null : m[0];
}

const CONFIDENCE_RE = new RegExp(`${CONFIDENCE_PREFIX}(?:<!-- -->)?中`);

// 字面更新（風控 2026-10-26 定稿 1-L／1-X，C-4）：信心 chip 下架，改為常駐「未經歷史驗證」。
// 保護的字面：UNVALIDATED_LABEL（1-L）、UNVALIDATED_EXPLANATION（1-X）。
describe("DecisionCardBody — 未經歷史驗證標示取代信心行（1-L／1-X；原 BLOCKING 2／3；K2）", () => {
  it("held 且 action === aggregated_action：標示在 MainSlot 同一列、緊接 RULE_SOURCE_CHIP 之後；信心行不再出現", () => {
    const html = renderHeld(counterExampleCard());
    const slot = mainSlot(html);
    expect(slot).toContain(RULE_SOURCE_CHIP);
    const chipEnd = slot.indexOf(RULE_SOURCE_CHIP) + RULE_SOURCE_CHIP.length;
    const label = slot.indexOf(UNVALIDATED_LABEL);
    expect(label).toBeGreaterThan(chipEnd);
    // Exactly one standing label on the whole card (the 3-S disclaimer also contains the words
    // 「未經歷史驗證」 inside a longer sentence, so count the label as a <summary>); the chip is gone.
    expect(html.split(`${UNVALIDATED_LABEL}</summary>`)).toHaveLength(2);
    expect(html).not.toMatch(CONFIDENCE_RE);
    expect(html).not.toContain(CONFIDENCE_PREFIX);
  });

  it("標示用 <details>（可聚焦、不靠 hover）；summary 為 text-sm text-neutral-400，說明 1-X 逐字、同為 text-sm text-neutral-400（C-4：不弱於被取代的 chip）", () => {
    const html = renderHeld(counterExampleCard());
    const m = html.match(/<details class="group"><summary class="([^"]*)">([\s\S]*?)<\/summary><p class="([^"]*)">([^<]*)<\/p><\/details>/);
    expect(m).not.toBeNull();
    expect(m![1]).toContain("text-sm text-neutral-400");
    expect(m![2]).toContain(UNVALIDATED_LABEL);
    expect(m![3]).toContain("text-sm text-neutral-400");
    expect(m![4]).toBe(UNVALIDATED_EXPLANATION);
    // `[&::-webkit-details-marker]:hidden` only hides the native triangle (the shared <details> idiom).
    const tag = html.match(/<summary[^>]*>/)![0].replace("[&amp;::-webkit-details-marker]:hidden", "");
    expect(tag).not.toMatch(/title=|hidden|sr-only|opacity/);
  });

  it("action !== aggregated_action（降級或被上限擋下）：標示仍恆顯示（不綁規則一致性）；信心與失效條件兩行不渲染", () => {
    const html = renderHeld(
      counterExampleCard({ action: "hold", aggregated_action: "reduce" }),
    );
    expect(html).toContain(UNVALIDATED_LABEL);
    expect(html).not.toMatch(CONFIDENCE_RE);
    expect(html).not.toContain(CONFIDENCE_PREFIX);
    expect(html).not.toContain("失效條件");
    // Heading is still the held conclusion.
    expect(html).toContain(RULE_SOURCE_CHIP);
  });

  it("aggregated_action 為 null 時（action !== aggregated_action）：標示仍顯示，信心與失效條件不渲染", () => {
    const html = renderHeld(counterExampleCard({ aggregated_action: null }));
    expect(html).toContain(UNVALIDATED_LABEL);
    expect(html).not.toContain(CONFIDENCE_PREFIX);
    expect(html).not.toContain("失效條件");
  });

  it("候選模式（支持與未支持）：不渲染信心行也不出現 K1 句；恆顯示「未經歷史驗證」（C-4）", () => {
    const supportive = renderHeld(
      makeCard({
        action: "add",
        aggregated_action: "add",
        matched_rules: [rule("uptrend_ma_stack", "add", 0.5, MA_INVALIDATION)],
        invalidation_conditions: [MA_INVALIDATION],
      }),
      false,
      "close-not-held",
    );
    const notSupportive = renderHeld(
      makeCard({ action: "hold", aggregated_action: "hold", matched_rules: [], invalidation_conditions: [] }),
      false,
      "close-not-held",
    );
    for (const html of [supportive, notSupportive]) {
      expect(html).not.toContain(CONFIDENCE_PREFIX);
      expect(html).not.toContain(CANDIDATE_CONFIDENCE_NOT_COMPARABLE_NOTE);
      expect(html).toContain(UNVALIDATED_LABEL);
      expect(html).toContain(UNVALIDATED_EXPLANATION);
    }
  });

  it("no_action／no_price：不渲染信心行，也不渲染「未經歷史驗證」（沒有結論可標）", () => {
    const noAction = renderHeld(
      counterExampleCard({ action: "insufficient_data", aggregated_action: "insufficient_data", quantity_range: null }),
    );
    const noPrice = renderCard({
      response: makeResponse({ status: "insufficient_data", reason: "資料不足，無法計算。", advice: null }),
      bars: null,
      anchorSource: "close-unknown",
      avgCost: null,
    });
    for (const html of [noAction, noPrice]) {
      expect(html).not.toContain(CONFIDENCE_PREFIX);
      expect(html).not.toContain(`${UNVALIDATED_LABEL}</summary>`);
      expect(html).not.toContain("失效條件");
    }
  });
});

describe("DecisionCardBody — 失效條件行（BLOCKING 1／3／5）", () => {
  it("反例：減碼參考時取 rsi_overbought 的原文（不是權重最重的均線多頭排列、也不是索引第 0 項），句尾「。」保留、逐字", () => {
    const html = renderHeld(counterExampleCard());
    const p = invalidationParagraph(html);
    expect(p).not.toBeNull();
    expect(p).toContain(`${DECISION_CARD_INVALIDATION_PREFIX_ONE_OF}${RSI_INVALIDATION}</p>`);
    expect(html).not.toContain(MA_INVALIDATION);
    expect(html).not.toContain(KD_INVALIDATION);
  });

  it("前綴：invalidation_conditions.length === 1 → 「失效條件：」；>= 2 → 「失效條件之一：」", () => {
    const one = renderHeld(
      counterExampleCard({ invalidation_conditions: [RSI_INVALIDATION] }),
    );
    expect(invalidationParagraph(one)).toContain(
      `>${DECISION_CARD_INVALIDATION_PREFIX}${RSI_INVALIDATION}</p>`,
    );
    expect(one).not.toContain(DECISION_CARD_INVALIDATION_PREFIX_ONE_OF);
    const many = renderHeld(counterExampleCard());
    expect(invalidationParagraph(many)).toContain(`>${DECISION_CARD_INVALIDATION_PREFIX_ONE_OF}`);
  });

  it("前綴與內文同一個 <p>，class 恰為 text-xs text-neutral-400；無截斷／折疊／更淡／斜體／tooltip 類 class，且不在 <details> 內", () => {
    const html = renderHeld(counterExampleCard());
    const p = invalidationParagraph(html)!;
    expect(p).toMatch(/^<p class="mt-2 text-xs text-neutral-400">/);
    expect(p).not.toMatch(
      /truncate|line-clamp|max-h|overflow|nowrap|italic|neutral-500|neutral-600|opacity|hidden|hover:|title=|sr-only/,
    );
    // Whole-card (字面更新, 2026-10-26: the card now carries two click-to-open <details>, 1-X and
    // 4-E, so "no <details> anywhere" became the equivalent, stricter statement): the invalidation
    // line sits outside every <details> element, and carries no tooltip attribute.
    const detailsBlocks = html.match(/<details[\s\S]*?<\/details>/g) ?? [];
    expect(detailsBlocks.length).toBeGreaterThan(0);
    for (const block of detailsBlocks) expect(block).not.toContain(p);
    expect(html).toContain(p);
  });

  it("內文前後不拼接任何祈使或動作語：<p> 內容恰為 前綴＋原文", () => {
    const html = renderHeld(counterExampleCard());
    const text = invalidationParagraph(html)!.replace(/<[^>]+>/g, "");
    expect(text).toBe(`${DECISION_CARD_INVALIDATION_PREFIX_ONE_OF}${RSI_INVALIDATION}`);
  });

  it("invalidation_conditions 為空時整行不渲染", () => {
    const html = renderHeld(counterExampleCard({ invalidation_conditions: [] }));
    expect(html).not.toContain("失效條件");
  });

  it("選出的規則沒有 invalidation 文字（null）時整行不渲染，不退回索引或其他規則", () => {
    const html = renderHeld(
      counterExampleCard({
        matched_rules: [
          rule("uptrend_ma_stack", "add", 0.5, MA_INVALIDATION),
          rule("rsi_overbought", "reduce", 0.4, null),
          rule("kd_high_level_weakening", "reduce", 0.35, KD_INVALIDATION),
        ],
      }),
    );
    expect(html).not.toContain("失效條件");
    expect(html).not.toContain(KD_INVALIDATION);
  });

  it("沒有任何命中規則提議該 action 時整行不渲染", () => {
    const html = renderHeld(
      counterExampleCard({ matched_rules: [rule("uptrend_ma_stack", "add", 0.5, MA_INVALIDATION)] }),
    );
    expect(html).not.toContain("失效條件");
  });

  it("候選支持進場（action add）渲染；候選「本次未支持進場」不渲染", () => {
    const supportive = renderHeld(
      makeCard({
        action: "add",
        aggregated_action: "add",
        matched_rules: [rule("uptrend_ma_stack", "add", 0.5, MA_INVALIDATION)],
        invalidation_conditions: [MA_INVALIDATION],
      }),
      false,
      "close-not-held",
    );
    expect(invalidationParagraph(supportive)).toContain(
      `${DECISION_CARD_INVALIDATION_PREFIX}${MA_INVALIDATION}</p>`,
    );
    // Not supportive: even with an invalidation text and a hold rule on hand.
    const notSupportive = renderHeld(
      makeCard({
        action: "hold",
        aggregated_action: "hold",
        matched_rules: [rule("volume_spike_watch", "hold", 0.3, "成交量回到近 20 日均量附近。")],
        invalidation_conditions: ["成交量回到近 20 日均量附近。"],
      }),
      false,
      "close-not-held",
    );
    expect(notSupportive).not.toContain("失效條件");
    expect(notSupportive).toContain("本次未支持進場");
  });

  it("備選 B 與「此依據的失效條件：」不出現在任何狀態的輸出", () => {
    const outputs = [
      renderHeld(counterExampleCard()),
      renderHeld(counterExampleCard({ invalidation_conditions: [RSI_INVALIDATION] })),
    ];
    for (const html of outputs) {
      expect(html).not.toContain("此依據的失效條件");
      expect(html).not.toContain("（規則一致性與資料完整度）");
      expect(html).not.toMatch(/信心 (?:<!-- -->)?[低中高]（/);
    }
  });
});

/**
 * B0 / R-6 (risk A-15 R-6 and first-batch wording review 2.14): in the held
 * branch the stop / take-profit anchor is the LATEST CLOSE (same formula as
 * not held) and the cost P&L is listed separately below the basis sentence.
 * The 2026-10-04 "crossed" sentences and their disclosure line are gone.
 * A single bar (< 15 bars, so no ATR) makes the references deterministic:
 * stop = close x 0.92, target = close + 2 x (close - stop) = close x 1.16.
 */
describe("DecisionCardBody — R-6 持有分支以最新收盤為錨(B0)", () => {
  const OLD_CROSSED_DISCLOSURE = "上方動作由規則判斷，規則未讀取停損參考與停利參考。";
  const OLD_COST_LABEL = "基準價（持倉平均成本）";
  const OLD_COST_BASIS = "本卡以你的持倉平均成本";

  /** Small-print texts of the stop and target cells, in DOM order. */
  function distances(html: string): string[] {
    return [
      ...html.matchAll(/<p class="mt-0\.5 text-xs text-neutral-400">([^<]*)<\/p>/g),
    ].map((m) => m[1]!);
  }

  /** The two standing lines under the numbers, in DOM order. */
  function infoLines(html: string): string[] {
    return [...html.matchAll(/<p class="mt-[12] text-xs text-neutral-400">([^<]*)<\/p>/g)].map((m) => m[1]!);
  }

  function renderCost(close: number, avgCost: number | null, anchorSource: "cost" | "close-unknown" = "cost"): string {
    return renderCard({
      response: makeResponse(),
      bars: makeBars(1, () => close),
      anchorSource,
      avgCost,
    });
  }

  it("LM-16 / LM-17 / LM-19 逐字出現,且順序為 基準價標籤 → 基準句 → 相對成本損益(另列於下,各自獨立的區塊列)", () => {
    // 80 bars: last close 102.00 on 2026-03-24; avgCost 120 -> -15.0%.
    const html = renderCard({ response: makeResponse(), bars: makeBars(80), anchorSource: "cost", avgCost: 120 });
    const lines = infoLines(html);
    const labelIdx = lines.indexOf("基準價（最新收盤）");
    expect(labelIdx).toBeGreaterThan(-1);
    expect(lines[labelIdx + 1]).toBe(
      "停損參考與停利參考以最新收盤 102.00（2026-03-24）為基準計算；相對成本的損益另列於下。",
    );
    expect(lines[labelIdx + 2]).toBe("相對成本損益 -15.0%");
    // Each is its own <p>, directly adjacent: "另列於下" does not depend on the viewport width.
    expect(html).toContain(
      '<p class="mt-1 text-xs text-neutral-400">停損參考與停利參考以最新收盤 102.00（2026-03-24）為基準計算；相對成本的損益另列於下。</p>' +
        '<p class="mt-1 text-xs text-neutral-400">相對成本損益 -15.0%</p>',
    );
    // No responsive display switch on these two lines, and none of the shapes that hide or inline text.
    for (const line of ["基準價（最新收盤）", lines[labelIdx + 1]!, lines[labelIdx + 2]!]) {
      const m = html.match(new RegExp(`<p class="([^"]*)">${line.replace(/[()]/g, "\\$&")}</p>`));
      expect(m, line).not.toBeNull();
      expect(m![1]).not.toMatch(/\b(hidden|sr-only|inline|float|truncate|line-clamp|opacity|(sm|md|lg|xl):)/);
    }
  });

  it("成本損益符號明示;0 印 0.0%(沿用 fmtSigned)", () => {
    expect(infoLines(renderCost(100, 80))).toContain("相對成本損益 +25.0%");
    expect(infoLines(renderCost(100, 125))).toContain("相對成本損益 -20.0%");
    expect(infoLines(renderCost(100, 100))).toContain("相對成本損益 0.0%");
  });

  it("停損以最新收盤為錨:成本遠高於或遠低於收盤,數字與距離都不變（停利格已移出決策卡）", () => {
    // Close 1305 with avgCost 1027.25 used to anchor on the cost (stop 945.07, target 1191.61).
    // 字面更新（C-11）：停利格已移出決策卡，只剩停損距離。
    const expected = ["距最新收盤 -8.0%"];
    for (const avgCost of [1027.25, 100000, 1, 1305]) {
      const html = renderCost(1305, avgCost);
      expect(distances(html), `avgCost ${avgCost}`).toEqual(expected);
      expect(html).toContain("1,200.60"); // 1305 x 0.92
      expect(html).not.toContain("1,513.80"); // 1305 x 1.16: the take-profit figure is no longer on the card
    }
    // The two cells (and everything but the P&L line) are byte-identical for any cost.
    const strip = (h: string): string => h.replace(/相對成本損益 [+-]?\d+\.\d%/, "PNL");
    expect(strip(renderCost(1305, 1027.25))).toBe(strip(renderCost(1305, 100000)));
  });

  it("相對成本損益只顯示、不當停損或減碼理由:LM-19 列文字不含任何動作字眼,且改變成本不影響動作大字與股數", () => {
    const a = renderCost(100, 50);
    const b = renderCost(100, 500);
    for (const html of [a, b]) {
      const pnl = infoLines(html).find((l) => l.startsWith("相對成本損益"));
      expect(pnl).toMatch(/^相對成本損益 [+-]?\d+\.\d%$/);
      for (const banned of ["停損", "減碼", "賣出", "出場", "回本", "停利", "應", "建議"]) {
        expect(pnl).not.toContain(banned);
      }
    }
    const withoutPnl = (h: string): string => h.replace(/<p class="mt-1 text-xs text-neutral-400">相對成本損益 [^<]*<\/p>/, "");
    expect(withoutPnl(a)).toBe(withoutPnl(b));
  });

  it("舊字面全數消失:持倉平均成本標籤與基準句、越過句型與其揭露行,即使收盤遠離成本", () => {
    for (const [close, avgCost] of [
      [1305, 1027.25],
      [900, 1027.25],
    ] as const) {
      const html = renderCost(close, avgCost);
      expect(html).not.toContain(OLD_COST_LABEL);
      expect(html).not.toContain(OLD_COST_BASIS);
      expect(html).not.toContain("此參考水位");
      expect(html).not.toContain(OLD_CROSSED_DISCLOSURE);
      // The stop is never above the latest close (the take-profit cell is gone, C-11).
      const [stop, target] = distances(html);
      expect(stop).toMatch(/^距最新收盤 -/);
      expect(target).toBeUndefined();
    }
  });

  it("持有但成本未取得(建議持有、持倉查詢為 close-unknown):LM-53 取代整列,只出現一次,不印停損停利數字與 LM-16", () => {
    const html = renderCost(100, null, "close-unknown");
    expect(infoLines(html)).toContain("相對成本損益：未取得持倉成本，無法計算");
    expect(html.split("相對成本損益").length - 1).toBe(1);
    expect(html).not.toContain("相對成本損益 ");
    expect(html).not.toContain("另列於下");
    expect(html).not.toContain("基準價（");
  });

  it("R2 降級(建議持有、持倉查詢說未持有)同為成本未取得:LM-53 一列,不顯示未持有徽章", () => {
    const html = renderCard({ response: makeResponse(), bars: makeBars(80), anchorSource: "close-not-held", avgCost: null });
    expect(infoLines(html)).toContain("相對成本損益：未取得持倉成本，無法計算");
    expect(html).not.toContain(NOT_HELD_BADGE);
  });

  it("未持有、候選模式、bars 不可用:沒有 LM-16、沒有相對成本損益列", () => {
    const notHeld = renderCard({
      response: makeResponse({ held: false, advice: makeCard({ action: "hold" }) }),
      bars: makeBars(80),
      anchorSource: "close-not-held",
      avgCost: null,
    });
    expect(notHeld).not.toContain("相對成本損益");
    expect(notHeld).not.toContain("另列於下");
    expect(notHeld).toContain(KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE);
    const candidateCost = renderCard({
      response: makeResponse({ held: false, advice: makeCard({ action: "add" }) }),
      bars: makeBars(80),
      anchorSource: "cost",
      avgCost: 120,
    });
    expect(candidateCost).not.toContain("相對成本損益");
    const noBars = renderCard({ response: makeResponse(), bars: null, anchorSource: "cost", avgCost: 120 });
    // Cost known but no close to compare with: neither a made-up number nor LM-53 ("cost not obtained" would be false).
    expect(noBars).not.toContain("相對成本損益");
    expect(noBars).not.toContain("另列於下");
  });
});


describe("DecisionCardBody — R-2-a：advice no_price 時不顯示任何 bars 推導值", () => {
  // R-2-a (F-1 portfolio valuation guard): when advice is no_price the card must
  // treat bars as unavailable even if /api/bars returns an unusable latest close.
  // computeKeyLevels itself now refuses any series holding a close/high/low <= 0
  // (RC-584/RC-598), so this describe checks the card's no_price path on top of it.
  const NO_DATA_TEXT = "資料不足，無法計算。";
  const NOT_HELD_FULL_SENTENCE =
    "未持有此標的，以最新收盤 — 試算；此數字不是任何進場暗示。";

  function badBars(lastClose: string): Bar[] {
    const bars = makeBars(80);
    const last = bars[bars.length - 1]!;
    // high/low stay 105/95 (makeBars defaults); only the latest close is bad.
    bars[bars.length - 1] = { ...last, close: lastClose };
    return bars;
  }

  const noPriceResponse = (held: boolean): AdviceResponse =>
    makeResponse({ status: "insufficient_data", reason: null, advice: null, held });

  type Scenario = {
    name: string;
    held: boolean;
    anchorSource: Parameters<typeof DecisionCardBody>[0]["anchorSource"];
    avgCost: number | null;
  };
  const scenarios: Scenario[] = [
    { name: "held (cost anchor)", held: true, anchorSource: "cost", avgCost: 120 },
    { name: "not held", held: false, anchorSource: "close-not-held", avgCost: null },
    { name: "unknown", held: false, anchorSource: "close-unknown", avgCost: null },
  ];
  const closes: Array<{ raw: string; value: number; fixed: string }> = [
    { raw: "0", value: 0, fixed: "0.00" },
    { raw: "-1", value: -1, fixed: "-1.00" },
  ];

  const toText = (n: number): string =>
    n.toLocaleString("zh-TW", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

  for (const c of closes) {
    for (const s of scenarios) {
      it(`close ${c.raw} × ${s.name}: no bars-derived number or sentence appears`, () => {
        const bars = badBars(c.raw);

        // 1. Witness: computeKeyLevels now refuses the whole series when any
        // close/high/low is <= 0, so it returns null. The card-level guard below
        // is still asserted independently (defence in depth).
        expect(computeKeyLevels(bars, evaluateDailyBarsUsability(bars, "TW"))).toBeNull();

        const props = {
          response: noPriceResponse(s.held),
          anchorSource: s.anchorSource,
          avgCost: s.avgCost,
        };
        const html = renderCard({ ...props, bars });

        // 2. Main word position keeps the existing insufficient text.
        expect(html).toContain(NO_DATA_TEXT);

        // 3. No crossed disclosure, distance sentences, anchor labels or percentages.
        expect(html).not.toContain("此參考水位");
        expect(html).not.toContain("距最新收盤");
        expect(html).not.toContain(KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE);
        expect(html).not.toContain("%");

        // 4. None of the witness-derived numbers is rendered.
        // No witness object exists any more; the bad close itself is the leak candidate.
        const leaked = new Set<string>([toText(c.value), c.fixed, "0.00", "-1.00"]);
        for (const text of leaked) {
          expect(html).not.toContain(text);
        }

        // 5. Three dash cells (close, stop, quantity) and three invisible distance placeholders
        //    (字面更新: the take-profit cell left the card, 4 -> 3; risk remediation C-11).
        expect(html.split(">—<").length - 1).toBe(3);
        expect(html.split('aria-hidden="true"> <').length - 1).toBe(3);

        // 6. Equivalence with bars === null for the same props.
        expect(html).toBe(renderCard({ ...props, bars: null }));

        // 7. Not-held badge and full sentence follow the existing Q1 gate only.
        if (s.anchorSource === "close-not-held") {
          expect(html).toContain(NOT_HELD_BADGE);
          expect(html).toContain(NOT_HELD_FULL_SENTENCE);
        } else {
          expect(html).not.toContain(NOT_HELD_BADGE);
        }
      });
    }
  }

  it("defensive: advice null with status ok is also treated as no_price (assertions 2, 3, 6)", () => {
    for (const c of closes) {
      for (const s of scenarios) {
        const bars = badBars(c.raw);
        const props = {
          response: makeResponse({ status: "ok", reason: null, advice: null, held: s.held }),
          anchorSource: s.anchorSource,
          avgCost: s.avgCost,
        };
        const html = renderCard({ ...props, bars });
        expect(html).toContain(NO_DATA_TEXT);
        expect(html).not.toContain("此參考水位");
        expect(html).not.toContain("距最新收盤");
        expect(html).not.toContain(KEY_LEVELS_LADDER_RUNG_ANCHOR_CLOSE);
        expect(html).not.toContain("%");
        expect(html).toBe(renderCard({ ...props, bars: null }));
      }
    }
  });
});


describe("DecisionCardBody — bars holding a non-positive value (computeKeyLevels null)", () => {
  it("advice ok + a bar with low <= 0: close and stop cells print the dash, no unit chip, no distance sentence", () => {
    const bars = makeBars(80);
    bars[40] = { ...bars[40]!, low: "0" };
    expect(computeKeyLevels(bars, evaluateDailyBarsUsability(bars, "TW"))).toBeNull();
    const html = renderCard({ response: makeResponse(), anchorSource: "close-not-held", avgCost: null, bars });
    expect(html).toContain(">—<");
    expect(html).not.toContain("價格單位");
    expect(html).not.toContain("距最新收盤");
    expect(html).not.toContain("%");
  });
});
