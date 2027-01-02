# PR-B 實機代跑第二輪交件（2027-01-03 D11；整合 PR-A；只取證、不判定）

- 審查者／交件者：qa-automation
- 日期：2027-01-03
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

**結論（只取證、不判定）**
- 整合分支 `90099a6f` 上，開頁與重新整理各只送 1 次 `GET /today`。首次開頁的結算逐筆標示（含全部出清賣出）與 R1 句停留在畫面上，375 與 1280px 皆然。
- 重新整理、導覽離開再回來、合成 `visibilitychange` 之後，仍會重抓 1 次，逐筆列變 0、改顯示 R3，全部出清的結果消失。
- 真實「開新分頁再切回」在 headless 下沒有觸發任何事件，這條沒有驗到。

證據目錄（1.9M，未 commit）：`/home/user/AICompany/work/reviews/2027-01-03-PRB實機證據-第二輪/`，索引是 `00-證據索引.md`。

## `/today` 請求數（375 與 1280 結果相同）
| 情境 | 動作 | 請求數 | 結算逐筆列／result_text |
|---|---|---|---|
| 01 一般清單 | 首次開頁 | 1 | 6／6 |
| 01 | 重新整理 | 1 | 0／0 |
| 08 全部出清 | 首次開頁 | 1 | 4／4 |
| 08 | 重新整理 | 1 | 0／0 |
| 03-spa | 導覽到首頁再回排程台 | 1 | 0／0 |
| 03-tab | 開新分頁再切回（未觸發事件） | 0 | 4／4 |
| 03-vis | 合成 `visibilitychange`（非真實切分頁） | 1 | 0／0 |
| 12 帳冊 | 首次開頁 | 1 | 6／6 |
| 13 待賣出 | 首次開頁、重新整理 | 各 1 | 4（皆未結算）／0 |
| 99 時鐘不固定（1280） | 首次開頁 natural、exit | 各 1 | 6／6、4／4 |

## 觀察
- **觀察 A**：第一輪「開頁送兩次、結果約 50～60ms 後被蓋掉」本輪沒有出現。首次開頁後再等 networkidle 加 2 秒，結算區塊只變化一次（從無到有）。
  - `03-spa` 回到頁面時，快取的 4 列先出現，約 18ms 後變 0 列（375 的時間軸：4381ms 到 4399ms）。
  - `singleFetch.test.ts` 有一條測試名稱即寫明 "returning to the tab still refetches (expected remainder, left to the backend fix)"。
- **第 1 項**：首次開頁有 R1 句（本次結算成交 4、未成交 2），6 筆逐筆標示。
- **第 8 項**：首次開頁有 R1 句（成交 4、未成交 0）、全部出清前 R 系列買進的說明段，以及 4 筆逐筆標示（1 買、3 筆「全部出清的賣出：帳冊判定成交」）。新區塊只列 2454 第 2 批買單。
- **第 8／9 項重新整理後**：全部出清那幾筆消失。R 句變成 `SETTLEMENT_NOTHING_PENDING`（R3）：「T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。…請看排程台頁面的「近期帳冊判定紀錄」（全部出清的賣出不在那裡）。」
- **第 12 項**：帳冊徽章、結算區塊、新區塊三處都是「帳冊判定成交」與「帳冊判定未成交（MISSED）」。375px 徽章單行（高 20px，MISSED 那個寬 165.3px）。結算區塊與新區塊全文在 `12-三處用語-首次開頁-*.txt`。
- **待賣出區塊**：首次開頁與重新整理後都顯示，列出 2317 600 股、2330 300 股、2454 900 股三列。情境 `13` 是日線只到 08-11，讓賣單保持未結算。此時結算區塊顯示 R2（維持待結算 4 筆）。
- **console 與請求**：沒有任何 console 訊息、pageerror、requestfailed 或 4xx/5xx。
- **後端 log**：沒有 traceback。有 2 條 `ALPHA_VANTAGE_DAILY_LIMIT is not set` 的 WARNING（來自 `app.api.settings`），另有 Starlette testclient 的 deprecation 警告與 `UV_NATIVE_TLS` 警告。
- **版面**：兩寬度整頁無水平溢出。375px 部位快照表格需在表格內捲動（640／341）。結算與新區塊沒有 ellipsis 或裁切。

## 觀察 B：日期在連字號處拆行
路徑相對於 `apps/stock-desk/frontend/app/playbook/`。

| 位置 | 是否經 `withNoBreakDates` | 375px | 1280px |
|---|---|---|---|
| 結算 `line`（`SettlementPanel.tsx:31`） | 否 | 有：`2026-08-11`（P1 那列，情境 01、12） | 未量到 |
| 結算 warnings（`SettlementPanel.tsx:23`） | 否 | 有：`2026-08-12`（全部出清前買進說明段，情境 08a、03-tab） | 未量到 |
| 結算 `result_text`（`:32`） | 否 | 本批文字不含日期，無從量 | 同左 |
| 結算 unsettled（`:42`） | 否 | 未量到 | 未量到 |
| 新區塊 notes、列、無日期段（`RecentSettlementsBlock.tsx:20,23,37,39`） | 是 | 未量到 | 未量到 |
| 帳冊日期三欄（`DirectiveLedger.tsx:56-58`） | 否 | 未量到（375px 為單欄） | 未量到 |
| 帳冊 `rule_summary:53`、`limit_note:80`、`data_reason:104` | 否 | 本批沒有量到拆行 | 同左 |
| 帳冊 row notes（`DirectiveLedger.tsx:70`） | 是 | 未量到 | 未量到 |
| 待賣出區塊（`PendingExitBlock.tsx:61,77,82,85,90,105`） | 是 | 未量到 | 未量到 |

## 前端三項檢查（原始結尾，全文在 `前端檢查.txt`）
```
> tsc --noEmit
exit=0

 Test Files  17 passed (17)
      Tests  323 passed (323)
exit=0
（單跑 singleFetch.test.ts：Tests  5 passed (5)）

○  (Static)   prerendered as static content
ƒ  (Dynamic)  server-rendered on demand
exit=0   (npm run build)
```
另 `npm ci` 結尾有 `npm audit` 提示，內容未查。

## 做不到或沒有驗證
- 真實切分頁沒有驗到（見上）。`03-vis` 是用 script 覆寫 `visibilityState` 並派送事件。沒有扣住或改寫任何請求。
- 沒有真實行情、`dev-up` 啟動路徑、`next dev`、真機或其他瀏覽器；未量 390px、焦點走查、對比。
- 第一輪的 `09b-R2`（含它在 1280px 的日期拆行）本輪沒有重跑。
- 拆行只量待賣出、帳冊、部位快照、結算、新區塊；頁面上方的提示與警示沒量。
- 全部出清的確認對話框流程沒有操作，情境由 service 直接產生。
- 截圖只目視了版控目錄內的 5 張。目錄內共 5 張：指定的 5 種含第 8 項首次與重新整理後各一張；其餘在 `/tmp/claude-0/s/335715294643/scratchpad/prb-e2e-r2/screens/`。

## 收尾
- worktree `/home/user/AICompany/.claude/worktrees/prb-pra-e2e`：`git status --short` 為空，HEAD 為 `90099a6f`。未 commit、未 push。該 worktree 內新增了不受版控的 `node_modules`、`.next`、`.venv`。
- 我啟動並已結束的程序：`next-server` PID 7123、後端 `uv run` PID 7124 與其 python 子程序 PID 7134；結束後 3000 與 8000 埠皆無回應。瀏覽器由腳本自行關閉。
