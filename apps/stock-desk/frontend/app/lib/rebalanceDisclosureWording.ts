/**
 * ADR-0048 Decision 8 / amendment 1 M-6: the generic disclosure sentence shown
 * on every REBALANCE 帳冊 row's status line, right after the shared
 * 「資料狀態」 prefix and before `data_reason` (when present).
 *
 * Verbatim from the risk review (RC-1857, part 1). Do not reword. It is defined
 * only here on the front end; the backend keeps no copy (Z-14'). The prefix is
 * deliberately not part of this constant (it is shared with the other rows).
 */
export const REBALANCE_ROW_DISCLOSURE =
  "本列的部位市值依各持倉的收盤價與帳冊持股數推算，不是資料來源直接提供的數字。" +
  "這些收盤價可能來自備援源、快取，或由多個來源拼接而成，各檔的狀態與來源可能不同。" +
  "依據資料日可能與實際用到的收盤價日期不同：較早寫入的紀錄，依據資料日記的是執行 REBALANCE 當天的日期，可能晚於實際用到的收盤價日期。" +
  "以上情形都可能使部位市值，以及由它算出的超額金額與新的 TOTAL_DEPLOY，和實際情況有落差。";
