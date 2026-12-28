# D74 PR-B 最終字面改字句核對

- 審查者／交件者：dev-lead
- 日期：2026-12-28
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# D74 PR-B 最終字面改字句核對（dev-lead，2026-12-28）

唯讀；沒有改檔，也沒有跑產品程式或測試，只用小腳本把附件全文對禁用詞做字串比對。行號以產品線 `product/stock-desk` 為準，`backend/app` 與 `bb33bf1d` 相同。`store.py`、`service.py`、`engine.py`、`wording.py` 在 `/home/user/AICompany/apps/stock-desk/backend/app/playbook/`。

## 1. 改字句逐條核對：全部與程式一致

| 代號 | 結果 | 依據 |
|---|---|---|
| 常駐 1、`undated_note`、X1 | 一致 | `settled_at` 可空（`store.py:166`、`:208`）；「沒有可用」同時涵蓋空值與無法解析 |
| 常駐 5 | 一致 | 判定結果只由執行判定的那次回應帶出（`store.py:1721-1732`）；重新取得資料後不再有 |
| X2 | 一致 | `settled_open_price` 可空（`store.py:167`、`:209`） |
| B1 逐列 | 一致 | 判定成交即把批次記為買進（`store.py:1866-1886`） |
| B2 | 一致 | MISSED 不動股數與現金（`store.py:1827-1833`），所以「不會因此納入」成立；同批後來由另一張買單入帳時也不會說錯。「可能記為持有」涵蓋中斷等例外 |
| B3 | 一致 | 沒有批次號就一定不動帳（`store.py:1831-1833`）。刪「查明前」正確，查明本身不會解除占用 |
| B4 | 一致 | 批次存在才動帳（`store.py:1865-1886`）；已不再斷言現金 |
| B5 | 一致 | 成交入帳必把批次改為 open（`store.py:1868-1886`），planned／skipped 即沒有入帳 |
| B6 | 一致 | 股數覆寫、現金逐筆扣（`store.py:1869-1886`）；沒有斷言是哪一種 |
| B7 | 一致 | 同 B2；沒有批次號、查不到批次兩種都成立 |
| S1、P1 | 一致 | `store.py:1887-1915`；`engine.py:447` |
| S2a | 一致 | `store.py:1945-1987`；沒有暗示全數減少 |
| S2b | 一致 | `store.py:1970-1987`、`:349`；「通常」有保留 |
| S2c | 一致 | `store.py:1943-1988`；沒有推斷原因 |
| P2 | 一致 | `engine.py:1383-1386`；`store.py:1827-1833` |
| R2、R3 | 一致 | `service.py:1869-1870`、`:1780-1790`。「先前的單」指向明確，也沒有宣稱一定有先前的單 |
| R4 丙 | 一致 | `service.py:534-554`、`:1837-1842`；0 股情形由「可能」涵蓋 |

B3～B5 的占用額度句仍以 PR-1 先合入為前提，順序已訂在 ADR-0051。

## 2. 另核對事項

### (1) `notes` 固定順序：做得到
- 區塊與每列 `notes` 都是後端組好的字串清單，RC-2493 的順序可直接照排，不必改介面。
- `unavailable` 時仍可填 `window_start`、`window_end`：結束日取自時鐘，起始日在日線不可用時用 60 天。只是不把常駐 1 放進 `notes`。
- `unavailable` 時 `rows`、`undated_rows` 為空，`undated_note` 為 null，B1 說明不會出現。
- 每列「後果句 → X1 → X2」可行；`undated_rows` 每一列必帶 X1。
- `rows` → `undated_note` → `undated_rows` 由前端依欄位順序渲染，要有前端測試守住。

### (2) 佔位符：對得上
- 六個規則名稱與 `RULE_TEXT`（`wording.py:220-249`）意思一致。P2 確實含移動停利（`:242-245`、`engine.py:656-668`）；P3 是「過熱…強制減 1/3」（`:246-248`），寫「過熱減碼」相符。
- `{open_price}`：`_format_price` 遇空值回「—」（`wording.py:1342-1343`），表中「先判空再格式化」正確。
- 其餘佔位符與介面欄位相符。

### (3) RC-2495 掃描字串：沒有誤中
- 附件全文只有常駐 2 命中「恢復加碼」，正是已列的唯一例外。
- 「帳冊可能已依這筆減少股數」**不含**「已減少股數」，已確認。
- 「一定會」「成交價」「都列在」「不影響」等均為 0。
- **一個條件：欄位名與 `kind` 值的掃描要區分大小寫。** 欄位名 `missed` 若不分大小寫，會誤中定稿的「MISSED」。

### (4) 既有禁用詞掃描：不會誤中定稿字面
- **找不到對所有 `wording.py` 常數的全站禁用詞掃描。** 排程台測試都是針對指名的常數。
- 共用清單 `/home/user/AICompany/apps/stock-desk/shared/forbidden-terms.json` 與前端 `FRONTEND_FORBIDDEN_TERMS`（`frontend/app/lib/adviceWording.ts:392` 起）對附件全文比對：**命中 0**。
- 對三個結算句與 `SETTLEMENT_UNAUTHORED_NOTE` 的既有禁用詞清單比對：
  - `test_playbook_rc1716_settlement_summary.py:104-110`（R1、R2）：0。
  - `test_playbook_wording.py:972-987`（R3，連「已」都禁）：0。
  - `test_playbook_settle_on_request.py:391-418`：只有「本回應的」含「應」，既有測試已明文放行，且仍恰好一次。
- **實作新測試時不要套用這兩份既有清單**，否則會誤中：
  - 含「應」「對應」的清單（如 `test_playbook_n190_wording.py:186`），會中 B7 的「對應不到」。
  - PR-1 `test_playbook_cash_floor_wording.py:100` 的「一定」，會中「不代表…一定有變動」「不一定」。它目前只掃 PR-1 自己的常數。

## 3. 會因換字而變紅的既有測試（不是字面問題，實作時處理）
1. **逐字比對**：四個結算常數的既有測試都鎖舊字面，須改為新定稿：`test_playbook_rc1716_settlement_summary.py:86-93`、`test_playbook_wording.py:968-970`、`test_playbook_settle_on_request.py:378-387`，以及 `test_playbook_n190_wording.py:103-110` 的定稿登記。
2. **句尾斷言會衝突**：`test_playbook_rc1716_settlement_summary.py:113-119` 要求 R1、R2 以「實際成交結果以你的券商回報為準。」結尾（RC-1722 第 5～7 條）。新定稿在後面加了指向句，**這條斷言必須改**；免責句仍在句中。請在 PR 說明引用 RC-2491 取代它，讓風控知道舊規則已被覆蓋。
3. **seam 登記**：`/today` 的結算句已由 `approved/n168.json`（RC1716-D1）與 `n171a.json`（N171A-D1～D3）登記差異。登記規則**不准兩個 owner 改同一個值**（`tests/seam_helpers.py:291-303`），所以 PR-B 不能用自己的檔再改這幾句，要更新原檔的 `after`。ADR-0051 只寫了用 `added_keys` 登記，沒提到這點，請 TA 確認做法。`result_text` 是既有清單內的新增鍵，登記方式也請一併確認。

## 沒有驗證到
- 新區塊尚未實作，順序與版面只從介面推論。
- 上述測試會變紅是讀碼判斷，沒有執行。

**可用**
