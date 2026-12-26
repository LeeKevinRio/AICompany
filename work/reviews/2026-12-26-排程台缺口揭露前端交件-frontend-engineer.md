# 排程台缺口揭露前端交件

- 審查者／交件者：frontend-engineer
- 日期：2026-12-26
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

排程台頁面的缺口揭露已完成並 commit，未 push、未合併。typecheck、test、build 通過；截圖用 mock 回應拍的，不是接真後端，仍需 qa-reviewer 審查與 qa-e2e 實機驗收。

## 實作摘要
- 新元件 `CashFloorGapNotice` 依序渲染 `lead`、`steps[]`、`footnotes[]`，每個字串一段。前端沒有自撰字面，沒有用清單元素，也不依內容判斷，所以後端換字時前端不用改。
- 位置在「尚未結算的賣出指令」區塊之後、歸屬語與 `page_summary` 之前。
- 樣式為 `text-sm`、`neutral-200`、獨立框線區塊，不收合。欄位缺失（舊後端）時整塊不渲染。
- ISO 日期沿用既有的 `withNoBreakDates` 包一層不換行的 span，避免手機上日期被拆行；文字內容不變。

## Commit 與變更檔案
worktree `/home/user/AICompany/.claude/worktrees/agent-a5a2838ac95ae4bea`，分支 `feat/playbook-gap-disclosure`，新 commit `1de2dd32`。以下路徑在 `apps/stock-desk/frontend/app/` 之下：
- `playbook/CashFloorGapNotice.tsx`：新增。
- `playbook/page.tsx`：掛載元件。
- `lib/types.ts`：新增 `PlaybookCashFloorGapNotice` 與選填欄位。
- `playbook/__tests__/CashFloorGapNotice.test.ts`：新增。涵蓋逐字與順序、編號不重複、五種模式加空帳冊、位置、樣式、欄位缺失、不在出清對話框內。

注意：我工作期間，同一個 worktree 有別人在改檔並提交了 `588a639a`（登記新增鍵與 ADR-0035 E-37）。我的 commit 疊在它上面，只加了上列 4 個檔。

## 驗證結果
- `npm ci`：依既有 lock 安裝，沒有新增依賴。
- lint：`package.json` 沒有 lint script，CI 的 frontend job 也沒有，所以沒跑。
- `npm run typecheck`：通過。
- `npm test`：149 個檔、4398 條全過。
- `npm run build`：成功。
- Playwright（mock `/api/playbook/today`，揭露字串取自 worktree 的 `wording.py`，比例填 30；其他欄位是 MOCK 佔位字）：

| 寬度 | 水平捲動 | 字級 | 段落與後端字串逐字相同 | page error |
|---|---|---|---|---|
| 1280px | 無 | 14px | 是 | 0 |
| 375px | 無 | 14px | 是 | 0 |

截圖：
- `/tmp/claude-0/s/335715294643/scratchpad/gap-notice/desktop.png`
- `/tmp/claude-0/s/335715294643/scratchpad/gap-notice/mobile-375.png`

## RC-2287 與已知限制
前端負責的部分沒有發現不符的地方（第 5、6 點由後端處理）。以下幾點供審查與驗收注意：
- `/today` 載入中或失敗時不顯示這塊，因為字面只來自後端；此時指令帳冊也不顯示。
- 375px 下整塊高約 614px，在 812px 高的首屏看不完，要往下捲（沒有收合或截斷）。
- 截圖只拍了 normal 模式、空帳冊、沒有待賣出區塊的情況。其他模式只有單元測試，有待賣出區塊時的實際版面沒有拍。
