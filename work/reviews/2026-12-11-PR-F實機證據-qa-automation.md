# PR-F 實機證據（e2e-fallback）

- 審查者：qa-automation
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
PR-F（HEAD `a413123a`）與基準（`8c5ed3f4`）的實機證據已收齊。本報告只交事實，不判 PASS / NEEDS_CHANGES，判讀交 qa-e2e。以 e2e-fallback 代跑，代跑者為 qa-automation。

- 8 個 case 全部跑成：4 個情境 × 375 與 1280 兩種寬度，被測與基準各一組。
- 兩邊的可見文字 diff 只有 warnings 中 2330 那一句，其餘逐字相同。
- 被測 `/today` 整頁的「不產生指令」為 0，基準為 1。

## 各部門回報（事實表）

**1. 儀器來源（供 qa-e2e 做儀器來源查核）**
- `provenance.playwrightModule` = `/opt/node-tools/node_modules/playwright/index.js`
- `provenance.chromiumExecutable` = `/opt/pw-browsers/chromium`（symlink，指向 `/opt/pw-browsers/chromium-1243/chrome-linux64/chrome`）
- `provenance.trustedPrefix` = `/opt/`
- runner 開頭的 `assertTrusted` 與 provenance 都保留，沒有 ABORT。

**2. 資料來源**
- 畫面資料全是合成資料：後端 `http://localhost:8000/**` 由 playwright route stub 回傳，沒有連任何真實後端。
- 所有後端句子都用 ast 唯讀解析各自 worktree 的 `wording.py` 取得，沒有手打。
- 被測用 `DATA_GAP_HOLDING_EXIT_COVERED_NOTE`，基準用 `DATA_GAP_HOLDING_NOTE`。

**3. 2330 那一句的逐字內容（cached_stale＋來源 twse）**
- 被測：「【停損今日無法評估】2330 資料狀態為「快取資料」（來源 twse），規則集依鐵律⑤本次未評估這檔；因此本檔帳冊仍記為持有的各批，停損/停利（S/P 系列）今日無法依規則評估。」
- 基準：「【停損今日無法評估】2330 資料狀態為「快取資料」（來源 twse），依鐵律⑤當日不產生指令；本檔目前持有部位，停損/停利（S/P 系列）今日無法依規則評估。」
- 沒有來源的情形（`source_clause` 為空字串，J4）：
  - 被測：「…2330 資料狀態為「資料不足」，規則集依鐵律⑤本次未評估這檔；因此本檔…」
  - 基準：「…2330 資料狀態為「資料不足」，依鐵律⑤當日不產生指令；本檔…」
  - 兩邊渲染後都沒有連續標點，也沒有殘留括號。
- 這一句在 warnings 的位置：情境 1 只有這一句（#0）；情境 2、3 是 #0，A 句是 #1。
- A 句逐字：「2330 本次資料狀態為「快取資料」，本次未重新評估這檔；指令帳冊中這檔的 1 筆買賣指令，是同一預定執行日稍早這檔資料可用時的評估已產生的指令，未因本次資料狀態而取消或修改，仍會照常以預定執行日開盤價在帳冊判定。」
- 順序：被測與基準都是「2330 句 → A 句」，與 RC-1746 J2 的 t10 順序一致。

**4. 區塊（兩邊逐字相同）**
- 標題：「全部出清產生、尚未結算的賣出指令」。
- lead（A-2）：「本區塊依 2026/12/11 10:00（台北時間） 讀取的紀錄，…」。其中含「未產生指令」一次，語境是「本頁其他說明若提到指令帳冊中的指令或未產生指令，不包括本區塊的指令」。
- covering lead（A-3）：「下列指令仍涵蓋所列批次。若你已依這些指令在券商賣出…」。
- 兩列：
  - 「2330第 1 批賣出 1000 股（預定執行日 2026-12-11 開盤以市價單送出）」
  - 「2330第 2 批賣出 500 股（預定執行日 2026-12-11 開盤以市價單送出）」
- closing（A-14）：「本頁若同時顯示以「EMERGENCY_EXIT 已受理」開頭的說明，其中所述、尚未結算的賣出指令與本區塊所列的是同一組指令，不是另外一組。」
- 區塊沒有 A-12（`hasA12` 為 false，對應 RC-1746 J2 的 t11）。
- 矛盾字樣掃描（「不產生指令」「未產生」「沒有指令」「保護」「已賣出」「將於」）：
  - 新句本身：0 項命中。
  - 基準 2330 句：「不產生指令」1 次。
  - 區塊文字：「未產生」1 次（即 lead 裡 A-2 那句）、「已賣出」1 次（lead 中「也不代表你在券商已賣出這批」）。這兩項兩邊相同。
  - 整頁「不產生指令」：被測 0，基準 1（三種情境相同）。

