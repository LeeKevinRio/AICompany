# ADR-0049 PR-1：依 RC-2448～RC-2451 的最終裁示

- 審查者／交件者：tech-architect
- 日期：2026-12-27
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# ADR-0049 PR-1：依 RC-2448～RC-2451 的最終裁示

**本文取代我前兩版關於 A、B、例外句、`ExitEntries` 新欄位、計數 helper 的全部內容。** 前一版請風控確認的兩點（B 插在 W-B1 與 W-B1p 之間、每個清單各一句 B）一併撤回，已不需要。依據是讀碼，沒有執行指令。

**結論：** RC-2448 與 ADR-0049、任務單相容，不需要新 ADR，也不牴觸 `emergency_exit` 零 diff。

## 1. 任務單補登文字（請 coordinator 貼入）

**貼在 3.5 節末尾：**

> - 沒有批次號的買單（TA 2026-12-27 核准，為第 5 節「不得改其他字面」的例外）：
>   - 新增常數 `SAME_DAY_EARLIER_ENTRY_ITEM_NO_BATCH`。用途：買進指令的 `batch_no` 是空值時，取代清單項目 `SAME_DAY_EARLIER_ENTRY_ITEM`。字面見風控 RC-2448，逐字含標點。
>   - 例外範圍只限 `wording.py` 的這個常數（含它的註解），以及 `service.py` 的 `_entry_item`（含 docstring）。
>   - `SAME_DAY_EARLIER_ENTRY_ITEM`、使用 `{entry_items}` 的各主句、排序與筆數都是零 diff。
>   - RC-2444 的定稿 A、B 已撤回，不得使用。
> - `commit_evaluation` 的 docstring 補一句：規則變動時買進列不逐檔評估，所以不附逐檔句（RC-2449）。程式不變。

**6.2 節 T-13 加：**

> RC-2448～RC-2450 的測試，見 TA 2026-12-27 最終裁示第 3 節。「回應沒有 `None`」只涵蓋買單情境（RC-2451）。

## 2. `emergency_exit` 零 diff：不牴觸

RC-2448 只改共用的 `_entry_item`。`_exit_entries` 本來就呼叫它，所以 `EMERGENCY_EXIT_PENDING_ENTRY_NOTE` 會自動套用新格式，出清流程的程式不用動。

任務單 3.4 的零 diff，指的是**函式原始碼不變**，不是「回應文字在任何資料下都不變」。qa 這樣判定：

1. **原始碼：** 對 `e78f35dc` 比對，以下函式沒有任何變動：
   - `service.py`：`emergency_exit`、`plan_emergency_exit`、`_exit_entries`、`_pending_entry_frozen_notes`；
   - `store.py`：`commit_emergency_exit`；
   - `wording.py`：`ExitEntries`、`exit_entry_notes`、`emergency_exit_message`。
   - 若最終分支併入的產品線 commit 也動到這些函式，那部分不算本 PR，以併入後的產品線為基準比對。
2. **有批次號的買單：** 出清回應逐字不變。以既有出清測試與 seam 不修改而全過為證。
3. **沒有批次號的買單：** 只有清單項目的文字不同。出清的賣出列、股數、解凍日、筆數、句子順序都不變。

第 3 點的文字變動是 RC-2448 核可的結果，**不得判為違反零 diff**。

`same_day_warnings` 因 C49-8 本來就在本 PR 修改範圍內，不適用零 diff。但它組出 `SAME_DAY_EARLIER_ENTRY_NOTE` 的那一段，不得為 RC-2448 再改。

## 3. 給 dev-lead 的最終修法與測試

### 修法
1. `wording.py` 新增 `SAME_DAY_EARLIER_ENTRY_ITEM_NO_BATCH`，逐字用 RC-2448。
2. `_entry_item`：`line.batch_no is None` 時用新常數，否則用原常數。其他佔位符的來源與格式不變。更新 docstring。
3. `commit_evaluation` 的 docstring 補 RC-2449 那一句，用英文。
4. `cash_floor_notes` 的順序已符合 RC-2450，不改程式。

不沿用 `UNBOUNDED_ITEM_NO_BATCH`，不新增例外句、欄位或 helper。

