/**
 * ADR-0045 F-3, constant layer (supplement 5 sections 5.7 (b)-(d), F-T21 extension, F-T20, RC-1490 to RC-1499):
 * every gap-version literal is pinned verbatim with `toBe`, then scanned with the shared negative list, the
 * allow-list, the positive assertion and the structure locks. Wording is copied from the risk-final tables
 * (RC-1490 verbatim table; RC-762 / RC-763 / RC-804 for W-2, RC-763 and W-22; RC-1010 / RC-1015 for W-19);
 * any change is wording drift and must go back to risk review.
 *
 * Test-writing rules kept here (RC-1512, RC-1518, RC-1519): digits are blocked only with /[0-9０-９]/ and
 * /[%％]/, Chinese numerals are never listed as negative characters, the phrase 「沒有可用日線」 is not used
 * as a negative substring where it is legitimate, and no string length is pinned.
 */

import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { describe, expect, it } from "vitest";
import {
  ADVICE_CARD_GAP_TOP_NOTE,
  ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE,
  ADVICE_CARD_XREF_GAP,
  ADVICE_CARD_XREF_UNUSABLE_BARS,
  ADVICE_EVALUATION_ROW_GAP,
  ADVICE_EVALUATION_ROW_UNUSABLE_BARS,
  CANDIDATE_COVERAGE_GAP,
  CANDIDATE_COVERAGE_UNUSABLE_BARS,
  CANDIDATE_GAP_COMPOSITION,
  CANDIDATE_UNUSABLE_BARS_COMPOSITION,
  FRONTEND_FORBIDDEN_TERMS,
  HELD_GAP_HEADLINE,
  HELD_UNUSABLE_BARS_HEADLINE,
  MATCHED_RULES_EMPTY_GAP,
  MATCHED_RULES_EMPTY_UNUSABLE_BARS,
  MATCHED_RULES_HEADING_GAP,
  MATCHED_RULES_HEADING_UNUSABLE_BARS,
  OPERATION_GAP_NOTE_DEFENSIVE,
  OPERATION_GAP_NOTE_TRACE_ONLY,
  OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE,
  OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY,
  QUANTITY_GAP_STATEMENT,
  QUANTITY_UNUSABLE_BARS_STATEMENT,
  VOLATILITY_CAP_GAP_LIST_NOTE,
  VOLATILITY_CAP_GAP_NOTE,
  VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE,
  VOLATILITY_CAP_UNUSABLE_BARS_NOTE,
  VOLATILITY_CAP_VIOLATED_GAP_NOTE,
  VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE,
} from "../adviceWording";
import {
  DECISION_CARD_GAP_SECOND_LINE,
  DECISION_CARD_GAP_SECOND_LINE_HIDDEN,
  DECISION_CARD_QUANTITY_LABEL,
  DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN,
  QUANTITY_GAP_CELL,
  QUANTITY_UNUSABLE_BARS_CELL,
  buildDecisionCardGapLine1,
} from "../decisionCardWording";
import {
  ENTRY_BASIS_RULES,
  ENTRY_NO_DATA_GAP_STATEMENT,
  ENTRY_NO_DATA_STATEMENT,
  buildEntryBasisRange,
} from "../entryObservationWording";
import {
  ADVICE_HIT_COUNT_GAP,
  ADVICE_HIT_COUNT_UNUSABLE_BARS,
  buildTechnicalSectionGapStatement,
} from "../oneLinerWording";
import {
  KEY_LEVELS_FALSE_NEGATIVE_STATEMENT,
  KEY_LEVELS_HEADER_UNADJUSTED_NOTICE,
  KEY_LEVELS_LADDER_RUNG_CLOSE,
  KEY_LEVELS_NO_DATA_STATEMENT,
  KEY_LEVELS_STOP_CARD_TITLE,
  KEY_LEVELS_USABLE_DETECTION_NOTICE,
  buildKeyLevelsGapStatement,
} from "../../position/[symbol]/KeyLevelsPanel";
import { TECHNICAL_SECTION_NO_DATA_STATEMENT } from "../dailyBarsUsability";
import { findBareRealtimeClaims } from "./wordingScanHelpers";

const UNUSABLE_CAUSE = "目前沒有可用的日線資料";
const GAP_CAUSE = "日線疑似跳空";
const UNUSABLE_ATTRIBUTION = "依本頁判定為不可用的日線資料";
const GAP_ATTRIBUTION = "依疑似跳空的日線";

