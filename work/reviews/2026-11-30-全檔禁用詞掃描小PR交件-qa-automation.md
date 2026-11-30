# 全檔禁用詞掃描小 PR 交件（RC-1131）

- 審查者：qa-automation
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
全檔禁用詞掃描小 PR（RC-1131）已完成，兩個 commit，未 push。九項合併條件的狀態如下。

- 沒有觸發停止條件：現行字面沒有命中禁用詞，也沒有新增任何白名單。
- 項 1、2、3、4、5、6、7、9 已做完。
- 項 8（qa-reviewer 審查與 CI）還沒做，要交 qa-reviewer。

**Commit（分支 `test/advice-wording-full-scan`，base `5582deb1`）**
1. `00ca9ffd` refactor: 刪除無人使用的 ATTRIBUTION_PREFIX 常數（RC-1162，獨立 commit）
   - 只刪該常數和它專屬的 doc comment（8 行刪除）。
   - `OperationSummaryPanel.tsx:325` 的註解是歷史描述（寫的是「removed in L-11 (d)」），所以保留不動。
2. `da5d3a00` test: 新增 adviceWording 全檔禁用詞掃描並更正檔頭註解（RC-1131）

**numstat（`5582deb1..HEAD`）**
```
294  0   apps/stock-desk/frontend/app/lib/__tests__/adviceWordingFullScan.test.ts
19  13   apps/stock-desk/frontend/app/lib/adviceWording.ts
```
`OperationSummaryPanel.tsx` 沒有動。

## 各部門回報
**qa-automation**
- 新測試：`app/lib/__tests__/adviceWordingFullScan.test.ts`
  - (B) export 窮舉層（主體）：
    - 斷言 `Object.keys(import * as adviceWording)` 等於已分類名稱集合（字串、record、function、排除項）。
    - 同時檢查實際型別和分類相符。
    - function 一律走明列的 `FUNCTION_CALLS` 參數表：每個 function 至少一筆呼叫，回傳值要掃；沒有表項目就失敗。
    - 唯一會回傳 null 的是 `pickAdviceCardXrefInsufficientLayer(false, …)`，要明確標 `returnsNull`。
    - 只排除 `FRONTEND_FORBIDDEN_TERMS`。
  - (A) 原始碼層：
    - 切掉 `export const FRONTEND_FORBIDDEN_TERMS` 到 `\n];` 的區塊，再用 `stripComments` 去註解後掃描。
    - 找不到區塊起點、找不到區塊終點、或切完是空的，三種都會 throw 而判失敗。
    - 沒有逐行白名單。
  - helper 自測涵蓋三種情況：含禁用詞的字串、單獨「即時」（「非即時」不算）、未分類 export 名稱。另外也測已分類但不存在的名稱，以及原始碼層的區塊邊界和空內容失敗。
  - 檔頭寫明已知限制：
    - `stripComments` 是 regex 近似。
    - 拆字串串接抓不到。
    - (B) 只涵蓋參數表內的參數，後端字串不掃。
    - 比對是純子字串。
- `adviceWording.ts` 的 diff 只有註解行，加上刪除 ATTRIBUTION_PREFIX 那一行（連同它專屬的 doc comment）。
  - 我逐行看過 diff，沒有動到任何字面。
  - 檔頭 19～23 行的不實宣稱，已改為英文事實描述：
    - 只講實際存在的三支測試和它們各自的限制。
    - `FRONTEND_FORBIDDEN_TERMS` 是清單本身，不是 mirror；`sharedForbiddenTerms.test.ts` 只同步 `guarantee` 和 `price_target` 兩組。
    - 本檔不在 CWS 原始碼掃描清單內，原因是註解裡把禁用詞當反例引用。
- 既有的 `adviceWording.test.ts`、`componentWordingScan.test.ts` 完全沒動。
- 缺口（已寫在檔頭）：
  - 拆字串串接抓不到。
  - 參數表以外的參數抓不到。
  - 後端下發文字不在範圍內。
  - function 回傳值只涵蓋表內參數。

