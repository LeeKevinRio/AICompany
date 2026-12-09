# 甲案小 PR 交件（未持有頁不顯示向上價位與資料不足停損）

- 審查者：frontend-engineer
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

甲案已在 worktree `/home/user/AICompany/.claude/worktrees/notheld-hide-levels` 實作完成，分支 `fix/not-held-hide-upward-levels`，共 2 個 commit，尚未 push。

- `0e216906`：功能與既有測試的調整。
- `a036470a`：新增測試與零差異雜湊快照。

驗證全綠。`app/lib/keyLevels.ts` diff 為零。沒有新增價位或距離計算。

沒做的事：qa-reviewer 審查、Codex 第二意見、qa-e2e 在 375 與 1280 寬度實機驗收。沒有啟動 dev-server，所以沒有殺任何 PID。

### 實作摘要
- **S-1(a)**：`anchorSource === "close-not-held"` 時，價位階梯不含 `target-fixed`、`target-2r`。
  - `buildLadderViewModel` 新增第三個選用參數 `excludedRungIds`，在算 `maxAbsDistancePct` 之前排除。
  - 「詳細」停利卡不渲染 2R 與 +20% 兩列，也不印「—」。
  - `KEY_LEVELS_TARGET_ANCHOR_CROSS_REF`（RC-1315 (1)）隨之不渲染。
  - 卡名、`TARGET_FORMULA_TAG`、移動停利列與 `TRAILING_NOTE` 保留。
- **S-1(b)(c)**：N∧I（未持有且資料不足）時，面板的停損大字、`StopQualifier`、階梯停損組（含「大字所示」）都不渲染。
  - 「詳細」停損區塊的標題與 `KEY_LEVELS_STOP_CONDITION_*` 不渲染，只留未持有句，並換成 RC-1344 變體。
  - 面板新增 prop `adviceInsufficient`，預設 false。`page.tsx` 用 `advice.isSuccess && (isNoPriceResponse(advice.data) || isInsufficientDataCard(advice.data))` 算出。
  - `isNoPriceResponse` 是從 `buildOperationSummary` 抽出的單一述詞，由原處與頁面共用。
  - 因 `advice.data` 不會被它收窄型別，`buildOperationSummary` 內多留了一個 `response.advice === null` 運算元，僅供型別收窄，不改結果，程式內已註明。
- **決策摘要（DecisionCard）**：`stopHidden = notHeld && model.kind === "no_action"`。
  - 停損格保留，值印「—」，距離為 null（不可見佔位），`StopQualifier` 由既有 C-10 閘門一併不顯示。
  - 基準標籤 `anchorLabel` 不顯示。
  - 未持有句只在 `stopHidden && levels !== null && Number.isFinite(levels.anchorPrice)` 時用 `buildStopBasisConfirmedNotHeldInsufficient`。`levels === null` 或 `no_price` 時退回現行 `buildStopBasisConfirmedNotHeld`（印「—」）。
  - 外層 `notHeld` 閘門未動。
  - N 頁決策卡本來就沒有停利距離小字（RC-1343），測試已斷言頁面不含「停利」。
- **頁尾**：`buildKeyLevelsFooterItems(bars, anchorSource?, adviceInsufficient = false)`，只讀這兩個輸入。
  - N 時：`KEY_LEVELS_TARGET_STANDING_NOTICE_NOT_HELD`、`KEY_LEVELS_BASIS_TARGET_NOT_HELD`、`KEY_LEVELS_BASIS_CLOSE_DISTANCE_NOT_HELD`。
  - N∧I 時：額外整條不顯示 `KEY_LEVELS_BASIS_STOP` 與距離依據。
  - 持有、holding-unknown 與其他錨點的頁尾位元組相同。
- **新常數**（`KeyLevelsPanel.tsx`，字面照 RC-1340～RC-1345，一字未改）：
  - `buildStopBasisConfirmedNotHeldInsufficient`
  - `KEY_LEVELS_STOP_ABSENT_INSUFFICIENT`
  - `KEY_LEVELS_TARGET_STANDING_NOTICE_NOT_HELD`
  - `KEY_LEVELS_BASIS_TARGET_NOT_HELD`
  - `KEY_LEVELS_BASIS_CLOSE_DISTANCE_NOT_HELD`