/** The 16 gap versions of ADR-0045 supplement 5.7 (b) (RC-1490 table), by W number. */
const SIXTEEN: Readonly<Record<string, string>> = {
  "W-4": HELD_GAP_HEADLINE,
  "W-5a": QUANTITY_GAP_CELL,
  "W-5b": QUANTITY_GAP_STATEMENT,
  "W-6a": OPERATION_GAP_NOTE_DEFENSIVE,
  "W-6b": OPERATION_GAP_NOTE_TRACE_ONLY,
  "W-7": ADVICE_HIT_COUNT_GAP,
  "W-8": ADVICE_EVALUATION_ROW_GAP,
  "W-10": CANDIDATE_GAP_COMPOSITION,
  "W-11": DECISION_CARD_GAP_SECOND_LINE_HIDDEN,
  "W-12a": MATCHED_RULES_HEADING_GAP,
  "W-12b": MATCHED_RULES_EMPTY_GAP,
  "W-13": ADVICE_CARD_GAP_TOP_NOTE,
  "W-14a": VOLATILITY_CAP_GAP_NOTE,
  "W-14b": VOLATILITY_CAP_GAP_LIST_NOTE,
  "W-14c": VOLATILITY_CAP_VIOLATED_GAP_NOTE,
  "W-15": CANDIDATE_COVERAGE_GAP,
};

/** W-1 with the placeholders left in (RC-1499: the template is scanned before substitution). */
const W1_TEMPLATE = buildTechnicalSectionGapStatement("{d}", "{x}");

/** The 18 items of RC-1490 that this commit adds (the 19th, the RC-803 rewrite, is scanned by its own test). */
const EIGHTEEN: Readonly<Record<string, string>> = {
  ...SIXTEEN,
  "W-1": W1_TEMPLATE,
  "W-3": ENTRY_NO_DATA_GAP_STATEMENT,
};

/** F-T20 eight words plus the RC-1499 general negative list. */
const NEGATIVE_TERMS: readonly string[] = [
  "偵測到公司行動",
  "確認",
  "已除權",
  "資料錯誤",
  "未偵測到",
  "沒有公司行動",
  "已檢查",
  "已還原",
  UNUSABLE_CAUSE,
  "判定為不可用",
  "公司行動",
  "除權",
  "還原",
  "偵測",
  "檢查",
  "目前",
  "暫時",
  "稍後",
  "恢復",
  "修正",
  "無法取得",
  KEY_LEVELS_FALSE_NEGATIVE_STATEMENT,
  "指標數值可能因此失真",
];

function readLib(rel: string): string {
  return readFileSync(fileURLToPath(new URL(rel, import.meta.url)), "utf8");
}

