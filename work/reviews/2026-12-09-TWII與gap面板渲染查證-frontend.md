# ^TWII 與 gap 面板渲染查證

- 審查者：frontend-engineer
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
1. ^TWII（補 5.2 第 6 點）：**前端層面能，後端是否有資料不確定。** 依 ADR，請 F-3 先停下，回報 tech-architect。我沒有加參數，也沒有寫排除規則。
2. X-8：**頁面外層的守門只有一個，在 gap 狀態下面板一定會掛載。** 但面板內部有一個提前返回的分支，F-3 必須處理（見下方第 2 題）。

## 各部門回報（frontend-engineer 唯讀查證，沒有改檔、沒有 commit、沒有啟動 server）

### 第 1 題：個股頁能不能用 `market=TW` 開 ^TWII
**結論：能（前端不擋）；後端能否回出資料，前端查不到，屬不確定。**

證據：
- 路由取 symbol：`apps/stock-desk/frontend/app/position/[symbol]/page.tsx:85` 的 `decodeURIComponent(params.symbol)`。這裡沒有任何格式檢查，`%5ETWII` 會被還原成 `^TWII`。
- 路由取 market：`page.tsx:93-94`。`market=TW` 合法，其他值或缺省都退回 `"TW"`。`isMarket` 在 `page.tsx:57-59`，只認 TW 和 US。
- `Market` 型別是 `"TW" | "US"`（`app/lib/types.ts:28`），和 ADR 描述一致，不帶任何指數代號。
- symbol 直接送進後端請求：
  - bars：`app/lib/api.ts:294-297`，`/api/bars/${encodeURIComponent(symbol)}?market=...`。
  - signals：`api.ts:290`。
  - 目錄 resolve：`api.ts:410-415`，`/api/directory/resolve/${encodeURIComponent(symbol)}`。這裡沒有 `^` 或 `TWII` 的特判。
  - 目錄查不到時回 `null`（`api.ts:417、420`），頁面標題只顯示 symbol（`page.tsx:232-237`）。
- 只有手動輸入網址 `/position/%5ETWII?market=TW` 才進得去：
  - NavBar 搜尋框的 `SYMBOL_PATTERN = /^(?=.*[A-Za-z0-9])[A-Za-z0-9.]+$/`（`app/lib/directorySearch.ts:18`、`:243-244`）不收 `^`，所以從搜尋框 Enter 進不去，會顯示「代號格式不正確」。
  - 但搜尋框的候選下拉（`NavBar.tsx:97-99`）是用 `item.symbol` 呼叫 `navigateTo`，不經過這個 pattern。目錄裡若真有 `^TWII` 這筆，點候選就會進去。目錄內容在 `backend/data/`，依規定我沒有讀，所以不確定。
- 站內沒有連到 ^TWII 個股頁的連結：
  - 我 Grep `apps/stock-desk/frontend/app/`（排除 `__tests__`），關鍵字 `TWII`、`%5E`，0 筆命中。
  - 站內連到個股頁的地方只有四處：`NavBar.tsx:94`、`PositionsTable.tsx:400`、`SectorMomentumCard.tsx:145`（固定帶 `?market=TW`）、`positions/InventoryRowView.tsx:244`。四處都用持倉或目錄的 symbol，沒有硬編 `^TWII`。
  - 我另外用 `\^` 做過一次全目錄搜尋，命中太多（幾乎都是測試檔裡的 regex），沒有用處。

後續請 tech-architect 決定：
- 第 4 節簽名要不要重新評估（ADR 第 1804 行）。
- 補規則的話，要加上不顯示的案例（ADR 第 1691 行）。
- 後端能否回出 ^TWII 的 bars，請向 dev-lead 確認。

### 第 2 題：X-8，gap 狀態下關鍵價位面板是否一定渲染
**結論：頁面外層無條件掛載，但面板內部有提前返回的分支，需要 F-3 處理。**

