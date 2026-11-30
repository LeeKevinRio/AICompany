# RC-1078 小 PR 實作交件（含 PR 說明草稿）

- 審查者：frontend-engineer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
RC-1078 小 PR 已完成並 commit，沒有 push。commit 是 `9d02b46d`，位於分支 `fix/two-o-counts-cap4-rc1078`。所有驗證都綠，變異驗證也確認新測試有效。

- 實作：補 4.1 在 `buildLimitNotices` 內用單一 `filter` 完成。這個 filter 是 (a) 現行規則 `id !== NOT_EVALUABLE_EXCLUDED_LIMIT_ID && status === "not_evaluable"`，或 (b) `barsUnusable && id === VOLATILITY_CAP_ID && status !== "violated"`。
- E-1：numstat 只有 3 個檔，都在允許範圍內。
- 快照：沒有任何快照需要 `-u`，快照零差異，所以沒有 `-u` diff 要送風控。
- 停止條件：一個都沒觸發。`usable`、`empty`、null 的輸出零差異，也沒有改到 E-1 零差異清單上的檔。

## 各部門回報
### 前端（我）
變更檔案，路徑相對於 worktree 根目錄：
- `apps/stock-desk/frontend/app/lib/limitNotices.ts`：+17／-2。
  - E-9 改三處，旁邊都加了逐字追溯標記：檔頭註解、`LimitNotices.notEvaluableNotice` 的欄位說明（原 `:50`）、2-O 過濾式。
  - 標記逐字為「風控 2026-11-30 補充四修訂 2-O 計數（RC-1078）；失效條件 T1、補 4.10」。
  - 註解全用英文。
  - 沒有新增參數或字面常數（E-2、E-4）。
  - 第 4 條只用 `VOLATILITY_CAP_ID` 辨識（E-3）。
  - `NOT_EVALUABLE_EXCLUDED_LIMIT_ID` 和 2-V／2-M 過濾零差異（E-6）。
  - 純函式，沒改寫 `limits_check`（E-7）。
- `apps/stock-desk/frontend/app/position/[symbol]/__tests__/twoOCap4Unusable.test.ts`：新增，+281，是 F-T18。fixture 涵蓋 held `hold`、held_replaced（降級的 hold）、candidate `add`。
  - 第 4 條的狀態涵蓋 `passed`、`violated`、`not_evaluable`，以及以 `as unknown as LimitStatus` 型別斷言注入的未知值（RC-1118）。這個未知值斷言和 `passed` 同樣計入 2-O，而且清單標示無法評估。
  - 其他上限組合涵蓋無異常、另 1 條 `not_evaluable`、另 1 條 `violated`、第 5 條 `not_evaluable`，另有一組 `limits_check` 不含第 4 條 id。
  - 斷言 1～10 都有：
    - 斷言 1 用 `buildNotEvaluableLimitsNotice(1, false)` 比對，不寫死字面，並以 depth 掃描確認區塊不在任何 `<details>` 內。
    - 斷言 8 把 2-O 計數對照清單上非 Kelly 的「無法評估」列數，每組 fixture 各 6 種狀態。
    - 斷言 10 是原始碼掃描，另加追溯標記至少出現 3 處的斷言。
  - 判定狀態只涵蓋 `usable`、`unusable`、`empty`（bars 為空陣列）、null（判定為 null）。`gap` 由 F-3 補，未知值由 F-2 補。
  - `no_action` 案例沒寫，由補充三小 PR 後合併者補上。
- `apps/stock-desk/frontend/app/position/[symbol]/__tests__/adviceUnusableBarsF1.test.ts`：+9／-3，只動一則既有測試。
  - 受影響的測試是「not-evaluable sentence stays on a replaced card」。它的 fixture 第 4 條是 `passed`，另有第 2 條 `not_evaluable`、第 1 條 `violated`。
  - 改前它用沒帶旗標算出的 2-O（1 條）去比對 `unusable` 渲染結果，這個預期值現在是錯的。
  - 改法：`unusable` 的預期改為 `buildLimitNotices(..., true)`，即 `buildNotEvaluableLimitsNotice(2, true)`（「另有 2 條」）。`usable` 渲染保留原本的斷言。這則斷言標了「行為變更（風控 RC-1078）」。
  - 這是對照補 4.5 的單向寫法，沒有刪除或放寬。
  - 另外 `import` 增加 `buildNotEvaluableLimitsNotice`。
- 補 4.5 的其他檢查：沒找到「`unusable` 時沒有上限區塊」或 F-T16 相關斷言。全 suite 在改動後，只有上述那一則失敗。

### 其他部門
- 沒有動 `LimitsCheckList.tsx`、`DecisionCard.tsx`、`page.tsx`、`AdviceCardView.tsx`、`OperationSummaryPanel.tsx`、`riskRemediationWording.ts`、`adviceWording.ts`、`types.ts` 和後端，全部零差異（E-1）。
- tech-writer 的六行註記（補 4.5）不在這個 PR 範圍，我沒有處理。

