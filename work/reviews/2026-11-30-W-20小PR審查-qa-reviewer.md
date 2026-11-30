# W-20 小 PR 審查

- 審查者：qa-reviewer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

W-20 小 PR（da662886..0227be59）審查結果：PASS，`BLOCKING_ISSUES=false`。

- 沒有 high 以上問題。
- 有 3 項 medium／low 的流程或覆蓋建議，都不擋件。
- 合併前仍需完成任務單第 17 項（風控一次性核對）和第 18 項（CI 綠燈、qa-e2e 375／1280 實機）。
- 我沒有跑測試。測試結果採交件所報（vitest 3420 項全過、tsc 零錯誤），未獨立重現。
- Codex 不可用，依 CEO #58 採單家審查。

## 各部門回報（qa-reviewer 逐項核對）

重點核對 1～7：

1. 字面與常數：成立。
   - `adviceWording.ts` 的 `ADVICE_OPPOSING_DIRECTIONS_NOTE` 逐字等於「本次同時命中方向相反的規則，無論上方操作摘要呈現的是什麼，這兩個方向的規則都已命中。」，全形逗號與句號都在。
   - 檔案位置符合 RC-1004，上方註解標明風控逐字審、不得再改。
   - JSX 只寫 `{ADVICE_OPPOSING_DIRECTIONS_NOTE}`，沒有留字面。
2. 顯示條件：成立。
   - 條件仍是 `hasOpposingDirections(advice) && (...)`，沒有讀 `barsUnusable`。
   - 位置仍在方向列表和 `has_conflict` 句之後，`className` 仍是 `mt-2 text-xs text-amber-300`。
   - `has_conflict` 句與同區其他字面沒有動。
   - `hasOpposingDirections` 定義沒有動，且 numstat 裡沒有 `AdviceCardView.test.ts`。
3. 註解：成立。
   - 新註解（`AdviceCardView.tsx` 約 :241-248）已無 "highest-weight" 和 "derived from"。
   - 它只說明「`hasOpposingDirections` 為真時顯示」「不依 `barsUnusable`」「刻意不描述 action 怎麼選出來」，沒有對 action 來源做宣稱。
   - 註解仍是英文。
4. RC-1005 第 1～13 項：全部到位，範圍限於本 PR 涵蓋的 `usable`、`unusable`、null。

| 項 | 對應 | 判定 |
| --- | --- | --- |
| 1 | `componentWordingScan.test.ts` 新增 `toBe` 逐字釘住 | 到位 |
| 2 | 同檔跑 `FRONTEND_FORBIDDEN_TERMS`、bare-realtime、額外詞與無 RC 編號／日期的掃描 | 到位（見 M-2） |
| 3 | 前六組方向相反，另有 defensive+neutral 與 constructive+neutral，`has_conflict` 皆為 true，且驗證 `hasOpposingDirections` 真假 | 到位 |
| 4 | 每組 × 狀態：恰好 1 次、無原句、位於方向區塊內且在列表之後、`className` 正確、各狀態逐字相同；非方向相反組兩句都不出現 | 到位 |
| 5 | constructive+neutral 的補充組 | 到位 |
| 6 | 第 2 組 D-1 降級提示與 W-20 並存且逐字 | 到位 |
| 7 | 渲染與原始碼雙重鎖，原句消失 | 到位 |
| 8 | 單一來源：原始碼含常數名稱，不含 W-20 字面 | 到位 |
| 9 | 14 個負面子字串 | 到位 |
| 10 | `has_conflict` 句逐字，且緊接在 W-20 之前 | 到位（比「順序在前」更嚴） |
| 11 | `hasOpposingDirections` 既有測試零差異 | 到位 |
| 12 | `barsUnusable` 真假各渲染一次，W-20 節點相同 | 到位 |
| 13 | 快照零變更 | 到位（numstat 無 `.snap`） |

   - F-T15 範圍正確：只涵蓋 `usable`、`unusable`、null，並以 `page.tsx` 的 `barsUnusable` 推導式原始碼斷言，證明 usable 與 null 都對應 false。
   - `empty`、未知值、`gap` 依 RC-999 留給 F-2、F-3，測試檔頭已寫明。這不算缺漏。
5. `componentWordingScan.test.ts:1181` 的改寫：屬正當的「對應測試」改寫，沒有削弱保護。
   - 原斷言是 `toContain(原句)`，釘住的正是被 RC-995 判為錯誤的那句。RC-1005 第 7 項要求原句消失，不改就會紅燈，所以這是必要改寫。
   - 同一行沒有變弱：現在是 `not.toContain(原句)` 加 `toContain("{ADVICE_OPPOSING_DIRECTIONS_NOTE}")`。
   - 原本「這個位置有一句指涉操作摘要的揭露」的保護沒有消失，改由 `toBe` 逐字釘住和新測試檔承接。
   - 同一 `it` 的 C5 斷言（`buildAttributedHeadline` 等回流即紅燈）沒有動。
   - 流程上的瑕疵見 L-1。
