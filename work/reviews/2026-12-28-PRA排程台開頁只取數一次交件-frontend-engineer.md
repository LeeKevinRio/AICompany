# PR-A（排程台開頁只取數一次）交件

- 審查者／交件者：frontend-engineer
- 日期：2026-12-28
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 交件回報：PR-A（排程台開頁只取數一次）

- worktree：`/home/user/AICompany/.claude/worktrees/agent-a86bce41ee881af09`
- 分支：`feat/playbook-single-fetch`
- 起點 SHA：`bb33bf1d86948889201147a69e47d3222969aff2`（`origin/product/stock-desk`）
- commit：`495e373a1a18ba966ca68ae7cd5883a57fb0083c`「fix: 排程台開頁只取一次當日資料」
- 未 push、未合併；工作樹乾淨。

## 實作摘要
`PendingExitBlock` 改呼叫 `usePlaybookToday(false)`，只訂閱 `["playbook-today"]` 快取，請求由 `page.tsx` 發出。hook 本來就有 `enabled` 參數，所以產品碼只改一個值並補註解。這符合 ADR-0039 附錄 A 的 C7（獨立元件，只讀 `["playbook-today"]`）。

## 變更檔案
`git diff bb33bf1d HEAD --stat`：4 files changed, 183 insertions(+), 3 deletions(-)

以下路徑都在 `apps/stock-desk/frontend/`。
- `app/playbook/PendingExitBlock.tsx:46`：`true` 改 `false`；`:28-33` 補元件註解。
- `app/lib/queries.ts:417-419`：hook 註解說明只有頁面傳 `true`。
- `app/playbook/__tests__/PendingExitBlock.test.ts:636-637`：改了一條既有斷言。原為「含 `usePlaybookToday(true)`」，現為「所有呼叫恰好是 `usePlaybookToday(false)` 一個」，沒有放寬。
- `app/playbook/__tests__/singleFetch.test.ts`（新增，4 個測試）：
  - 開頁只發一次，且保留第一次回應；
  - 該區塊單獨掛載不發請求；
  - invalidate 後該區塊更新；
  - 切回分頁仍會重抓。

## 驗證結果
- `npm ci` 完成；有 `npm audit` 提示，我沒改任何相依。
- `npm run typecheck`：通過（`tsc --noEmit`，無輸出）。
- `npm test`：150 個檔案、4402 個測試全過。
- `npm run build`：通過，`/playbook` 為靜態頁。
- lint：`package.json` 沒有 lint script，未跑。
- 反向對照（單元測試）：暫時改回 `true`，跑 `singleFetch` 與 `PendingExitBlock` 共 5 個測試轉紅。
- bundle 預算未另外量測；沒有新增相依。

### 瀏覽器實測
```
commit：495e373a1a18ba966ca68ae7cd5883a57fb0083c
執行方式：next start（production build）與 next dev --webpack；API 由 Playwright 攔截回假資料，沒有啟動後端
瀏覽器與寬度：Playwright Chromium，375px、390px、1440px
時間：2026-12-28 15:12，台北時間
```
假資料只讓第一次回應帶結算結果。下表的數字是累計的 `/today` 請求次數，三個寬度結果相同。

| 版本 | 開頁 3 秒後 | 觸發 `visibilitychange` 後 | 重新整理後 |
|---|---|---|---|
| 修正後（production 與 dev） | 1 次，結算明細在畫面上 | 2 次，結算明細消失 | 3 次，仍無 |
| 改回舊寫法（只跑 dev） | 2 次，結算明細不在 | 3 次 | 5 次 |

- 修正後三個寬度都沒有水平捲動，也沒有 page error。
- 截圖在 `/tmp/claude-0/s/335715294643/scratchpad/e2e/`，檔名 `prod-375.png`、`prod-390.png`、`prod-1440.png`、`dev-*.png`；腳本是同目錄的 `check.js`。我只目視看過 `prod-375.png`。
- 畫面結構沒改，我沒有做鍵盤 Tab 走查。
- 我啟動的兩個 server 已停掉。

## A1～A4 狀態
- **A1：達成。** dev 與 production build 開頁都只發一次（假 API，非真後端）。
- **A2：達成（元件層）。** invalidate 後發第二次請求，區塊換成新內容。出清與確認規則兩個 mutation 本身沒改；我沒有在瀏覽器實際操作這兩個流程。
- **A3：達成。** `providers.tsx` 未動，沒加 `staleTime`，沒關任何自動重抓。
- **A4：草稿如下，待開 PR 時貼入。**

## PR 說明草稿
> **fix: 排程台開頁只取一次當日資料**
>
> 排程台開頁時會發兩次 `/api/playbook/today`：`PendingExitBlock` 在第一次回應到了才掛載，於是再抓一次，畫面留下第二次回應，結算結果因此不在畫面上。現在該區塊只訂閱既有快取，開頁只發一次。
>
> **結算結果在重新整理、切回分頁或隔日後仍會消失，由後續的後端修正（PR-B）處理；本修正不代表結算結果已修正。**
>
> 不改後端、字面、API 型別與自動重抓設定。依 RC-2457，需等 CEO 回報 PR-1 更新完成後才推送產品線。

## 給 qa-e2e 的驗收提示
- 開 DevTools Network，過濾 `playbook/today`，勾 Preserve log 前先清空。一般開 `/playbook`，等畫面穩定，應只有 1 筆。
- 沒有待出清列時也要驗。舊行為與該區塊有沒有內容無關。
- 要看結算摘要，測試資料需讓「這次開頁的第一個 GET」實際結算到指令。結算只發生一次，所以每次重驗都要重置測試資料，開頁前也不要先用 curl 打 `/today`。
- 開頁後先停在原分頁確認「結算」區塊的明細。切走分頁、最小化或按 F5 都會重抓，明細消失是已知殘留，不是本 PR 的缺陷。
- 出清與確認規則後，確認待出清區塊有更新。

## 已知限制
- 結算結果在重新整理、切回分頁、斷線恢復、離頁再回來、隔日開頁後仍會消失，要靠 PR-B。
- `PendingExitBlock` 現在依賴上層有一個 `enabled` 的訂閱者。單獨放到別的頁面不會自己抓資料。
- 專案沒有 jsdom，`singleFetch.test.ts` 是錄下真實元件交給 `useQuery` 的選項，再按掛載順序用 `QueryObserver` 重播，不是真的掛載。真正的掛載行為由上面的瀏覽器實測涵蓋，但那支腳本沒有進 repo。
