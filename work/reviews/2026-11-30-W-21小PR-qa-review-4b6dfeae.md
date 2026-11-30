# W-21 小 PR qa-reviewer 審查（4b6dfeae）

- 審查者：qa-reviewer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

**PASS，`BLOCKING_ISSUES=false`。** 審查範圍是 base `0ba3d601` 到 head `4b6dfeae`（兩個 commit），我逐檔看完整份 diff。W-21 任務單合併條件，加上 RC-1045、RC-1049～RC-1053、RC-1059、RC-1072、RC-1081、RC-1082、ADR-0045 補 2.8～2.10 的條件，我都逐項對照過，沒有發現 critical 或 high 問題。
- Codex 第二意見：依 CEO 裁定 #58，Codex 不可用，本次只做單家審查。我沒有嘗試安裝或設定 Codex。
- 我只能跑你指定的三條 git 指令，無法自己執行測試。測試是否通過，以實作者回報為準：tsc 通過，vitest 127 檔 3576 測試全過，build 成功。這一點要靠 CI 補確認。

## 各部門回報

### qa-reviewer 逐項核對結果

**字面與常數**
- `ADVICE_CARD_XREF_INSUFFICIENT_DATA` 是字串字面，不是別名。逐字比對風控 RC-1049 的定稿，包含標點在內相同。
- 英文註解涵蓋 RC-1049 的六個要點。

**C-1：四個檔案零差異**
- `--stat` 只列出 5 個檔案：`componentWordingScan.test.ts`、`adviceWording.ts`、`operationSummary.ts`、新測試檔、`page.tsx`。
- `sectionTaglines.ts`、`OperationSummaryPanel.tsx`、`DecisionCard.tsx`、`AdviceCardView.tsx` 都不在其中，零差異。

**C-2：`"insufficient_data"` 出現次數**
- 我用 Grep 讀 head 的 `page.tsx`，帶雙引號的 `"insufficient_data"` 在 405、425、575 行，共 3 次，等於 base。
- diff 沒有動到這三行。`adviceWording.ts` 裡是 0 次。測試用 `count(...) <= 3` 和 `toBe(0)` 鎖住。

**C-3：選句函式只收兩個參數**
- `pickAdviceCardXrefInsufficientLayer(isInsufficientDataCard: boolean, _verdict: string | null)`。
- 為真回 W-21，為假回 `null`，`_verdict` 沒有被使用。
- 測試窮舉 `usable`、`unusable`、`empty`、`null`、`gap`、未知字串，並斷言 `.length === 2`。符合補 2.2 與 RC-1051 第 8 項。

**`isInsufficientDataCard` 抽出（K-24）**
- 條件是 `status !== "insufficient_data" && advice !== null && advice.action === "insufficient_data"`。
- 對照 `buildOperationSummary`：no_price 守衛 `status === "insufficient_data" || advice === null` 在前，抽出的 `isInsufficientDataCard` 取代原本 `card.action === "insufficient_data"` 的判斷。
- 在 no_price 守衛之後，前兩個條件必為真，所以行為與 base 等價，守衛順序也一致，零行為差異。
- `page.tsx` 與 `operationSummary.ts` 都呼叫這個函式。K-24 的原始碼掃描測試只允許 `lib/operationSummary.ts` 出現 `action === "insufficient_data"`。

**`page.tsx`**
- 先判斷 `advice.data !== undefined`，再傳入判定函式。
- 選句函式回傳非 null 時渲染 W-21，否則渲染原本的 `{ADVICE_CARD_XREF_TO_SUMMARY}`。
- `<p>` 的 class 是 `text-xs text-neutral-400`，位置在 `space-y-3 border-t` 容器第一個子元素。
- `page.tsx` 不含 W-21 字面。

