/**
 * Fixtures for the ADR-0051 front-end tests (not a test file). Every sentence is
 * copied from the backend's `app/playbook/wording.py` (rendered with sample
 * values); nothing here is authored by the front end.
 */

import type {
  PlaybookRecentSettlementRow,
  PlaybookRecentSettlementsBlock,
} from "../../lib/types";

export const HEADING = "近期帳冊判定紀錄";
export const PERIOD_NOTE =
  "列出帳冊判定日（台北）2026-12-01 起到 2026-12-30 的紀錄；沒有可用判定日期的排在最後，不受期間限制。";
export const STANDING_NOTES = [
  "這裡不列未結算的單，也不是上方做法第 3 點說的「結算結果的區塊」；只看這裡，不能恢復加碼。",
  "帳冊只用預定執行日的開盤價判定，不知道你有沒有下單、券商有沒有成交，以券商回報為準。",
  "判定成交不代表帳冊股數一定有變動（該批當時可能已無持股，或處理中斷）；停損、停利、減碼的逐批賣單，這裡無法逐筆確認帳冊是否減少。同批再出現賣出指示時，先核對券商剩餘股數並對照自己的下單紀錄，不要賣超過。",
  "只列買單與停損、停利、減碼的賣出，不含尚未判定的指令、期間以前的紀錄和全部出清的賣出。全部出清賣出的判定結果目前可能只短暫出現，甚至一開始就看不到；重新整理或切回頁面後不再顯示，請以券商紀錄為準。",
  "券商結果和這裡不一致，請告訴我們。",
  "買進仍照頁面上方的暫停加碼做法；我們另外通知過你更嚴的限制時，以更嚴的為準，第一次買進也一樣。",
];
export const EMPTY_NOTE =
  "這段期間沒有帳冊判定過的買單或停損、停利、減碼賣單。這不代表你沒有下單，也可能是還沒判定、判定日在期間以前，或屬於全部出清的賣出；以券商回報為準。";
export const ONLY_UNDATED_NOTE = "期間內沒有查到有判定日期的紀錄，下面這些也可能在期間內。";
export const UNAVAILABLE_NOTE =
  "這個區塊這次讀取失敗，這不表示沒有紀錄。請以券商回報為準；重新整理後仍失敗，請告訴我們。";
export const UNDATED_NOTE = "這些列沒有可用的判定日期，不受期間限制。";
export const RECORDED_BUY_NOTE =
  "下面記為買進的買單，如果你沒有下單或沒有買到，帳冊仍可能記為持有，之後可能出現那一批的賣出指示。請對照自己的下單紀錄；沒有買到的那一批不要照著賣，即使你手上有同一檔的其他批。";

export const BUY_RECORDED_NOTE = "讀取時帳冊已把這一批記為買進。如果沒有買到這一批，就不要照著賣。";
export const NO_DATE_NOTE = "這筆沒有可用的判定日期，不能判斷是否在期間內，所以一律列出。";
export const NO_PRICE_NOTE =
  "這筆沒有可用的開盤價紀錄，這裡看不到判定當時用的價格。以券商回報為準。";

export const DATED_ROW: PlaybookRecentSettlementRow = {
  directive_id: 2,
  symbol: "2330",
  batch_no: 1,
  action: "buy",
  rule_id: "R1",
  shares: 1000,
  execution_date: "2026-12-29",
  status: "executed",
  open_price: "100.00",
  settled_on: "2026-12-29",
  kind: "buy_recorded",
  text: "2330｜第 1 批｜買進｜R1 排程日進場｜指令股數 1,000 股｜預定執行日 2026-12-29｜帳冊判定成交｜判定用的開盤價 100.00｜帳冊判定日期（台北）2026-12-29",
  notes: [BUY_RECORDED_NOTE],
};

export const UNDATED_ROW: PlaybookRecentSettlementRow = {
  ...DATED_ROW,
  directive_id: 1,
  open_price: null,
  settled_on: null,
  text: "2330｜第 1 批｜買進｜R1 排程日進場｜指令股數 1,000 股｜預定執行日 2026-12-29｜帳冊判定成交｜判定用的開盤價 沒有可用的紀錄｜帳冊判定日期（台北）沒有可用的紀錄",
  notes: [BUY_RECORDED_NOTE, NO_DATE_NOTE, NO_PRICE_NOTE],
};

export function recentBlock(
  overrides: Partial<PlaybookRecentSettlementsBlock> = {},
): PlaybookRecentSettlementsBlock {
  return {
    state: "listed",
    rule_set_confirmed: true,
    window_start: "2026-12-01",
    window_end: "2026-12-30",
    window_degraded: false,
    heading: HEADING,
    notes: [PERIOD_NOTE, ...STANDING_NOTES, RECORDED_BUY_NOTE],
    rows: [DATED_ROW],
    undated_note: null,
    undated_rows: [],
    ...overrides,
  };
}
