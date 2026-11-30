# W-21 小 PR 實作交件（含 PR 說明草稿）

- 審查者：frontend-engineer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

W-21 小 PR 已實作完成並 commit 在 `fix/advice-xref-insufficient-w21`，沒有 push。RC-1083 要求補的兩項讀碼核對都沒有觸發 RC-1053 新文，所以我直接開工。驗證全部通過。

- worktree：`/home/user/AICompany/.claude/worktrees/w21-xref-insufficient`
- commit：`2c56b1bf`（fix，實作）和 `4b6dfeae`（test，測試）。兩個 commit 都附指定的 Co-Authored-By 與 Claude-Session。
- 沒有快照需要 `-u`，快照檔零差異。
- 四個必須零差異的檔案（`sectionTaglines.ts`、`OperationSummaryPanel.tsx`、`DecisionCard.tsx`、`AdviceCardView.tsx`）都是零差異。

## 各部門回報

### frontend-engineer

**實作內容**
- `adviceWording.ts`：
  - 新增 `ADVICE_CARD_XREF_INSUFFICIENT_DATA`。右邊是字串字面，上方英文註解照 RC-1049 的要點。
  - 新增兩參數選句函式 `pickAdviceCardXrefInsufficientLayer(isInsufficientDataCard, _verdict)`。
  - 是資料不足卡時回 W-21；不是時回 `null`，代表走下一層。
- `operationSummary.ts`：
  - 抽出唯一判斷函式 `isInsufficientDataCard`。
  - 判斷的守門順序和原本 `buildOperationSummary` 一致，行為零差異。
- `page.tsx`：
  - 只在 `advice.data` 存在時呼叫判斷函式，再把結果傳進選句函式。
  - 選句函式回傳非 null 時渲染 W-21，否則渲染原本的 `{ADVICE_CARD_XREF_TO_SUMMARY}`。
  - 我選這個寫法，是為了讓既有的兩條釘住斷言（`componentWordingScan.test.ts` 內 page 含 `{ADVICE_CARD_XREF_TO_SUMMARY}`、且位置在 `</summary>` 之後）不必改動。
  - `page.tsx` 不含 W-21 字面，`"insufficient_data"` 帶引號的出現次數仍是 3 次，和 base 一致。

**RC-1083 兩項核對結果（寫進 PR 說明）**
1. 候選卡正面結論句：
   - `buildOperationSummary` 對資料不足卡先回 `no_action`，排在持有／候選分叉之前，所以候選卡不會走到 `CANDIDATE_HEADING_LABEL`、`compositionText`、`supportiveDisclaimer`。
   - `AdviceCardView` 沒有 headline 或結論句。
   - `page.tsx` 建議卡內，候選卡的文字只有「目前未持有此標的，以候選部位（0 股）評估。」，這是事實描述，不是結論。
2. `DecisionCard.tsx` 在 `no_action` 的完整呈現：
   - 主區只有標題 `HELD_ACTION_LABELS.insufficient_data` 和 `INSUFFICIENT_DATA_NO_EVALUATION`。
   - 沒有 `RULE_SOURCE_CHIP`，沒有 `UnvalidatedNotice`，沒有 `LimitNoticeBlock`，沒有失效條件行。
   - `resolveUnusableBarsBranch` 對 `no_action` 回 `null`，數量欄顯示「—」。
   - 有 `OPERATION_REFERENCE_DISCLAIMER`，在 `DecisionCardBody` 的唯一 return 內，不在任何 `<details>` 內。
   - 頁尾 `buildAdviceFooterItems` 只回 `DIRECTION_SHARE_QUALIFIER` 或空陣列，不含動作標籤。該句是「占比為各方向命中規則權重佔全部命中規則權重總和的比例，不代表機率、達成率或建議強度。」。
3. RC-1080（採 (a)）：方向列「（命中動作：…）」保留，W-21 字面和 C-1 不變。

**RC-1052 第 9、10 項**
- `aggregated_action` 在 `apps/stock-desk/frontend/app` 內逐檔 grep：只有註解和判斷用途，沒有渲染成畫面文字。命中的檔案：
  - `DecisionCard.tsx`（269、448、454 行）
  - `operationSummary.ts`
  - `ruleSelection.ts`
  - `quantityAbsenceWording.ts`
