# F-1 建議面日線不可用處置實作交件

- 審查者：frontend-engineer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
F-1 已在 `/home/user/AICompany/.claude/worktrees/f1-advice-unusable`（分支 `fix/advice-unusable-bars`）完成，共 3 個 commit，沒有 push、merge、rebase、amend。測試、tsc、build 和 `validate_agents.py` 全綠。

動工前核對 (a)(b)(c)(d) 都沒有觸發停止條件。第一次回報的 worktree 基底問題，已照 coordinator 指示改在新 worktree 作業，舊的沒動。
- (a) `AdviceCardView.tsx:254-259` 那一行只有「規則共 N 條、可評估 N 條、命中 N 條、資料完整度 X%」，沒有規則版本或日期，整行換成 W-8。
- (b) cap 4 的固定 id 是 `per_trade_loss`（index 4，後端 `LIMIT_IDS`），我只用 id 辨識，不看字面或位置。找不到這個 id 時，整份清單下方掛 W-14b。「通過」的字面確實是「通過」。not_evaluable 已有既有字面「無法評估」（`format.ts` 的 `limitStatusLabel`），與定稿相同，我沿用，沒另立新常數。
- (c) 快照基準已在改動前單獨 commit（`b0c21032`）。
- (d) 沒有用過 `-u`，`__snapshots__` 沒有任何被修改的檔，usable 的 16 個快照在改動後全數不變。

兩個需要 coordinator 或風控知道的解讀：
- 「日線正常四種狀態」我解讀為四個 fixture 都在 usable 下：持有防禦型（reduce）、持有非防禦型（hold，medium，12/12/0/1.0）、持有 add、候選卡（add，12/11/1）。每個 fixture 各 4 張快照：決策卡、操作摘要、建議卡、整頁。
- F-T7 的另外 4 個 fixture（take_profit、stop_loss、降級 hold、只有 concentration_watch 的 hold）沒有改動前的基準快照。它們的 usable 輸出只能用斷言鎖：F-1 字面一個都不出現，既有字面都在。

## 各部門回報或發現
我在規格沒寫清楚的地方做了以下判斷，請 coordinator 與 risk-compliance-officer 確認：
1. **持有非防禦型（標題被換掉）時，`<details>` 內的「——{依據說明}」也不顯示。** 它是「依據」那句的後半，依據行被隱藏後會變成孤立的「——」。
2. **候選卡 unusable 時，`<details>` 內的 `CANDIDATE_NOT_SUPPORTIVE_TEXT_LEGACY`（「本次規則評估未支持進場」）和 `quantityBasisNote` 也不顯示。** 前者是從壞日線得出的結論；後者是在說明已不顯示的數量區間。
3. **cap 4 在 unusable 時，該列的 `detail` 說明句和「觀察值／上限」行也不顯示。** 這兩項是同一批日線算的，留著會和「無法評估」矛盾。
4. **cap 4 一律改成「無法評估」，包含後端回「已違反」時。** 這是照任務字面做的。違規句仍由 `LimitNoticeBlock` 顯示。若風控要求「已違反」不被蓋掉，要另外裁示。
5. `LimitNoticeBlock` 的 `actionNotice`（hold 加上有違規時的「上限不改變動作」那句，會帶出「續抱參考」字樣）不在規格範圍，我沒動。它屬於必顯元素。
6. **候選卡的決策卡第二行維持現行句子。** W-11 只用在持有非防禦型。
7. 判定入口：`page.tsx` 新增 `barsUnusable = dailyBarsUsability?.status === "unusable"`。決策卡內部維持 RC-801 原有的觸發條件（bars 非空且 kind 不是 no_price），page 上兩者等價。

既有測試因 F-1 有意改變而調整，共 2 個檔案（不是 `.snap`）：
- `decisionCardUnusableBars.test.ts`：原本的 HELD fixture 是 add 且沒有 `direction_weights`，在新規則下會被判成非防禦型。改成防禦型 reduce 讓原斷言維持意義，並把「股數格仍顯示 500」改成斷言顯示 W-5a。
- `componentWordingScan.test.ts`：三處對 `page.tsx` 的原始碼釘子改成帶新 prop 的寫法：`<OperationSummaryPanel advice={advice} barsUnusable={barsUnusable} />`（兩處）、`buildSummaryFooterItems(advice.data, barsUnusable)`、`AdviceCardView` 那段 regex。`homeReflow` 的 `riskGaugeChipClass(limit.status)` 釘子和 `{model.attributedHeadline}` 釘子，我用保留字串的寫法讓它們不用改。

## 驗證
在 `apps/stock-desk/frontend` 執行的真實結果：
- `npm ci`：成功（有 npm audit 提示，沒處理）。
- `npx tsc --noEmit`：零錯誤，無輸出。
- `npx vitest run`：**125 檔、3351 項全過**，無 failed、無 obsolete snapshot。基準是 123 檔、3257 項；新增 2 檔（快照測試、F-1 測試），新增 94 項。
- `npm run build`：成功，8 個頁面，`/position/[symbol]` 正常產出。
- repo 根目錄 `python3 scripts/validate_agents.py`：`validate_agents: OK（15 個 agents 全數通過）`。

