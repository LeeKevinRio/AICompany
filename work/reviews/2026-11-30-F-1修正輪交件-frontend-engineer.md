# F-1 修正輪交件（cf6a032a）

- 審查者：frontend-engineer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
修正輪已完成，新增 commit `cf6a032a`（分支 `fix/advice-unusable-bars`，接在 `dc42a549` 後）。沒有 push、merge、rebase、amend。RC-946 至 RC-951、W-14c、qa medium/low 和 RC-960 至 RC-962 全部做完。只有兩件事要請 coordinator 注意：
1. qa medium (1) 要我跑的 `test_advice_wording_frontend`，我查不到這支測試，所以沒跑（詳見各部門回報）。
2. 我把所有修改併成一個 commit，沒有拆開。

## 各部門回報
- **RC-946**：補測試。`held_defensive` 時依據句與「——」後半都顯示；`held_replaced` 與 `candidate` 時都隱藏。
- **RC-947**：候選卡 `<details>` 的 W-5b 原本就有，沒改程式，只補測試：W-5b 恰一次，「本次規則評估未支持進場」與 `quantityBasisNote` 不出現。
- **RC-948**：cap 4 列的項目名稱照常顯示，只隱藏該列的 detail 與觀察值行，其他列不變。
- **RC-949**：
  - cap 4 後端為 violated 時，狀態欄保留「已違反」的字面與樣式，列內緊接著掛 W-14c，不掛 W-14a。
  - 其他狀態維持「無法評估」加 W-14a；辨識不出 cap 4 時只掛 W-14b。
  - W-14c 與 W-14a 互斥，樣式與 W-14a 相同，不在 `<details>` 內。
  - 常數 `VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE` 放在 `adviceWording.ts`，字面逐字照抄。
  - 我在 `componentWordingScan.test.ts` 把它加進逐字釘住（現在共 17 項，含 W-14c），並檢查：與 W-13 共用同一段子句、不含「無法評估」與「僅供追溯」、禁用詞零命中。
  - 備2' 沒有實作。
- **RC-950**：
  - `held_replaced` 與 `candidate` 時，決策卡隱藏 `actionNotice` 與 `blockedNotices`；`violationLines`、`violationTitle`、`notEvaluableNotice` 照常顯示。
  - 測試涵蓋：hold 加違規加 unusable，整張卡沒有「續抱參考」；usable 時 `actionNotice` 照舊顯示。
  - **`blockedNotices` 核對結果（需回報給風控）**：字面來自 `backend/app/advice/engine.py:396-399`，格式是 `加碼建議被第 {index} 條上限（{名稱}）擋下。`，有引用「加碼」。所以我照 `actionNotice` 的方式處理，`held_replaced` 時隱藏。
  - `held_defensive` 與 usable 時照舊顯示。候選卡本來就沒有 `blockedNotices`。
- **RC-951**：候選卡 unusable 時，決策卡第二行改用 W-11，並斷言沒有現行第二行。因此 `decisionCardUnusableBars.test.ts` 裡「candidate, unusable」那則原本斷言現行第二行的測試，已改成斷言 W-11（調整檔：`decisionCardUnusableBars.test.ts`、`adviceUnusableBarsF1.test.ts`）。
- **qa medium**：
  - (1) 後端 `test_advice_wording_frontend` **找不到**。後端 `tests/` 沒有這個檔名，前端也沒有。`adviceWording.ts` 檔頭提到的 `test_advice_wording_frontend.test.ts` 實際不存在，是過期註解。最接近的是前端 vitest 的 `adviceWording.test.ts` 與 `componentWordingScan.test.ts`，都在全套測試內通過；後端 `test_advice_wording.py` 沒跑，因為你限定只能跑那一支。要不要改跑 `test_advice_wording.py` 請你決定。
  - (2) W-13 已改成 `text-sm`，字面不變。
  - (3) W-4 加上防溢出：`max-w-full break-words [overflow-wrap:anywhere]`。決策卡只在標題被換掉時才加這些 class，所以 usable 的 HTML 逐字不變。操作摘要是獨立的一個分支，原本的 span 沒動。
