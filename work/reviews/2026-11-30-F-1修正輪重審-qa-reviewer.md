# F-1 修正輪重審（cf6a032a）

- 審查者：qa-reviewer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
F-1 修正輪（cf6a032a）審查結論：**PASS，`BLOCKING_ISSUES=false`**。

- RC-946～951、W-14c（RC-953～957）、RC-958、RC-960～962 都已落實，並有測試。
- 兩個零差異檢查都過：usable 快照 0 變更，`riskRemediationWording.ts` 零 diff。
- 有 2 項 medium 和 2 項 low，都不擋件。
- **Codex 不可用，依 CEO #58 採單家審查，沒有跨廠商交叉。**
- 我沒有跑 vitest、tsc 或 build。交件寫的「125 檔、3370 項通過」是我沒重現的自述，請 coordinator 另行確認。

## 各部門回報（逐項核對）

**1. RC-946～951**

| 項目 | 結果 | 依據 |
|---|---|---|
| RC-946 依據句後半 | 落實 | 後半「——說明」由 `!headlineReplaced` 把關；測試斷言 `held_defensive` 保留、`held_replaced` 和 candidate 都沒有。 |
| RC-947 候選卡 `<details>` | 落實 | 兩句在 `unusableBranch === null` 才顯示；W-5b 在 `unusableBranch !== null` 時顯示一次。測試斷言 `count(sum, W-5b)` 為 1，且沒有「本次規則評估未支持進場」和 `CANDIDATE_QUANTITY_BASIS_NOTE`。 |
| RC-948 cap 4 列 | 落實 | 名稱保留；`detail` 和「觀察值」隱藏；只認 id `per_trade_loss`。 |
| RC-949 已違反 | 落實 | 見第 2 點。 |
| RC-950 `actionNotice` | 落實 | `held_replaced` 和 candidate 時，`actionNotice` 為 null；整卡沒有「續抱參考」；`violationLines` 和 `notEvaluableNotice` 照常；usable 時照舊。 |
| RC-951 第二行 | 落實 | `held_replaced` 和 candidate 用 W-11；`held_defensive` 用原第二行。候選卡測試斷言有 W-11 且沒有原第二行，F-T7 矩陣同步修正。 |

**2. W-14c 與 RC-949 / 953～957**

- 字面逐字等於「這項違規是依本頁判定為不可用的日線資料得出的，可能受到影響，但不代表沒有違反。」，並已加入 PINNED（現為 17 項）。
- PINNED 同時跑禁用詞掃描（`componentWordingScan.test.ts` 第 3221 行）和句尾「。」斷言。
- 結構：W-14c 與 W-14a 在同一個 `<p class="mt-1 text-neutral-400">` 內二選一，所以互斥、樣式相同。它在 `<li>` 內，在狀態欄之後，不在 `<details>`。
- 狀態欄：`cap4Violated` 時不套 `not_evaluable`，保留「已違反」和 `riskGaugeChipClass("violated")`。測試用 `limitStatusLabel("violated")` 比對，沒有手打字面。
- cap 4 辨識不出時，只有 W-14b，W-14a 和 W-14c 都不出現；其他列的「已違反」不受影響。
- RC-957 防漂移：測試斷言 W-14c 與 W-13 共用「是依本頁判定為不可用的日線資料得出的，可能受到影響」，且不含「無法評估」和「僅供追溯」。
- RC-949 第 5 點的四項斷言（已違反、有 W-14c、沒有 W-14a、決策卡違規句存在）都有測試。
- `test_advice_wording_frontend` 不存在，已記錄；由 coordinator 合併時改跑後端 `test_advice_wording.py`。

**3. RC-960～962**

