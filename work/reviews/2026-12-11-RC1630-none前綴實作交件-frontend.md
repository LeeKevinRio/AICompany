# RC-1630 資料來源 none 前綴實作交件

- 審查者：frontend-engineer
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
RC-1630 / RC-1634 已實作並提交 1 個 commit，沒有任何停下的項目。typecheck、npm test（4313 全綠）、build、validate_agents 都通過。尚未 push，也沒有 amend 或 rebase。

欄位名：三處（bars、signals、advice）的 meta 型別都是 `DataMeta`（`app/lib/types.ts:332`）。我用的是 `DataMeta.source: string` 和 `DataMeta.status: string`。
- 狀態欄位叫 `status`，不是 `data_status`。`data_status: PriceDataStatus` 屬於 `PriceInfo`，不屬於 `DataMeta`。
- 三處欄位名相同，所以不需要停下回報。
- `DataMeta.status` 的型別是 `string`，不是 union，所以判斷函式的參數也是 `string`。
- 字串 `"unavailable"` 與 `DataMetaStatusBadge` 的 case 一致。

## 各部門回報（前端）
- commit：`49e5fad2` fix: 拒絕與無資料時不顯示資料來源 none 前綴（RC-1630）。
- 新增檔案：
  - `/home/user/AICompany/.claude/worktrees/none-source/apps/stock-desk/frontend/app/lib/dataMetaSourcePrefix.ts`：`shouldShowDataSourcePrefix(source, status)`。
  - `.../app/lib/__tests__/dataMetaSourcePrefix.test.ts`：表格驅動測試，8 列。
  - `.../app/position/[symbol]/__tests__/dataSourcePrefixRc1630.test.ts`：三處渲染測試。
- 修改檔案：
  - `.../app/position/[symbol]/page.tsx`：bars 行、signals 行。
  - `.../app/position/[symbol]/OperationSummaryPanel.tsx`：`DataMetaPrefixLine`。
- 寫法是 `{shouldShowDataSourcePrefix(src, status) && <>資料來源：{src}</>}`。Fragment 在 `renderToStaticMarkup` 下不增加任何標記。原有的 `<p>`、`DataMetaStatusBadge` 與 props 沒有動。

### RC-1634 八項逐項對照
1. 單一判斷函式，產品碼正好呼叫 3 次，兩檔的來源判斷 `"none"` 字面為 0。
   - 核對方式：`grep -rn "shouldShowDataSourcePrefix("` 排除 `__tests__`，結果是 page.tsx:545、page.tsx:557、OperationSummaryPanel.tsx:471 三處呼叫，外加 lib 內的定義。`grep -n '"none"'` 查兩個檔，結果是 0 筆。
   - 結果：通過。
2. 只拿掉前綴，`<p>`、徽章、props、reason 不變。
   - 核對方式：看 diff，只有前綴那一段文字被包進條件。測試斷言隱藏時仍含「資料不足」與 reason 全文。
   - 結果：通過。
3. 前綴顯示時一字不變，沒有對應表或中文化。
   - 核對方式：正常情境測試斷言含 `資料來源：twse`。既有快照沒有更新。
   - 結果：通過。
4. none 配非 unavailable 時照現況印出。
   - 核對方式：測試 (none, fresh / backup / cached_stale) 在三處都含 `資料來源：none`。變異一會讓這 3 項變紅，表示測試有鎖住。
   - 結果：通過。
5. 不新增渲染字串。
   - 核對方式：產品碼 diff 只有 import 與條件式；`資料來源：` 是既有字面。`git diff e0a42156 --stat` 沒有 `adviceWording.ts` 或它的守衛測試。後端沒有改。
   - 結果：通過。
