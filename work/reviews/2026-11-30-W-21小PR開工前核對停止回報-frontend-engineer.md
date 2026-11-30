# W-21 小 PR 開工前核對（RC-1052 第 9、10 項）停止回報

- 審查者：frontend-engineer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

**我停在 RC-1052 第 9 項的讀碼核對，沒有寫任何程式，也沒有 commit。** 這項核對的結果落在 RC-1053 的「動作標籤出現在資料不足卡的頁面上」，所以我照任務單停下來回報。

worktree `/home/user/AICompany/.claude/worktrees/w21-xref-insufficient` 的分支是 `fix/advice-xref-insufficient-w21`，HEAD 是 `0ba3d601`，工作樹乾淨，沒有任何改動。

## 各部門回報

### frontend-engineer：RC-1052 第 9、10 項核對結果

**第 10 項：成立，沒有問題。**
- `AdviceCardView.tsx:228` 的方向區塊標題原文是 `命中規則方向`，含「命中規則」。
- 路徑 B 的方向權重在 W-21 的揭露範圍內。

**第 9 項前半：`aggregated_action` 沒有被渲染，成立。**
- 我只在 `apps/stock-desk/frontend/app` 內 grep。
- 非測試檔的命中有三處：`DecisionCard.tsx:269/448/454`（註解與條件判斷）、`operationSummary.ts` 的註解和判斷、`ruleSelection.ts`、`quantityAbsenceWording.ts`（註解）。
- 沒有任何一處把它渲染成畫面文字。

**第 9 項後半：不成立，是 RC-1053 的情況。**
- `AdviceCardView.tsx:233-234` 在「命中規則方向」區塊渲染 `{ruleDirectionLabel(dw.direction)}：權重 … （命中動作：{dw.actions.map(actionRawLabel).join("、")}）`。
- `actionRawLabel`（`app/lib/format.ts:529-531`）直接查 `HELD_ACTION_LABELS`，而 `HELD_ACTION_LABELS` 在 `adviceWording.ts:47-54`。
- 路徑 B 的方向權重第一個是建設方向，其 `actions` 含 `add`。
- 所以路徑 B 的資料不足卡，展開的建議卡上會顯示「命中動作：加碼參考」這類 `HELD_ACTION_LABELS` 動作標籤。
- 這屬於「動作標籤出現在資料不足卡的頁面上」，也和 RC-1052 第 9 項「沒有 HELD_ACTION_LABELS 的動作標籤（insufficient_data 除外）」的要求不符。

我的判斷，供風控參考（我不代為裁定）：
- 這個標籤是「命中規則涵蓋的動作」，不是結論，也在 W-21 點名的「命中規則」範圍內。風控可能認為可接受。
- 但「沒有產生結論」的真實性，依 RC-1048 和 RC-1052 第 9 項，靠的就是「頁面上沒有動作標籤」。字面上這個前提不成立，我不能自己放行。
- 若要放行，需要風控明示：
  - 方向區塊的「命中動作：加碼參考」可以保留；
  - 或要求改動（改動會碰 `AdviceCardView.tsx`，而 C-1 規定它零差異，所以需要新的裁示）。

**第 9 項還有一點待確認：**
- 我沒有再往下驗證候選卡的正面結論句，因為上一項已經觸發停止條件。
- 另外 `DecisionCard.tsx` 在 `no_action` 的呈現，我也沒有逐行讀完。

## 驗證

- 沒有執行 `npm ci`、`tsc`、`vitest`、`build`、`validate_agents.py`、pytest，因為沒有寫程式。
- 讀過的檔案：任務單、RC-1045～RC-1055 重發版、ADR-0045 補充二（902～1067 行）、RC-1056～RC-1059 的相關行。
- 讀過的程式碼（只讀，限 `apps/stock-desk/frontend/app`）：
  - `position/[symbol]/AdviceCardView.tsx`：130～300 行；
  - `position/[symbol]/page.tsx`：380～430 行、535～640 行；
  - `lib/format.ts`：520～532 行；
  - `lib/adviceWording.ts`：45～62 行。
- 另外對 `ADVICE_CARD_XREF_TO_SUMMARY`、`aggregated_action`、`HELD_ACTION_LABELS`、`actionRawLabel` 做了 grep。
- 沒有讀 `.env*`，沒有碰 `backend/data`，沒有對 `apps/` 遞迴搜尋，沒有執行 `.bat`，沒有 git reset／rebase／amend／push。

## 下一步

1. **coordinator**：把上述第 9 項的發現轉給 risk-compliance-officer，請風控裁示下列其中一項：
   - (a) 方向區塊的「命中動作：加碼參考」視為命中規則的描述，可以保留，W-21 字面不變，並由風控把「動作標籤」的範圍在 RC-1052 第 9 項改寫清楚；
   - (b) 不接受，需要另案處理方向區塊的動作標籤（會碰 `AdviceCardView.tsx`，需要 C-1 的新裁示）；
   - (c) 因為前提不成立，需要重審 W-21 字面。
2. 風控回覆後，我再繼續實作。需要的話，我可以先把已讀懂的範圍整理好：
   - 常數與選句函式放在 `adviceWording.ts`；
   - `operationSummary.ts` 抽出判斷函式；
   - `page.tsx` 第 589 行改成呼叫選句函式；
   - F-T16 及 RC-1059 的兩條新斷言。
3. 在風控裁示前，我不動手。