- `riskRemediationWording.ts` 零 diff（指令 5 輸出為空）。
- 只用 id 辨識：`VOLATILITY_CAP_ID` 統一在 `limitNotices.ts`。`describe()` 在隱藏時讓 `complete=false`，交給既有的無數字分支。RC-960 要求的註解已逐字寫入。
- `LimitsCheckList.tsx` 改為從 `limitNotices.ts` import，並 re-export，舊的 import 路徑不會斷。
- RC-962 第 1～7 項：測試齊全、斷言正確。
  - 第 1 項斷言違規句逐字等於 `已違反第 4 條上限：單筆最大可承受虧損`，不含百分比。
  - 第 5 項涵蓋 index 改成 9 仍隱藏，以及 `kelly_fraction` 在 index 4 時數字保留。
  - 第 7 項涵蓋 DOM 和 `buildLimitNotices` 輸出都不含 W-14c。
  - 第 8 項見下方 medium M-1。
- 第 9、10 項：usable 快照 0 變更，`riskRemediationWording.ts` 零 diff，都已達成。
- 條件來源：清單列用 page 的 `barsUnusable`，決策卡傳 `showUnusableBarsNotice`。兩者都來自 `evaluateDailyBarsUsability`，不是兩套定義。
  - 差異只有決策卡額外要求 bars 非空、且 `kind !== "no_price"`。
  - 空陣列時 verdict 本來就是 usable，所以前者是等價。
  - `no_price` 沒有 `LimitNoticeBlock`，所以後者沒有可觀察的差異。
  - 我判斷**不違反**「同一條件來源」，只記為 low（L-1）。

**4. RC-958**
- cap 4 違規句在 unusable 時不帶數字，只剩「已違反第 N 條上限：單筆最大可承受虧損」，多條時為「第 N 條・名稱」。
- 這是 RC-960 的落實，無需另行回報風控。

**5. `blockedNotices`**
- 隱藏條件是 `held_replaced || candidate`；`held_defensive` 和 usable 不變。
- 測試覆蓋三種：`held_replaced`（隱藏）、usable（顯示）、`held_defensive`（顯示）。
- 字面確實引用「加碼」，隱藏符合 RC-950 對 `actionNotice` 的處理精神。
- `hasAny` 重算為 `violationLines.length > 0 || notEvaluableNotice !== null`。這假設 `hasAny` 原本只由這四項組成，我沒有讀 `LimitNotices` 型別定義逐一核對。

**6. usable 快照**：指令 4 輸出為空，0 變更。

**7. 上一輪 medium 的處理**
- W-13 字級：已改為 `text-sm`，並有測試。
- W-4 折行：已加 `max-w-full break-words [overflow-wrap:anywhere]`，只在標題被替換時加；kept 標題的 markup 不變。
- `OperationSummaryPanel.tsx` 的 W-4 用同一組 class。
- 375 寬度實際換行仍須 qa-e2e 驗收。
- `VOLATILITY_CAP_ID` 已集中，且註解保留後端出處。
- 後端 wording 測試見上方第 2 點。

### 問題分級

**medium**
- **M-1** [可維護性][medium] RC-962 第 8 項的測試偏弱，位置在 `adviceUnusableBarsF1.test.ts`。
  - 「cap 4 absent」情境把 `per_trade_loss` 從 `limits_check` 濾掉，所以清單和決策卡兩邊都沒有 cap 4，兩個斷言必然為 false。
  - 測試也只驗「不顯示」那一側，沒驗 usable 時兩邊都顯示的對稱面。它沒有真正證明「若且唯若」。
  - 第 1、2、5 項已從 builder 層和清單層分別證明行為，所以不構成缺口。
  - 建議：補一條 usable 的對照，兩邊都斷言有 31%。
- **M-2** [Edge case][medium] 隱藏 `blockedNotices` 沒有 candidate 分支的測試。
  - 實務上候選卡沒有 blocked 內容，所以不影響行為。
  - 建議：補一條 candidate 加 `blocked_notices` 的斷言。

**low**
- **L-1** [可維護性][low] 清單列和決策卡各自推導 unusable（`barsUnusable` 與 `showUnusableBarsNotice`），目前等價，但日後 F-3 加 `gap` 時兩處要同步。建議在 F-3 的任務單中列為檢查項。
- **L-2** [可維護性][low] `hasAny` 的手工重算與 `limitNotices.ts` 內部定義重複。若 `LimitNotices` 日後新增欄位，這裡要同步。建議之後把「隱藏動作引用」抽成 `limitNotices.ts` 的選項。