- **X-3（RC-1345）**：`<p class="mt-1 text-sm text-neutral-300">` 真文字節點，在主視圖，不在 `<details>`，無 `aria-hidden`。
  - 與停損大字用同一個布林值 `stopHidden`，互斥互補。
  - advice 載入中或失敗時，大字照現行顯示，句子不出現。
- 「此數字不是任何進場暗示」3 處都保留：決策摘要未持有句、面板詳細未持有句、頁尾 `KEY_LEVELS_BASIS_ANCHOR`。

## 各部門回報

### frontend-engineer：驗證結果（`apps/stock-desk/frontend`）
- `npm ci`：成功。
- `npx tsc --noEmit`：exit 0。
- `npx vitest run`：132 個檔案、3901 個測試全過。起點為 131 個檔案、3857 個測試。
- `npm run build`：成功，路由表正常。
- 根目錄 `python scripts/validate_agents.py`：`OK（15 個 agents 全數通過）`。
- backend `uv run --frozen pytest tests/test_advice_wording.py -q -p no:cacheprovider`：`47 passed, 1 warning`。
- lint：`package.json` 沒有 lint script，未執行。

**`git diff origin/product/stock-desk --numstat`**
```
49  2   app/lib/__tests__/componentWordingScan.test.ts
3   1   app/lib/__tests__/decisionCard.test.ts
3   1   app/lib/__tests__/keyLevelsAnchorMismatch.test.ts
11  1   app/lib/keyLevelsVisuals.ts
13  1   app/lib/operationSummary.ts
22  6   app/position/[symbol]/DecisionCard.tsx
119 18  app/position/[symbol]/KeyLevelsPanel.tsx
4   4   app/position/[symbol]/__tests__/__snapshots__/decisionCardSnapshot.test.ts.snap
127 0   app/position/[symbol]/__tests__/__snapshots__/notHeldHideLevels.test.ts.snap   (新)
462 0   app/position/[symbol]/__tests__/notHeldHideLevels.test.ts                      (新)
9   2   app/position/[symbol]/page.tsx
```
路徑前綴 `apps/stock-desk/frontend/` 省略。`keyLevels.ts` 不在清單內。

**變異驗證**：暫時把面板排除 `target-fixed`、`target-2r` 的那行改成空陣列，11 個測試失敗：
- 4 張整頁快照。
- `notHeldHideLevels.test.ts` 的 7 個測試：SC-2 面板 2 個、頁面接線 5 個。

已還原，還原後全綠。

補充：「渲染出的最長橫條為 50%」那個測試在變異下不會失敗，因為 +20% 本來就是最長橫條。比例尺的實質把關在 view-model 測試：全量與排除後的 `maxAbsDistancePct` 不同，且等於剩餘 rung 的最大值。

### 新增測試涵蓋（`notHeldHideLevels.test.ts`）
- **SC-2**：面板 N（資料不足為 false、true 兩種）不含兩列、價格數字、cross ref、「2R=」「固定停利=」「×1.2」「賺賠比 2:1」。
- **SC-3 面板（N∧I）**：不含任何停損數字、`2×ATR(14)`、「−8% 固定停損」、「大字所示」、條件句。X-3 在主視圖，且互補。詳細區塊只剩 RC-1344 變體句。
- **SC-3 決策摘要**：`held` 為 true、false、null、缺漏，四種輸出位元組完全相同。
  - 「—」格保留，不含基準標籤、停損距離與停利。
  - N∧no_action∧`levels === null` 與 N∧no_price 都退回現行句，不出現「最新收盤為」。
