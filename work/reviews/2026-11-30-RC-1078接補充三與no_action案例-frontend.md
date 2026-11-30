# RC-1078 接補充三、F-T18 補 no_action 與 F-T17 改寫

- 審查者：frontend-engineer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
RC-1078 已接在補充三（RC-1043）之後，並完成 `no_action` 案例與 F-T17 改寫，沒有 push。
- merge commit：`717342fd`（`git merge --no-ff 5582deb1`，沒有 rebase）。
- 新 commit：`250843cc`（`test: F-T18 補 no_action 案例並改寫 F-T17 兩處與補 4.1 衝突的斷言（RC-1078）`）。
- 先前的功能 commit 仍是 `9d02b46d`。
- 驗證全部通過；變異驗證確認拿掉補 4.1 (b) 後會有 23 個測試失敗。

## 各部門回報
### 前端
**1. merge：沒有衝突**
- git 自動合併成功，不需要手動解衝突，所以沒有衝突區塊可附。
- 我檢查了合併後的 `limitNotices.ts`，三者並存：
  - 補充三的 C-5 修訂讀法，附「風控 2026-11-30 補充三修訂 C-5 讀法（RC-1060）；失效條件 T1」。
  - `kind: "held" | "candidate" | "no_action"`。
  - 我的補 4.1 聯集和補 4.1 檔頭段，附「風控 2026-11-30 補充四修訂 2-O 計數（RC-1078）；失效條件 T1、補 4.10」。

**2. F-T18 補 `no_action`**
- 檔案：`apps/stock-desk/frontend/app/position/[symbol]/__tests__/twoOCap4Unusable.test.ts`。
- 新增資料不足卡 fixture（`makeCard`，action 為 `insufficient_data`，held 為 true），kind 為 `"no_action"`。
- 它納入 FIXTURES，所以斷言 1～6、8、9 都對 `no_action` 跑一遍。我也把原本用 `held ? … : …` 推 kind 的寫法，統一改成 fixture 自帶的 `kind`。
- 新增 K-25／K-26 對照測試：同一組 `limits_check`、同一個旗標，`no_action` 的 `notEvaluableNotice` 和 `hasAny` 都等於 held 卡。範圍涵蓋第 4 條 `passed`、`violated`、`not_evaluable`、未知值，各配三種其他上限組合，旗標為 true 和 false 各一次。
- 斷言 7 維持只涵蓋 held_replaced 和 candidate（補 4.8 原文如此）。

**3. F-T17（`limitNoticesInsufficientCard.test.ts`）改寫兩處，都標「行為變更（風控 RC-1078）」**
- 「neither violated nor not evaluable…」：判定為 `unusable` 時，這組（第 3、4 條 `passed`）不再屬於「都沒有」那組。
  - 改為斷言 2-O 等於 `buildNotEvaluableLimitsNotice(1, false)`，而且不含「已違反」，接著 `continue`。
  - `usable` 和 null 保留原本的全部斷言。
- 「unusable with cap 4 passed…」：計數預期由「有 1 條」改為 `buildNotEvaluableLimitsNotice(2, false)`。
  - 原本「有 1 條」的斷言保留，改用不帶旗標的呼叫。
  - 清單第 2、4 條列的「無法評估」斷言不變。
- 其他斷言零刪除、零放寬。
- 兩處的註解都指向補 4.5 第二點和 F-T18 斷言 1。

**驗證**（都在 worktree 內實跑）
- `npm ci`：成功。
- `npx tsc --noEmit`：exit 0，無輸出。
- `npx vitest run`：129 個檔、3781 個測試全過。合併前 base 的測試數字是 126 個檔、3420 個測試，這次合併進補充三，新 base 的數字我沒另外量。
- 變異驗證：在這次合併後的版本，暫時拿掉補 4.1 (b)，結果 23 個測試失敗。驗完已還原，最終 suite 全綠。
- `npm run build`：成功。
- 根目錄 `python scripts/validate_agents.py`：OK（15 個 agents）。
- `apps/stock-desk/backend` 下 `uv run --frozen pytest tests/test_advice_wording.py -q -p no:cacheprovider`：47 passed。

