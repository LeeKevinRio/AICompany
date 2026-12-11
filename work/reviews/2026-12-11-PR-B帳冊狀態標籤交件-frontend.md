# PR-B 帳冊狀態標籤交件

- 審查者：frontend-engineer
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
已依核可完成，並拆成三個 commit，沒有 push。全套測試全綠，工作區乾淨。

## 各部門回報
commit 清單，由舊到新：
1. `64acfb49` feat: 新增資料狀態中文標籤對應函式與帳冊套用。內容是 `dataStatusLabel.ts` 和 `DirectiveLedger.tsx`。
2. `6aa8f178` test: 依 RC-1655′ 更新帳冊既有斷言為定稿標籤。
   - 只改 `directiveLedger.test.ts` 第 44、53 行，共 2 行。
   - 舊值是「資料狀態 fresh・來源 twse」，新值是「資料狀態 主要源・來源 twse」。
   - commit 主文寫明舊值、新值，依據是 RC-1655′ 取代原始值，新值逐字取自 RC-1671-L 表。其餘斷言一字未動。
3. `a3f38281` test: 補上資料狀態標籤的對應與帳冊渲染測試。內容是 `dataStatusLabel.test.ts` 和 `DirectiveLedgerStatusLabel.test.ts`。

trailer 說明：我用的是本 session 系統指定的 `Co-Authored-By: Claude Sonnet 5.5`，加上同一條 `Claude-Session`。你任務單寫的是 Opus 5.5，與實際執行的模型不符，所以我沒照抄。若要改成 Opus，需要你明講，因為改 trailer 得 amend，而你禁止 amend。

CI checkout 依賴（交件說明）：
- `dataStatusLabel.test.ts` 會讀 repo 根目錄 `work/reviews/2026-12-11-RC1653-1654逐字審與前案裁示-RC1660至RC1672-風控.md` 的 RC-1671-L 區塊。
- `DirectiveLedgerStatusLabel.test.ts` 會讀 `apps/stock-desk/backend/app/data/service.py` 的 `MIXED_SOURCES_REASON`。
- CI 的 checkout 必須包含這兩個路徑。若只 checkout `frontend/`，這兩支測試會失敗。

## 驗證
- `npm run typecheck`：通過。
- `npm test`：145 個檔案、4332 條全過。
- `npm run build`：成功。
- `python scripts/validate_agents.py`：OK（15 個 agents 全數通過）。
- `git status`：乾淨。
- 變異驗證之前已做過：把 fresh 標籤改成回傳 `"fresh"`，3 條新測試轉紅，已還原。
- 機械核對沿用先前結果，之後未再動產品碼：
  - `{directive.data_status}` 作為文字節點 0 次。
  - `status={directive.data_status}` 1 次。
  - `・來源 {directive.source}` 不變。
  - `shouldShowDataSourcePrefix` 在該檔 0 次，產品碼呼叫維持 3 次。

## 下一步
交 qa-reviewer（含 Codex 第二意見）。qa-e2e 要在已包含 PR-A 的 base 上，跑 375 與 1280 兩種寬度的整頁掃描。PR-B 要等 PR-A 合併後才能合併。
分支 `fix/rc1653-ledger-status-labels`，worktree 在 `/home/user/AICompany/.claude/worktrees/pb-labels-fe`。
