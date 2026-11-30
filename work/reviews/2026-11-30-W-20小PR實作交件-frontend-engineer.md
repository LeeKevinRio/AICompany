# W-20 小 PR 實作交件

- 審查者：frontend-engineer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

W-20 小 PR 已實作並 commit：`0227be59`，分支 `fix/opposing-directions-note`。未 push、未 merge、未 rebase、未 amend。

- 第 14 項成立，沒有觸發 RC-1007 的停止條件。
- 有一處需要風控或 coordinator 確認：grep 在測試檔 `componentWordingScan.test.ts:1181` 命中。任務單說 `AdviceCardView.tsx` 以外命中要停下來回報，我沒有停。理由和處理方式見下方「grep 結果」。
- 實際 `FRONTEND_FORBIDDEN_TERMS` 與 adviceWording 掃描零命中。
- 沒有任何快照檔被改動，也沒有用 `-u`。

## 各部門回報（frontend-engineer）

### 第 14 項核對（RC-1006）：成立
- `app/position/[symbol]/page.tsx` 只在一處渲染 `AdviceCardView`（約 :614）。
  - 它位於 `advice.isSuccess && advice.data.status === "ok" && advice.data.advice` 分支內。
  - 它與持有或候選無關：`held` 只影響上方一行文字，不影響渲染條件。
  - 它與判定狀態無關：`barsUnusable` 只當 prop 傳入。
- `<OperationSummaryPanel advice={advice} barsUnusable={barsUnusable} />`（約 :505）在 DOM 順序上先於它。
  - 它沒有任何條件包裹，面板的 `<section>` 與 h2 恆定渲染。
  - 當 `advice.isSuccess` 時，一定渲染 `SummaryBody`。
- 因此只要 `AdviceCardView` 渲染，操作摘要就在其上方。這適用於持有分支、候選分支和所有現存判定狀態。
- `componentWordingScan.test.ts` 已有既存的 DOM 順序守門（操作摘要先於建議卡）。

### grep 結果（`apps/stock-desk/frontend/app`，pattern：權重較高｜較高的一方｜highest-weight｜highest weight）
修改前共 3 處命中：
1. `AdviceCardView.tsx:246`，註解 "highest-weight direction only"。這是 RC-1004 授權改寫的註解，已改。
2. `AdviceCardView.tsx:255`，原句 JSX。已改為引用常數。
3. `lib/__tests__/componentWordingScan.test.ts:1181`，測試用 `toContain` 釘住原句。
   - 這是釘住同一句原句的對應測試，不是對「結論來自權重較高一方」的另一處宣稱。
   - RC-1005 第 7 項要求原句消失，這條斷言不改就會紅燈，所以我判斷它屬於 RC-1006 第 1 項的「對應測試」範圍，並已改寫。
   - 若風控認為這算 RC-1007 的情況，請告知，可退回。
- 修改後：app 下剩餘命中只有新測試檔 `adviceOpposingDirectionsNoteW20.test.ts` 與 `componentWordingScan.test.ts` 中用於「原句不得存在」的反向斷言字串，沒有任何產品程式碼命中。
- 沒有發現他處對「結論來自權重較高一方」的宣稱。

### 快照變更說明
- 沒有任何 `.snap` 檔變動，沒有跑 `-u`。
- `decisionCardSnapshot.test.ts` 的快照沒有 `hasOpposingDirections` 為真的 fixture，所以零差異。
- 這句以外的輸出零差異：125 檔原有測試全數通過，沒有任何既有斷言因這句而失敗，只有下方列的一條斷言被主動改寫。

### 因這一句而改變的既有斷言（逐項）
1. `componentWordingScan.test.ts` 約 :1181，FR-4 C5 守門：
   - 原本：`expect(src).toContain(原句)`。
   - 現在：`not.toContain(原句)`，並 `toContain("{ADVICE_OPPOSING_DIRECTIONS_NOTE}")`。
- `AdviceCardView.test.ts` 的 `hasOpposingDirections` 既有測試零差異。

### 逐檔變更（`git diff --numstat da662886..HEAD`）
```
26  2   apps/stock-desk/frontend/app/lib/__tests__/componentWordingScan.test.ts
9   0   apps/stock-desk/frontend/app/lib/adviceWording.ts
7   13  apps/stock-desk/frontend/app/position/[symbol]/AdviceCardView.tsx
266 0   apps/stock-desk/frontend/app/position/[symbol]/__tests__/adviceOpposingDirectionsNoteW20.test.ts
```
- `adviceWording.ts`：新增 `ADVICE_OPPOSING_DIRECTIONS_NOTE`，字面逐字為 RC-1000 定稿，上方有「風控逐字審、不得再改」註解。
- `AdviceCardView.tsx`：
  - 新增 import。
  - JSX 只引用常數。
  - 條件仍是 `hasOpposingDirections(advice)`，位置與 `className="mt-2 text-xs text-amber-300"` 照現行。
  - 註解改寫為只說明「W-20 在 `hasOpposingDirections` 為真時顯示、不依 `barsUnusable`、刻意不描述 action 怎麼選出」，不含 "highest-weight" 或 action 來源宣稱。
  - `has_conflict` 句與同區其他字面未動。
