# rule_summary 帳冊顯示與 TOTAL_DEPLOY 呈現查證（RC-1861、RC-1869）

- 審查者：frontend-engineer
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
1. 帳冊上 rule_summary 是完整顯示、無截斷；尾端多接「｜」揭露段會完整出現，也不會被任何字串解析影響。
2. RuleSetConfirmPanel 與整個 app/ 都沒有畫出 TOTAL_DEPLOY 數值、total_deploy_set_at、total_deploy_source。只有一句固定說明文字提到「TOTAL_DEPLOY」這個詞，沒有數值。

## 各部門回報（frontend-engineer，唯讀搜尋 app/，未讀 .env*）
**題 1 rule_summary**
- 渲染處只有一處：`apps/stock-desk/frontend/app/playbook/DirectiveLedger.tsx:49`。
  `<p className="mt-2 text-sm text-neutral-400">{directive.rule_summary}</p>`
  - 字級是 text-sm，顏色是 text-neutral-400，上緣間距 mt-2。
  - 直接輸出字串，沒有 truncate、line-clamp、overflow-hidden、tooltip、title 屬性或收合元件。
  - 上層 `<li>` 在 DirectiveLedger.tsx:33-35，也沒有高度或溢位限制。
  - 所以 60～120 字的尾段會自然換行、全文可見，不會被切掉。
  - 該段沒有包 `withNoBreakDates`，也沒有加 break-words。純中文可正常換行。若尾段含很長的英文或數字串，可能撐出版面，這點我只從 class 推論，沒有實測。
- 有沒有解析 rule_summary 字串的邏輯：沒有。
  - 全 app 非測試碼中，rule_summary 只出現在 DirectiveLedger.tsx:49、型別定義 `app/lib/types.ts:1710`，以及 `app/lib/playbookView.ts:9` 的註解。
  - 「｜」切段只套用在 `directive.line`：`playbookView.ts:191-193` 的 `splitDirectiveLine` 做 `line.split("｜")`。DirectiveLedger.tsx:28 傳入的是 `item.line`，不是 rule_summary。
  - 所以 rule_summary 尾端加「｜」不會影響 splitDirectiveLine，也不會影響 parts[0..6] 的取值。
  - `collectRowNotes(item)`（DirectiveLedger.tsx:30）沒有出現 rule_summary。測試 `__tests__/RowNotes.test.ts:26` 與 `DirectiveLedgerStatusLabel.test.ts:29` 用 SENTINEL-SUMMARY 驗證它不參與狀態判斷與註腳。
  - 測試 fixture 的值是「規則全文」（`lib/__tests__/directiveLedger.test.ts:22`、`playbookView.test.ts:44`），沒有逐字比對 rule_summary 長度或格式的斷言。

**題 2 TOTAL_DEPLOY**
- 型別層有欄位，畫面層沒有使用。`app/lib/types.ts:2038-2041` 的 `/rule-set` 回應型別含 `cash`、`total_deploy`、`total_deploy_set_at`、`total_deploy_source`（皆為字串化 Decimal 或 null）、`as_of`。
- RuleSetConfirmPanel.tsx 中，`ruleSet.data.` 只用到 `rules`（:97）、`params`（:111）、`cap1_disclosure`（:125）、`deploy_ratio_pct`（:156）。`cash`、`total_deploy`、`total_deploy_set_at`、`total_deploy_source` 都沒被讀取。
- 面板上唯一提到 TOTAL_DEPLOY 的是 :155-157 的固定句：
  `這個金額同時設定為你目前可動用的現金；系統會以「此金額 ×${deploy_ratio_pct}」計算出部署資金（TOTAL_DEPLOY），之後每一批進場的股數都以這筆部署資金為基礎換算。`
  - 樣式是 text-sm text-neutral-300，常駐，位於資本額輸入欄下方。
  - 只代入比例（例如「70%」），沒有金額，也沒有設定時間或來源。
  - 輸入欄 label 為「資本額（TWD）」，在 :140-142。
  - 這句有逐字保護測試：`playbook/__tests__/RuleSetConfirmPanel.test.ts:43`。
- 全 app 非測試碼搜尋 total_deploy、TOTAL_DEPLOY、totalDeploy，只有 types.ts 與 RuleSetConfirmPanel.tsx:156 命中。
  - 部署資金或「因 rebalance 改變」的時間點，/today 其他元件都沒有顯示。
  - 搜尋「deploy」、「部署資金」、「可動用」，也只多命中 types.ts 的 deploy_ratio 註解與 adviceWording.ts:60 的註解，後者與此無關。
  - 這是在 app/ 範圍內的靜態搜尋。我沒有逐檔確認 /today 頁面元件樹。

## 驗證
- 只用 Read 與 Grep。沒有改檔、commit 或啟動服務。
- 行號都取自實際讀取的檔案內容。

## 下一步
- 若要顯示 TOTAL_DEPLOY 數值或 set_at / source，前端要新增渲染。資料已在 `/rule-set` 回應型別中，不需後端改介面。我不定字面，等 art-lead 與 risk-compliance-officer 定稿。
- 若只靠後端在 rule_summary 尾端加揭露，前端不用改就能完整看到。要不要視覺上與規則本文區隔，等 art-lead 決定。