**RC-1050 負面子字串**
- 我逐項比對任務單與風控列表，測試清單完整，沒有漏項：指路 9 項、那五項、範圍與條數、原因與資料、恢復暗示、方向與動作、上限清單、弱化與重述，全部都在。
- 數字用 `/[0-9０-９%％]/` 斷言 0 筆。
- 正面五項、`toBe` 逐字、互不包含（原句、W-20、W-12a、W-12b、W-13）、單一來源、`HELD_ACTION_LABELS.insufficient_data === "資料不足"` 與 `INSUFFICIENT_DATA_NO_EVALUATION === "本次不提供操作評估"` 的釘住都有。
- 常數已加進 `componentWordingScan.test.ts` 的禁用詞與「即時」掃描清單。

**RC-1051 斷言**
- fixture 共 10 組：持有與候選各 5 組，涵蓋路徑 A、B 有對向、B 無對向且有 `violated`、C、C 加 `context_notes`。
- 所有組的 `blocked_notices` 與 `downgrade_notices` 都是空陣列，`confidence` 都是 `low`。
- 每組在 `usable`、`unusable`、`null` 三個狀態下都斷言：
  - W-21 是容器第一個子元素；
  - W-21 整頁恰好出現 1 次；
  - class 正確；
  - 祖先只有一個 `<details>`；
  - 各狀態的 W-21 節點相同；
  - 不含原句；
  - 操作摘要輸出與 `usable` 相同；
  - 決策卡的 `OPERATION_REFERENCE_DISCLAIMER` 在 `<details>` 外；
  - 5.1 最後一列五個元素與 `usable` 時相同；
  - 命中規則標題與跳過清單一定渲染；
  - W-20 與 W-21 各出現 1 次；
  - 違反列與換成 `hold` 的對照組逐字相同；
  - 沒有 blocked 或降級區塊。
- 判定狀態只涵蓋現有三種，檔頭註明 `empty`、未知值由 F-2 補，`gap` 由 F-3 補，符合 RC-1051 第 2 項。

**RC-1059（RC-1072 更正版）**
- 第 1 條：`unusable` 時，決策卡含 `<p class="mt-2 text-xs text-neutral-400">${line1}</p>`。`line1` 是 `buildDecisionCardUnusableBarsLine1(KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE)` 的回傳值，而且不在 `<details>` 內。
- 我對照 `DecisionCard.tsx` 573～577 行，class 與渲染方式相符。
- 第 2 條：所有狀態下，決策卡與操作摘要的標題與小字逐字比對，又另外斷言兩個常數值。
- 兩條沒有為了變綠而改寫。

**RC-1082 三條斷言**
- 第 1 條：寫法是「每個標籤的每次出現，都必須在同一個 `<li>` 內，且在「命中規則方向」區塊範圍內，且該 `<li>` 含「（命中動作：」」，不是比次數。
- 「減碼參考」是「停損型減碼參考」的子字串，逐個出現位置檢查不受影響。
- 第 2 條：路徑 A、C 整頁不含 `insufficient_data` 以外的標籤，也沒有 `>命中規則方向</h3>`。
- 第 3 條：路徑 B 的區塊存在，含「（命中動作：」，且至少印出一個標籤，防止空轉。
- 另有一個 helper 自測，證明放在 `<p>` 裡的標籤會被判為違規。
- fixture 的 `name`、`explanation`、`weight_meaning` 不含任何 `HELD_ACTION_LABELS` 值，檔內有測試斷言。測試也把 skipped 與 limits 的文字一併檢查。

**測試不是空轉**
- 實作者做過變異測試：選句函式永遠回 null，33 個測試失敗。
- 我讀碼確認過的防空轉設計：
  - `FIXTURES` 長度 10 的斷言；
  - 標籤至少印出一個的斷言；
  - helper 自測；
  - RC-1050 第 4 項負面子字串清單的正反雙向檢查。

**F-T13 自建 8 組 fixture：合理**
- ADR 補 2.8 之前的 F-T13（ADR-0045 第 829～835 行）規定的 fixture 清單是：持有 `reduce`、`take_profit`、`stop_loss`、`hold`、`add`、被降級的 `hold`、只有 `concentration_watch` 命中的 `hold`，以及候選 `add`。
- 實作者的 8 組逐項對應，而且是重用 `unusableBarsFixtures.ts` 既有的 `heldHold`、`heldReduce` 等函式，不是另起爐灶，所以不是另創新定義。
- 這 8 組都斷言：不是資料不足卡、`kind !== "no_action"`、不含 W-21、第一行逐字等於 `ADVICE_CARD_XREF_TO_SUMMARY`（C-4），在三個判定狀態下都成立。
- 此 PR 不處理 `unusable` 時的 W-19，那是 F-3 的範圍。

