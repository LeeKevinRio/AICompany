# F-1 建議面日線不可用處置審查

- 審查者：qa-reviewer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
審查 F-1（分支 `fix/advice-unusable-bars`，c8129518..dc42a549，3 個 commit，15 個檔案）的結論是 **PASS，`BLOCKING_ISSUES=false`**。

- 未發現 high 或 critical 問題。
- 有 3 項 medium 和 3 項 low，都不擋件。
- **Codex 第二意見：目前無法使用，依 CEO 決策 #58 採單家審查。** 這輪沒有跨廠商交叉。
- 我只能讀 diff，沒有跑 vitest、tsc 或 build。交件寫的「125 檔、3351 項全過」我沒有獨立重現，請另行確認。

## 各部門回報

### 逐項核對（任務重點 1～9）
1. **16 項定稿字面逐字相符。**
   - 我把 `adviceWording.ts`、`decisionCardWording.ts`、`oneLinerWording.ts` 的 15 個新常數和風控定稿表逐字對過，W-14 狀態沿用 `limitStatusLabel("not_evaluable")`，等於「無法評估」。字、全形冒號、括號、句號都相符，沒有增減。
   - 標點規則（標題、格值、summary、區塊標題不加句號，完整句加句號）也符合定稿。
   - `componentWordingScan.test.ts` 新增的 `PINNED` 陣列用 `toHaveLength(16)` 加逐字 `toBe` 釘住。
2. **常數引用符合 RC-934。**
   - W-5a、W-11 在 `decisionCardWording.ts` 內用既有常數組成。W-4 用 `INSUFFICIENT_DATA_NO_EVALUATION` 組成，原因子句因 import 方向不能引用，改用字面。
   - 原因子句、股數標籤、W-4 前半，都有測試斷言與既有常數逐字相等（`F1_CAUSE`、`F1_QUANTITY_LABEL`、`F1_INSUFFICIENT_DATA_NO_EVALUATION`）。這符合 RC-934 第 1 點的「改用字面但要有測試」。
3. **方向判斷符合 5.2。**
   - `isCardActionDefensive` 只呼叫 `ruleDirection(card, card.action)`，也就是只讀卡片的 `direction_weights`。
   - 讀不到時回 null，不等於 `"defensive"`，所以是 fail-closed，歸入 `held_replaced`。測試也涵蓋 `direction_weights: []` 的情況。
   - `ruleDirection.ts` 本身沒改。
4. **五個必顯元素每個分支都在。**
   - 五個元素是 `UnvalidatedNotice`、`OPERATION_REFERENCE_DISCLAIMER`、`StaleDataAlert`、`LimitNoticeBlock` 違規句、`SettingsFallbackNoticeLine`。我在 diff 中沒看到任何移除。
   - F-T7 對 8 個 fixture 逐格斷言這些元素（K-13）。
5. **usable 時與現況逐字相同。**
   - 所有新 prop 預設為 `false`，並用 `unusableBranch === null` 把舊路徑包住。
   - 第 3 條 git 指令（b0c21032..dc42a549，限 `__snapshots__`）**輸出為空**，即基準 commit 之後快照 0 變更。該檔在基底之上是新增 33 行，與「基準先 commit」一致。
   - 提醒：快照測試呼叫 `AdviceCardView` 與 `SummaryBody` 時沒有傳 `barsUnusable`，所以它鎖的是預設路徑。
6. **零差異清單。**
   - numstat 的 15 個檔案中，`api.ts`、`queries.ts`、`types.ts`、`ruleDirection.ts`、`indicatorBands.ts`、backend、shared、`.py` 都沒有出現。
   - `adviceWording.ts` 是 53 行純新增、0 刪除，`HELD_ACTION_LABELS` 和既有字面沒動。
7. **cap 4 辨識。**
   - 只用 `limit.id === "per_trade_loss"`，我在後端 `limits.py` 核對，這個 id 存在，且 `PRICE_INPUT_LIMIT_IDS` 只有它。
   - 找不到時，清單下方掛 W-14b。測試涵蓋改名、反轉排序、移除、換 id 四種情況。
8. **兩個既有測試檔的調整正當，沒有削弱保護。**
   - `decisionCardUnusableBars.test.ts`：
     - 原 HELD fixture 是 add 且沒有 `direction_weights`，在新規則下會被判成 `held_replaced`，原本針對防禦型第二行的斷言會失去意義。
     - 改成 reduce 加 defensive 權重，讓 RC-801 的兩行斷言維持原意。「500 股」改為斷言顯示 W-5a 且不含 500，直接對應 5.1 的「數量區間一律不顯示」。
     - 非防禦型的 W-11 路徑由 F-1 新測試補上，所以沒有覆蓋缺口。
   - `componentWordingScan.test.ts`：
     - 原始碼釘子的調整只是帶上 `barsUnusable` 這個新 prop（`<OperationSummaryPanel … barsUnusable=…>`、`buildSummaryFooterItems(advice.data, barsUnusable)`、`AdviceCardView` 的 regex）。
     - 釘子仍在檢查元件存在、順序、接線，沒有放寬。
     - 另外新增了 158 行逐字釘與禁用詞掃描。
9. **7 項判斷，程式面沒有問題。**
   - 第 1、2、3 項實作與交件描述一致，且有測試。
   - 第 4 項（cap 4 一律改「無法評估」，連後端回已違反也蓋掉）：行為取捨留給風控，實作與規格 5.1 字面一致。
   - 第 7 項我確認 page 與決策卡兩者等價：`evaluateDailyBarsUsability` 對空陣列回 usable，所以 page 的 `unusable` 必然代表 bars 非空。
   - 補一點：第 4 項裁示若放行，W-14a 和同卡 `LimitNoticeBlock` 的違規句會並存，語意上不矛盾。