外層唯一的守門在 `page.tsx:533`：`bars.data && bars.data.status === "ok"`。面板不渲染的條件只有三種：
1. `bars` 還在 pending，沒有資料（`bars.data` 是 undefined）。
2. `bars` 請求失敗，而且沒有舊資料。
3. `bars.data.status === "insufficient_data"`。

以下條件**不會**讓面板不渲染：
- `technicalCollapsed`（`page.tsx:151-152`）。它只收起技術分析區：`:418-419`、`:490-497`。
- `barsUnusable`（`:155`）。
- `no_price`、`adviceInsufficient`。這些只當 prop 傳進面板（`:540`），不是外層條件。
- `chartTab`、`<details>` 開合。
- `isSuccess` 不是條件。refetch 失敗但還留著舊的 ok 資料時，面板照樣渲染。
- `page.tsx` 在 `:228` 的 return 之前沒有任何提前返回。

gap 判定本身只在 `bars.data.status === "ok"` 時才算（`page.tsx:147-149`）。所以「有 gap 判定」就代表外層條件成立，面板一定會掛載。

內部有一個要處理的分支：`KeyLevelsPanel.tsx:497-506`。
- `computeKeyLevels(bars)` 回 null 時，面板只輸出標題加 `KEY_LEVELS_NO_DATA_STATEMENT`，然後直接 return。這個分支沒有 `<details>`，也沒有主視圖結構。
- `keyLevels.ts:108` 在 unusable 時回 null。依 ADR 1.6，gap 也會回 null。
- 所以 gap 時面板會掛載，但走的是這個精簡分支。補 5.1 說 W-2 和 RC-762 偽陰性句都在面板主視圖。如果 F-3 只在完整分支加這兩句，gap 時它們不會出現，整頁偽陰性句就是 0 次，不是 1 次。
- 另外，`buildKeyLevelsFooterItems`（`KeyLevelsPanel.tsx:726-727`）在 levels 為 null 時回 `[]`，頁尾的關鍵價位群組會是空的。

判斷：RC-1433「整頁剛好 1 次，由面板承擔」的前提在外層成立。F-3 必須讓 W-2 和偽陰性句同時出現在 `levels === null` 的 gap 分支，並用測試鎖住。

## 驗證
- 本次只用 Read 和 Grep 查證，沒有執行 lint、type check、build 或測試。
- 沒有讀 `.env*`，沒有碰 `backend/data/`，Grep 範圍限於 `apps/stock-desk/frontend/app/` 和 `app/lib/` 下的具體檔。
- 未驗證：後端對 `^TWII` 的支援，以及目錄是否收錄 `^TWII`。

## 下一步
1. 把第 1 題的結論回報 tech-architect。依 ADR，TA 回覆之前 F-3 不開工，也不加參數或排除規則。
2. 向 dev-lead 確認後端 `/api/bars/%5ETWII?market=TW` 與 `/api/directory/resolve/%5ETWII` 的實際行為。
3. F-3 的任務單要明列：gap 的 W-2 和偽陰性句必須放進 `KeyLevelsPanel.tsx:499-505` 的 null 分支，這項寫進 X-8 的查證與測試。

相關檔案：
- `/home/user/AICompany/apps/stock-desk/frontend/app/position/[symbol]/page.tsx`
- `/home/user/AICompany/apps/stock-desk/frontend/app/position/[symbol]/KeyLevelsPanel.tsx`
- `/home/user/AICompany/apps/stock-desk/frontend/app/lib/api.ts`
- `/home/user/AICompany/apps/stock-desk/frontend/app/lib/types.ts`
- `/home/user/AICompany/apps/stock-desk/frontend/app/lib/directorySearch.ts`
- `/home/user/AICompany/apps/stock-desk/frontend/app/lib/keyLevels.ts`
- `/home/user/AICompany/apps/stock-desk/frontend/app/components/NavBar.tsx`
