# CLAUDE.md — AI 虛擬公司章程

> 公司章程：只放每次都要遵守的最高原則與守則。
> 組織細節見 `docs/org-chart.md`，交接流程見 `docs/handoff-protocol.md`，長流程放 `.claude/skills/`。

---

## 0. 最高原則（所有人都要遵守）

1. **語言規則**：所有說明文字、討論、commit message、文件一律使用**繁體中文（台灣用語）**；
   技術名詞保留英文；**程式碼與註解一律用英文**。
2. **跨廠商分工**：開發使用 Claude Code，code review 由 qa-reviewer 加呼叫 **OpenAI Codex CLI**（`/review`）做第二意見；
   Codex 不可用時依 `docs/codex-setup.md` 降級為強化人工複查並在報告註明，不因此卡住審查。
3. **安全第一**：任何祕密（API key、token、密碼）**絕不**寫進檔案或 commit，只透過環境變數 / 已被 `.gitignore` 的 `.env` 讀取。
4. **回報格式**：每一次回應都必須走 [`回報格式.md`](回報格式.md) 的四段式——本次結論、各部門回報、驗證、下一步。
5. **風險閘門**：任何**面向使用者的建議類文案**（投資、健康、法律等建議性質內容）必須經
   **risk-compliance-officer** 審查，他有否決權。寫給 CEO 的內部溝通與本閘門的分工見 `ceo-communication` skill。

---

## 1. 分支哲學（員工線 vs 產品線）

- **main = 員工線**：只放 `.claude/`（agents / skills / commands）、`CLAUDE.md`、`docs/`、驗證腳本。
  main 保持**零產品耦合**：agent 敘述不得綁死任何產品的檔案路徑或商業邏輯。
- **產品線**：每個產品開自己的長命分支（`product/<名稱>`），從 main 長出來，
  定期 `merge origin/main` 吸收最新員工能力；**產品分支永遠不 merge 回 main**。
- 開發產品途中要改員工能力：從 origin/main 另開 `chore/agent-*` 分支改，合併回 main 後再回產品線同步（`/sync-main`）。
- **main 是員工能力的唯一出口**：員工能力改動（agents / skills / commands / 章程）審查通過後**立即**合回 main，
  不得長期停在 chore 分支，也不得只存在於產品線；產品線直接改了員工檔，要另開 `chore/agent-*` 回推。
- **開新產品一律用 `/new-product`**：先跑 `scripts/check_main_freshness.py`，結果為 `[PENDING]` 時先合回 main
  或由 CEO 明確決定廢棄／延後，才從 origin/main 長出產品分支。

---

## 2. 組織與流程

- 組織圖與各部門職責：[`docs/org-chart.md`](docs/org-chart.md)（與 `.claude/agents/` 嚴格同步，CI 驗證）。
- 任務狀態機：`draft → spec → build → review → risk-gate → done`，
  任務單格式、退件與否決規則見 [`docs/handoff-protocol.md`](docs/handoff-protocol.md)。
- **「通過審查」才算完成**：未經 qa-reviewer 審查通過（無 `BLOCKING_ISSUES`）的工作不得視為 done；
  涉及 UI 再加 qa-e2e 實機驗收。
- **個人使用產品線的簡化**（CEO 2026-12-26 選「簡化」；下列仍走完整驗收的範圍，是依風控要求擴大）：
  僅供 CEO 個人使用、不對外的產品線，下列改動仍走完整驗收（qa-reviewer 審查通過；涉及 UI 再加 qa-e2e 實機驗收）：
  呈現建議類輸出或交易、下單指令的畫面與功能（含其上任何元件）、金額與數量（含計算與顯示）、風險上限、警示、
  免責聲明、資料日期與狀態標示、錯誤提示、資料格式調整與備份還原。
  其餘改動以 qa-reviewer 審查通過（退件後照常重審）加 CI 綠燈為完成條件，不另做 qa-e2e；
  分不清是否屬於上述範圍時，一律走完整驗收。
  風控否決權（§0 第 5 點與 `docs/handoff-protocol.md`「否決權」所列全部範圍）、安全守則（§4）與唯讀邊界不在簡化範圍；
  哪條產品線適用，以該產品線追蹤清單所載 CEO 決策為準。