- **no_price＋未持有（只驗面板）**：整頁測試確認 X-3 出現。
- **頁面接線**：以 `held` 的 true、false、null、缺漏四種組合驗證關鍵價位區塊相同。另驗 advice 載入中、一般 candidate 卡、advice 判持有且錨點 `close-not-held` 的一般卡：停損照現行，兩個向上價位消失。
- **SC-4 零差異矩陣**：`cost`、`close-unknown`、`holding-unknown` 各配 no_action、no_price、一般持有卡、一般候選卡；各比對面板、決策卡、頁尾三者的 sha256 雜湊快照。另有：
  - `held=null`＋`cost`
  - advice 判持有且錨點 `close-not-held`（kind 為 held）的決策卡
  - advice 未成功的持有錨點
  - 雜湊快照是在 stash 掉原始碼、回到 `e46f8a5b` 的狀態下產生，再用新碼比對通過，沒有用 `-u` 調整。
- **字面**：新常數用 `toBe` 逐字釘住，並納入 `componentWordingScan.test.ts` 的 `STATIC_CONSTANTS` 與 `BUILT_SAMPLES`。禁用詞與無裸即時掃描涵蓋它們。沒有放寬任何既有掃描、也沒有刪斷言。`adviceWordingFullScan` 只掃 `adviceWording.ts`，與本次無關。

### 既有測試的調整（請 qa-reviewer 特別看）
以下 4 處都是原本釘死舊簽章或舊字面的斷言，我改成釘新值，沒有放寬：
1. `componentWordingScan.test.ts`
   - 頁尾呼叫點字串改為 `buildKeyLevelsFooterItems(bars.data.bars, keyLevelsAnchor.anchorSource, adviceInsufficient)`。
   - `{anchorBasisSentence(anchorSource, levels)}` 改為 `{anchorBasisSentence(anchorSource, levels, stopHidden)}`。
2. `decisionCard.test.ts`：N∧no_action 的斷言改為新變體「未持有此標的；最新收盤為」，並新增反向斷言（不含舊句）。
3. `keyLevelsAnchorMismatch.test.ts`：`buildKeyLevelsFooterItems.length` 由 1 改為 2（T-10 允許新增讀 `anchorSource`）。

### SC-7 變動快照（要送風控）
只有 `app/position/[symbol]/__tests__/__snapshots__/decisionCardSnapshot.test.ts.snap` 的 4 張，且只用 `-u` 更新這個檔案。

名稱（前綴 `F-T8 baseline snapshots, daily bars usable >`）：
1. `held defensive (reduce): whole page`
2. `held non-defensive (hold, medium, 12/12/0/1.0): whole page`
3. `held non-defensive (add): whole page`
4. `candidate (add, 12/11/1): whole page`

這 4 張都用 `NO_POSITIONS`，所以錨點是 `close-not-held`。前 3 張的 advice 是持有，屬於 S-5 的矛盾情況，面板依 S-1 處理，不算持有頁。
- 面板與頁尾對 4 張的差異完全相同，都在 SC-2 範圍內：
  - 階梯移除 `+20% 固定停利`（1,080.00，+20.0%）與 `2R（賺賠比 2:1）`（1,044.00，+16.0%）兩列。
  - 比例尺重算，橫條寬度改變。例如 2.2778% 變 5.125%、2.2222% 變 5.0%，左側 47.22%／2.78% 變 43.75%／6.25%，30%／20% 變 5%／45%，27.78%／22.22% 變 0%／50%。
  - 「詳細」停利卡移除 cross ref 與 2R、+20% 兩列。
  - 頁尾：
    - `STANDING_NOTICE` 改為 N 版：「以下數字僅為固定算式的計算結果，不代表價格未來會到達此水位。」
    - `BASIS_TARGET` 改為只剩「移動停利觀察=MA20」加 qualifier。
    - `BASIS_CLOSE_DISTANCE` 改為 4 行 N 版：拿掉停利距離行與「該參考」說法。
- 這 4 張都不是 N∧I，所以停損數字、停損區塊、決策摘要沒有變。
- 同檔其他快照（決策卡、操作摘要、建議卡）零差異。

**風控請特別確認 RC-1343**：N 頁決策卡本來沒有停利距離小字，已用測試斷言頁面不含「停利」。