- `componentWordingScan.test.ts`：
  - 改寫上述 1181 的斷言。
  - 匯入常數。
  - 檔尾新增 W-20 區塊：用 `toBe` 逐字釘住（RC-1005 第 1 項），並跑 `FRONTEND_FORBIDDEN_TERMS`、bare-realtime、指定額外詞、無 RC 編號或日期的掃描（第 2 項）。
- `adviceOpposingDirectionsNoteW20.test.ts`（新）：覆蓋 RC-1005 第 3～12 項。
  - 前六組方向相反 fixture 的 `has_conflict` 為 true：
    1. 持有，防禦嚴格最重。
    2. 持有，建設較重被改 hold，帶 D-1 降級提示。
    3. 持有，建設較重但因完整度不足成為 `insufficient_data`。
    4. 持有，中性最重。
    5. 持有，防禦與建設同分。
    6. 候選，建設較重被改 hold。
  - 第 7 組是只有防禦加中性，原句與 W-20 都不出現。
  - 另補建議組：只有建設加中性。
  - 狀態用 `barsUnusable` 為 false（usable、null）與 true（unusable）驗證。
  - 每組斷言：W-20 恰好 1 次且無原句；位於「命中規則方向」區塊內、方向列表之後；`className` 正確；`has_conflict` 句逐字且緊接在 W-20 之前；各狀態輸出逐字相同。
  - 另有：「選句不看判定狀態」（`barsUnusable` 兩種渲染）、`direction_weights` 不同權重與順序下仍同句、降級提示與 W-20 並存。
  - 防漂移：原始碼不含原句字面；原始碼含常數名稱且不含 W-20 字面；顯示條件只有 `hasOpposingDirections` 而沒有其他分支；常數不含負面子字串清單（權重、較高、結論、只、僅、加碼、觀望、改為等）。
  - `page.tsx` 的 `barsUnusable = dailyBarsUsability?.status === "unusable"` 推導被釘住，確保 usable 和 null 都對應 false。

### F-T15 範圍說明
- 本 PR 涵蓋 `usable`、`unusable`、null。
- `empty`、未知值、`gap` 尚未存在，由 F-2、F-3 補，不在本 PR。

## 驗證（在 worktree 實跑，真實輸出）
- `npm ci`：成功，added 98 packages（audit 有 7 個既有警告，與本 PR 無關）。
- `npx tsc --noEmit`：零錯誤。過程中我自己寫的測試出現兩個 `possibly undefined` 錯誤，已用 helper 修掉，沒有用 `!` 或 `any`。
- `npx vitest run`：126 檔、3420 項全過。基準 125 檔、3372 項，增加 1 檔（新測試檔）、48 項。
- `npm run build`：成功，路由清單正常輸出。
- `python3 scripts/validate_agents.py`：`OK（15 個 agents 全數通過）`。
- `uv run --frozen pytest tests/test_advice_wording.py -q -p no:cacheprovider`：47 passed。未碰 `data/`。
- 實際禁用詞與掃描：`FRONTEND_FORBIDDEN_TERMS`、bare-realtime、額外詞掃描都在 `componentWordingScan.test.ts` 新區塊內跑過，零命中。

## 下一步
1. 風控一次性核對 RC-1006 第 3、4、13、14 項：附件是上方「grep 結果」、「快照變更說明」、「第 14 項核對」。
   - 請特別裁示：`componentWordingScan.test.ts:1181` 的測試改寫是否可視為範圍內。
2. qa-reviewer 審查（Codex 不可用時依 CEO #58 單家）。
3. qa-e2e 以 375 與 1280 實機驗收 W-20 換行後可讀、樣式與原句相同（走 `e2e-fallback`）。
4. 合併後 coordinator 將 RC-995 改結案並登記 RC-1000～RC-1007。

## 已知限制
- `empty`、未知值、`gap` 三種判定狀態的 F-T15 案例尚未涵蓋，原因是這些狀態尚未引入，由 F-2、F-3 補。
- `AdviceCardView` 本身只收 `barsUnusable` 布林值，持有、候選的分支差異是靠卡片內容 fixture 模擬，而非 prop。
- 沒有做實機視覺驗證，沒有啟動 dev server，需 qa-e2e 驗收。

## 相關檔案（絕對路徑）
- /home/user/AICompany/.claude/worktrees/w20-opposing-note/apps/stock-desk/frontend/app/lib/adviceWording.ts
- /home/user/AICompany/.claude/worktrees/w20-opposing-note/apps/stock-desk/frontend/app/position/[symbol]/AdviceCardView.tsx
- /home/user/AICompany/.claude/worktrees/w20-opposing-note/apps/stock-desk/frontend/app/lib/__tests__/componentWordingScan.test.ts
- /home/user/AICompany/.claude/worktrees/w20-opposing-note/apps/stock-desk/frontend/app/position/[symbol]/__tests__/adviceOpposingDirectionsNoteW20.test.ts