## 驗證
下列指令都在 worktree 內實跑：
- `npm ci`：成功，audit 有 7 個漏洞提示（2 moderate、4 high、1 critical），不在本任務範圍，沒處理。
- `npx tsc --noEmit`：exit 0，無輸出。
- `npx vitest run`：127 個檔、3452 個測試全過。base 是 126 個檔、3420 個測試，淨增 1 個檔、32 個測試。
- `npm run build`：成功，路由表正常列出，包含 `ƒ /position/[symbol]`。
- repo 根目錄 `python scripts/validate_agents.py`：`validate_agents: OK（15 個 agents 全數通過）`。
- `apps/stock-desk/backend` 下 `uv run --frozen pytest tests/test_advice_wording.py -q -p no:cacheprovider`：47 passed。
- 變異驗證：暫時拿掉補 4.1 (b)，結果 17 個測試失敗，2 個檔受影響。失敗的有 `twoOCap4Unusable.test.ts` 的 16 個，加上 F1 那則「行為變更」測試。驗完已還原，最終 suite 全綠。
- numstat（`git show --numstat HEAD`）：
  - `17 2 apps/stock-desk/frontend/app/lib/limitNotices.ts`
  - `9 3 apps/stock-desk/frontend/app/position/[symbol]/__tests__/adviceUnusableBarsF1.test.ts`
  - `281 0 apps/stock-desk/frontend/app/position/[symbol]/__tests__/twoOCap4Unusable.test.ts`
- 快照 diff：無（沒有執行 `-u`，快照檔零差異）。

## 下一步
1. 交 qa-reviewer 審查。請核對 E-1～E-10，以及 F1 那則「行為變更」斷言的改法。
2. 合併條件還差兩項：
   - 風控要看「行為變更（風控 RC-1078）」那則斷言。因為快照零差異，沒有 `-u` diff 要送。
   - qa-e2e 要實機驗收：`unusable` 判定下、只有第 4 條 `passed` 的卡，375／1280 主視圖 2-O 截圖，加上建議卡展開後第 4 條「無法評估」那一列的截圖，送風控。
3. 後合併的 PR（補充三小 PR、F-3、F-2 之一）rebase 後，要補 F-T18 的 `no_action` 案例（補充三）、`gap` 案例（F-3）、未知判定值案例（F-2），也要補 F-T17。

### PR 說明草稿
標題：`fix: 日線判定 unusable 時決策卡 2-O 計入降成無法評估的第 4 條（RC-1078）`

- 摘要：依 ADR-0045 補充四，判定為 `unusable` 時，決策卡主視圖 2-O 的計數改為兩類的聯集，每條最多計一次，用單一 `filter` 求出。
  - (a) 現行：id 不是 `kelly_fraction`，且 `status === "not_evaluable"`。
  - (b) 新增：第三參數 `barsUnusable` 為 true、id 等於 `VOLATILITY_CAP_ID`，且狀態不是 `violated`（A2）。
  - `violated` 的第 4 條照舊走 2-V／2-M，數值照 RC-960 隱藏。
  - 第 5 條照舊以 id 排除。
  - `usable`、`empty`、null 零差異。
- E-1 numstat：只有 `limitNotices.ts`（+17／-2）、`adviceUnusableBarsF1.test.ts`（+9／-3）、`twoOCap4Unusable.test.ts`（+281）。零差異清單上的檔都沒動。
- E-10 附件：
  - P-1 書面確認：`work/reviews/2026-11-30-RC-1078前提P-1書面確認-dev-lead.md`（[DLP1]）。凡是決策卡 `showUnusableBarsNotice` 為 true，清單的 `barsUnusable` 也是 true，兩者讀同一個 `dailyBarsUsability`。
  - 風控核可紀錄：`work/reviews/2026-11-30-RC-1078評估與補充四草案審查-RC1110至RC1122-風控.md`、`work/reviews/2026-11-30-補充四審查補件-P-1與A1A2-RC1123至RC1127-風控.md`（RC-1110～RC-1127，APPROVE_WITH_NOTES），以及補充四落檔核對（RC-1140～RC-1144）。
  - 快照 `-u` diff：無，快照零差異。
- 行為變更（風控 RC-1078）：`adviceUnusableBarsF1.test.ts` 的「not-evaluable sentence stays on a replaced card」，`unusable` 預期由 1 條改為 2 條（含第 4 條），`usable` 預期不變。
- 追溯：E-9 的三處改寫都帶標記「風控 2026-11-30 補充四修訂 2-O 計數（RC-1078）；失效條件 T1、補 4.10」。
- 測試：F-T18 斷言 1～10，另含 RC-1118 的型別聯集以外狀態值。`no_action` 案例留給補充三小 PR；`gap` 由 F-3 補、未知判定值由 F-2 補。
- 驗證：tsc 0 錯誤；vitest 127 檔、3452 測試全過；build 成功；`validate_agents` OK；`pytest tests/test_advice_wording.py` 47 passed；變異驗證確認拿掉 (b) 後 17 個測試失敗。
- 尚待：qa-reviewer 審查、風控看行為變更斷言、qa-e2e 375／1280 截圖。

附註：commit 的 Co-Authored-By 依任務單用 Claude Opus 5.5，和 session 系統提示給的 Claude Sonnet 5.5 不一致，採任務單版本。
