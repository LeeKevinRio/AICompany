# 買單成交狀態頁面可見性查證（RC-1916 第二題前提）

- 審查者：frontend-engineer
- 日期：2026-12-14
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
部分可以。CEO 能從頁面看到「帳冊有列出、狀態為待結算」的買單，但有三個缺口：頁面不能保證列出前幾天未結算的買單；同批買單並列時，列上看不出批次編號；結算區只列出上一輪結算後仍未結算的線。前端沒有做日期過濾，所以帳冊實際涵蓋哪些日期，取決於後端 `data.directives` 的內容。這一點前端查不到，我也沒有讀後端。

## 各部門回報（frontend 事實，唯讀，無改檔）

**1. 前幾天發出、尚未結算的買單在哪裡看得到**
- 帳冊 `DirectiveLedger` 只渲染 `data.directives`（`app/playbook/page.tsx:211-217`、`DirectiveLedger.tsx:108-136`）。
  - 元件沒有任何日期過濾。只有 `sortDirectiveLines` 排序，依規則優先序再依 symbol，見 `lib/playbookView.ts:169-178`。
  - 列的範圍是否含過去日期，由後端決定。前端型別註解只寫 `directives: PlaybookDirectiveLine[]`（`lib/types.ts:1863`），沒寫涵蓋日期。
- 每列的「依據資料日／預定執行日」顯示在 `DirectiveLedger.tsx:51-55`（`parts[4]`、`parts[5]`、`parts[6]`）。若帳冊含舊列，CEO 能從預定執行日分辨。
- 結算區 `SettlementPanel`（`page.tsx:223`、`SettlementPanel.tsx:12-44`）：
  - `settlement` 為 null 時整塊不渲染（`:13`）。
  - 列 `settled`（本輪已結算，`:25-31`）和 `unsettled`（`:33-41`，格式為 `line｜reason`）。
  - `unsettled` 是「T+1 結算跑完後仍未結算」的線（`types.ts:1756-1776`、`SettlementPanel.tsx:4-10`）。
  - `unsettled` 的每一項不是帳冊那種狀態徽章。畫面上只有後端組好的 `line` 字串加 `reason`，沒有前端自己的「待結算」字樣。
  - `warnings` 逐字渲染，內含每條未結算線的原因，最後一句是結算摘要（`:19-23`）。摘要詞彙見 `playbookView.ts:200-201` 註解：「成交 N 筆、未成交（MISSED）N 筆、未結算 N 筆」、「維持待結算狀態」。
- 其他在途清單：`pending_exit_directives`、`entry_before_exit_directives`、`entry_before_exit_blocked_directives`（`types.ts:1889-1900`）是賣單／W-B 類，不是買單。註解寫明「No view renders them yet」。待出清區塊 `PendingExitBlock`（`page.tsx:152`）只處理緊急出清賣單。
- 持倉快照 `PositionSnapshotTable`（`:62-86`）每批顯示 symbol、第 N 批、成本、收盤、未實現%、高點。
  - 型別有 `status`（planned／open／closed／skipped，`types.ts:1963`），但表格不渲染它（`PositionSnapshotTable.tsx:68-86` 無 status 欄）。所以「已發出但未成交的批」不會在快照中標示。

**2. 每張買單狀態顯示在哪裡**
- 只在帳冊列：`DirectiveLedger.tsx:43-45`，小徽章 `directiveStatusLabel(directive.status)`。
- 對應字樣見 `playbookView.ts:205-213`：pending 顯示「待結算」，executed 顯示「成交」，missed 顯示「未成交（MISSED）」。
- 徽章位置在列首行，緊接「規則 X」和「動作・股數・規則」之後。
- 徽章為同一樣式的中性灰（`bg-neutral-800 text-neutral-300`），三種狀態無色彩區分。

**3. 同批買單再次出現，能否看出前一張仍未結算**
- 兩列並列的前提是後端把兩列都放進 `data.directives`。前端渲染 key 含 `batch_no`（`DirectiveLedger.tsx:131`），表示允許同 symbol 同批多列。
- 列上能看到的批次資訊，只有後端 `directive.line` 的第 0 段，也就是 `symbol batch`（`playbookView.ts:183-185` 註解，`DirectiveLedger.tsx:41` 的 `parts[0]`）。
  - 格式依該註解為 `symbol batch`，我沒有核對後端實際字串。若確實帶批次編號，兩列會並列顯示相同編號。
  - 前端沒有任何地方把「同批前一張仍待結算」做對照、標記或警示。
  - 排序以規則優先序為主，同規則才依 symbol。同批兩張不保證相鄰，也沒有依日期分組（`playbookView.ts:169-178`）。
- 兩張並列時，CEO 能靠各列的「預定執行日」（`:52-54`）和狀態徽章（`:43-45`）自行比對。

**4. 結論**
CEO 能在一個條件下分辨「已發出、系統尚未記為成交的買單」：該買單所在的列有被後端放進帳冊。滿足時，位置在帳冊列的狀態徽章「待結算」（`DirectiveLedger.tsx:43-45`），旁邊可看預定執行日（`:52-54`）。

缺口如下：
1. 帳冊是否包含前幾天的未結算列，前端無法保證，也沒有「過去未結算」的區段或標題。標題固定為「今日指令帳冊」（`:121`），這一點與「含過去列」語意可能不一致。
2. 結算區只列「本輪結算後仍未結算」的線，不是全部已發出買單。`settlement` 為 null 時整塊不顯示（`SettlementPanel.tsx:13`）。
3. 「同批買單再次出現」沒有前端的批次對照或警示。能否看出，取決於後端 `line` 是否帶批次編號，以及兩列是否同時回傳。
4. 帳冊在沒有歸屬語時整塊不渲染（`playbookView.ts:238-240`、`page.tsx:211`）。此時帳冊上的待結算徽章也看不到。
5. 持倉快照不顯示批次 status（`PositionSnapshotTable.tsx` 無此欄），所以快照無法補上「已發出未成交」的訊號。

## 驗證
純讀取。已讀檔案：`DirectiveLedger.tsx`、`SettlementPanel.tsx`、`page.tsx`、`PositionSnapshotTable.tsx`、`lib/playbookView.ts`、`lib/types.ts`。未讀後端，未讀 `.env*`，未跑 lint／build。
- 待後端查證的部分：`data.directives` 實際涵蓋日期、`directive.line` 的批次字串是否帶編號。這兩點建議交 dev-lead 確認。

## 下一步
- 請 dev-lead 確認 `/today` 的 `directives` 是否含過去日期的 pending 列，以及 `line` 第 0 段是否含批次編號。
- 若 CEO 需要「前幾天未結算買單」的明確位置，需 art-lead 出規範，再由我實作。
- 本次未定任何面向使用者的字面。日後新增相關文案需走 risk-compliance-officer。
