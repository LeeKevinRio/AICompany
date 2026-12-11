# PR-B 帳冊狀態標籤交件（停在既有斷言）

- 審查者：frontend-engineer
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
**已停下，未 commit。** 實作與新測試都已完成，但既有測試 `app/lib/__tests__/directiveLedger.test.ts` 有兩條斷言的預期要改。依你的指令「既有斷言預期需要改就停下回報」，我沒有動它，所有改動都留在 worktree 的未追蹤或未提交狀態。

停下的項目（需要你或風控裁示後才能改）：
- `directiveLedger.test.ts:44`，測試名「shows the persisted reason on a fresh line…」，原斷言 `toContain("資料狀態 fresh・來源 twse")`。
- `directiveLedger.test.ts:53`，測試名「says nothing extra when the line carries no reason」，同一句斷言。
- 這兩條斷言的是舊的原始值 `fresh`，而 RC-1655′ 要求改成 `資料狀態 主要源・來源 twse`。
- 兩處都只需把這個字串改成 `資料狀態 主要源・來源 twse`，其他斷言不變。
- 請核可由我改，或指定誰改。
- 目前 `npm test` 的結果是 2 failed、4330 passed，共 4332 條。這 2 條失敗就是上面兩處。
- 沒有任何快照變動，專案內沒有快照檔，也沒有用 `-u`。

## 各部門回報
frontend-engineer 的變更都在 `/home/user/AICompany/.claude/worktrees/pb-labels-fe/apps/stock-desk/frontend/`，分支 `fix/rc1653-ledger-status-labels`，HEAD 仍是 `7e7f3177`。

- commit 清單：無。原因是會留下 2 條紅燈。核可後預計拆成兩個 commit：
  1. `feat: 新增資料狀態中文標籤對應函式與帳冊套用`
  2. `test: 補上資料狀態標籤的對應與帳冊渲染測試`，這個 commit 含上述兩條既有斷言的更新。
- `app/lib/dataStatusLabel.ts`（新增）：純函式 `dataStatusLabel(status)`，只實作 L 表四列。其他值原樣回傳，包括 `insufficient_data`、`foo`、空字串，以及 `constructor` 這類原型鏈名稱，因為我用 `Object.hasOwn` 判斷。
- `app/playbook/DirectiveLedger.tsx`（修改）：只改一行，變成 `資料狀態 {dataStatusLabel(directive.data_status)}・來源 {directive.source}`，並加一行 import。
- `app/lib/__tests__/dataStatusLabel.test.ts`（新增）：表格驅動測試，涵蓋四個已知值，以及 `insufficient_data`、`foo`、空字串、`constructor`、`toString` 回原值，另有標籤不含「、」、即時、最新、今日、已更新的檢查。
  - **L 表的讀取方式**：前端測試環境是 Node，可以讀 repo 檔，所以測試直接重讀轉存檔 `work/reviews/2026-12-11-RC1653-1654逐字審…-風控.md` 的 RC-1671-L 區塊，並斷言恰好 4 列且逐字等於預期。沒有寫死四列當唯一依據。
  - **相依範圍**：這份轉存檔存在於本 worktree。若 CI 或 Docker 的 checkout 沒有 `work/`，這支測試會失敗。
- `app/playbook/__tests__/DirectiveLedgerStatusLabel.test.ts`（新增）：帳冊列渲染測試。
  - 涵蓋 fresh、backup、cached_stale、fresh 加 `MIXED_SOURCES_REASON`、未知值 `foo` 五種。
  - 用 `htmlTree` 的 `findAll` 找出含「資料狀態」的那一個 `<p>`，斷言範圍只限這個 `<p>`，並先斷言恰好 1 個。
  - 另有一條同步測試，讀 `backend/app/data/service.py` 的 `MIXED_SOURCES_REASON` 區塊，確認測試內複製的全文與後端逐字相同。後端只讀了這一段。