describe("RC-1490: the 16 gap versions, W-1 and W-3 are pinned verbatim", () => {
  it("W-4, W-5a, W-5b, W-6a, W-6b, W-7, W-8, W-10, W-11, W-12a, W-12b, W-13, W-14a, W-14b, W-14c, W-15", () => {
    expect(HELD_GAP_HEADLINE).toBe("本次不提供操作評估：日線疑似跳空");
    expect(QUANTITY_GAP_CELL).toBe("不顯示：日線疑似跳空");
    expect(QUANTITY_GAP_STATEMENT).toBe("「股數參考」不顯示：日線疑似跳空。");
    expect(OPERATION_GAP_NOTE_DEFENSIVE).toBe(
      "上方標籤與「詳細」裡的反面論點、失效條件，都是依疑似跳空的日線得出的，可能受到影響。",
    );
    expect(OPERATION_GAP_NOTE_TRACE_ONLY).toBe(
      "「詳細」裡的反面論點與失效條件，是依疑似跳空的日線得出的，可能受到影響，僅供追溯。",
    );
    expect(ADVICE_HIT_COUNT_GAP).toBe("命中數不顯示：日線疑似跳空");
    expect(ADVICE_EVALUATION_ROW_GAP).toBe("本次規則評估的條數統計與資料完整度不顯示：日線疑似跳空。");
    expect(CANDIDATE_GAP_COMPOSITION).toBe("本次不提供評估結論：日線疑似跳空。");
    expect(DECISION_CARD_GAP_SECOND_LINE_HIDDEN).toBe(
      "本卡依規則得出的結論與「股數參考」也不顯示：它們用到同一段日線，可能同樣受到上述變動影響。",
    );
    expect(MATCHED_RULES_HEADING_GAP).toBe("命中規則（條數不顯示）");
    expect(MATCHED_RULES_EMPTY_GAP).toBe("這裡沒有列出命中的規則，不代表規則都沒有命中：日線疑似跳空。");
    expect(ADVICE_CARD_GAP_TOP_NOTE).toBe("以下規則明細是依疑似跳空的日線得出的，可能受到影響，僅供追溯。");
    expect(VOLATILITY_CAP_GAP_NOTE).toBe("依近期波動計算的上限無法評估：日線疑似跳空。");
    expect(VOLATILITY_CAP_GAP_LIST_NOTE).toBe(
      "這份清單中依近期波動計算的那一項上限無法評估：日線疑似跳空；該項即使顯示通過，也不代表符合上限。",
    );
    expect(VOLATILITY_CAP_VIOLATED_GAP_NOTE).toBe("這項違規是依疑似跳空的日線得出的，可能受到影響，但不代表沒有違反。");
    expect(CANDIDATE_COVERAGE_GAP).toBe("本次規則覆蓋度不顯示：日線疑似跳空。");
  });

  it("W-1 (template with a half-width space before each placeholder) and W-3", () => {
    expect(buildTechnicalSectionGapStatement("2026-03-02", "+12.3%")).toBe(
      "本區的指標不顯示：日線疑似跳空，最近一處是 2026-03-02，該日收盤價與前一根日線的收盤價相比變動 +12.3%。",
    );
    expect(W1_TEMPLATE).toBe(
      "本區的指標不顯示：日線疑似跳空，最近一處是 {d}，該日收盤價與前一根日線的收盤價相比變動 {x}。",
    );
    expect(ENTRY_NO_DATA_GAP_STATEMENT).toBe("六條條件均無法判定：日線疑似跳空（相鄰兩根的收盤價變動幅度較大）。");
  });
});