### 測試
**沒有批次號的買單（RC-2448）**
1. **一般模式：** 執行日與本次評估同一天、`batch_no` 是空值、缺限價帶。原因 4 用 `UNBOUNDED_ITEM_NO_BATCH`，`SAME_DAY_EARLIER_ENTRY_NOTE` 用新項目。
2. **並存：** 同一天有、無批次號的買單各一。兩種格式都正確，`{entry_count}` 是 2。
3. **凍結模式：** `PENDING_ENTRY_FROZEN_NOTE` 用新項目。
4. **全部出清：** `EMERGENCY_EXIT_PENDING_ENTRY_NOTE` 用新項目。
5. **字面：**
   - 新常數逐字等於 RC-2448，用測試內獨立的一份字串比對；
   - 納入 `test_playbook_cash_floor_wording.py` 的 `BANNED` 掃描；
   - 也用 `test_playbook_entry_before_exit.py` 的 `FORBIDDEN` 清單掃描，因為它會出現在 W 系列句子裡；
   - 我人工比對過，兩份清單都沒有命中，以實跑為準。
6. **事實測試（必做）：** 給開盤價，讓這筆買單結算成交。斷言：
   - 該列已判定成交；
   - 帳冊現金與全部批次不變；
   - 下一次評估仍把它計入預留，屬於 D 類。

第 1～4 案都要檢查回應 JSON 的所有字串值：沒有「第 None 批」、`None` 或空白批次。欄位的 `null` 是合法值，不算。

**規則變動（RC-2449）**

7. 規則變動與新買單缺參考價同時發生：
   - 有開頭句和第 5 號原因句，沒有缺參考價句，沒有寫入買進列；
   - 對照案：其他停買原因成立時，缺參考價句仍照附。既有的 `test_t13_a_new_buy_that_cannot_be_priced_gets_no_share_and_says_why`（現金 −1 案）已涵蓋，不必重寫。

**順序（RC-2450）**

8. 停買原因、估算句、缺參考價句同時出現，斷言順序是開頭句 → 原因句 → 估算句 → 逐檔句。
9. 整組排在非排程日句或凍結句之後。T-27 已有斷言就引用，不必重寫。

### 停下來的條件
- 任一禁用句掃描命中：**退回風控，不得自行改字，也不得加豁免或縮小掃描範圍。**
- 既有測試、seam 或 golden 因 RC-2448 變紅：回 TA，不得改期望值或核可檔。

## 4. 對實作的約束（最終版，qa 逐條檢查，全部 BLOCKING）
1. `SAME_DAY_EARLIER_ENTRY_ITEM_NO_BATCH` 逐字等於 RC-2448，只在 `wording.py`，只有一份。
2. 為清單項目選格式的 `batch_no is None` 判斷，只在 `_entry_item` 一處；新舊兩個項目常數都只由它使用。`_unbounded_item` 屬另一個清單，不在此限。
3. `SAME_DAY_EARLIER_ENTRY_ITEM`、各主句、排序、筆數零 diff；有批次號的輸出逐字不變。
4. 第 2 節所列函式零 diff，依該節的方法判定。
5. `settle`、`_settle_batch_line`、`_settle_pending`、`rebalance`、`_unauthored_evaluation` 零 diff；`SETTLEMENT_EXIT_ITEM` 及其主句不得在本 PR 修改。
6. 程式與測試中沒有 RC-2444 的 A、B 字面，也沒有為它們新增的常數、欄位或 helper。
7. 不新增 DB 讀取、API 欄位或持鎖工作；`app/api/playbook.py` 與前端產品碼零 diff。
8. 規則變動時不附逐檔句；其他原因成立時，缺參考價句照附（RC-2449）。
9. 輸出順序符合 RC-2450，並有測試鎖住。
10. 第 6 項事實測試存在，走真實的 `settle_pending` 與檔案型 DB，不得用 mock 代替結算。
11. seam／golden 核可檔零 diff；既有測試不因 RC-2448 而修改。
12. 掃描範圍沒有縮小，也沒有新增豁免。
13. C49-1～C49-13、C49-18～C49-21，以及我第一版第 5 節的審查重點照舊適用。

## 5. 仍要處理的事項
**coordinator 登記追蹤（期限 2027-01-22）：**
1. RC-2451：`SETTLEMENT_EXIT_ITEM` 及其主句。註明不只是格式問題。
2. RC-2448 的殘留：沒有批次號的買單判定成交後，結算摘要仍算一筆成交。
3. 我上一版回報的同類問題：買單有批次號、但帳冊沒有那一批時，`_settle_batch_line` 不會寫入任何東西，主句說「記為持有批次並扣除帳冊現金」就不成立。RC-2448 不涵蓋這種列，風控的更新也沒有提到，**請送風控看過**。我判定不擋本 PR，因為它不顯示 `None`，也不在 T-13 範圍。

**送 qa 前：** 完成我第一版第 4 節的五項，併入最新產品線後重跑全套。第 1 項所需字面已定稿，dev-lead 可以直接開工。RC-1907 維持否決，過渡規則照舊。