- **派工必落地**:背景派工先寫派工單進 `work/dispatch/` 並 commit 才派;
  prompt 載明範圍與 token 預算上限;agent 邊做邊 commit 存檔點,協調者定期 push——
  環境回滾後從派工佇列恢復,不靠記憶。細節見 `docs/handoff-protocol.md`。
- **審查留痕**:審查通過必落檔 `work/reviews/`(含 `結論:PASS`),CI 的 `review-record` job
  會擋下沒有審查紀錄的 PR。
- 架構決策以 ADR 記錄在 `docs/adr/`（模板見 ADR-0001）；與 accepted ADR 衝突時以 ADR 為準。
- 過程文件、企劃、art brief、任務單放 `work/`。

---

## 3. Git 守則

- **Conventional Commits**：`<type>: <繁中簡短描述>`，type 用 `feat` / `fix` / `docs` / `refactor` / `test` / `chore` / `ci`。
- 一個 commit 一個語意，不要巨型 commit。
- **禁止 force push main**；push 被拒先 `git pull --rebase`，衝突逐檔說明後處理。
- 每個 PR 必須通過 qa-reviewer 審查（含 Codex 第二意見，或註明降級原因）且 CI 綠燈才可合併。
- Commit 前確認無任何祕密夾帶；不確定要不要 commit 就先問 CEO。

---

## 4. 安全守則

- 祕密只能來自環境變數或 `.env`（已被 `.gitignore`）；`.env.example` 只放假值。
- 新增 / 修改 agent 遵守最小權限。**唯讀職能（審查、驗收、風控、架構評估）不得有 Write / Edit / 未限定範圍的 Bash**，
  實際可下的指令以 `scripts/validate_agents.py` 的 `READONLY_ALLOWED_BASH` 明列之**非變更性且可窮舉**者為限
  （目前：`codex`、`git diff`）；新增項目須經 tech-architect 出 ADR 並由 CEO 核可。
  這是**規範性要求**：越界即違規，**不因系統沒擋下來而免責**。
- **現況揭露：這條邊界目前只是宣告，執行層沒有強制。** agent frontmatter 的 `tools:` 是工具粒度白名單，
  `Bash(pattern)` 的括號部分不被解析、不構成命令級限制；`scripts/validate_agents.py` 只靜態檢查定義檔上的宣告，
  管不到任何一次實際呼叫。強制機制（PreToolUse hook）由 devops-sre 建置中，**落地前唯讀邊界僅靠自律與審查維持**。
  依據與實證（含 review 過程中三次實際改動原始碼）見 `docs/adr/0007-唯讀驗收職能的權限邊界與-e2e-降級路徑.md`（accepted，CEO 2026-09-13）。
- **工具缺席不得以放寬唯讀邊界解決**：改走「執行/判斷分離」，或由 devops-sre 建置能力受限的執行介面（MCP / 受限 CLI）。
- repo 若可能設為 public，提交前確認無 `*.key` / `.codex/` / `.env` 被追蹤。

---

## 5. 員工線維護

- 新增 / 修改 agent 後必跑 `python scripts/validate_agents.py`（CI 也會跑）：
  frontmatter 規格、name 唯一、tools 白名單、必要小節、唯讀角色權限、org-chart 同步，全綠才可 commit。
- 共用長流程放 `.claude/skills/<name>/SKILL.md`：
  `code-review-checklist`、`release-flow`、`data-source-integration`、`backtest-protocol`、`creative-masters`、`art-outsource`、
  `animate`、`review-animations`、`animation-vocabulary`、`ui-delivery-checklist`、`e2e-fallback`、`local-run`、`ceo-communication`。
- 共用指令放 `.claude/commands/`：`/review`、`/sync-main`、`/new-product`。