### 問題分級

**medium**
- [可維護性][medium] `adviceWording.ts` 的新字面不在原始碼掃描清單內，交件改以「掃描渲染後的字面值」補強。RC-934 第 2 點說這些字面也會被後端 `test_advice_wording_frontend` 掃到，但交件的驗證段沒有列出跑過這項。
  - 建議：合併前跑一次這項測試並回報結果。
- [Edge case][medium] W-13 放在建議卡本體最上方，使用 `text-xs text-neutral-300`。
  - 此卡本體的規則名稱等內文是 `text-sm`。依 ui-delivery-checklist 第 0 節，揭露類文字的字級不得低於所在區塊內文。
  - W-6a、W-6b 在定稿表中明訂為「小字」，屬已裁決，所以不計。W-13 沒有此明訂。
  - 建議：請風控確認 W-13 的字級；若要比照內文就改為 `text-sm`。
- [Edge case][medium] W-4 是 `text-2xl font-bold` 的標題，字面約 20 個全形字，在 375px 會折行。
  - `inline-block` 在 flex-wrap 內通常能自行換行，但我沒有實機驗證，交件也註明沒跑 dev server。
  - 建議：這是 qa-e2e 在 375px 的必驗項，必要時補 `overflow-wrap:anywhere`（checklist 3.4）。

**low**
- [可維護性][low] `LimitsCheckList.tsx` 的 `VOLATILITY_CAP_ID` 常數定義在元件檔，與後端 `LIMIT_IDS` 靠人工同步。建議在常數註解保留後端出處（目前已有），並考慮之後放進共用 lib。
- [可維護性][low] `DEFENSIVE_ACTIONS` 改成 export 只為 F-T10 測試使用，無害但請確認不被當成正式的前端方向表使用。
- [Edge case][low] `ruleDirection` 採「第一個列出該動作的方向」。若後端把同一動作同時列在兩個方向，結果取決於陣列順序。因 fail-closed 方向偏謹慎，且不在 F-1 範圍，僅記錄。

### UI 清單（ui-delivery-checklist）
- 第 5 節：沒有捏造數據，沒有假資料。所有新字面都是「不顯示」型句式，沒有新數字。
- 第 6 節：新增元素只用既有 Tailwind class，沒有 inline 色值。
- 第 1 節：新增文字色是 `neutral-300` 和 `neutral-400`，與同區塊既有文字相同，沒有新增對比風險。
- 第 2、3、4 節：沒有新增互動元素、動效或 grid。
- 第 3.4 節：長標題折行見上方 medium。

### 唯讀權限判準常數
未觸及。
- 第一道：numstat 的 15 個檔案全在 `apps/stock-desk/frontend/` 底下，沒有 `scripts/validate_agents.py`。
- 第二道：我不能對 diff 下 pipe，改對已存下來的完整 diff 輸出搜尋 `READONLY_AGENTS|READONLY_ALLOWED_BASH`，結果 0 筆。
- 因此：沒有 agent 名單異動、常數值未變、沒有 shadow 定義，也沒有對應 ADR 的需求。

## 驗證
- 我只執行了你列出的三條 git 指令，沒有加 pipe、沒有改參數：
  - numstat：15 個檔案，與交件逐檔對得上，沒有交件之外的檔案。
  - 完整 diff（297KB）：我讀了所有非測試檔、兩個既有測試檔的調整、新增的 F-1 測試與快照測試。只有 `unusableBarsFixtures.ts`（300 行）我沒有逐行讀。
  - 第 3 條：輸出為空。
- 另用 Read 讀了 `ruleDirection.ts`、`DecisionCard.tsx`、`AdviceCardView.tsx`、`page.tsx` 的相關段落，以及規格與定稿文件。用 Grep 對單一檔案查了後端 `limits.py` 的 id。
- 沒有讀 `.env*`，沒有碰 `backend/data/`，沒有遞迴搜尋 `apps/`，沒有寫入任何檔案。
- 未驗證的事項：測試與 build 實際結果、`test_advice_wording_frontend`、實機畫面。

## 下一步
1. **coordinator**：把本審查結論轉給風控，一併請他們裁示 cap 4 的「已違反」被蓋掉那項（交件第 4 項）。另請確認 W-13 的字級（上方第二個 medium）。
2. **frontend-engineer**：合併前跑一次 `test_advice_wording_frontend`，並回報結果。
3. **qa-e2e**：PASS 且涉及 UI，轉實機驗收。375px 與 1280px 都要看 W-4、W-5a 換行後的可讀性，以及 cap 4 列的呈現。
4. F-2 進來時需重跑 F-T7 矩陣。

審查範圍檔案（worktree 內，皆為相對 `/home/user/AICompany/.claude/worktrees/f1-advice-unusable/apps/stock-desk/frontend/app/` 的路徑）：
- `lib/adviceWording.ts`、`lib/decisionCardWording.ts`、`lib/oneLinerWording.ts`、`lib/operationSummary.ts`
- `position/[symbol]/DecisionCard.tsx`、`OperationSummaryPanel.tsx`、`AdviceCardView.tsx`、`LimitsCheckList.tsx`、`page.tsx`
- `lib/__tests__/componentWordingScan.test.ts`、`lib/__tests__/decisionCardUnusableBars.test.ts`
- `position/[symbol]/__tests__/adviceUnusableBarsF1.test.ts`、`decisionCardSnapshot.test.ts`、`unusableBarsFixtures.ts`、`__snapshots__/decisionCardSnapshot.test.ts.snap`

## Verdict
PASS
BLOCKING_ISSUES=false