**5. 回執（RC-1743 (iii)、RC-1746 J5）**
- `/today` 本身不會顯示回執。回執只在 POST `/api/playbook/emergency-exit` 之後才出現，由 `<div role="status">` 承載，載入時該節點是空的（children=0，text 為空）。
- 因此情境 3 照 PB 的作法操作 UI：點「全部出清」→ 勾選 4 個核取方塊 → 「我已閱讀，繼續」→「確認送出全部出清」。POST 由 stub 回傳。
- 結果：8 次中有 8 次出現回執，被測與基準各 4 次。
- 同一頁的順序是：回執「EMERGENCY_EXIT 已受理：已產生 2 批、共 1500 股的賣出指令，…S/P 系列停損停利仍照常評估。」→ 凍結說明 → 區塊 → … → 新句 → A 句 → 帳冊。
- 回執的「S/P 系列停損停利仍照常評估」與新句「今日無法依規則評估」確實同頁並存，這是 RC-1743 書面接受的那一項。
- 回執的逐字內容見 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-prf/text/tested-s3_receipt-375-receipt.txt`。

**6. RC-1633 十六項整頁掃描**
- 掃描範圍：可見文字（`innerText`）、DOM 文字（含 details 內）、屬性（`aria-` / `data-` / `title` / `alt` / `placeholder` / `label` / `name` / `value`）、`document.title`。
- 十六項（`none`、`fresh`、`backup`、`cached_stale`、`unavailable`、`symbol_not_admitted`、`unit_mismatch`、`unit_missing`、`cache_unit_rejected`、`equity_path_index_symbol`、`EQUITY_PATH_INDEX_SYMBOL`、`insufficient_data`、`null`、`undefined`、`NaN`、`[object Object]`）：
  - 可見文字命中數：16 個 case 全為 0。
  - DOM 文字命中數：全為 0。
  - 屬性命中數：全為 0。
  - 標題命中數：全為 0。
- 區域範圍：整頁掃描已涵蓋 warnings、區塊、`rule_summary`、結算區與回執。
- 區塊屬性（可見文字之外）只有四個，兩邊相同：`section[data-kind]=covering`、`li[data-testid]=pending-exit-row` ×2、`p[data-testid]=pending-exit-closing`。
- 可見文字與屬性分開列的完整資料在 `raw-output-{tested,base}.json` 與 `facts2.txt`。

**7. 句子完整性與 375 寬度句尾幾何**
- 新句 `textContent` 以「評估。」結尾，沒有截斷。
- 新句所在的 `<p>`：`overflow: visible`、`line-clamp: none`、`text-overflow: clip`、`white-space: normal`，沒有任何會裁切的祖先元素。
- 375 寬度下新句的 `<p>` 的量測值：`scrollWidth` 與 `clientWidth` 都是 341、`scrollHeight` 與 `clientHeight` 都是 96、行高 20px。
- 句尾「評估。」的矩形（cached_stale 版）：x=209.90625、width=42、y=1255、bottom=1272，`right`=251.90625，落在視窗寬 375 內。
- 沒有來源的版本：句尾 `right`=155。
- 1280 寬度下句尾 `right`=339（有來源）、255（沒有來源）。
- 區塊各段落的句尾也都落在視窗寬內。
- A 句在 375 的 `right` 是 239、1280 是 633；它以「判定。」結尾，不是「評估。」，所以 `textContentEndsWithTail`（以「評估。」判斷）為 false，這是我的探針設定，不是截斷。
- 基準 2330 句在 375 的 `right` 是 127（有來源）與 340.953125（沒有來源）。

**8. console、網路、溢位**
- 16 個 case 全部：console error / pageerror = 0、非 200（含 4xx 和 5xx）= 0、`requestfailed` = 0、橫向溢位 = false。
- 375 寬度下 `docScrollWidth` 和 `bodyScrollWidth` 都是 375。
- console 只有 2 筆 info / log：React DevTools 提示和 `[HMR] connected`。
- stub 收到的請求只有 `GET /api/playbook/today`（情境 3 另有 `POST /api/playbook/emergency-exit`）。

**9. 新句與區塊「同頁」的座標（375 寬度、情境 1）**
- 區塊文件座標 y=318～945，新句 y=1185～1283，整頁高 2241。
- 兩者同頁，但在 375 寬度下不會同時出現在一個 900 高的視窗內，所以另拍了「區塊頂到最後一則 warning 底」的連續畫面。

**10. 可見文字 diff**
- 檔案：`text-diff.txt`（`/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-prf/text-diff.txt`）。
- 內容：10 組文字檔（含 `-receipt` 後綴者）各自只有 1 行不同，就是 2330 那一句。

## 驗證
- 指令：`PW_MODULE=playwright NODE_PATH=/opt/node22/lib/node_modules PW_CHROME=/opt/pw-browsers/chromium OUT_DIR=<e2e-prf> BASE_URL=http://localhost:{3412|3413} LABEL={tested|base} node runner.js`
- 三個 stdout 檔（`stdout-tested.txt`、`stdout-base.txt`）顯示 `done tested 8`、`done base 8`，沒有 ABORT。
- 被測 dev server 在 3412、基準在 3413；`next dev --webpack`。
- `package-lock.json` 的 md5 相同：`4a1b7bf9664b583bc51ea346339ea465`。
- 兩個 worktree 的 `node_modules` 是用 `cp -a` 從 `pb-labels-fe` 複製的，沒有安裝。
- 兩個 commit 之間 frontend 的 diff 為空，只有後端 6 個檔有差異。
- 已結束的 server：`pid-tested.txt` 和 `pid-base.txt` 裡記的 PID 是錯的（`$!` 抓到的是包裝 subshell），那兩個 PID 已不存在。實際的 PID 是 18347（3412）和 18349（3413），子行程是 18371 和 18372；我用 `kill` 結束它們，`ps` 確認 `next` 行程已清空。實際 PID 記在 `pids-actual.txt`。
- 基準 worktree 已用 `git worktree remove --force` 移除，`git worktree list` 已不含它。
- 被測 worktree 的 `git status --short` 為 0 行，HEAD 仍是 `a413123a`；未改產品碼與測試，未 commit，未 push。

