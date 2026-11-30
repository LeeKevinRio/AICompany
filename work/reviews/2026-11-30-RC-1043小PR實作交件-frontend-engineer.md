# RC-1043 小 PR 實作交件（含 PR 說明草稿）

- 審查者：frontend-engineer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
RC-1043 小 PR 已實作並 commit，沒有觸發任何停止條件。commit 是 `cfb15de1`，在 worktree 分支 `fix/insufficient-card-limit-notices-rc1043`，沒有 push。
- 資料不足卡（kind 為 `no_action`）的決策卡主視圖，現在會顯示 2-V／2-M 和 2-O。2-R 和加碼被擋句不會出現。
- 沒有任何快照需要 `-u`。現有快照裡沒有帶上限違規的資料不足卡，所以整個 PR 的快照零差異。這點要請風控知悉：補 3.6 預期會有資料不足卡快照 diff，這次實際上沒有。
- held、candidate 的輸出零差異。既有測試全數照過，沒有刪除或放寬斷言。

## 各部門回報（frontend-engineer）
### 變更檔案
- `apps/stock-desk/frontend/app/position/[symbol]/DecisionCard.tsx`：
  - 條件改為 `card !== null && (model.kind === "held" || model.kind === "candidate" || model.kind === "no_action")`。
  - 呼叫 `buildLimitNotices(card, model.kind, showUnusableBarsNotice)`，kind 原值傳入，沒有新分支。
  - 改寫原第 470 行的註解並加追溯標記。
- `apps/stock-desk/frontend/app/lib/limitNotices.ts`：
  - `kind` 型別放寬為 `"held" | "candidate" | "no_action"`。
  - 改寫檔頭和 `kind` 參數的說明，並加追溯標記。
  - 內部 `kind === "held"` 判斷不動，`NOTICE_ACTIONS` 零差異，沒有新增或修改字面常數。
- `apps/stock-desk/frontend/app/lib/__tests__/limitNotices.test.ts`：原「no_action 不渲染上限區塊」改成新行為，標註「行為變更（風控 RC-1060）」。這個檔共 +13／-3，只動這一個 it。
- `apps/stock-desk/frontend/app/lib/__tests__/limitNoticesInsufficientCard.test.ts`（新檔，+423）：F-T17 和 K-25，共 164 個測試。
  - 追溯標記兩處皆逐字照寫：`風控 2026-11-30 補充三修訂 C-5 讀法（RC-1060）；失效條件 T1`。
  - fixture：三條路徑 A／B／C × 四種 limits_check（只有違反、只有無法評估、兩者都有、都沒有）× held／candidate × 判定狀態（`usable`、`unusable`、`null`），每組對照 held `hold` 卡。
  - 與對照卡比對的範圍只有 2-V／2-M、2-O 和容器 class。
  - 其餘斷言：
    - 不在 `<details>` 內；
    - 沒有 2-R、沒有被擋句（含卡上帶 `blocked_notices` 的情況）；
    - `unusable` 時 cap 4 數值隱藏方式與對照卡相同，其他上限的數值照常顯示；
    - `unusable` 時順序為數字格 → RC-801 第 1 行 → 上限區塊 → `OPERATION_REFERENCE_DISCLAIMER`；
    - `LimitNoticeBlock` 不是主字位容器的後代，違規句也不含因此、所以、由於；
    - 都沒有違反也沒有無法評估時，容器不渲染，也沒有「通過」「符合」字樣。
  - 頁面層級：用 `PositionDetailPage` 渲染。
    - 上限區塊在建議卡之前；
    - `<details>` 沒有 `open`；
    - 2-O 計入的每條上限，在清單上都標示「無法評估」，只斷言包含關係。
  - RC-1094 兩組 fixture：
    - `unusable` 加第 4 條 `passed`：清單多出第 4 條，2-O 不計入。
    - 第 5 條 `not_evaluable`：2-O 不計入，清單仍標示。
  - 原始碼掃描：
    - 只有一處呼叫 `buildLimitNotices`，且傳入 `model.kind`；
    - D-3 條件列舉三種 kind，沒有換算；
    - `NOTICE_ACTIONS` 仍只含 `"hold"`；
    - `page.tsx` 的建議卡條件和 `<details>` 沒有被動到。
  - 變異驗證：暫時拿掉 `no_action` 這一項後，新測試有 63 個失敗，確認測試有效。之後已還原。
- 判定狀態只涵蓋現有的 `usable`、`unusable`、`null`。`empty` 和未知值留給 F-2，`gap` 留給 F-3。

### D-1 到 D-4 核對
- D-1：numstat 如驗證段所列。`page.tsx`、`OperationSummaryPanel.tsx`、`AdviceCardView.tsx`、`adviceWording.ts`、`riskRemediationWording.ts` 全部零差異，沒有 `.snap` 檔。
- D-2：沒有新增或修改任何字面常數。
- D-3：照補 3.10 逐字做。
- D-4：`NOTICE_ACTIONS` 零差異。

## 驗證
- `npm ci`：成功。
- `npx tsc --noEmit`：exit 0，無輸出。
- `npx vitest run`：127 個檔、3584 個測試全數通過。base 是 126 個檔、3420 個測試，多了 1 個檔、164 個測試，與新檔 164 個測試吻合。
- `npm run build`：成功，路由表正常，包含 `/position/[symbol]`。
- `python scripts/validate_agents.py`：`validate_agents: OK（15 個 agents 全數通過）`。
- `uv run --frozen pytest tests/test_advice_wording.py -q -p no:cacheprovider`：47 passed, 1 warning。
- numstat（`HEAD~1..HEAD`，4 個檔）：

  | 新增 | 刪除 | 檔案 |
  |---|---|---|
  | 13 | 3 | `app/lib/__tests__/limitNotices.test.ts` |
  | 423 | 0 | `app/lib/__tests__/limitNoticesInsufficientCard.test.ts` |
  | 9 | 1 | `app/lib/limitNotices.ts` |
  | 6 | 2 | `app/position/[symbol]/DecisionCard.tsx` |