- 其他部門：未涉及。後端未改，art-lead 和 creative 無新增需求。
- 重複呈現：backup 和 cached_stale 的標籤與徽章重複，依 RC-1669 保留未刪，只記錄。

## RC-1655′ 六點逐點對照
1. 純函式只實作 L 表，其餘回原值：完成，見 `dataStatusLabel.ts`。
2. 機械核對：完成，結果見下一節。
3. 渲染為 `資料狀態 {標籤}・來源 {source}`，不加「」：完成，測試斷言 `資料狀態 主要源・來源 SENTINEL-SRC`，並斷言不含「「」。
4. 徽章 props、`data_reason`、`limit_note` 不變，不刪重複，不改後端：完成。`git diff` 只動 `DirectiveLedger.tsx` 一行加 import。
5. 測試：新測試已寫完且通過。
   - 對應函式的表格測試已完成。
   - 帳冊五種案例已完成。
   - 斷言範圍限定在含「資料狀態」的 `<p>`，不含整詞 fresh、backup、cached_stale、unavailable，含 `來源 {source}` 和 reason 全文。
   - fresh 加拼接那一列同時含「資料狀態 主要源」和 reason 全文。
   - 未知值那一列含 `foo`。
   - 既有兩條斷言需改，**已停下**。
6. e2e 由 qa 另跑，不在我的範圍。我也沒有動 e2e 的掃描清單。

## 機械核對結果
- `{directive.data_status}` 作為文字節點：0 次。檔內剩下的唯一一處是 `status={directive.data_status}` 這個 prop，出現 1 次，不變。
- `・來源 {directive.source}`：原樣保留，只出現在第 89 行。
- `shouldShowDataSourcePrefix` 在 `DirectiveLedger.tsx`：0 次。
- 產品碼的呼叫次數：3 次，分別在 `app/position/[symbol]/page.tsx` 兩處和 `OperationSummaryPanel.tsx` 一處，沒變。

## 驗證
- `npm ci`：成功。
- `npm run typecheck`：通過，無輸出。
- `npm run build`：成功。
- `npm test`：
  - 改動前基準是 143 個檔案、4313 條全過。
  - 目前是 145 個檔案、4332 條，其中 4330 過、2 條失敗。失敗就是上面停下的兩條既有斷言，新增的 19 條都過。
- `python scripts/validate_agents.py`（repo 根目錄）：`OK（15 個 agents 全數通過）`。
- 變異驗證：把 `fresh` 的標籤改成回傳 `"fresh"`，共 3 條測試轉紅，已還原，還原後 `fresh: "主要源"` 確認恢復。
  - `dataStatusLabel.test.ts` 的「maps fresh to 主要源」。
  - `DirectiveLedgerStatusLabel.test.ts` 的「fresh renders 主要源 with source」。
  - `DirectiveLedgerStatusLabel.test.ts` 的「fresh with MIXED_SOURCES_REASON shows both the label and the full sentence」。
  - 這次變異下那兩條舊斷言反而會通過，這也證明它們就是在綁定舊行為。
- 我只啟動了 `npm ci`、`npm test`、`npm run build`，都已結束。沒有 push、force、rebase 或 amend，也沒有讀 `.env*` 或 `*.db`。

## 下一步
1. 請裁示兩條既有斷言怎麼處理。建議由我只把 `directiveLedger.test.ts` 第 44、53 行的字串改成 `資料狀態 主要源・來源 twse`，並列入交件說明。
2. 核可後我拆成上述兩個 commit，commit 結尾加你指定的 trailer，主文與 trailer 之間空一行。
3. 之後交 qa-reviewer（含 Codex 第二意見）。qa-e2e 要在已包含 PR-A 的 base 上跑 375 與 1280 兩種寬度的整頁掃描。PR-B 要等 PR-A 合併後才能合併。
4. 風險提示給 qa：新測試依賴 `work/` 轉存檔與 `backend/app/data/service.py` 兩個 repo 內路徑。若 CI 的 checkout 範圍不含這兩處，需要改成寫死四列或移除同步測試。