**唯讀權限判準常數**
- 未觸及。
- 我讀了整份 diff：`scripts/validate_agents.py` 不在變更檔案內，diff 的 +/- 行也沒有出現 `READONLY_AGENTS` 或 `READONLY_ALLOWED_BASH`。
- 受限於只能跑指定的三條指令，我用人工掃讀 diff 取代 grep。

### 問題清單

**`apps/stock-desk/frontend/app/position/[symbol]/__tests__/adviceXrefInsufficientW21.test.ts`**
- [可維護性][low] RC-1050 第 1 項寫的是在 `componentWordingScan.test.ts` 用 `toBe` 斷言逐字等於定稿，實際是放在新檔的 `describe("W-21 RC-1050: wording pins")`。`componentWordingScan.test.ts` 只加掃描清單。語意等價，不擋合併。建議 PR 說明一句帶過。
- [可維護性][low] C-2 用 `<= 3` 而不是 `=== 3`。依 RC-1051 第 7 項「不得多於 base」，這樣寫合規。若要更嚴，可改 `toBe(3)`，非必要。

**`apps/stock-desk/frontend/app/lib/adviceWording.ts`**
- [可維護性][low] `_verdict` 目前沒有被使用，這是為了 C-3 簽名與 F-3 接線而保留，實作者交件已說明，可接受。

**`apps/stock-desk/frontend/app/position/[symbol]/page.tsx`**
- 無問題。

## 驗證

- 我實際執行的指令：`git log --oneline 0ba3d601..4b6dfeae`、`git diff --stat`、`git diff`（均如指定，沒有改動）。
- 我用 Read 與 Grep 讀過：
  - 風控 RC-1045～RC-1055 重發版與 RC-1080～RC-1084 裁示；
  - 任務單的 RC-1059、RC-1072、RC-1082 追加段；
  - ADR-0045 補 2.8、2.9、F-T13；
  - 實作交件；
  - `operationSummary.ts` 的 `buildOperationSummary` 守衛；
  - `DecisionCard.tsx` 573～577 行；
  - `adviceWording.ts` 的 W-12a、W-12b、W-13 常數；
  - `page.tsx` 的 `"insufficient_data"`；
  - `unusableBarsFixtures.ts` 的 8 個函式。
- 我沒有執行測試、tsc 或 build，也沒有讀 `.env*` 或 `backend/data/`。
- 風險與提醒：
  - 測試通過的數字（127 檔、3576 測試）來自實作者回報，我沒有獨立重跑。
  - 表單類字面比對（例如 `<span class="inline-block rounded-md ...">` 標題 class）屬於脆弱寫法，但這是 RC-1059 要求逐字鎖定的設計，且實作者回報已全綠。

## 下一步

1. coordinator：此 PR 可進 CI。CI 綠燈與 qa-e2e 為合併前必要條件。
2. qa-e2e：375 與 1280 兩種寬度實機驗收，工具缺席時走 `e2e-fallback` skill。
3. coordinator：依 RC-1052 第 12 項，把第 3、6、8、9、10 項的結果與（無）快照 diff 送風控一次性核對。第 3 項（`6bd2b60c` 在 base 內）需 coordinator 用 git 確認後寫進 PR 說明。
4. tech-architect：RC-1084 查證（候選卡方向列使用持有模式動作標籤），不擋本 PR。
5. 不需 CEO 決策。

相關檔案（均在 worktree `/home/user/AICompany/.claude/worktrees/w21-xref-insufficient/apps/stock-desk/frontend/app` 之下）：
- `lib/adviceWording.ts`
- `lib/operationSummary.ts`
- `lib/__tests__/componentWordingScan.test.ts`
- `position/[symbol]/page.tsx`
- `position/[symbol]/__tests__/adviceXrefInsufficientW21.test.ts`

BLOCKING_ISSUES=false
