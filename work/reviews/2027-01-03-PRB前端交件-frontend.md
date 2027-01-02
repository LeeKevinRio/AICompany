# PR-B 前端交件（2027-01-03 D01）

- 審查者／交件者：frontend-engineer
- 日期：2027-01-03
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 結論
PR-B 前端已完成並 commit，未 push。HEAD `4bcae80565f…`（短碼 `4bcae805`），工作區乾淨。
typecheck 與 build 通過；`npm test` 為 4392 passed、**28 failed**。這 28 個同名失敗在基底 `eaebf830` 上也存在，不是本次造成，但全套不是綠燈。

## commit
- `2999c383` feat: 排程台前端常駐顯示近期帳冊判定紀錄並逐筆標示結算結果
- `4bcae805` test: 近期帳冊判定紀錄區塊與結算逐筆標示的前端測試

## 變更檔案
根目錄：`/home/user/AICompany/.claude/worktrees/prb-adr0051/apps/stock-desk/frontend/`
- 新增 `app/playbook/RecentSettlementsBlock.tsx`：只渲染後端字串，順序 heading、notes、rows、undated_note、undated_rows；缺欄位不渲染；日期用 `withNoBreakDates`。
- 改 `app/playbook/SettlementPanel.tsx`：已判定清單在 `line` 後另起段顯示 `result_text`（`text-sm neutral-200`）。為了分得出哪段屬於哪筆，已判定清單間距由 `space-y-1` 改 `space-y-2`，`li` 加 `break-words`。未結算清單沒動。
- 改 `app/playbook/page.tsx`：新區塊緊接 `<SettlementPanel>`，其他區塊未動。
- 改 `app/lib/types.ts`：新增 `PlaybookRecentSettlementKind`、`PlaybookRecentSettlementRow`、`PlaybookRecentSettlementsBlock`；`result_text`、`recent_settlements` 標為選填。
- 改 `app/lib/playbookView.ts`：只改註解。
- 新增測試 `app/playbook/__tests__/RecentSettlementsBlock.test.ts`、`SettlementPanel.test.ts`、`recentSettlementFixtures.ts`。字串取自 `wording.py`，已用一次性腳本比對全部對得到。
- 改 `app/playbook/__tests__/PlaybookPageStates.test.ts`：只新增一個 import 與一個 describe（TB-17）。

**既有測試的斷言沒有任何改動（沒有「原值 → 新值」）。**

## 驗證結果
typecheck：
```
> tsc --noEmit
（無輸出，無錯誤）
```
test（全套）：
```
 Test Files  4 failed | 148 passed (152)
      Tests  28 failed | 4392 passed (4420)
```
`app/playbook` 單獨跑為 16 檔、318 tests 全過。

build：
```
✓ Compiled successfully in 4.5s
✓ Generating static pages using 3 workers (8/8) in 371ms
├ ○ /playbook
```

### 28 個紅燈
- 分布：`notHeldHideLevels` 14、`decisionCardSnapshot` 12、`sectorMomentumCard` 1、`technicalSectionNormalLock` 1；多數是 snapshot 雜湊不符。
- 基底比對：用 `git archive eaebf830 apps/stock-desk` 取到暫存目錄跑。28 個名稱全部在基底的失敗清單內，本次沒有新增。基底那次另多 14 個失敗，推測是暫存副本缺 repo 其他檔案，未查證。
- 加 `TZ=Asia/Taipei` 結果相同。根因沒查。**CI 可能因此紅燈，建議合併前派人確認。**

## 自檢（ui-delivery-checklist）
- 對比與字級：新區塊全為 `text-sm`，`neutral-200`／`100`；結果用文字表達，不靠顏色。
- 不收合、不截斷、不分頁。
- 沒有 inline 色值、沒有捏造數據（假資料只在測試檔）、沒有動效。
- 沒有新增互動元素，所以沒有新的焦點或五態項目。
- 空、讀取失敗、只有無日期列等狀態由後端字串呈現，已有測試。載入中沿用頁面既有骨架屏。
- 版面（看過截圖）：375px、390px 無橫向溢出，長字串完整換行。
  - 證據表頭：commit `4bcae805`；兩個元件用測試假資料靜態渲染，套 production build 的 CSS（不是整頁、沒接後端）；headless Google Chrome，375／390px；2027-01-02 16:22 UTC（台北 01-03 00:22）。
  - 截圖：`/tmp/claude-0/s/335715294643/scratchpad/vis/frames.png`。渲染用的暫時測試檔已刪。

## 沒驗證到的事
- 沒有接真實後端實機看整頁；桌面寬截圖有產生（同目錄 `page.png`）但沒有打開檢視。
- 沒有走鍵盤 Tab；沒有和 `CashFloorGapNotice` 同頁看整頁版面。這些留給 qa-e2e（任務單 9.1）。
- 沒有跑 CI，也沒有跑後端任何檢查。

## 停下或沒做的項目
沒有因缺字面或需要改後端而停下。另有兩點請注意：
- 帳冊列的狀態徽章（`directiveStatusLabel`）仍寫「成交」「未成交（MISSED）」，和新的「帳冊判定…」說法不同。這是使用者可見文字，不在範圍內，沒有改；是否要統一請轉風控判斷。
- commit 的 Co-Authored-By 照你的指示寫 `Claude Fable 5.2`；本環境的系統提示給的是 `Claude Sonnet 5.6`。依「不 amend」沒有改，請你決定是否需要處理。

## 限制
單一瀏覽器（Chrome）；版面檢查只做了上述靜態渲染。