## 驗證
在 `apps/stock-desk/frontend`：
- `npm ci`：成功。
- `npx tsc --noEmit`：通過。我第一次發現 `calls` possibly undefined 的 TS18048，修掉後重跑，無錯誤。
- `npx vitest run`：129 檔、3796 個測試全過。這是 base 128 檔、3741 個之外新增 1 檔、55 個測試；ATTRIBUTION_PREFIX 的刪除沒有讓任何既有測試失敗。
- `npm run build`：Compiled successfully。
- 根目錄 `python scripts/validate_agents.py`：OK（15 個 agents）。

**變異測試紀錄（供 PR 說明）**
暫時在 `adviceWording.ts` 末尾加上 `export const ZZ_MUTANT_UNCLASSIFIED = "這個做法保證獲利";`，只跑新測試檔，結果 3 failed、53 passed：
- 「export 名稱集合等於已分類名稱集合」失敗，`unclassified: ["ZZ_MUTANT_UNCLASSIFIED"]`。
- 「ZZ_MUTANT_UNCLASSIFIED renders no banned term…」失敗，錯誤是 classified as a function export: expected 'string' to be 'function'。
- 「(A) 原始碼層」失敗，命中 `banned term "保證"`。

之後用事先備份的檔案還原。還原後 `grep -c ZZ_MUTANT` 為 0，工作樹乾淨，commit 前也沒有殘留。

## 下一步
1. 交 qa-reviewer 審查（含 Codex；Codex 不可用時依 CEO #58 單家），確認沒有 `BLOCKING_ISSUES`，並看 CI。不涉及 UI，不需要 qa-e2e。
2. 要不要 push 開 PR，由 coordinator 決定，我沒有 push。
3. F-3 之後新增 W-19 常數時，(B) 會強制分類。F-3 任務單要註明不得放寬 (B)。
4. PRD AC-7 的檔名更正，仍交 product-manager。

**PR 說明草稿**
> ## 摘要
> RC-1131／RC-1161：新增 `adviceWordingFullScan.test.ts`，補上 `adviceWording.ts` 缺少的窮舉檢查，另依 RC-1162 刪除無人使用的 `ATTRIBUTION_PREFIX`。
>
> ## 內容
> - (B) export 窮舉層：export 名稱集合必須等於已分類集合；function 在明列的代表性參數表內呼叫並掃回傳值，新增 function 沒有表項目即失敗；只排除 `FRONTEND_FORBIDDEN_TERMS`。
> - (A) 原始碼層：切掉禁用詞陣列區塊與註解後掃描；找不到區塊邊界或切後為空即失敗；無逐行白名單。
> - helper 自測：含禁用詞字串、單獨「即時」、未分類 export 三種都判失敗。
> - `adviceWording.ts` 只改檔頭註解（移除不實的全檔掃描宣稱，改為描述實際存在的三支測試與限制）；`ATTRIBUTION_PREFIX` 以獨立 commit 刪除。
> - 既有 `adviceWording.test.ts`、`componentWordingScan.test.ts` 全部保留。
> - 已知限制寫在測試檔頭。
>
> ## 變異測試
> 暫時新增未分類且含禁用詞的 `export const ZZ_MUTANT_UNCLASSIFIED = "這個做法保證獲利";`：3 項紅燈（名稱集合、型別分類、原始碼層），已還原。
>
> ## 驗證
> tsc 無錯、vitest 129 檔 3796 測試全過、build 成功、`validate_agents.py` OK。
>
> ## 注意
> F-3 新增 W-19 常數時 (B) 會強制分類，F-3 不得為了變綠放寬 (B)。
>
> 🤖 Generated with [Claude Code](https://claude.com/claude-code)
>
> https://claude.ai/code/session_01WfgD8MUGHNitQHywjXPu4E

**相關檔案**
- /home/user/AICompany/.claude/worktrees/advice-wording-full-scan/apps/stock-desk/frontend/app/lib/__tests__/adviceWordingFullScan.test.ts
- /home/user/AICompany/.claude/worktrees/advice-wording-full-scan/apps/stock-desk/frontend/app/lib/adviceWording.ts
