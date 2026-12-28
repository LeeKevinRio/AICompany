# PR-A 第一輪退件處理交件

- 審查者／交件者：frontend-engineer
- 日期：2026-12-28
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## qa-reviewer 第一輪退件處理回報

- worktree：`/home/user/AICompany/.claude/worktrees/agent-a86bce41ee881af09`
- 分支：`feat/playbook-single-fetch`
- 起點 SHA：`bb33bf1d86948889201147a69e47d3222969aff2`
- 新 commit：`c99bb2be6d2712e253cd62d7498f4a2cded29ddf`「test: 補排程台單一取數的原始碼掃描與前置斷言」，接在 `495e373a` 之後。
- 未 push、未 amend；工作樹乾淨。

### low 修正（只動測試檔）
`git diff 495e373a HEAD --stat`：`apps/stock-desk/frontend/app/playbook/__tests__/singleFetch.test.ts`，1 file changed, 23 insertions(+)
- 新增原始碼掃描：`app/playbook`（含子目錄，排除 `__tests__`，去掉註解）中 `usePlaybookToday(true)` 恰好出現一次。
- 「切回分頁仍重抓」案在切焦點前加 `expect(todayRequests()).toHaveLength(1)`。
- 產品碼未改，既有斷言未放寬。

### 證據檔（在 `c99bb2be` 上執行，每檔第一行是 `HEAD=<SHA> COMMAND: ...`）

1. `/tmp/claude-0/s/335715294643/scratchpad/pra-evidence/node-version.txt`
```
v22.24.0
10.9.9
```
2. `/tmp/claude-0/s/335715294643/scratchpad/pra-evidence/typecheck.txt`
```
> tsc --noEmit

EXIT=0
```
3. `/tmp/claude-0/s/335715294643/scratchpad/pra-evidence/test.txt`
```
 Test Files  150 passed (150)
      Tests  4403 passed (4403)
   Start at  07:16:27
   Duration  16.20s (...)

EXIT=0
```
4. `/tmp/claude-0/s/335715294643/scratchpad/pra-evidence/build.txt`
```
○  (Static)   prerendered as static content
ƒ  (Dynamic)  server-rendered on demand

EXIT=0
```
5. `/tmp/claude-0/s/335715294643/scratchpad/pra-evidence/reverse-check.txt`（參數暫時改回 `true`，6 個案例轉紅）
```
 Test Files  2 failed (2)
      Tests  6 failed | 77 passed (83)
EXIT=1
--- restored; git status --porcelain:
--- end of porcelain output (empty = clean); HEAD=c99bb2be6d2712e253cd62d7498f4a2cded29ddf
```
轉紅的案例與斷言訊息：
- `PendingExitBlock.test.ts` 的 imports 案：`expected [ 'usePlaybookToday(true)' ] to deeply equal [ 'usePlaybookToday(false)' ]`
- `singleFetch.test.ts` 的 5 案全紅：
  - 掛載後不重抓：`to have a length of 1 but got 2`
  - 區塊單獨不取數：`to have a length of +0 but got 1`
  - invalidate 後更新：`to contain 'SENTINEL-TITLE-1'`
  - 切回分頁：`to have a length of 1 but got 2`（紅在新加的前置斷言）
  - 原始碼掃描：`to have a length of 1 but got 2`

先前的瀏覽器實測是在 `495e373a` 上做的。`c99bb2be` 只加測試，產品碼相同，我沒有重跑。

### PR 說明草稿（更新版）
> **fix: 排程台開頁只取一次當日資料**
>
> 排程台開頁時會發兩次 `/api/playbook/today`：`PendingExitBlock` 在第一次回應到了才掛載，於是再抓一次，畫面留下第二次回應，結算結果因此不在畫面上。現在該區塊只訂閱既有快取，開頁只發一次。
>
> **結算結果仍會消失，由後續的後端修正（PR-B）處理；本修正不代表結算結果已修正。**
>
> 仍會讓結算結果消失的情境：
> - 重新整理
> - 切回分頁
> - 斷線恢復
> - 離開本頁再回來
> - 確認規則或全部出清後的重抓
> - 隔日開頁
>
> 不改後端、字面、API 型別與自動重抓設定。依 RC-2457，需等 CEO 回報 PR-1 更新完成後才推送產品線。