- **qa low**：`VOLATILITY_CAP_ID` 註解已保留後端出處（`apps/stock-desk/backend/app/advice/limits.py`，`LIMIT_IDS` 第 4 項，`PRICE_INPUT_LIMIT_IDS` 只有它）。
- **RC-960 至 RC-962**：
  - `lib/limitNotices.ts` 新增第三個參數 `barsUnusable`，預設 false。unusable 且 `id === "per_trade_loss"` 時，`describe()` 把 observed 與 threshold 當 null，走原本已核可的無數字分支。
  - `VOLATILITY_CAP_ID` 搬到 `limitNotices.ts` 當唯一來源，`LimitsCheckList.tsx` 改為 import 並 re-export，清單列與決策卡用同一個條件。
  - 註解已寫入風控指定的失效條件字句。
  - `riskRemediationWording.ts` 零 diff。決策卡的違規句不加 W-14c 或任何附註。
  - RC-962 的 10 項中，第 1 至 8 項寫成測試；第 9 項由快照結果支持；第 10 項由 git diff 確認。
  - 第 8 項（清單列與決策卡一致）我測了兩種情境：cap 4 存在、cap 4 被拿掉（W-14b）。兩處判斷一致，沒有分歧需要回報。
  - 一個實作細節：決策卡傳入 `buildLimitNotices` 的旗標是 RC-801 原有的 `showUnusableBarsNotice`（bars 非空且 kind 不是 no_price）。在 page 上它與 `barsUnusable` 等價；只在單獨渲染決策卡且 bars 為 null 時，兩者會不同，那時整張決策卡本來就維持不變。

## 驗證
在 `apps/stock-desk/frontend` 與 repo 根目錄跑的結果：
- `npx tsc --noEmit`：零錯誤。
- `npx vitest run`：**125 檔、3370 項全過**，無 failed、無 obsolete。比上一輪多 19 項測試，檔數不變。
- `npm run build`：`Compiled successfully`，沒有錯誤。
- `python3 scripts/validate_agents.py`：`validate_agents: OK（15 個 agents 全數通過）`。
- `npm ci`：這輪沒有改依賴，沒有重跑；上一輪已跑過。
- **快照**：`git diff --stat b0c21032..HEAD -- '*__snapshots__*'` 輸出為空，就是基準 commit 之後快照 0 變更，16 張 usable 快照逐字不變，沒有用 `-u`。這輪也沒有新增 unusable 快照，所以沒有需要逐一說明的 unusable 快照變更。
- 零差異檔：`riskRemediationWording.ts` 在 `git diff --numstat` 沒有出現，`api.ts`、`queries.ts`、`types.ts`、`ruleDirection.ts`、`indicatorBands.ts`、backend、shared、`.py` 都沒有動。

`git diff --numstat dc42a549..HEAD`（路徑前綴 `apps/stock-desk/frontend/app/`）：
```
10	3	lib/__tests__/componentWordingScan.test.ts
4	2	lib/__tests__/decisionCardUnusableBars.test.ts
9	0	lib/adviceWording.ts
19	4	lib/limitNotices.ts
1	1	position/[symbol]/AdviceCardView.tsx
19	4	position/[symbol]/DecisionCard.tsx
15	11	position/[symbol]/LimitsCheckList.tsx
1	1	position/[symbol]/OperationSummaryPanel.tsx
267	3	position/[symbol]/__tests__/adviceUnusableBarsF1.test.ts
```
`git diff --numstat c8129518..HEAD`：
```
165	4	lib/__tests__/componentWordingScan.test.ts
29	5	lib/__tests__/decisionCardUnusableBars.test.ts
62	0	lib/adviceWording.ts
15	0	lib/decisionCardWording.ts
19	4	lib/limitNotices.ts
7	0	lib/oneLinerWording.ts
41	3	lib/operationSummary.ts
28	7	position/[symbol]/AdviceCardView.tsx
62	16	position/[symbol]/DecisionCard.tsx
48	8	position/[symbol]/LimitsCheckList.tsx
76	20	position/[symbol]/OperationSummaryPanel.tsx
33	0	position/[symbol]/__tests__/__snapshots__/decisionCardSnapshot.test.ts.snap
741	0	position/[symbol]/__tests__/adviceUnusableBarsF1.test.ts
76	0	position/[symbol]/__tests__/decisionCardSnapshot.test.ts
300	0	position/[symbol]/__tests__/unusableBarsFixtures.ts
8	3	position/[symbol]/page.tsx
```

## 下一步
1. coordinator：決定 `test_advice_wording_frontend` 找不到該怎麼處理，要不要改跑後端 `test_advice_wording.py`。
2. coordinator：把 `blockedNotices` 的核對結果轉給風控。
3. qa-reviewer：對照 RC-946 至 RC-962、RC-957 重新審這個 commit。
4. qa-e2e：在 375px 與 1280px 驗收。
   - 看 W-4 標題的換行，以及 cap 4「已違反」加 W-14c 那一列有沒有跟列分離（RC-956）。若分離，換用備2'，只要直接替換該常數值並同步更新釘住的測試。
   - 看候選卡的第二行是否為 W-11。

worktree：`/home/user/AICompany/.claude/worktrees/f1-advice-unusable`