- 方向區塊標題原文是「命中規則方向」（`AdviceCardView.tsx:228`），含「命中規則」。

**測試對照（任務單點名的項目）**
- F-T16 新增兩個測試檔動作：
  - 新檔 `adviceXrefInsufficientW21.test.ts`，共 156 個測試。
  - `componentWordingScan.test.ts` 的禁用詞掃描加入新常數（3 行新增、1 行修改）。
- RC-1059 的兩條斷言：
  - `unusable` 時決策卡主視圖含 `buildDecisionCardUnusableBarsLine1(...)` 第一行逐字，且不在 `<details>` 內；
  - 所有狀態下，決策卡與操作摘要的標題逐字等於 `HELD_ACTION_LABELS.insufficient_data`，小字逐字等於 `INSUFFICIENT_DATA_NO_EVALUATION`。
  - 兩條都已用測試鎖住，補 2.4 前提 (2) 的 `unusable` 部分與 (3) 成立。
- RC-1082 三條斷言：
  - 路徑 B：每個動作標籤的出現位置，都必須在「命中規則方向」區塊內、含「（命中動作：」的 `<li>` 裡；同時確認 B 組真的有印出標籤，避免空轉。
  - 路徑 A、C：整頁不含 `insufficient_data` 以外的標籤，也沒有方向區塊。
  - fixture 的 `name`、`explanation`、`weight_meaning` 已用測試確認不含任何 `HELD_ACTION_LABELS` 值。
  - 比對用「元素必須在允許的 `<li>` 內」的寫法，不是次數相等。
- 為了確認測試不是空轉，我做過一次變異測試：暫時讓選句函式永遠回 null，新檔有 33 個測試失敗；之後已還原。
- 判定狀態只涵蓋現有的 `usable`、`unusable`、`null`。`empty`、未知值由 F-2 補，`gap` 由 F-3 補。

**替代說明（任務要求）**
- `test_advice_wording_frontend` 不存在。
- 我改用兩個測試代替：
  - `componentWordingScan.test.ts` 的禁用詞掃描，含單獨出現的「即時」檢查（`findBareRealtimeClaims`），新常數已加入掃描清單，命中 0；
  - 後端 `tests/test_advice_wording.py`：47 passed。

## 驗證

在 `apps/stock-desk/frontend`：
- `npm ci`：成功。
- `npx tsc --noEmit`：無輸出，通過。
- `npx vitest run`：127 個檔、3576 個測試全部通過。
  - 比 base 的 126 個檔、3420 個測試，多 1 個檔、156 個測試。
- `npm run build`：成功。

其他：
- `python scripts/validate_agents.py`（repo 根目錄）：`validate_agents: OK（15 個 agents 全數通過）`。
- `uv run --frozen pytest tests/test_advice_wording.py -q -p no:cacheprovider`（backend）：47 passed，1 warning。

**C-1 numstat（相對 base `0ba3d601`）**
```
3    1   apps/stock-desk/frontend/app/lib/__tests__/componentWordingScan.test.ts
25   0   apps/stock-desk/frontend/app/lib/adviceWording.ts
16   1   apps/stock-desk/frontend/app/lib/operationSummary.ts
648  0   apps/stock-desk/frontend/app/position/[symbol]/__tests__/adviceXrefInsufficientW21.test.ts
17   3   apps/stock-desk/frontend/app/position/[symbol]/page.tsx
```
- 快照 diff：無。沒有任何快照受影響，也沒有用 `-u`，所以沒有快照 diff 要送風控。

## PR 說明草稿

**標題**：fix: 資料不足卡建議卡第一行改為 W-21 交叉引用句（RC-1019）

