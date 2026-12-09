# playbook 到期日期測試修正審查

- 審查者：qa-reviewer
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
PASS，`BLOCKING_ISSUES=false`。依 CEO #58 只有單家審查（Codex 不可用）。commit b5255125 是 `e46f8a5b..b5255125` 的唯一 commit，只改 `apps/stock-desk/backend/tests/test_playbook_exit_idempotency.py` 一個測試檔（+25/-3）。測試結果依交件回報，標「採信未複驗」。

## 各部門回報（qa-reviewer）

### 1. 修改範圍
- diff 沒有動 `app/`，沒有刪除或放寬斷言，沒有 skip 或 xfail。
- 原斷言 `freeze_until == ….isoformat()` 保留，只把比較對象從 `LATE` 換成動態的 `late`。
- 另外新增一條前置斷言。

### 2. 時鐘與時區
- service 第 2319 行是 `as_of = today or datetime.now(UTC).date()`。測試端 `_real_today()` 是 `datetime.now(UTC).date()`，兩者同一時鐘、同一時區（UTC）。
- 這種寫法沒有本機時區漂移的問題。

### 3. `2 * FREEZE_DAYS` 的餘裕
- 以我讀到的範圍，`weekdays_after` 用純平日規則數 40 個平日。
- endpoint 的恢復日是 `calendar.shift(as_of, freeze_days)`，也就是從 as_of 起數約 20 個交易日。
- 跨午夜時 as_of 最多晚 1 天，算出的日期約晚 1 個交易日，仍遠早於 +40 個平日。
- 假日日曆只會讓 endpoint 的日期更晚，每個假日最多多算 1 個交易日。要追上 20 個平日的缺口需要約 20 個假日，現實上不會發生。
- 週末起算兩邊都是從下一個平日往後數，不影響結論。

### 4. 前置斷言
- `_remaining(_real_today(), late) >= FREEZE_DAYS + 2` 用的是同檔 F-c 測試既有的寫法（L250、L310）。
- 它保護的是儲存日必須明顯晚於當日算出的日期。日後若有人縮小倍數或改動 helper，它會直接失敗，不會讓測試悄悄退化成什麼都沒驗。
- 它驗的是測試輸入，不是 endpoint 行為。這是預期用途，不算缺陷。

### 5. 模組層 `LATE` 保留
- 同檔 L250、L310 等 service 測試都傳固定的 `today=TUESDAY`，不讀牆鐘，不會過期，保留合理。
- 新增的註解把兩種用途分清楚。

## 問題清單
- [可維護性][low] `book` fixture 與 `client` fixture 的 bars 用 `recent_bars`，以真實日期為終點，結構上跟牆鐘綁定。這是已知限制，交件也已揭露，要根治需動 `app/` 加時鐘注入點。建議另案，由 tech-architect 評估，不在本 PR 處理。
- [Edge case][low] 前置斷言與 `weekdays_after` 同為平日規則，若將來 `TradingCalendar(())` 的 fallback 改變，兩者會一起偏。目前它是刻意獨立的重算，不需修改。

## sectors 相關寫死未來日期（建議另案）
- 交件逐一看過上下文：這些日期都是以參數注入（`now=`、`computed_at=`、`approved_at=`、`registered_at=`），或是純函式與格式化的輸入，不會因時間推移而過期。
- 我依指示不對 `apps/` 遞迴搜尋，也沒有讀被測產品碼，所以無法確認 `app/` 內有沒有拿牆鐘去比對這些時間欄位。
- 建議另開小任務，由 dev-lead 在 `app/sectors*` 範圍內 grep `datetime.now`／`date.today`，並用假時鐘（交件已做過的 scratchpad plugin）把日期推進到 2027-03 以後各跑一次。
- 判斷：風險低，不影響本 PR 放行。

## 驗證
- 本次審查實際執行：`git diff e46f8a5b b5255125`、`git log --oneline e46f8a5b..b5255125`，並讀了交件與 `service.py` 第 2300～2340 行、測試檔相關段落、`exit_idempotency_helpers.py` 的 `weekdays_after`。
- 沒有執行測試。以下結果依交件，採信未複驗：
  - 修改前該檔 1 failed。
  - 修改後該檔 43 passed。
  - backend 全套 12079 passed、2 xfailed。
  - 假時鐘模擬多日 2 passed。
- Codex `/review` 不可用，依 CEO #58 單家審查，已註明。

### 唯讀權限判準常數
未觸及（兩道機械檢查的前提是變更檔含 `scripts/validate_agents.py` 或出現 `READONLY_AGENTS` / `READONLY_ALLOWED_BASH` 的增刪行。這次 diff 只有一個 tests 檔，內容沒有這兩個字串，也沒有 shadow 定義或常數值被改。我只被允許執行兩條指定的 git 指令，沒有另外跑 `--name-only` 與 grep，這個結論是從完整 diff 文字直接讀出來的）。

## 下一步
1. CEO 決定 push 並開 PR 到 `product/stock-desk`。修正會讓 backend CI 恢復綠燈，建議優先合併。
2. 另案一：sectors 相關的牆鐘依賴盤查（見上，低優先）。
3. 另案二：tech-architect 評估 emergency-exit endpoint 的時鐘注入點，根治 API 測試對牆鐘的依賴。

Verdict: PASS
BLOCKING_ISSUES=false