describe("RC-1499 / F-T21 extension: negative list, allow-list, positive assertion, numbers", () => {
  it("none of the 18 items contains any negative term or banned wording", () => {
    for (const [name, text] of Object.entries(EIGHTEEN)) {
      for (const term of NEGATIVE_TERMS) {
        expect(text, `${name} must not contain ${term}`).not.toContain(term);
      }
      for (const term of FRONTEND_FORBIDDEN_TERMS) {
        expect(text, `${name} must not contain banned term ${term}`).not.toContain(term);
      }
      expect(findBareRealtimeClaims(text), name).toEqual([]);
    }
  });

  it("「沒有可用日線」 is a negative term for the 18 items (the RC-803 rewrite and the RC-860 rewrite are exempt)", () => {
    for (const [name, text] of Object.entries(EIGHTEEN)) {
      expect(text, name).not.toContain("沒有可用日線");
    }
  });

  it("no digits and no percent signs (Chinese numerals are not listed on purpose, RC-1512)", () => {
    for (const [name, text] of Object.entries(EIGHTEEN)) {
      expect(text, name).not.toMatch(/[0-9０-９]/);
      expect(text, name).not.toMatch(/[%％]/);
    }
  });

  it("the three phrases that are allowed only in specific items", () => {
    const only = (phrase: string, names: readonly string[]): void => {
      for (const [name, text] of Object.entries(EIGHTEEN)) {
        if (names.includes(name)) expect(text, `${name} carries ${phrase}`).toContain(phrase);
        else expect(text, `${name} must not contain ${phrase}`).not.toContain(phrase);
      }
    };
    only("上述變動", ["W-11"]);
    only("無法評估", ["W-14a", "W-14b"]);
    only("僅供追溯", ["W-6b", "W-13"]);
  });

  it("positive: every item except W-11 and W-12a says 「疑似跳空」", () => {
    for (const [name, text] of Object.entries(EIGHTEEN)) {
      if (name === "W-11" || name === "W-12a") {
        expect(text, name).not.toContain("疑似跳空");
      } else {
        expect(text, name).toContain("疑似跳空");
      }
    }
  });

  it("an unusable-version constant is never reused (W-12a is the approved same-characters exception)", () => {
    const pairs: ReadonlyArray<readonly [string, string, string]> = [
      ["W-4", HELD_GAP_HEADLINE, HELD_UNUSABLE_BARS_HEADLINE],
      ["W-5a", QUANTITY_GAP_CELL, QUANTITY_UNUSABLE_BARS_CELL],
      ["W-5b", QUANTITY_GAP_STATEMENT, QUANTITY_UNUSABLE_BARS_STATEMENT],
      ["W-6a", OPERATION_GAP_NOTE_DEFENSIVE, OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE],
      ["W-6b", OPERATION_GAP_NOTE_TRACE_ONLY, OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY],
      ["W-7", ADVICE_HIT_COUNT_GAP, ADVICE_HIT_COUNT_UNUSABLE_BARS],
      ["W-8", ADVICE_EVALUATION_ROW_GAP, ADVICE_EVALUATION_ROW_UNUSABLE_BARS],
      ["W-10", CANDIDATE_GAP_COMPOSITION, CANDIDATE_UNUSABLE_BARS_COMPOSITION],
      ["W-11", DECISION_CARD_GAP_SECOND_LINE_HIDDEN, DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN],
      ["W-12b", MATCHED_RULES_EMPTY_GAP, MATCHED_RULES_EMPTY_UNUSABLE_BARS],
      ["W-13", ADVICE_CARD_GAP_TOP_NOTE, ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE],
      ["W-14a", VOLATILITY_CAP_GAP_NOTE, VOLATILITY_CAP_UNUSABLE_BARS_NOTE],
      ["W-14b", VOLATILITY_CAP_GAP_LIST_NOTE, VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE],
      ["W-14c", VOLATILITY_CAP_VIOLATED_GAP_NOTE, VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE],
      ["W-15", CANDIDATE_COVERAGE_GAP, CANDIDATE_COVERAGE_UNUSABLE_BARS],
      ["W-3", ENTRY_NO_DATA_GAP_STATEMENT, ENTRY_NO_DATA_STATEMENT],
      ["W-1", W1_TEMPLATE, TECHNICAL_SECTION_NO_DATA_STATEMENT],
    ];
    for (const [name, gap, unusable] of pairs) {
      expect(gap, name).not.toBe(unusable);
      expect(gap, name).not.toContain(unusable);
    }
    // W-12a: same characters by risk approval (RC-1497), but its own literal (checked in the source scan below).
    expect(MATCHED_RULES_HEADING_GAP).toBe(MATCHED_RULES_HEADING_UNUSABLE_BARS);
  });

  it("structure locks: the ten 'cause' items equal the unusable version with the cause swapped", () => {
    const causeSwap: ReadonlyArray<readonly [string, string, string]> = [
      ["W-4", HELD_GAP_HEADLINE, HELD_UNUSABLE_BARS_HEADLINE],
      ["W-5a", QUANTITY_GAP_CELL, QUANTITY_UNUSABLE_BARS_CELL],
      ["W-5b", QUANTITY_GAP_STATEMENT, QUANTITY_UNUSABLE_BARS_STATEMENT],
      ["W-7", ADVICE_HIT_COUNT_GAP, ADVICE_HIT_COUNT_UNUSABLE_BARS],
      ["W-8", ADVICE_EVALUATION_ROW_GAP, ADVICE_EVALUATION_ROW_UNUSABLE_BARS],
      ["W-10", CANDIDATE_GAP_COMPOSITION, CANDIDATE_UNUSABLE_BARS_COMPOSITION],
      ["W-12b", MATCHED_RULES_EMPTY_GAP, MATCHED_RULES_EMPTY_UNUSABLE_BARS],
      ["W-14a", VOLATILITY_CAP_GAP_NOTE, VOLATILITY_CAP_UNUSABLE_BARS_NOTE],
      ["W-14b", VOLATILITY_CAP_GAP_LIST_NOTE, VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE],
      ["W-15", CANDIDATE_COVERAGE_GAP, CANDIDATE_COVERAGE_UNUSABLE_BARS],
    ];
    for (const [name, gap, unusable] of causeSwap) {
      expect(unusable, name).toContain(UNUSABLE_CAUSE);
      expect(gap, name).toBe(unusable.replace(UNUSABLE_CAUSE, GAP_CAUSE));
    }
  });

  it("structure locks: the four 'attribution' items equal the unusable version with the attribution swapped", () => {
    const attributionSwap: ReadonlyArray<readonly [string, string, string]> = [
      ["W-6a", OPERATION_GAP_NOTE_DEFENSIVE, OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE],
      ["W-6b", OPERATION_GAP_NOTE_TRACE_ONLY, OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY],
      ["W-13", ADVICE_CARD_GAP_TOP_NOTE, ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE],
      ["W-14c", VOLATILITY_CAP_VIOLATED_GAP_NOTE, VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE],
    ];
    for (const [name, gap, unusable] of attributionSwap) {
      expect(unusable, name).toContain(UNUSABLE_ATTRIBUTION);
      expect(gap, name).toBe(unusable.replace(UNUSABLE_ATTRIBUTION, GAP_ATTRIBUTION));
    }
  });

  it("W-14c's drift-guard clause equals the same clause inside W-13, W-6a and W-6b (RC-1498)", () => {
    const clause = "是依疑似跳空的日線得出的，可能受到影響";
    expect(VOLATILITY_CAP_VIOLATED_GAP_NOTE).toContain(clause);
    expect(ADVICE_CARD_GAP_TOP_NOTE).toContain(clause);
    expect(OPERATION_GAP_NOTE_TRACE_ONLY).toContain(clause);
    expect(VOLATILITY_CAP_VIOLATED_GAP_NOTE).not.toContain("無法評估");
    expect(VOLATILITY_CAP_VIOLATED_GAP_NOTE).toContain("但不代表沒有違反");
  });

  it("every gap constant is its own string literal on the right-hand side (X-13, RC-1497: no aliases)", () => {
    const adviceSrc = readLib("../adviceWording.ts");
    for (const name of [
      "HELD_GAP_HEADLINE",
      "QUANTITY_GAP_STATEMENT",
      "OPERATION_GAP_NOTE_DEFENSIVE",
      "OPERATION_GAP_NOTE_TRACE_ONLY",
      "ADVICE_EVALUATION_ROW_GAP",
      "CANDIDATE_GAP_COMPOSITION",
      "MATCHED_RULES_HEADING_GAP",
      "MATCHED_RULES_EMPTY_GAP",
      "ADVICE_CARD_GAP_TOP_NOTE",
      "VOLATILITY_CAP_GAP_NOTE",
      "VOLATILITY_CAP_GAP_LIST_NOTE",
      "VOLATILITY_CAP_VIOLATED_GAP_NOTE",
      "CANDIDATE_COVERAGE_GAP",
      "ADVICE_CARD_XREF_UNUSABLE_BARS",
      "ADVICE_CARD_XREF_GAP",
    ]) {
      expect(adviceSrc, name).toMatch(new RegExp(`export const ${name} =\\s*"[^"]+";`));
    }
    const cardSrc = readLib("../decisionCardWording.ts");
    expect(cardSrc).toMatch(/export const QUANTITY_GAP_CELL = "[^"]+";/);
    const oneLinerSrc = readLib("../oneLinerWording.ts");
    expect(oneLinerSrc).toMatch(/export const ADVICE_HIT_COUNT_GAP = "[^"]+";/);
  });

  it("no non-test source contains the retracted RC-800 wording (X-14)", () => {
    for (const rel of [
      "../adviceWording.ts",
      "../decisionCardWording.ts",
      "../oneLinerWording.ts",
      "../entryObservationWording.ts",
      "../../position/[symbol]/KeyLevelsPanel.tsx",
    ]) {
      expect(readLib(rel), rel).not.toContain("指標數值可能因此失真");
    }
  });
});