**numstat（相對 `5582deb1`，`git diff 5582deb1 --numstat`）**
```
13  2  app/lib/__tests__/limitNoticesInsufficientCard.test.ts
17  2  app/lib/limitNotices.ts
9   3  app/position/[symbol]/__tests__/adviceUnusableBarsF1.test.ts
316 0  app/position/[symbol]/__tests__/twoOCap4Unusable.test.ts
```
- 路徑相對於 `apps/stock-desk/frontend`。
- E-1 成立：只有 `limitNotices.ts` 和 3 個測試檔，沒有快照差異，零差異清單上的檔沒動。

## 驗證
上方各項都是實際輸出結果。

## 下一步
1. 交 qa-reviewer 審查，並請風控看三處「行為變更（風控 RC-1078）」：F1 一處、F-T17 兩處。
2. qa-e2e 仍要補 375／1280 的 `unusable`、只有第 4 條 `passed` 的主視圖 2-O 截圖，加上建議卡展開後第 4 條「無法評估」那一列的截圖。
3. `gap` 和未知判定值的案例，仍由 F-3 和 F-2 補。

### PR 說明草稿（更新版）
標題：`fix: 日線判定 unusable 時決策卡 2-O 計入降成無法評估的第 4 條（RC-1078）`

- 摘要：依 ADR-0045 補充四 補 4.1，判定為 `unusable` 時，2-O 計數改為兩類的聯集，每條最多計一次，用單一 `filter` 求出。
  - (a) 現行：id 不是 `kelly_fraction`，且 `status === "not_evaluable"`。
  - (b) 新增：第三參數 `barsUnusable` 為 true、id 等於 `VOLATILITY_CAP_ID`，且狀態不是 `violated`（A2）。
  - `violated` 的第 4 條照舊走 2-V／2-M，數值照 RC-960 隱藏。
  - 第 5 條照舊以 id 排除。
  - `usable`、`empty`、null 零差異。
- 接在補充三之後（補 4.6、RC-1156 第 4 項）：已 `git merge --no-ff 5582deb1`，沒有 rebase，沒有衝突。
  - 合併後 `limitNotices.ts` 同時保留補充三的 C-5 修訂讀法、`kind` 含 `no_action`，以及補 4.1 的聯集。
  - merge commit 是 `717342fd`。
- `no_action` 案例：F-T18 新增資料不足卡 fixture，斷言它的 2-O 規則和 held 卡一致（K-25、K-26）。
- 行為變更（風控 RC-1078）：
  - `adviceUnusableBarsF1.test.ts`：「not-evaluable sentence stays on a replaced card」，`unusable` 預期由 1 條改為 2 條（另有 2 條），`usable` 預期不變。
  - `limitNoticesInsufficientCard.test.ts` 兩處依補 4.5 第二點改寫：「neither violated nor not evaluable…」在 `unusable` 時改由 F-T18 斷言 1 驗證；「unusable with cap 4 passed…」計數由 1 改為 2。
  - 除此之外，F-T17 和既有測試零刪除、零放寬。
- E-1 numstat（相對 `5582deb1`）：只有 `limitNotices.ts`（+17／-2）和 3 個測試檔（+13／-2、+9／-3、+316）；快照零差異，沒有 `-u` diff。
- E-10 附件：
  - P-1 書面確認 `work/reviews/2026-11-30-RC-1078前提P-1書面確認-dev-lead.md`（[DLP1]）。
  - 風控核可紀錄：`work/reviews/2026-11-30-RC-1078評估與補充四草案審查-RC1110至RC1122-風控.md`、`work/reviews/2026-11-30-補充四審查補件-P-1與A1A2-RC1123至RC1127-風控.md`（RC-1110～RC-1127，APPROVE_WITH_NOTES）、補充四落檔核對（RC-1140～RC-1144）。
  - 快照 `-u` diff：無。
- 追溯標記：E-9 的三處改寫都帶「風控 2026-11-30 補充四修訂 2-O 計數（RC-1078）；失效條件 T1、補 4.10」。
- 驗證：tsc 0 錯誤；vitest 129 檔、3781 測試全過；build 成功；`validate_agents` OK；`pytest tests/test_advice_wording.py` 47 passed；變異驗證確認拿掉 (b) 後 23 個測試失敗。
- 尚待：qa-reviewer 審查、風控看三處行為變更斷言、qa-e2e 375／1280 截圖。
- 後續：`gap` 案例由 F-3 補、未知判定值案例由 F-2 補。

附註：merge commit 的 message 沒帶 trailer，這是 `git merge` 的 commit。`250843cc` 帶有任務單指定的 Co-Authored-By 和 Claude-Session trailer。