- 沒有讀任何 `.env*`，沒有碰 `*.db`，沒有對 `apps/` 遞迴搜尋，沒有跑 `.bat`，沒有起 dev server。
- 已知限制：沒有做 375／1280 實機截圖，那是合併條件 7 的 qa-e2e 工作。頁面層級測試用 `renderToStaticMarkup`，不是瀏覽器實機。

## 下一步
1. 交 qa-reviewer 審查（無 `BLOCKING_ISSUES`，Codex 不可用時依 CEO #58 單家）。
2. 交 qa-e2e 實機驗收：375／1280，含違反與無法評估的資料不足卡各一張，加上建議卡 summary 可見的截圖，送風控看（RC-1064 觀察）。
3. coordinator 需在 PR 說明註明「資料不足卡快照零差異」，因為補 3.6 預期有 `-u` diff。
4. 後合併者（F-3、W-21）要 rebase，補 F-T17 的 `gap` 案例。

### PR 說明草稿
```
## 摘要
RC-1043（ADR-0045 補充三）：資料不足卡（決策卡 kind 為 no_action）的主視圖，顯示上限違規句 2-V／2-M 和 2-O。
2-R 與加碼被擋句不顯示。no_price 維持排除。
只動 DecisionCard.tsx、limitNotices.ts 和測試，不併入 RC-1078（補充四）。

## 合併條件 3：numstat（D-1）
- app/position/[symbol]/DecisionCard.tsx  +6 -2
- app/lib/limitNotices.ts  +9 -1
- app/lib/__tests__/limitNotices.test.ts  +13 -3
- app/lib/__tests__/limitNoticesInsufficientCard.test.ts  +423 -0
- 快照：零差異（無 .snap 變動）
- page.tsx、OperationSummaryPanel.tsx、AdviceCardView.tsx、adviceWording.ts、riskRemediationWording.ts：零差異
- D-2：未新增、未修改任何字面常數
- D-3：條件為 card !== null && (model.kind === "held" || model.kind === "candidate" || model.kind === "no_action")，
  kind 明列；buildLimitNotices 的 kind 型別放寬為含 "no_action"，直接傳入 model.kind，不換算；
  limitNotices.ts 內既有的 kind === "held" 判斷不改，no_action 的被擋句與 2-R 因此一律不產生
- D-4：NOTICE_ACTIONS 零差異（仍只含 "hold"）

## 合併條件 4：dev-lead 前提確認
work/reviews/2026-11-30-RC-1065前提1書面確認-dev-lead.md（附件，要點如下）
- no_action 蘊含 status 為 ok 且 advice 不是 null（operationSummary.ts:400-419；types.ts:329、:366、:676）
- page.tsx:576 的建議卡渲染條件被蘊含；展開內容必含 LimitsCheckList（AdviceCardView.tsx:255-262；LimitsCheckList.tsx:72；format.ts:333-334）
- 前端型別允許 status 為 insufficient_data 而 advice 非 null 的組合，後端目前不產生（advice.py:238-258、:279-295），故 D-3 以 kind 明列
- 尚未查證：後端 common.py 的 PayloadStatus 型別

## 合併條件 5
### 資料不足卡實際主視圖順序（DecisionCard.tsx，本 PR 後）
1. 主字位（「資料不足」＋「本次不提供操作評估」）
2. 數字格（最新收盤、停損參考、股數參考）
3. RC-801 不可用說明第 1 行（僅 unusable）
4. LimitNoticeBlock（2-V／2-M、2-O；無違反且無無法評估時容器不渲染）
5. OPERATION_REFERENCE_DISCLAIMER
（SettingsFallbackNoticeLine 只限 held、candidate，資料不足卡不渲染）
違規句位在數字格之後、免責句之前（C-7）。F-T17 以 unusable 情境鎖住此順序。

### C-5 修訂讀法原文引用（ADR-0045 補 3.1）
「2026-10-26 C-5『held 與 candidate 都要顯示』，讀為：決策卡 model.kind 為 held、candidate、no_action 時都要顯示；no_price 不顯示。」
結構約束（RC-1064）：位置與容器同 held／candidate，不移進主字位，不與標題或「本次不提供操作評估」同容器，不加因此、所以、由於。

### 資料不足卡快照 -u diff
無。現有快照沒有帶上限違規的資料不足卡，快照零差異，不需要 -u。

## 測試
- F-T17／K-25：新檔 limitNoticesInsufficientCard.test.ts（164 個測試）；RC-1094 兩組 fixture 已含（unusable 加第 4 條 passed；第 5 條 not_evaluable），只斷言包含關係
- 既有 limitNotices.test.ts：held、candidate 斷言零刪除、零放寬；資料不足卡原斷言改為新行為，標註「行為變更（風控 RC-1060）」
- 判定狀態只涵蓋 usable、unusable、null；empty 與未知值由 F-2、gap 由 F-3 補
- npx tsc --noEmit 通過；vitest 127 檔、3584 測試通過（base 126 檔、3420）；npm run build 成功；
  validate_agents 通過；test_advice_wording.py 47 passed

## 待辦（合併條件 6、7、8）
- qa-reviewer 審查；qa-e2e 實機 375／1280 截圖送風控；F-3、W-21 後合併者補 gap 案例
```