describe("W-19 (RC-1010, RC-1015, RC-1016 items 1 to 4)", () => {
  it("both constants are the risk-final sentence, byte for byte", () => {
    expect(ADVICE_CARD_XREF_UNUSABLE_BARS).toBe("免責事項請見上方操作摘要。");
    expect(ADVICE_CARD_XREF_GAP).toBe("免責事項請見上方操作摘要。");
  });

  it("neither contains a banned term or any RC-1016 item 3 negative word", () => {
    const negative = [
      "結論",
      "完整",
      "全部",
      "所有",
      "數量",
      "區間",
      "反面論點",
      "失效條件",
      "建議",
      "僅",
      "只",
      "不是",
      "恢復",
      "暫時",
      "稍後",
      "修正",
      "錯誤",
      "跳空",
      "不可用",
    ];
    for (const text of [ADVICE_CARD_XREF_UNUSABLE_BARS, ADVICE_CARD_XREF_GAP]) {
      for (const term of negative) expect(text).not.toContain(term);
      for (const term of FRONTEND_FORBIDDEN_TERMS) expect(text).not.toContain(term);
      expect(findBareRealtimeClaims(text)).toEqual([]);
    }
  });
});

describe("W-2 and RC-763 (RC-762, RC-763, RC-1432): single and multiple versions", () => {
  const single = { count: 1, date: "2026-03-02", change: "-51.2%" } as const;
  const multi = { count: 3, date: "2026-03-02", change: "-51.2%" } as const;

  it("W-2 single version, multiple version and the false-negative sentence", () => {
    expect(buildKeyLevelsGapStatement(single)).toBe(
      "2026-03-02 的收盤價與前一根日線的收盤價相比變動 -51.2%，幅度較大，可能是公司行動（如除權息、分割、減資）造成，也可能是價格本身的大幅變動；本面板無法分辨，因此不計算關鍵價位。",
    );
    expect(buildKeyLevelsGapStatement(multi)).toBe(
      "日線中有 3 處相鄰兩根的收盤價變動幅度較大，最近一處是 2026-03-02，與前一根日線的收盤價相比變動 -51.2%；這些變動可能是公司行動（如除權息、分割、減資）造成，也可能是價格本身的大幅變動，本面板無法分辨，因此不計算關鍵價位。",
    );
    expect(KEY_LEVELS_FALSE_NEGATIVE_STATEMENT).toBe(
      "這項偵測只比較相鄰兩根日線的收盤價：比例小的減資、配股可能偵測不到；兩根日線之間隔了好幾個交易日時，隔得越久，連分割這類比例大的事件也可能偵測不到。",
    );
  });

  it("W-2 carries no range wording and no assertion words (RC-1432, RC-765 item 4)", () => {
    for (const text of [buildKeyLevelsGapStatement(single), buildKeyLevelsGapStatement(multi)]) {
      for (const term of ["252", "近 ", "區間", "本面板使用的範圍", "偵測到公司行動", "確認", "已除權", UNUSABLE_CAUSE]) {
        expect(text).not.toContain(term);
      }
      for (const term of FRONTEND_FORBIDDEN_TERMS) expect(text).not.toContain(term);
    }
  });

  it("RC-763 line 1 (single and multiple) is composed from the two cell-name constants", () => {
    expect(KEY_LEVELS_LADDER_RUNG_CLOSE).toBe("最新收盤");
    expect(KEY_LEVELS_STOP_CARD_TITLE).toBe("停損參考");
    expect(buildDecisionCardGapLine1(KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE, single)).toBe(
      "「最新收盤」與「停損參考」兩格不顯示數字：2026-03-02 的收盤價與前一根日線的收盤價相比變動 -51.2%，可能是公司行動，也可能是價格本身的大幅變動。",
    );
    expect(buildDecisionCardGapLine1(KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE, multi)).toBe(
      "「最新收盤」與「停損參考」兩格不顯示數字：日線中有 3 處相鄰兩根的收盤價變動幅度較大，最近一處是 2026-03-02，變動 -51.2%，可能是公司行動，也可能是價格本身的大幅變動。",
    );
  });

  it("RC-763 line 2, version A, is byte for byte the risk-final sentence and names the quantity cell by constant", () => {
    expect(DECISION_CARD_QUANTITY_LABEL).toBe("股數參考");
    expect(DECISION_CARD_GAP_SECOND_LINE).toBe(
      "本卡依規則得出的結論與「股數參考」也用到同一段日線，可能同樣受到上述變動影響。",
    );
  });

  it("neither the lines nor W-2 mention the unusable cause; none is a banned term hit", () => {
    const lines = [
      buildDecisionCardGapLine1("最新收盤", "停損參考", single),
      buildDecisionCardGapLine1("最新收盤", "停損參考", multi),
      DECISION_CARD_GAP_SECOND_LINE,
    ];
    for (const text of lines) {
      expect(text).not.toContain(UNUSABLE_CAUSE);
      for (const term of FRONTEND_FORBIDDEN_TERMS) expect(text).not.toContain(term);
    }
  });
});