**內容**
1. 範圍：只動 `page.tsx`、`adviceWording.ts`、`operationSummary.ts` 與測試檔，C-1 的四個檔案零差異。
2. 字面：照 RC-1045 定稿，由常數 `ADVICE_CARD_XREF_INSUFFICIENT_DATA` 引用。單一來源以 `app/` 內逐檔掃描確認，非測試檔只有 `adviceWording.ts` 一處含此字面。
3. RC-1052 第 3 項（待 coordinator 補）：`6bd2b60c` 在 base `0ba3d601` 內，coordinator 已用 `git merge-base --is-ancestor` 確認；我沒有重複驗證。
4. RC-1052 第 6 項：禁用詞掃描（含單獨「即時」）命中 0；後端 `test_advice_wording.py` 47 passed。`test_advice_wording_frontend` 不存在，已用上述兩個測試代替。
5. RC-1052 第 8 項：
   - F-T7 fixture：既有 `adviceUnusableBarsF1.test.ts` 的整頁 fixture（`heldHold`、`candidateAdd` 等）都不是 `insufficient_data`。檔內只有一處（第 450 行）以單元方式在 `buildOperationSummary` 層測 `no_action`，不是整頁 fixture。
   - F-T13 fixture：沒有找到獨立既有的 F-T13 測試；我另建了同義的 8 組非資料不足 fixture，包含 `heldHold`、`heldReduce`、`heldTakeProfit`、`heldStopLoss`、`heldAdd`、`heldDowngradedHold`、`heldConcentrationOnly`、`candidateAdd`。這 8 組都不是資料不足卡，也不顯示 W-21，第一行逐字等於現行 `ADVICE_CARD_XREF_TO_SUMMARY`（C-4）。請風控留意：若 F-T13 在別處另有定義，需要對照。
   - `ADVICE_CARD_XREF_TO_SUMMARY` 全部使用處：
     - `page.tsx`：import 一處、註解一處、JSX 一處；
     - `AdviceCardView.tsx`：只有註解；
     - `sectionTaglines.ts`：定義；
     - 測試：`componentWordingScan.test.ts`、`riskRemediationWording.test.ts`，加上本 PR 新測試。
   - `LimitsCheckList` 違反列實際字面：`第 N 條・{名稱}`，狀態標籤「已違反」，下面一行是後端 `detail` 原文，再下一行「觀察值：…　上限：…」。
     - 沒有暗示任何動作被擋下。
     - 資料不足卡沒有 blocked 區塊和降級區塊，已用測試鎖住。
     - 違反那一列與同一筆 advice 換成非資料不足 action 後逐字相同，已用測試鎖住。
6. RC-1052 第 9 項：依 RC-1081 新文，兩項讀碼核對結果見上，全部通過。唯一例外是方向列內的規則層級標籤（RC-1080）。
7. RC-1052 第 10 項：方向區塊標題原文是「命中規則方向」，含「命中規則」。
8. 補 2.4 前提：(2) 的 `unusable` 部分與 (3) 已用測試鎖住，F-T16 新增 RC-1059 兩條斷言。
9. RC-1084（候選卡方向列用持有模式動作標籤）列管給 tech-architect，不擋本 PR。
10. C-6：`OperationSummaryPanel.tsx` 零差異，`no_action` 分支未動。
11. 驗證數字：tsc 通過；vitest 127 檔、3576 測試通過；build 成功；`validate_agents` 通過；後端 pytest 47 passed。
12. 待辦（不在本 PR）：qa-reviewer 審查、CI、qa-e2e 在 375／1280 實機（走 `e2e-fallback`）、風控一次性核對。

## 下一步

1. coordinator：把 PR 說明草稿轉給 qa-reviewer 和風控。F-T13 的對應關係建議風控一併確認。
2. qa-reviewer：審查時對照 RC-1082 三條斷言與 C-1 零差異。
3. 後續 PR（F-2、F-3）：補 `empty`、未知值、`gap` 三種判定狀態的 F-T16 斷言。
4. tech-architect：RC-1084 查證。

## 已知限制

- F-T16 只涵蓋現有三種判定狀態（`usable`、`unusable`、`null`）。
- `pickAdviceCardXrefInsufficientLayer` 的 `_verdict` 目前沒有被使用，因為 W-21 在所有判定狀態下都相同。它保留是為了 C-3 的簽名，以及日後讓 F-3 接上 W-19 時簽名不變。