## 驗證
上面「驗證結果」為實際輸出。

## 下一步
1. **qa-reviewer**：審查，並呼叫 Codex `/review` 第二意見。
2. **risk-compliance-officer**：看上述 4 張快照 diff，確認 RC-1343、RC-1344、RC-1345 的 required 條件。
3. **qa-e2e**：在 375 與 1280 寬度實機確認：
   - 決策摘要主字位與「—」格在主視圖可見（RC-1316）。
   - X-3 句在主視圖，與停損大字互斥。
4. **coordinator**：SC-9 要求獨立 PR，不併入 L-8、W-21、ADR-0046 那一批。

### 已知限制與殘餘事項（不需風控裁決）
- 沒有發現清單外的落空句，所以沒有停下回報。
- advice 載入中時，面板在 N∧I 下會短暫顯示停損，等 advice 到了才消失。這是 RC-1318 已接受的行為，測試有釘住。
- 殘餘問題留 Phase 4：N∧I 時面板仍顯示拉回觀察三價位與移動停利觀察（RC-1318 已列）。

### PR 說明草稿
```
標題：feat: 未持有頁不顯示向上價位，未持有且資料不足不顯示停損數字（ADR-0025 補充一，CEO 甲案）

## 摘要
- 未持有頁（錨點 close-not-held）：價位階梯與「詳細」停利卡不顯示 +20% 固定停利與 2R；
  比例尺在排除之後才計算；頁尾改用風控 RC-1340／1341／1343 定稿字面。
- 未持有且資料不足（決策摘要：no_action；面板：no_action 與 no_price）：不顯示停損數字與由其推導的距離。
  決策摘要停損格保留並印「—」；面板主視圖顯示「因資料不足，不提供停損參考。」（RC-1345）；
  未持有句改用 RC-1344 變體（最新收盤為實際數字時才用，否則退回現行句）。
- 持有頁（cost、close-unknown）、holding-unknown、advice 未成功時的停損：零差異。
- 閘門只讀 anchorSource／effectiveAnchorSource、isInsufficientDataCard、新抽出的單一述詞
  isNoPriceResponse（由 buildOperationSummary 與頁面共用）；不讀 held、成本、股數。
- app/lib/keyLevels.ts 零 diff；不新增任何價位或距離計算。

## 快照（SC-7，要送風控）
只更新 decisionCardSnapshot.test.ts.snap 的 4 張整頁快照（皆為 close-not-held 頁），
差異全在 SC-2 範圍：兩列價位、比例尺、cross ref、頁尾三條變體。其餘快照零差異。

## 測試
- tsc --noEmit 通過；vitest 132 檔 3901 測試全過；next build 成功；validate_agents 通過；
  backend tests/test_advice_wording.py 47 passed。
- 新增 notHeldHideLevels.test.ts：SC-2／SC-3／T-8／RC-1344／RC-1345、held true／false／null 結果相同、
  零差異雜湊快照（於修改前 commit 產生）。
- 變異驗證：拿掉 S-1(a) 的 rung 排除後 11 個測試失敗，還原後全綠。

## 待辦
- qa-reviewer 審查（含 Codex 第二意見）、風控看快照 diff、qa-e2e 於 375／1280 實機驗收。

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01WfgD8MUGHNitQHywjXPu4E
```

相關檔案（皆在 `/home/user/AICompany/.claude/worktrees/notheld-hide-levels/apps/stock-desk/frontend/app/`）：
- `lib/keyLevelsVisuals.ts`
- `lib/operationSummary.ts`
- `position/[symbol]/KeyLevelsPanel.tsx`
- `position/[symbol]/DecisionCard.tsx`
- `position/[symbol]/page.tsx`
- `position/[symbol]/__tests__/notHeldHideLevels.test.ts`
- `position/[symbol]/__tests__/__snapshots__/notHeldHideLevels.test.ts.snap`
- `position/[symbol]/__tests__/__snapshots__/decisionCardSnapshot.test.ts.snap`
