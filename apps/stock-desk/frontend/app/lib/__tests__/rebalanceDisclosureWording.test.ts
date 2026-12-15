/** ADR-0048 Z-14': the REBALANCE disclosure constant is pinned verbatim to RC-1857 part 1. */
import { describe, expect, it } from "vitest";
import { dataStatusLabel } from "../dataStatusLabel";
import { REBALANCE_ROW_DISCLOSURE } from "../rebalanceDisclosureWording";

const RC_1857_PART_1 =
  "本列的部位市值依各持倉的收盤價與帳冊持股數推算，不是資料來源直接提供的數字。這些收盤價可能來自備援源、快取，或由多個來源拼接而成，各檔的狀態與來源可能不同。依據資料日可能與實際用到的收盤價日期不同：較早寫入的紀錄，依據資料日記的是執行 REBALANCE 當天的日期，可能晚於實際用到的收盤價日期。以上情形都可能使部位市值，以及由它算出的超額金額與新的 TOTAL_DEPLOY，和實際情況有落差。";

describe("REBALANCE_ROW_DISCLOSURE (Z-14')", () => {
  it("equals RC-1857 part 1 verbatim", () => {
    expect(REBALANCE_ROW_DISCLOSURE).toBe(RC_1857_PART_1);
  });

  it("contains neither the fresh label nor the 資料狀態 prefix", () => {
    expect(REBALANCE_ROW_DISCLOSURE).not.toContain(dataStatusLabel("fresh"));
    expect(REBALANCE_ROW_DISCLOSURE).not.toContain("資料狀態");
  });

  it("does not contain the ADR-0040 QB-13 B-1 fragment", () => {
    expect(REBALANCE_ROW_DISCLOSURE).not.toContain("資料層判定這份快取仍在有效期間內");
  });
});