測試覆蓋：
- F-T7：8 個 fixture（持有 hold、reduce、take_profit、stop_loss、add、降級 hold、只有 concentration_watch 的 hold、候選 add）。每格斷言五個必顯元素仍在，以及該分支的替換與保留字面。另外涵蓋整頁、W-12b、cap 4（依 id 辨識、改名和換位置仍辨識得到、辨識不出時 W-14b）、direction 讀不到時 fail-closed。
- F-T10：`ruleDirection` 與 `DEFENSIVE_ACTIONS`（我把它改成 export）在 add、hold、reduce、take_profit、stop_loss 五種動作上結果相同。
- 16 項定稿字面（W-14 狀態算一項）逐字釘住，並檢查：
  - 原因子句和標籤與既有常數逐字相等；
  - 標點規則；
  - `FRONTEND_FORBIDDEN_TERMS`、RC-933 點名的禁用詞、裸「即時」、RC 編號與日期。
- **沒有新增需要放進 `SCANNED_FILES` 的新檔。** 新增的字面都放在已被掃描的 `oneLinerWording.ts`、`decisionCardWording.ts`，以及 `adviceWording.ts`。`adviceWording.ts` 本身因註解會引用禁用詞，一直不在原始碼掃描清單內，所以我改用掃描渲染後的字面值來涵蓋。

零差異檢查：`api.ts`、`queries.ts`、`types.ts`、`ruleDirection.ts`、`indicatorBands.ts`、`apps/stock-desk/backend/`、`shared/`、任何 `.py` 都沒有變動。`HELD_ACTION_LABELS` 和 `adviceWording.ts` 既有字面沒動，只新增常數。

`git diff --numstat c8129518..HEAD`（新增行、刪除行、檔案，路徑前綴 `apps/stock-desk/frontend/app/`）：
```
158	4	lib/__tests__/componentWordingScan.test.ts
25	3	lib/__tests__/decisionCardUnusableBars.test.ts
53	0	lib/adviceWording.ts
15	0	lib/decisionCardWording.ts
7	0	lib/oneLinerWording.ts
41	3	lib/operationSummary.ts
28	7	position/[symbol]/AdviceCardView.tsx
44	13	position/[symbol]/DecisionCard.tsx
44	8	position/[symbol]/LimitsCheckList.tsx
76	20	position/[symbol]/OperationSummaryPanel.tsx
33	0	position/[symbol]/__tests__/__snapshots__/decisionCardSnapshot.test.ts.snap
477	0	position/[symbol]/__tests__/adviceUnusableBarsF1.test.ts
76	0	position/[symbol]/__tests__/decisionCardSnapshot.test.ts
300	0	position/[symbol]/__tests__/unusableBarsFixtures.ts
8	3	position/[symbol]/page.tsx
```

逐檔改了什麼：
- `lib/adviceWording.ts`：新增 W-4、W-5b、W-6a/b、W-8、W-10、W-12a/b、W-13、W-14a/b、W-15 共 12 個常數。W-4 由 `INSUFFICIENT_DATA_NO_EVALUATION` 組成。
- `lib/oneLinerWording.ts`：新增 W-7。
- `lib/decisionCardWording.ts`：新增 W-5a、W-11，都由既有的原因與標籤常數組成。
- `lib/operationSummary.ts`：`DEFENSIVE_ACTIONS` 改為 export；新增 `isCardActionDefensive`、`resolveUnusableBarsBranch`（三種分支）；`buildSummaryFooterItems` 多一個選用參數，候選卡的覆蓋度句換成 W-15。
- `OperationSummaryPanel.tsx`：新增選用 prop `barsUnusable`，處理標題與來源 chip 替換、W-6a/b、依據行、W-10、W-5b。
- `DecisionCard.tsx`：`MainSlot` 依分支換標題、W-10、隱藏來源 chip；股數格換成 W-5a；`restoresComplianceWarning` 不顯示；第二行換成 W-11；失效條件行與揭露句在標題被換掉時不顯示。
- `LimitsCheckList.tsx`：新增 `barsUnusable`；cap 4 狀態改成「無法評估」並加 W-14a；辨識不出時整份清單下方加 W-14b。
- `AdviceCardView.tsx`：新增 `barsUnusable`；最上方加 W-13（不在 `<details>` 內）；標題換成 W-12a；0 條時換成 W-12b；評估那行換成 W-8；把旗標傳給 `LimitsCheckList`。
- `page.tsx`：算出 `barsUnusable` 並傳給 `OperationSummaryPanel`、`AdviceCardView`、`buildSummaryFooterItems`；summary 的命中數換成 W-7。
- `__tests__/`：快照基準（`decisionCardSnapshot.test.ts` 及其 `.snap`）、共用 fixture、F-T7 與 F-T10；還有上述兩個既有測試檔的調整。

## 下一步
1. coordinator：送 qa-reviewer 審查（含 Codex 第二意見）。審查時請特別看「各部門回報」的第 1 到 4 項判斷。
2. risk-compliance-officer：確認第 1 到 4 項。尤其是第 4 項，若 cap 4 後端回「已違反」時不該被改成「無法評估」，需要另外裁示，我這版是照任務字面做的。
3. qa-e2e：在 375px 與 1280px 實機驗收 W-4、W-5a 換行後的可讀性，以及 cap 4 列的呈現。這次沒有跑實機，也沒啟動 dev server。
4. F-2、F-3 沿用 `unusableBarsFixtures.ts` 與 F-T7 的矩陣，F-2 進來時需重跑 F-T7。
