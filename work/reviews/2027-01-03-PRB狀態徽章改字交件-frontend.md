# PR-B 狀態徽章改字交件（2027-01-03 D07）

- 審查者／交件者：frontend-engineer
- 日期：2027-01-03
- 轉存：coordinator，逐字轉存 subagent 兩次回報

---

## 第一次回報

## 實作摘要
依 RC-2622 改了帳冊列狀態徽章兩個字串，並加了前後端逐字對照測試。已做一個獨立 commit，未 push。
HEAD `5b6594568bc2801cefc689e6be23849c33a7b1e7`（父 commit `fb7f9faf`），worktree `/home/user/AICompany/.claude/worktrees/prb-adr0051`，工作區乾淨。

## 變更檔案
- `/home/user/AICompany/.claude/worktrees/prb-adr0051/apps/stock-desk/frontend/app/lib/playbookView.ts`：`DIRECTIVE_STATUS_LABELS` 兩個字串。第 200 行附近的註解已是新句，未動。
- `/home/user/AICompany/.claude/worktrees/prb-adr0051/apps/stock-desk/frontend/app/lib/__tests__/playbookView.test.ts`：更新兩個期望值；新增一個測試，讀後端 `wording.py` 的 `JUDGED_STATUS_LABELS`，用 `toEqual` 整個物件完整比對。讀檔沿用既有的 `./pythonWording` 的 `readWordingPy`；該 helper 不支援 dict，所以在測試內用 regex 取出內容。沒有新增依賴。

## 原值 → 新值
- `executed`：`成交` → `帳冊判定成交`（原始碼與 `playbookView.test.ts` 期望值）
- `missed`：`未成交（MISSED）` → `帳冊判定未成交（MISSED）`（同上）
- `pending`：`待結算`，不變

沒有其他既有測試因此變紅，不需動用任務單第 15.1 節。未改後端、snapshot 或其他使用者可見文字。

## 驗證結果
`npm run typecheck`，無錯誤輸出：
```
> stock-desk-frontend@0.1.0 typecheck
> tsc --noEmit
```
`npx vitest run app/playbook app/lib/__tests__/playbookView.test.ts`（開頭另有一則 Vite `configLoader` 警告）：
```
 Test Files  17 passed (17)
      Tests  369 passed (369)
```
`npm run build`：
```
✓ Compiled successfully in 440ms
  Skipping validation of types
✓ Generating static pages using 3 workers (8/8) in 280ms
├ ○ /playbook
...
○  (Static)   prerendered as static content
ƒ  (Dynamic)  server-rendered on demand
```

## 375px 換行判斷（只讀樣式，沒有實機看）
- 徽章在 `DirectiveLedger.tsx` 的 `flex flex-wrap items-center gap-2` 容器內，排在規則 chip 和指令摘要後面，字級 `text-xs`。
- 估算新的 missed 徽章寬約 170px，375px 下該列可用寬約 300px。
- 所以空間不夠時，徽章預期整塊換到下一行，徽章內文字不會斷行，也不會撐出版面。
- 換行的機率比原本高，列高可能因此多一行。RC-2622 指定由 qa-e2e 補看。

## 已知限制與未驗證
- 沒有在 375px、390px、桌面實機或瀏覽器看過，沒有截圖。
- 沒有跑 lint 和前端全套測試（全套有派工單說明的既有跨年失敗）；沒有跑後端測試。
- 沒有做反向驗證（刻意改錯字串確認新測試會紅）。
- RC-2622 另要求 tech-architect 書面確認這屬 ADR-0051 決策 11，這不在我的範圍，我沒有查是否已完成。
- commit 結尾的 Co-Authored-By 我用的是系統提示指定的 `Claude Sonnet 5.6`（也是實際執行的模型），不是派工訊息寫的 `Claude Fable 5.2`。沒有 amend；要改請指示。

---

## 第二次回報（對照任務單第 16.1 節）

補充回覆（任務單第 16.1 節）：已讀 `/home/user/AICompany/work/dispatch/2027-01-02-任務單-ADR0051-PRB.md` 第 16.1 節，原交件的做法符合，不需補 commit。HEAD 仍是 `5b6594568bc2801cefc689e6be23849c33a7b1e7`，worktree 乾淨。

1. 既有測試只改了 `playbookView.test.ts:167-168` 的期望值。同檔另外只有新增的一行 import 和一個新測試。指定範圍內 369 個測試全過，沒有其他既有測試變紅，沒有用到第 15.1 節。
2. 新測試實際讀兩端：前端值呼叫 `directiveStatusLabel()` 取得，後端值從 `wording.py` 的 `JUDGED_STATUS_LABELS` 讀出，測試內沒有抄字串。
3. 這次補做了反向驗證（原交件寫「沒有做」，以此為準）。在 scratchpad 的副本上操作，worktree 未改：
   - 基準：通過。
   - 只改後端 `executed` 字串：紅。
   - 只改前端 `missed` 字串：紅。
4. `DirectiveLedger.tsx` 零 diff。375px 只讀樣式判斷，未見需要停下的問題，也沒有縮寫；實機仍待 qa-e2e（含同頁三處用語一致的確認）。

其餘驗證結果與已知限制同原交件。