6. 範圍：成立。
   - 只動 4 個檔案：`AdviceCardView.tsx`（7+/13−）、`adviceWording.ts`（9+）、`componentWordingScan.test.ts`（26+/2−）、新測試檔（266+）。
   - 沒有 `.snap` 異動，也沒有後端或 `page.tsx` 異動。
7. 這句以外的輸出：零差異。
   - `AdviceCardView.tsx` 的 diff 只有 import 一行、註解和那個 `<p>`。
   - 渲染結果除了這句的文字之外沒有結構變化：條件、標籤、class 不變。
   - 原句與新句都不依 `barsUnusable`，所以各判定狀態下變動的只有這一句。

## 問題清單

### high
無。

### medium
- **M-1**：[可維護性]（`adviceOpposingDirectionsNoteW20.test.ts`）fixture 名稱寫「held」「candidate」，但 `AdviceCardView` 沒有這個 prop，兩者只是標籤。
  - 檔頭已誠實揭露，RC-1005 第 3 項也只要求七組內容。
  - 建議之後 F-2、F-3 補測試時，若分支會影響渲染就改測 `page.tsx` 層。不擋件。
- **M-2**：[Edge case／驗證缺口] RC-1005 第 2 項要求確認 `adviceWording.ts` 的後端掃描（`test_advice_wording_frontend`）有掃到新常數，並把結果寫進 PR 說明。
  - 交件只寫了 pytest 47 passed 和前端測試新區塊的掃描，沒有說明後端掃描是否實際涵蓋新常數。
  - 前端測試已用 `FRONTEND_FORBIDDEN_TERMS` 直接掃常數值，實質風險低。
  - 建議 PR 說明補一句：後端掃描是否涵蓋、結果為何。這是文件補件，不改 code。

### low
- **L-1**：[流程]（`componentWordingScan.test.ts:1181`）任務單第 4 項與 RC-1007 要求「他處命中先回報風控」。
  - 交件已揭露並標明請風控裁示，但實作者已先改寫。
  - 我的判斷是它屬於「對應測試」，不是「他處對結論來自權重較高一方的宣稱」，不觸發 RC-1007。
  - 建議在第 17 項的風控一次性核對中明列此項，由風控確認。
- **L-2**：[風格] `componentWordingScan.test.ts` 的 import 把 `ADVICE_OPPOSING_DIRECTIONS_NOTE` 插在 `ADVICE_EVALUATION_ROW_UNUSABLE_BARS` 之前，字母序略亂，純排版。
- **L-3**：[可維護性]（新測試檔）「顯示條件只有 `hasOpposingDirections`」的防漂移斷言，是用 regex 排除 `?`、`action` 等字樣的原始碼掃描，對格式化較敏感。
  - 目前成立，未來註解或排版調整時可能誤報。這是偏嚴的方向，可接受。

## 驗證

- 已讀：兩份 skill、任務單、風控逐字審 RC-1000～RC-1007（含 RC-1004、RC-1005 的 13 項斷言、RC-1006）、交件檔、ADR-0045 補充一（補 2.1 第三列、F-T15、K-22 的 grep 條目），以及 worktree 內 `AdviceCardView.tsx` 的 100～270 行。
- 已執行指令：`git diff --numstat da662886 0227be59` 與 `git diff da662886 0227be59`，照原樣。
- 另用 Grep 只對 `componentWordingScan.test.ts` 單一檔案確認 `assertNoForbiddenTerms`、`findBareRealtimeClaims`、`FRONTEND_FORBIDDEN_TERMS` 已 import。
- 未跑測試、未跑 `/review`（Codex 不可用，依 CEO #58 單家）。
- ADR 核對：補 2.1 第三列（所有判定狀態、三分支同一句、顯示條件與位置不變）、補 2.3 W-20 小 PR 範圍、F-T15、K-22 都和 diff 相符。
- 唯讀權限判準常數：
  - 本 diff 的 4 個檔案都在 `apps/stock-desk/frontend/` 下。
  - 兩道機械檢查（`scripts/validate_agents.py` 檔名、`READONLY_AGENTS|READONLY_ALLOWED_BASH` 字樣）依指令限制無法另行執行。我以全 diff 與 numstat 人工確認：未觸及 `scripts/validate_agents.py`，diff 內也沒有這兩個常數字樣。
  - 判定：未觸及。
  - 沒有 shadow 定義、沒有常數值異動、沒有 agent 成員異動，也沒有 ADR 需求。
- 受限於指令限制，這項是人工比對的結果，不是 grep 輸出。

## 下一步

1. 實作者（frontend-engineer）：PR 說明補 M-2 的後端掃描說明；L-1 在風控一次性核對時明列。
2. coordinator：把交件附件送風控做第 17 項核對（特別是 `componentWordingScan.test.ts:1181`）。
3. qa-e2e：這是 UI 變更，在 375／1280 實機確認換行後可讀、樣式與原句相同（走 `e2e-fallback`）。
4. 合併後依第 19 項結案 RC-995。

## Verdict
PASS
BLOCKING_ISSUES=false