describe("W-22 (RC-804, RC-1430, RC-1436; F-T20 constant layer)", () => {
  it("is the RC-804 sentence, byte for byte", () => {
    expect(KEY_LEVELS_USABLE_DETECTION_NOTICE).toBe(
      "本面板所用的日線中，有相鄰兩根的收盤價變動幅度較大時，不計算關鍵價位；但這項偵測只比較相鄰兩根日線的收盤價：比例小的減資、配股可能偵測不到；兩根日線之間隔了好幾個交易日時，隔得越久，連分割這類比例大的事件也可能偵測不到。偵測不到時，這些事件造成的失真會留在本面板的數字裡。",
    );
  });

  it("is assembled from the false-negative constant, which is never retyped in the source (RC-808 PR-gamma item 5)", () => {
    expect(KEY_LEVELS_USABLE_DETECTION_NOTICE).toContain(KEY_LEVELS_FALSE_NEGATIVE_STATEMENT);
    const src = readLib("../../position/[symbol]/KeyLevelsPanel.tsx");
    const i = src.indexOf("export const KEY_LEVELS_USABLE_DETECTION_NOTICE");
    const block = src.slice(i, src.indexOf(";", i) + 1);
    expect(block).toContain("KEY_LEVELS_FALSE_NEGATIVE_STATEMENT");
    expect(block).not.toContain("這項偵測只比較");
    expect(src.split("這項偵測只比較").length - 1).toBe(1);
  });

  it("the eight negative words, the banned terms and the R7 sentence", () => {
    for (const term of [
      "偵測到公司行動",
      "確認",
      "已除權",
      "資料錯誤",
      "未偵測到",
      "沒有公司行動",
      "已檢查",
      "已還原",
    ]) {
      expect(KEY_LEVELS_USABLE_DETECTION_NOTICE).not.toContain(term);
    }
    for (const term of FRONTEND_FORBIDDEN_TERMS) expect(KEY_LEVELS_USABLE_DETECTION_NOTICE).not.toContain(term);
    expect(findBareRealtimeClaims(KEY_LEVELS_USABLE_DETECTION_NOTICE)).toEqual([]);
    // R7 and the no-data sentence stay untouched (zero difference).
    expect(KEY_LEVELS_HEADER_UNADJUSTED_NOTICE).toBe(
      "以下所有計算皆以未還原權值之原始收盤價進行；跨除權息日之區間、均線與 ATR(14) 可能因此失真。",
    );
    expect(KEY_LEVELS_NO_DATA_STATEMENT).toBe("目前沒有可用的日線資料，本面板無法計算任何關鍵價位。");
    expect(KEY_LEVELS_USABLE_DETECTION_NOTICE).not.toContain(KEY_LEVELS_HEADER_UNADJUSTED_NOTICE);
  });
});

