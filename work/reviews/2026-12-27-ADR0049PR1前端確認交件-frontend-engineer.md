# ADR-0049 階段一 PR-1 前端確認交件

- 審查者／交件者：frontend-engineer
- 日期：2026-12-27
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 實作摘要
前端產品碼零 diff 的前提成立，沒有改任何產品碼。只新增一個元件測試並 commit。
- worktree：`/home/user/AICompany/.claude/worktrees/agent-ae070499455a2cd91`
- 分支：`feat/adr0049-stage1`
- commit：`cf834914`（父 commit 為 `2016b49d`），未 push、未合併，工作樹乾淨
- 依你的指示，沒有改後端、API 型別，沒有啟動後端。

## 變更檔案
- `apps/stock-desk/frontend/app/playbook/__tests__/LongSentences.test.ts`：用長 sentinel 字串（含負數）渲染排程台，確認 `warnings` 與 `rule_summary` 全文存在，且該段落及其祖先沒有 `truncate`、`line-clamp`、`overflow-hidden`、固定高度、`whitespace-nowrap`、`break-all` 這類 class。我暫時在 `page.tsx` 加 `truncate` 時，有 2 個案例轉紅，還原後全過。

## 1. 零 diff 前提（成立）
以下路徑相對於 `apps/stock-desk/frontend/`。

| 欄位 | 位置 | 渲染方式 |
|---|---|---|
| `cash_floor_gap_notice` | `app/playbook/page.tsx:159`、`CashFloorGapNotice.tsx:20-26` | 依後端順序逐段輸出，只把 ISO 日期包成不斷行的 span |
| `warnings` | `page.tsx:183-194` | 逐條輸出 |
| `rule_summary` | `DirectiveLedger.tsx:53` | 原樣 |
| 規則說明（含 IRON1） | `RuleSetConfirmPanel.tsx:97-101` | `rules[].text` 原樣 |
| 出清回執 `warnings` | `ExitReceiptBanner.tsx:44-49` | 原樣 |
| 結算 `warnings` | `SettlementPanel.tsx:19-23` | 原樣 |

沒有寫死任何相關字面，也不依段落順序做判斷。

有一處內容比對，需讓你知道：`app/lib/playbookView.ts:302-308` 的 `visibleWarnings` 會濾掉與 `fast_market.carried_note` 完全相等的那一條。這是兩個後端欄位互相比對，用來避免快市說明重複顯示，是既有邏輯，不含字面，新句子不受影響。我判定不算違反前提。

## 2. 測試與 fixture 的舊句
沒有找到，不需更新任何字面。「沒有扣掉」「目前有缺口」「2026-12-11 查證」「即使沒有上面的缺口」「沒有計入總資產」「本批不進場」都沒有命中。`2026-12-11` 只出現在不相關的日期值、註解與檔名。`CashFloorGapNotice.test.ts` 用的是 sentinel。

## 3. 截斷與斷行
**截斷與重疊：沒有。** 讀碼確認上表各處都沒有截斷類 class 或固定高度。`PositionSnapshotTable` 的 `whitespace-nowrap` 只在表格欄位，不承載這些新句。

另做了靜態版面量測（不是實機驗收）：
- 做法：元件靜態渲染，套 `next build` 產出的 CSS，字面由 `wording.py` 常數取出後代入示意數值。
- 環境：Google Chrome 159。寬度為 320–800px 逐 1px，另加 1440px。
- 範圍：一般與未確認兩個模式，含規則說明、缺口揭露、14 條 `warnings`（最長 455 字）、`rule_summary`。
- 結果：沒有水平捲動、段落裁切或重疊。結算區塊與出清回執沒有量，只讀過碼。

**負號（RC-2445）：沒有斷行。** `-17,932`、`-35.9%` 在所有寬度都在同一行。字面中負號前是空格，Chrome 不會在「-」和後面的數字之間斷行。不需要改樣式。Firefox 與 Safari 沒有實測。

**日期會斷行（需裁示）。** `warnings` 與 `rule_summary` 裡的 ISO 日期在窄螢幕會從連字號處拆開，例如「2026-／12-28」。360、375、390px 都出現，320–800px 的 481 個寬度中有 300 個出現，1440px 沒有。
- 這不在 RC-2445 的範圍（只要求負號），字也沒有少。
- 原因是這兩處沒有套用既有的 `withNoBreakDates`。缺口揭露與逐列註記有套。
- 我沒有改，因為這會打破產品碼零 diff。

## 驗證結果
- `npm ci`：完成（原本沒有 `node_modules`）。
- `npm run typecheck`：通過，加入新測試後也通過。
- `npm test`：150 個檔案、4401 個測試全過。加新測試前是 149 個檔案、4398 個。
- `npm run build`：成功，8/8 靜態頁。這是在加新測試前跑的，之後只多了測試檔。

## 需要 TA 或風控裁示
1. **日期斷行要不要處理。**
   - 甲（建議）：本 PR 不改，另記追蹤。
   - 乙：在 `page.tsx` 的 `warnings` 和 `DirectiveLedger.tsx` 的 `rule_summary` 套 `withNoBreakDates`。約兩三行，不增刪任何字元。代價是打破零 diff，而且它用正規式辨識日期，和「前端不解析字面」需要一併裁示。出清回執、結算、規則說明是否一起套，也要決定。

沒有需要改型別的地方。

## 給 qa-e2e 的畫面核對提示
- **缺口揭露**：`data-testid="cash-floor-gap-notice"`，常駐展開、`text-sm`、`neutral-200`，在所有模式（含空帳冊）都要在歸屬語上方。
- **IRON1**：只有「未確認」模式的「確認規則集」畫面會顯示。
- **要找的長句**：同日稍早買單那一句（含沒有批次編號的項目）、原因 4 的完整清單（多張買單）、估算句。確認句尾都看得到。
- **負數**：原因 1 與原因 6，在 360、375、390px 確認負號沒有和數字分開。
- **日期**：窄螢幕看到日期拆成兩行是上面第 1 點的已知現象。
- **畫面內容**：不得出現 `None` 或「第  批」。
- **結算與出清回執**：我沒有量版面，請實機補看。
- **表頭**：截圖照 `ui-delivery-checklist` 第 7 節附證據表頭。

## 已知限制
- 沒有做實機驗收、鍵盤 Tab 走查，只在 Chrome 量過版面。
- 量測腳本與截圖在暫存區，沒有進 repo：`/tmp/claude-0/s/335715294643/scratchpad/fe/measure.js`、`/tmp/claude-0/s/335715294643/scratchpad/fe/normal-360.png`、`/tmp/claude-0/s/335715294643/scratchpad/fe/normal-1440.png`。截圖裡的狀態列、歸屬語等是 sentinel 假字，不能當驗收證據。
