# RC-1043 小 PR qa-reviewer 審查（cfb15de1）

- 審查者：qa-reviewer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
**PASS，`BLOCKING_ISSUES=false`。** 沒有 critical 或 high 問題。
- 我逐行讀完 `c701a16d..cfb15de1` 的完整 diff（單一 commit `cfb15de1`），並對照 ADR-0045 補 3.1～3.12、F-T17、K-25、D-1～D-4。
- **Codex 不可用**，依 CEO 裁定 #58 由我單家審查。我沒有嘗試安裝或設定 Codex。
- 限制：我只能執行指定的三條 git 指令，沒有跑 vitest、tsc 或 build。「3584 測試通過」「變異驗證 63 個失敗」是實作者自述，我只做了靜態推演，沒有重跑。
- 還要做的事：合併條件 7（qa-e2e 在 375 和 1280 寬度實機截圖，送風控）。這是 UI 變更，qa-reviewer 的 PASS 不等於 done。

## 各部門回報（逐項核對，qa-reviewer）
### 對照 D-1 到 D-4 與你列的重點
| 項目 | 結果 | 依據 |
|---|---|---|
| D-1 numstat | 通過 | 只有 `DecisionCard.tsx`（+6／-2）、`limitNotices.ts`（+9／-1）、`limitNotices.test.ts`（+13／-3）、新檔 `limitNoticesInsufficientCard.test.ts`（+423）。`page.tsx`、`OperationSummaryPanel.tsx`、`AdviceCardView.tsx`、`adviceWording.ts`、`riskRemediationWording.ts` 都不在 diff 內。 |
| D-2 字面常數 | 通過 | 兩個產品檔的 diff 只有註解、型別和條件，沒有新增或修改字面常數。 |
| D-3 條件 | 通過 | 條件逐字是 `card !== null && (model.kind === "held" \|\| model.kind === "candidate" \|\| model.kind === "no_action")`。<br>`model.kind` 原值傳入 `buildLimitNotices`，沒有 `card.held` 換算，沒有只給 `no_action` 的新分支，也沒有寫 `!== "no_price"`。<br>`DecisionCard.tsx` 全檔只有一處呼叫（`buildLimitNotices(card, model.kind, showUnusableBarsNotice)`）。 |
| D-4 `NOTICE_ACTIONS` | 通過 | 不在 diff 內，零差異。 |
| `buildLimitNotices` 內部 | 通過 | 函式本體零變動，只放寬 `kind` 型別。<br>被擋句仍由 `kind === "held" ? [...card.blocked_notices] : []` 控制，2-R 仍要求 `kind === "held"` 且 `NOTICE_ACTIONS.includes(card.action)`，所以 `no_action` 一律不產生被擋句和 2-R。 |
| `held_replaced` 重算 `hasAny`（第 482～491 行） | 通過，無意外行為 | `resolveUnusableBarsBranch`（`operationSummary.ts` 第 214～225 行）只對 candidate、held 回傳分支，`no_action` 回傳 null。<br>所以 `hidesActionReferences` 為 false，`shownLimitNotices` 就是 `limitNotices` 本身，重算路徑不會被 `no_action` 觸發。 |
| 結構約束 RC-1064 | 通過 | 上限區塊（第 590 行）在數字格 grid（第 553～570 行）和 RC-801 兩行（第 577～588 行）之後，在 `OPERATION_REFERENCE_DISCLAIMER`（第 612 行）之前。<br>它不在 `MainSlot` 的 `min-h-[3.5rem]` 容器內，也沒有連接字。<br>新測試也鎖住這些。 |
| 追溯標記 | 通過 | `DecisionCard.tsx` 和 `limitNotices.ts`（檔頭、`kind` 參數）都逐字是「風控 2026-11-30 補充三修訂 C-5 讀法（RC-1060）；失效條件 T1」。新測試檔頭和一條原始碼掃描斷言也有。 |
| 舊註解改寫（補 3.6） | 通過 | 原第 470 行註解已改寫並引用修訂讀法，註解本文是英文。 |

### 測試核對
- **既有測試**：`limitNotices.test.ts` 只動一個 `it`，也就是原「no_action 不渲染上限區塊」，已改成新行為並標註「行為變更（風控 RC-1060）」。
  - held、candidate 的斷言零刪除、零放寬。
  - 該 `it` 用到的 `CAP1_VIOLATED`、`CAP2_NOT_EVALUABLE`、`BLOCKED` 都在作用域內。
- **F-T17 覆蓋**：
  - 相同 `limits_check` 下，2-V／2-M、2-O 和容器 class 與 held `hold` 對照卡逐字比對，範圍只限這三者，沒有擴大成整個區塊。
  - 沒有 2-R，沒有被擋句，也含卡上帶 `blocked_notices` 的情況。
  - `<details>` 內沒有違規句和 2-O。
  - `unusable` 時第 4 條數值隱藏方式與對照卡相同。
  - `unusable` 時順序為數字格 → RC-801 第 1 行 → 上限區塊 → `OPERATION_REFERENCE_DISCLAIMER`。
  - 上限區塊不在主字位容器內。
  - 都沒有違反和無法評估時，容器不渲染，也沒有「通過」「符合」字樣。
  - 頁面層級：建議卡存在且收合，2-O 的計數是清單的子集（只斷言包含，不斷言相等）。
  - RC-1094 兩組 fixture 都有：`unusable` 加第 4 條 `passed`，以及第 5 條 `not_evaluable`。
