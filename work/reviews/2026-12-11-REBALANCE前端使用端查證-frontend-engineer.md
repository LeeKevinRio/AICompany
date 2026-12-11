# REBALANCE 前端使用端與 DataMetaStatusBadge 查證（RC-1832 (b)、RC-1834-2）

- 審查者：frontend-engineer
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
1. 整個 apps/stock-desk/frontend/app/ 內，沒有任何地方呼叫 /api/playbook/rebalance，也沒有任何元件顯示 REBALANCE、TOTAL_DEPLOY 的 rebalance 結果或超額警示。dev-lead 的查證成立。
2. DirectiveLedger 與 dataStatusLabel 的唯一使用端是 app/playbook/DirectiveLedger.tsx。
3. RC-1804 說得對：DirectiveLedger.tsx:79-81 的註解「fresh 回 null」只對 DataMetaStatusBadge 成立，對整列不成立。整列的「資料狀態 主要源・來源 …」純文字恆常顯示。
4. rule_id === "REBALANCE" 分流的做法，我看不到障礙。
5. /today（app/playbook）目前沒有任何元件顯示加權指數的資料狀態，連 reason 也沒有。

## 各部門回報（前端查證）
**1. 命中清單**
- /api/playbook/*：app/lib/api.ts 只有 today(:438)、rule-set(:447)、confirm-rules(:458)、emergency-exit(:471)；app/lib/queries.ts 對應這四支。沒有 rebalance。
- REBALANCE 字面：
  - app/lib/types.ts:1699 是 rule_id 聯集型別成員，只是型別。
  - app/lib/playbookView.ts:84,90,145 是 ruleFamily 的註解，REBALANCE 歸為 OTHER。測試在 app/lib/__tests__/playbookView.test.ts:97。
  - 沒有任何 .tsx 渲染 REBALANCE。
- TOTAL_DEPLOY / total_deploy：
  - app/lib/types.ts:2039-2041 是 RuleSetResponse 欄位。
  - app/playbook/RuleSetConfirmPanel.tsx:156 是確認規則集的說明句，內含「TOTAL_DEPLOY」，不是 rebalance 結果。
  - 其餘為測試 fixture：Cap1DisclosureBlock.test.ts:153、RuleSetConfirmPanel.test.ts:43,77、TodaySeamFixture.test.ts:34。
- 超額警示：全目錄沒有 rebalance 的超額警示顯示端。
- DirectiveLedger：
  - 定義在 app/playbook/DirectiveLedger.tsx:108。
  - 唯一渲染處是 app/playbook/page.tsx:212，由 playbookView.ts:238 的 shouldRenderDirectiveLedger 把關。
  - 其餘是測試或註解：directiveLedger.test.ts、DirectiveLedgerStatusLabel.test.ts、RowNotes.test.ts、Cap1DisclosureBlock.test.ts:447,575-577、PendingExitBlock.test.ts:674、componentWordingScan.test.ts:373（把 DirectiveLedger.tsx 列入詞彙掃描清單）。
- dataStatusLabel：
  - 定義在 app/lib/dataStatusLabel.ts:17。
  - 唯一使用端是 DirectiveLedger.tsx:89。
  - 對照表（:10-15）：fresh=主要源、backup=備援源、cached_stale=快取資料、unavailable=資料不足，其他值原樣回傳。
  - 測試是 app/lib/__tests__/dataStatusLabel.test.ts。
- settings、position、positions、backtest、page.tsx：沒有 rebalance 命中。這些目錄只使用 DataMetaStatusBadge，不使用 DirectiveLedger 或 dataStatusLabel。

**2. DataMetaStatusBadge（app/components/DataMetaStatusBadge.tsx）**
非 compact（statusBadge，:136-167）：
- fresh：回傳 null，什麼都不畫。
- backup：「備援源」琥珀色小標。
- cached_stale：cachedStaleLabel 的句子，例如「本機快取，資料截至 …（N 分鐘前取得）」或「快取資料，資料截至 …（…可能未含最近交易日）」。stalenessMinutes、isWithinTtl、lastBarDate 缺值時截斷句子，不編造。
- unavailable：「資料不足」，中性亮框。
- 其他任何值：把 status 原字串放進同一個亮框，當作絆線。

compact（:99、:115-134）：fresh 回 null，backup 畫「備援源」，cached_stale 畫「快取資料」，unavailable 畫「資料不足」，其他畫原字串。例外：status 為 fresh 且有 reason 時，改走完整版渲染（:99）。

reason：只要為真值（:101），不論哪個 status，都在徽章旁多畫一個 text-sm text-neutral-400 的 span。fresh 時只剩這個 span。compact 且非 fresh 時，reason 不在此畫，交給呼叫端 details 內的第二次完整渲染。

RC-1804 確認：DirectiveLedger.tsx:88-96 在徽章前另有一段恆常純文字「資料狀態 {dataStatusLabel(status)}・來源 {source}」。fresh 列因此實際會畫出「資料狀態 主要源・來源 …」。註解只描述徽章本身，與整列行為不符。

**3. rule_id 分流**
- 障礙：看不到。該列是單一 p（:88-96），可在上方以 directive.rule_id === "REBALANCE" 分流。rule_id 型別已含 "REBALANCE"，data_reason 已是欄位（:94 在用）。ruleFamily("REBALANCE") 回 OTHER，不影響分流。
- 要補的測試：DirectiveLedgerStatusLabel.test.ts 與 directiveLedger.test.ts 新增 REBALANCE 案例，斷言輸出不含「主要源」，也不含 DataMetaStatusBadge 的 chip。若新增 app/lib 常數檔，要先確認 componentWordingScan.test.ts 的掃描清單與禁詞規則是否涵蓋新檔。我只確認它列了 DirectiveLedger.tsx(:373)，沒有逐項核對新檔會被哪些規則掃到。
- 揭露句放哪裡，建議放 app/lib 新檔（例如 rebalanceDisclosureWording.ts），前端測試逐字釘住。理由：
  1. 有成熟先例：sectorMomentumWording.ts 複製後端句子並由測試釘字面，SectorMomentumCard.tsx:60 註明對應 sectors_wording.py::TAIEX_REFERENCE。
  2. 前端讀後端原始碼比對也有先例（backtestFrontendBoundary.test.ts:224-226、adviceWording.test.ts:134），但多用於禁詞或詞彙。逐字等值比對一句揭露句需要自寫 Python 常數解析，較脆弱。
  3. 後端若同時有 wording.py 同字面，建議後端測試也反向讀前端常數檔做互鎖，避免漂移。
  - 取捨：兩份字面需靠雙向測試維持一致。字面由風控定，我不擬字。

**4. 指數狀態**
- app/playbook/ 非測試檔搜尋「加權、index_status、taiex、index_data、indexMeta」零命中。/today 頁面（app/playbook/page.tsx 及子元件）沒有任何元件顯示加權指數的資料狀態，也沒有 reason。
- 全 app/ 內與加權指數相關的顯示只有：
  - app/components/SectorMomentumCard.tsx:61-67、381-382 與 app/lib/sectorMomentumWording.ts:311-322：「加權指數（近 N 日，僅供參考）：±x%」，是報酬數字，沒有 status。
  - app/lib/leverageWording.ts:56,65：槓桿章節的「指數資料截至 …」，只有日期，沒有 status。
  - 兩處都不在 /playbook。
- /position/[symbol] 與 /backtest 顯示的是個股或 ETF 的 DataMeta，不是加權指數的狀態。

## 驗證
- 全程只用 Grep、Read 唯讀查證，沒有改檔、commit 或啟動服務；搜尋僅限 apps/stock-desk/frontend/app/，未讀 .env*。
- 關鍵字涵蓋：rebalance、REBALANCE、TOTAL_DEPLOY、total_deploy、DirectiveLedger、dataStatusLabel、DataMetaStatusBadge、api/playbook、加權、指數、benchmark。
- 限制：沒有逐一展開 components/ 各使用端傳入 reason 的值，也沒有讀完 __tests__ 全部內容。結論以非測試檔命中為準。

## 下一步
1. RC-1801 絆線 a：以目前前端狀態可回報「無 rebalance 使用端」，風控可據此決定顯示層修正是否延後。
2. 若後端之後讓 REBALANCE 列進入 /today 帳冊，在 DirectiveLedger.tsx:88-96 以 rule_id === "REBALANCE" 分流，並補第 3 點所列測試。
3. 同時改正 DirectiveLedger.tsx:79-81 註解：整列純文字恆常顯示，fresh 回 null 只指徽章。
4. 指數狀態目前整頁沒有。若風控要求顯示，需 dev-lead 先在 /today 回應補欄位，再由 art-lead 定樣式。

相關檔案（絕對路徑前綴 /home/user/AICompany/apps/stock-desk/frontend/app/）：playbook/DirectiveLedger.tsx、components/DataMetaStatusBadge.tsx、lib/dataStatusLabel.ts、lib/types.ts、lib/playbookView.ts、lib/api.ts、lib/queries.ts、playbook/page.tsx。