## 輸出檔（絕對路徑，目錄 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-prf/`）
- 腳本與探針：`runner.js`、`genfix2.js`、`extract.py`、`facts2.py`
- 事實彙整：`facts2.txt`
- 原始輸出（含 provenance）：`raw-output-tested.json`、`raw-output-base.json`
- 假資料與句子：`fixtures-{tested,base}.json`、`strings-{tested,base}.json`、`wording-{tested,base}.json`
- 可見文字：`text/{tested,base}-{case}-{375,1280}.txt`，情境 3 另有 `-receipt.txt`
- 文字差異：`text-diff.txt`
- 日誌：`next-tested.log`、`next-base.log`、`stdout-tested.txt`、`stdout-base.txt`
- 截圖（`shots/tested/` 與 `shots/base/` 各 44 張）：
  - `{case}-{375,1280}-full.png`
  - `{case}-{375,1280}-before.png`（點開 details 之前）
  - `{case}-{375,1280}-block-to-warnings.png`（區塊頂到最後一則 warning 底，同框近照）
  - `{case}-{375,1280}-block.png`
  - `{case}-{375,1280}-warn1.png`
  - 情境 3 另有 `s3_receipt-{375,1280}-receipt-full.png` 與 `s3_receipt-{375,1280}-receipt-banner.png`
- case 名稱：`s1_covered`、`s1_covered_nosrc`、`s2_covered_A`、`s3_receipt`。
- 截圖依 e2e-fallback 第 6 節只留在 scratchpad，驗收結束後可刪。

## 假設清單
1. `pending_exit_block` 是照 `service.py` 的 builder 形狀（title、`lead_template`、covering section、`closing_notes` 只放 A-14）用 wording 常數手組的，沒有跑真實後端。
2. 兩批 2330 的股數（1000、500）與回執的「2 批、共 1500 股」是合成數字；回執用 `EMERGENCY_EXIT_RESULT` 格式化，沒有 pending 附註。
3. 情境 2、3 為了讓 A 句成立，帳冊放了一筆 2330 的 R1 買進指令（line_count=1）；這是合成資料。
4. 快照中 2330 的 `close` 與 `unrealized_pct` 設為 null，2317 有值。
5. 我沒有核對 stub 的 `/today` 結構與真實後端回應逐欄位一致，只確認前端能正常渲染。
6. 回執在刷新頁面後是否還在，沒有測。

## 未跑成或不涵蓋的項目
- 沒有跑真實後端的實機 `/today`，因為環境禁止連正式資料源，也沒有現成的離線示範種子流程。
- RC-1746 J3 的「新常數不含禁用字」屬後端測試，我沒有跑，也沒有改測試；我只量到畫面上新句的矛盾字樣掃描為 0。
- 其餘項目無缺漏。
- 截圖我只看了一張（被測 s3_receipt 375 的 `block-to-warnings`）確認畫面正常，其餘由 qa-e2e 判讀。