- **K-25 原始碼掃描**：一處呼叫並傳入 `model.kind`；D-3 條件逐字；不換算；`NOTICE_ACTIONS` 仍只含 `hold`；`page.tsx` 的建議卡閘門和 `<details>` 未動。
- **測試數**：我自己算 144（組合）+ 20（其他）= 164，和實作者自述吻合。
- **變異驗證合理性**：拿掉 `no_action` 後，「與對照卡相同」和「容器、被擋句」類斷言會失敗。要 63 個失敗是合理的，但我沒有重跑。

### 快照零差異是否合理
合理。
- repo 內只有兩個 `.snap`：`decisionCardSnapshot.test.ts.snap` 和 `technicalSectionNormalLock.test.ts.snap`。
- `decisionCardSnapshot.test.ts` 完全沒有 `insufficient`、`limits_check`、`no_action`，所以沒有任何帶上限違規的資料不足卡快照。
- 補 3.6 寫的是「只能對資料不足卡那幾張 `-u`」，是條件式的上限，不是必有 diff。零差異不違反。
- PR 說明要註明這一點，實作者草稿已寫。

## 驗證
### 發現的問題
1. [可維護性][low] `limitNoticesInsufficientCard.test.ts`：判定狀態只覆蓋 `usable`、`unusable`、`null`。
   - `empty`、未知值、`gap` 在補 3.7 清單內。
   - 目前 `DailyBarsUsability` 型別只有 `usable | unusable`，`gap` 不存在。實作者已在檔頭註明 `empty` 和未知值歸 F-2、`gap` 歸 F-3，後合併者補（補 3.6、補三 4）。
   - 這是補三 4 已安排的後續工作，不擋本 PR。建議 PR 說明明列，並讓 coordinator 追蹤 F-2、F-3 的後合併者要補案例。
2. [可維護性][low] 頁面層級測試和 K-25 部分斷言用原始碼字串比對，例如 `toContain("buildLimitNotices(card, model.kind, showUnusableBarsNotice)")`。
   - 這是補 3.7 明文要求的原始碼掃描，所以合規。
   - 缺點是日後純格式化（換行或改名）會讓測試誤報。屬 K-16 保護對象，不需改。

沒有 Bug、安全、效能類問題。

### 唯讀權限判準常數
未觸及。
- 我只能用指定的三條指令，沒有跑 `--name-only | grep` 的管線版。我改用已授權的指令輸出推演：
  - `diff --stat` 的 4 個檔案都在 `apps/stock-desk/frontend/app/`，沒有 `scripts/validate_agents.py`。
  - 完整 diff 內容我逐行看過，沒有 `READONLY_AGENTS` 或 `READONLY_ALLOWED_BASH` 出現在新增或刪除行。
- 三問回答：
  - 改了什麼：沒有，常數的成員和值都沒動。
  - 為何改：不適用。
  - 對應 ADR：不適用。
  - 異動 agent 名單：空。也沒有 shadow 定義，因為整個 diff 沒有這兩個名稱。

## 下一步
1. 本 PR 可進下一關（無 `BLOCKING_ISSUES`）。
2. 交 qa-e2e：375 和 1280 兩種寬度，各截一張含違反和無法評估的資料不足卡，要看得到建議卡 summary，送風控觀察（補三 3、RC-1070 第 7 點）。
3. PR 說明要註明「資料不足卡快照零差異」，並附 [DL1065]、順序說明、C-5 修訂讀法引用。實作者草稿已備齊。
4. 追蹤 F-2、F-3、W-21 的後合併者，補 F-T17 的 `empty`、未知值、`gap` 案例，或重送快照 diff。
5. 建議 coordinator 或 CI 補跑一次 `npx vitest run`，因為我這次沒有重跑測試。

## Verdict
PASS
BLOCKING_ISSUES=false

審查範圍檔案（worktree 內）：
- `/home/user/AICompany/.claude/worktrees/rc1043-limit-notices/apps/stock-desk/frontend/app/position/[symbol]/DecisionCard.tsx`
- `/home/user/AICompany/.claude/worktrees/rc1043-limit-notices/apps/stock-desk/frontend/app/lib/limitNotices.ts`
- `/home/user/AICompany/.claude/worktrees/rc1043-limit-notices/apps/stock-desk/frontend/app/lib/__tests__/limitNotices.test.ts`
- `/home/user/AICompany/.claude/worktrees/rc1043-limit-notices/apps/stock-desk/frontend/app/lib/__tests__/limitNoticesInsufficientCard.test.ts`
