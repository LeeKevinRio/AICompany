# 可用性小修交件

- 審查者：frontend-engineer
- 日期：2026-12-16
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
B-5、C-1、C-4 三條都已修好並推上 origin 的 `fix/usability-small-ui`（單一 commit，沒有動 product/stock-desk 或 main；沒有 force、rebase 或 amend）。
- 分支 HEAD：`2bbcd0eac5c80d0848bacf70af0dc07014c8849d`（10 檔，+213/-8，基底為 origin/product/stock-desk）。
- 沒有改任何面向使用者的文案字面。
- 實機（瀏覽器）驗收未做，目前只有單元測試與 build。

**B-5：dev-lead 的一行修法不正確，我改成別的做法。**
- 他的 `currency: prev.currency || marketCurrency(value)` 有缺陷。使用者先選台股再改選美股時，幣別已被帶成 TWD，「有值就不動」會讓它留在 TWD，造成市場 US 配幣別 TWD。
- 我的做法：幣別只是由市場推出來的預設值。使用者沒手選幣別時，幣別跟著市場走（台股帶 TWD、其餘帶 USD），選錯市場再更正會一起更正。使用者一旦手選幣別，之後換市場不再覆寫。
- 從代號候選清單選項目時（會連動改市場），也套用同一規則。
- 送出成功後會重置手選旗標。
- 邏輯放在新檔 `app/lib/positionFormDefaults.ts` 的 `currencyAfterMarketChange`。
- `EditPositionModal` 刻意不改：它的幣別來自已儲存的持倉，不是空值，自動改寫既有資料不妥。它的 handler 只處理產業別，與新增表單原本的行為一致。
- 另外兩個下拉：
  - 產業別原本就由市場與目錄連動處理，不用動。
  - 類型（股票／一般 ETF／槓桿型 ETF／期貨型 ETF）沒有合理預設，因為市場推不出它，且槓桿與期貨型牽涉風控，所以維持「請選擇」。
- 數量與價格沒有任何自動填入。

**C-1：** 設定頁的警示規則區塊加了 `id="alert-rules"`，「管理警示規則」連結改指向 `/settings#alert-rules`。
- 規則區塊在頁面最底，上方區塊載入後會變高，把目標往下推，瀏覽器已經捲過的位置會偏掉。所以設定頁在載入完成後會補捲一次，且只在網址帶這個 hash 時才捲。
- 首頁警示狀態列的三處連結（有事件、排程關閉、沒有規則）都改了。「沒有規則」那條的「去設定」也一併指向錨點。
- 因此我把既有測試 `alertStatusStrip.test.ts` 第 67 行的連結斷言從 `/settings` 改成 `/settings#alert-rules`。

**C-4：** 市場選擇列現在綁定「開啟時的路徑」，換頁後自動收起並丟棄，回到原頁也不會再冒出來。實作是 `directorySearch.ts` 的 `visiblePendingSymbol` 加 `NavBar.tsx` 的小改動。

## 各部門回報
- frontend-engineer：完成上述三項。自檢結果如下。
  - 新增三個 helper 與幾處小改，沒新增樣式。
  - 沒碰色值、字級或間距，沒有放寬型別，也沒有假資料。
  - 手機視口沒有版面變動。
- art-lead / risk-compliance-officer：不需要。沒有改文案、沒有新增建議類內容、視覺規範沒動。
- 報告來源：盤點報告與截圖在主 checkout 的 `work/reviews/`，這個 worktree 的分支上沒有，所以我是讀主 checkout 的檔案。截圖我沒有逐張看，是依報告文字與原始碼判斷。

## 驗證
在 `apps/stock-desk/frontend` 實跑：
- `npm ci`：成功。
- `npm run typecheck`：無錯誤。
- `npm test`：148 個測試檔、4385 個測試全過，沒有失敗。這次新增 1 個測試檔 `app/lib/__tests__/usabilitySmallUi.test.ts`（10 個測試），涵蓋：
  - B-5 的三種情境：預設、隨市場更正、手選後保留。
  - C-1 的三種連結狀態都指向錨點、區塊有 id、補捲條件。
  - C-4 的同頁顯示、換頁隱藏、無待選時為空。
- `npm run build`：成功，`/settings` 等路由皆正常產出。

## 下一步
1. 交 qa-reviewer 審查（含 Codex 第二意見），通過後由 qa-e2e 實機驗收。建議驗收項：
   - 手機寬度（375px）下，從首頁點「管理警示規則」是否落在規則區塊。
   - 選台股、改選美股，幣別是否跟著變。
   - 首頁搜尋一個查不到的代號，出現選擇列後換頁，選擇列是否消失。
2. 已知限制：補捲只處理「從別頁帶 hash 進設定頁」的情境。已停在設定頁時點同 hash 連結，依瀏覽器預設行為。
3. 如果 CEO 認為編輯持倉時改市場也該自動換幣別，請另行指示。這會改寫既有資料，我先不做。