### UI 清單
- 第 1 節對比：沒有新色，W-14c 沿用 `text-neutral-400`，與 W-14a 相同。
- 第 3.4 節：W-4 已補 `overflow-wrap:anywhere`。
- 第 5 節：沒有新數字，並且在 unusable 時移除了 cap 4 的數字。
- 第 6 節：沒有 inline 色值。
- 第 0 節風控地板：W-14c 常駐、不在 `<details>`、樣式不弱於 W-14a、字級未縮小。

## 驗證
- 我只執行了你列出的指令：
  - 指令 1：numstat 共 9 個檔，與交件描述一致。
  - 指令 2：完整 diff，已逐檔讀完，包含新增的 267 行測試。
  - 指令 3：`c8129518` 到 `cf6a032a` 的 numstat，共 15 個檔。
  - 指令 4：輸出為空。
  - 指令 5：輸出為空。
- 另用 Read 讀了三份風控裁示和上一輪審查。
- 另用 Read 或單一檔案 Grep，對照了 `DecisionCard.tsx`（第 420-445 行和各處 `unusableBranch`）、`OperationSummaryPanel.tsx`、`page.tsx` 的 `barsUnusable`，以及 `componentWordingScan.test.ts` 的 PINNED 迴圈。
- 沒有讀 `.env*`，沒有碰 `backend/data/`，沒有遞迴搜尋 `apps/`，沒有寫檔。
- 未驗證：vitest、tsc、build 的實際結果；`unusableBarsFixtures.ts` 沒有逐行讀；實機畫面（375 和 1280 寬度、cap 4 那一列有沒有與 W-14c 分離）需要 qa-e2e 驗收。
- 後端 wording 測試：`test_advice_wording_frontend` 不存在，已記錄，由 coordinator 合併時改跑 `test_advice_wording.py`。

## 唯讀權限判準常數
未觸及。
- 第一道：兩個 numstat 的檔案全在 `apps/stock-desk/frontend/` 底下，沒有 `scripts/validate_agents.py`。
- 第二道：我不能對 diff 下 pipe，改對完整 diff 輸出人工掃讀；沒有 `READONLY_AGENTS` 或 `READONLY_ALLOWED_BASH` 出現。
- 沒有 agent 名單異動，常數值未變，沒有 shadow 定義，也不需要對應 ADR。

## 下一步
1. **coordinator**：
   - 合併時確認 vitest 全綠。
   - 改跑後端 `test_advice_wording.py`。
   - 把 RC-958 的核對結果併入 RC-959 條件。
2. **frontend-engineer**：M-1、M-2 可在合併前順手補，不擋件。
3. **qa-e2e**：在 375 和 1280 兩種寬度驗收：
   - W-4 的換行；
   - cap 4「已違反」加 W-14c 那一列有沒有與列分離（RC-956）；
   - 候選卡第二行是 W-11；
   - 決策卡 cap 4 違規句沒有數字也沒有附註。

相關檔案：
- `/home/user/AICompany/.claude/worktrees/f1-advice-unusable/apps/stock-desk/frontend/app/lib/limitNotices.ts`
- `/home/user/AICompany/.claude/worktrees/f1-advice-unusable/apps/stock-desk/frontend/app/lib/adviceWording.ts`
- `/home/user/AICompany/.claude/worktrees/f1-advice-unusable/apps/stock-desk/frontend/app/position/[symbol]/DecisionCard.tsx`
- `/home/user/AICompany/.claude/worktrees/f1-advice-unusable/apps/stock-desk/frontend/app/position/[symbol]/LimitsCheckList.tsx`
- `/home/user/AICompany/.claude/worktrees/f1-advice-unusable/apps/stock-desk/frontend/app/position/[symbol]/__tests__/adviceUnusableBarsF1.test.ts`

## Verdict
PASS
BLOCKING_ISSUES=false