describe("RC-803 rewrite and RC-860 rewrite (RC-1491, RC-1513, RC-1514): standing wording that must stay state-free", () => {
  const RC803 = buildEntryBasisRange(252).qualifier ?? "";
  const RC860 = ENTRY_BASIS_RULES.qualifier ?? "";
  const C_TAIL = "台股日線中，有相鄰兩根的收盤價變動幅度較大時，本條也無法判定。";

  it("both depend on the same tail words and are not the old sentences", () => {
    expect(buildEntryBasisRange(null).qualifier).toBe(RC803);
    expect(RC803.endsWith("；" + C_TAIL)).toBe(true);
    expect(RC860.endsWith("；" + C_TAIL)).toBe(true);
  });

  it("neither contains any negative term, banned wording, the three allow-list-only phrases or a state word", () => {
    for (const [name, text] of [["RC-803", RC803], ["RC-860", RC860]] as const) {
      for (const term of NEGATIVE_TERMS) expect(text, `${name} must not contain ${term}`).not.toContain(term);
      for (const term of FRONTEND_FORBIDDEN_TERMS) expect(text, `${name} banned ${term}`).not.toContain(term);
      for (const term of ["上述變動", "無法評估", "僅供追溯", "疑似", "跳空"]) expect(text, `${name} ${term}`).not.toContain(term);
      expect(findBareRealtimeClaims(text), name).toEqual([]);
    }
  });

  it("digits: the RC-860 rewrite is scanned whole; the RC-803 rewrite is scanned without its 「60 根」", () => {
    expect(RC860).not.toMatch(/[0-9０-９]/);
    expect(RC860).not.toMatch(/[%％]/);
    const withoutThreshold = RC803.replace("60 根", "");
    expect(withoutThreshold).not.toMatch(/[0-9０-９]/);
    expect(withoutThreshold).not.toMatch(/[%％]/);
  });

  it("「沒有可用日線」 stays in both (it is the prefix of RC-803 and the B part of RC-860)", () => {
    expect(RC803.startsWith("沒有可用日線")).toBe(true);
    expect(RC860).toContain("沒有可用日線");
  });
});