6. 測試涵蓋。
   - 判斷函式：表格 8 列，包含你要求的 6 種組合，另加 yfinance 兩列。
   - 三處渲染：每處 W-a US、W-b TW、W-e 三組全文，加冷卻句與 null 共 5 組情境，斷言相同。
   - 正常情境：三處都含 `資料來源：{source}`。
   - 結果：通過。
   - 說明：「不含整詞 none」是對去掉標籤後的可見文字比對。原因是 HTML 的 class `list-none` 會誤中 `\bnone\b`。
   - 說明：W-a、W-b、W-e 是逐字複製自 `gate_wording.py`。冷卻句是 `COOLDOWN_NO_CACHE_REASON`（`service.py:125`）以 minutes=30、cooldown_hours=4 格式化後的結果。
   - 說明：advice 一處用 `SummaryBody` 渲染 `heldHold` 與 `candidateAdd` 兩個 fixture，涵蓋 `DataMetaPrefixLine` 的不同分支。
7. e2e 驗收：不屬於我的範圍，留給 qa-e2e。
8. 不加版面規則：沒有加任何 class 或樣式。結果：通過。

## 驗證
- `npm ci`：成功。
- `npm run typecheck`：通過，沒有輸出錯誤。
- `npm test`：143 個檔案、4313 個測試全過。沒有使用 `-u`，既有快照零變動，也沒有改任何既有測試的預期。
- `npm run build`：成功。
- `python scripts/validate_agents.py`：`validate_agents: OK（15 個 agents 全數通過）`。
- 變異驗證，每次驗完都 `git checkout` 還原：
  - 變異一，條件改成只看 source（`source !== "none"`）：12 個測試變紅。
    - 函式表格：(none, fresh / backup / cached_stale) 三列，共 3 個。
    - 渲染測試：「none with fresh / backup / cached_stale still prints the prefix」，bars、signals、advice 各 3 個，共 9 個。
  - 變異二，三處分別不呼叫該函式（前綴一律顯示）：每處各讓該處 5 個測試變紅，其他兩處的測試不受影響。
    - 5 個是 W-a US、W-b TW、W-e、冷卻句、null reason 的隱藏斷言。
    - 失敗訊息對應的是 `RC-1630 data source prefix at bars / signals / advice`。
  - 還原後 `git status --short` 為空，工作區乾淨。
- 範圍遵守：沒有讀 `.env*`，沒有碰 `*.db`，後端只讀了 `gate_wording.py` 與 `service.py` 的常數附近。沒有遞迴搜尋整個 `apps/`，也沒有啟動需要結束的背景行程。

## 下一步
1. 交 qa-reviewer 審查（含 Codex 第二意見），再交 qa-e2e 做 RC-1634 第 7 點的實機驗收。RC-1633 的掃描清單另有人負責。
2. RC-1636 (2) 前端盤點：前端其他頁面直接印出 `.source` 的位置，只列不改，比照本案送審。搜尋範圍是 `app/` 下排除 `__tests__` 的 `.ts` 和 `.tsx`。
   - `app/backtest/BacktestReportView.tsx:350`：`來源：{data.source}`
   - `app/backtest/EventStudySection.tsx:132`：`來源：{result.data.source}`
   - `app/components/PositionsTable.tsx:109`：title 屬性 `資料來源：${valuation.price.source}／…`，滑鼠提示字，非內文。
   - `app/playbook/DirectiveLedger.tsx:88`：`資料狀態 {directive.data_status}・來源 {directive.source}`。這處同時印出狀態與來源，與本案 none 配 unavailable 的情境最相關，建議優先送風控判斷。
   - 非顯示用途：
     - `app/position/[symbol]/page.tsx:161`：`inferTradingViewExchange(bars.data?.data.source, …)` 傳參，不顯示。
     - `app/lib/exitDialogState.ts` 多行：`source` 是 `"formal"` 之類的狀態機欄位，不是資料來源。
     - `app/lib/tradingViewSymbol.ts:63`：註解。
   - 另外用 `source=\{` 與 `\{source\}` 的樣式查過 `.tsx`，沒有其他命中。盤點只涵蓋這兩種寫法，解構後改名再印出的情況沒有涵蓋。
3. 這些位置的 none 前綴是否也要隱藏，我不自行判斷，需要風控另案裁定。
