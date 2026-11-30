# RC-1043 實機證據（e2e-fallback，代跑者 qa-automation）

- 審查者：qa-automation
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
以 e2e-fallback 代跑，代跑者：qa-automation。本報告只交事實，不下 PASS / NEEDS_CHANGES，不輸出 Verdict / BLOCKING_ISSUES，判讀交 qa-e2e。畫面資料全為合成示範資料：`http://localhost:8000/**` 全由 `page.route` 回合成 fixture，後端沒起。

- 受測 worktree：`/home/user/AICompany/.claude/worktrees/rc1043-limit-notices`。開跑前與收尾 HEAD 都是 `cfb15de1`，`git status --short` 前後都是 0 行。我沒改任何程式或測試檔，沒 commit。
- 4 個情境 × 375 與 1280 共 8 次，全部跑完，`error` 皆為 null，stderr 空，exit 0。
- 每次截 3 張，共 24 張：主視圖（建議卡收合）、建議卡外層 `<details>` 展開、全頁（收合狀態）。dsf 1，每個寬度各用獨立 browser context，viewport 高 900。
- 網路請求全為 200，`requestfailed` 為空。console 只有 React DevTools 提示和 `[HMR] connected`，沒有 error。
- 展開只動建議卡外層 `<details>`。各次 `outerDetailsOpenedBefore` 都是 false。
- 我只用 Read 看了 `rc1043-375-c_cand_pathC_viol2_notEval3_unusable-main-collapsed.png` 一張，確認不是空白，其餘 23 張沒有逐張看。

## 各部門回報

### 儀器來源（以既定前綴 `/opt/` 為準，由 qa-e2e 查核）
```
"playwrightModule": "/opt/node-tools/node_modules/playwright/index.js",
"chromiumExecutable": "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome",
"trustedPrefix": "/opt/"
```
runner 開頭的 fail-closed 斷言通過，沒有 ABORT。

### 路徑與指令
`$S` = `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-rc1043`

- dev server：在前端目錄跑 `./node_modules/.bin/next dev --webpack --port 3187`，PID 9632（node）與 9646（next-server）。
- 指令：
```
cd $S && PW_CHROME=/opt/pw-browsers/chromium-1243/chrome-linux64/chrome OUT_DIR=$S BASE_URL=http://localhost:3187 NODE_PATH=/opt/node22/lib/node_modules:/opt/node-tools/node_modules PW_MODULE=/opt/node-tools/node_modules/playwright/index.js node $S/rc1043-runner.js > $S/rc1043-stdout.txt 2> $S/rc1043-stderr.txt
```
- 腳本：`$S/rc1043-genfix.js`（fixture 產生器）、`$S/rc1043-runner.js`、`$S/rc1043-fixtures.json`。
- raw JSON：`$S/rc1043-raw-output.json`。`$S/rc1043-stdout.txt` 是同一份輸出。stderr 是 `$S/rc1043-stderr.txt`，dev server log 是 `$S/next-dev.log`。
- 前例 runner 只參考沒改。我是複製後另寫新檔。

### 情境與 fixture
所有情境 `action` 與 `aggregated_action` 都是 `insufficient_data`（(d) 除外），`quantity_range` 為 null，`blocked_notices` 與 `downgrade_notices` 為空陣列。`limits_check` 共 5 條，沒指定的都是 `passed`。`unusable` 的做法是最新一根日線 `close="0"`。

| 情境 | symbol | 內容 | `limits_check` | 日線 |
|---|---|---|---|---|
| (a) `a_held_pathB_viol2_usable` | 9511 | 持有，路徑 B（命中 add 0.6、reduce 0.4，`has_conflict=true`） | 第 2 條 `violated`（觀察值 0.35、上限 0.3） | usable |
| (b) `b_held_pathA_notEval2_usable` | 9512 | 持有，路徑 A（`evaluated_rules=0`、無命中、無方向） | 第 2 條 `not_evaluable`（觀察值與上限為 null），沒有 violated | usable |
| (c) `c_cand_pathC_viol2_notEval3_unusable` | 9513 | 候選（`held=false`），路徑 C（`evaluated_rules=5`、無命中） | 第 2 條 `violated`、第 3 條 `not_evaluable` | unusable |
| (d) `d_held_hold_control_viol2_usable` | 9514 | 持有 `hold`，1 條 neutral 規則 | 與 (a) 相同 | usable |

(c) 的 `not_evaluable` 我放在第 3 條。你沒指定是哪一條。

### 截圖
目錄 `$S/shots/`，命名 `rc1043-{375|1280}-{情境代號}-{main-collapsed|advice-open|fullpage}.png`。
- `main-collapsed`：從頁面頂端截到建議卡 summary 那一列下方 16px，建議卡維持收合，summary 標題「建議卡」在圖內。這張是 clip 的 fullPage 截圖，所以很長。375 下 summary 的 y 約 1500 到 3150，視情境而定。
- `advice-open`：建議卡 `section` 元素截圖，外層 `<details>` 已展開。
- `fullpage`：整頁，建議卡收合，dsf 1。

絕對路徑（前綴都是 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-rc1043/shots/`）：

375：
- `rc1043-375-a_held_pathB_viol2_usable-main-collapsed.png`、`…-advice-open.png`、`…-fullpage.png`
- `rc1043-375-b_held_pathA_notEval2_usable-main-collapsed.png`、`…-advice-open.png`、`…-fullpage.png`
- `rc1043-375-c_cand_pathC_viol2_notEval3_unusable-main-collapsed.png`、`…-advice-open.png`、`…-fullpage.png`
- `rc1043-375-d_held_hold_control_viol2_usable-main-collapsed.png`、`…-advice-open.png`、`…-fullpage.png`

1280：
- `rc1043-1280-a_held_pathB_viol2_usable-main-collapsed.png`、`…-advice-open.png`、`…-fullpage.png`
- `rc1043-1280-b_held_pathA_notEval2_usable-main-collapsed.png`、`…-advice-open.png`、`…-fullpage.png`
- `rc1043-1280-c_cand_pathC_viol2_notEval3_unusable-main-collapsed.png`、`…-advice-open.png`、`…-fullpage.png`
- `rc1043-1280-d_held_hold_control_viol2_usable-main-collapsed.png`、`…-advice-open.png`、`…-fullpage.png`

我讀過的那張的實際路徑：`/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-rc1043/shots/rc1043-375-c_cand_pathC_viol2_notEval3_unusable-main-collapsed.png`。圖上可見：標題「資料不足」、「本次不提供操作評估」、數字格三格、RC-801 小字、玫瑰色違反框、一行 2-O、免責句，以及底部收合的「建議卡」summary。圖上左下的「N」圖示是 Next dev overlay。

## 驗證（raw 量測，數字與字串取自 raw JSON）

### 1. 主視圖上限區塊（兩個寬度結果一致）
區塊是 `div.mt-3.space-y-2`，定位方式是「與 `OPERATION_REFERENCE_DISCLAIMER` 同父層」。各情境都只有 1 個，祖先 `<details>` 為 0，也不是主字位容器（`div.flex.min-h-[3.5rem].flex-wrap.items-center.gap-3`）的後代。

| 情境 | 區塊存在 | 每一句（逐字） | className | color | fontSize | 句子的祖先 `<details>` | 句子在主字位容器內 |
|---|---|---|---|---|---|---|---|
| (a) | 是 | `已違反第 2 條上限：單一產業佔比 35.00%（上限 30.00%）`（2-V） | `font-semibold`（外層 `div.rounded-md.border.border-rose-800.bg-rose-950/50.px-4.py-3.text-sm.text-rose-300`） | `oklch(0.81 0.117 11.638)` | `14px` | 0 | 否 |
| (b) | 是 | `有 1 條上限無法評估，不代表已通過；見下方建議卡。`（2-O） | `text-sm text-neutral-200` | `oklch(0.922 0 none)` | `14px` | 0 | 否 |
| (c) | 是 | 1. `已違反第 2 條上限：單一產業佔比 35.00%（上限 30.00%）`（2-V，class、color、fontSize 同 (a)）<br>2. `另有 1 條上限無法評估，不代表已通過；見下方建議卡。`（2-O，class、color、fontSize 同 (b)） | 同左 | 同左 | 同左 | 0 | 否 |
| (d) | 是 | 1. `已違反第 2 條上限：單一產業佔比 35.00%（上限 30.00%）`<br>2. `「續抱參考」不代表你的部位在上限內；目前超過上限只會把加碼參考改為續抱參考，不會改成減碼參考。`（2-R） | 同 (a) 的 2-V；2-R 為 `text-sm text-neutral-200` | 2-V 同 (a)；2-R 為 `oklch(0.922 0 none)` | `14px` | 0 | 否 |

- (c) 是 unusable，但 2-V 的數字 `35.00%`、`30.00%` 照常顯示，因為 `violated` 的是第 2 條，隱藏數字只針對第 4 條。
- 每次區塊的子元素：(a)(c)(d) 有一個 `DIV.rounded-md.border.border-rose-800…` 的違反框；(b) 只有 2-O 的 `P`。
- 375 與 1280 的字面、className、color、fontSize 都相同。

### 2. 主視圖元素順序
DOM 順序（所有情境、兩個寬度都相同）：主字位 → 數字格 → [RC-801 第 1 行，只有 (c) 有] → 上限區塊 → `OPERATION_REFERENCE_DISCLAIMER`。

畫面 y 座標（頁面座標 px，格式為 yTop–yBottom）：

| 情境 | 主字位 | 數字格 | RC-801 第 1 行 | 上限區塊 | 免責句 |
|---|---|---|---|---|---|
| 375 (a) | 282–338 | 354–548 | 無 | 560–626 | 638–698 |
| 375 (b) | 282–338 | 354–548 | 無 | 560–600 | 612–672 |
| 375 (c) | 318–374 | 390–546 | 554–586 | 598–712 | 724–784 |
| 375 (d) | 282–338 | 354–574 | 無 | 586–720 | 732–792 |
| 1280 (a) | 218–300 | 204–314 | 無 | 326–372 | 384–404 |
| 1280 (b) | 218–300 | 204–314 | 無 | 326–346 | 358–378 |
| 1280 (c) | 232–288 | 224–296 | 304–320 | 332–406 | 418–438 |
| 1280 (d) | 216–302 | 204–314 | 無 | 326–400 | 412–432 |

- 1280 下主字位與數字格並排（`md:flex-row`），所以數字格 yTop 小於主字位 yTop。raw 裡 `yOrderLabels` 是「數字格、主字位、…」，`domOrderLabels` 是「主字位、數字格、…」。這是版面事實，我沒判讀。
- 375 下 y 順序與 DOM 順序一致。
- 上限區塊緊接在數字格或 RC-801 第 1 行之後，免責句緊接在上限區塊之後。
- 標題「資料不足」：(a)(b)(c) 有 2 個 `SPAN`（className `inline-block rounded-md border border-neutral-700 bg-neutral-900 px-4 py-2 text-2xl font-bold text-neutral-100`），第一個在主字位容器內，第二個不在主字位容器內（應是操作摘要那張卡），兩個祖先 `<details>` 都是 0。(d) 沒有「資料不足」元素。

### 3. 2-R 與「加碼建議被」
| 情境 | 2-R（「不代表你的部位在上限內」）出現次數 | 「加碼建議被」開頭的元素 | 「加碼建議被」子字串次數 |
|---|---|---|---|
| (a) | 0 | 無 | 0 |
| (b) | 0 | 無 | 0 |
| (c) | 0 | 無 | 0 |
| (d) | 1（上表 2-R 那句） | 無 | 0 |

### 4. 建議卡收合時的 summary
各情境兩個寬度都是 `detailsOpen=false`，`display: flex`、`visibility: visible`、`opacity: 1`、color `rgb(237, 237, 237)`、fontSize `16px`，`elementFromPoint`（先 scrollIntoView）命中 summary 內部。

summary 的 `innerText`（`\n` 為換行）：
- (a)：`▸\n建議卡\n命中 2 條`
- (b)：`▸\n建議卡\n命中 0 條`
- (c)：`▸\n建議卡\n命中數不顯示：目前沒有可用的日線資料`
- (d)：`▸\n建議卡\n命中 1 條`

summary rect（寬度 341px，top 為頁面座標）：
- 375：(a) top 3018 高 60；(b) top 2992 高 60；(c) top 1534 高 88；(d) top 3152 高 60。
- 1280：寬 990，left 145；(a) top 2062；(b) top 2036；(c) top 1118；(d) top 2130；高都是 60。

### 5. 建議卡展開後 `LimitsCheckList` 每一列（`li` 全文，兩個寬度相同）
共同的第 1 條：`第 1 條・單一標的佔比上限通過synthetic detail of cap 1觀察值：5.00%　上限：20.00%`。第 3、4 條在沒特別標示的情境與此同型（只差編號與名稱），第 5 條在各情境都相同。

(a) 與 (d)（兩者 5 列相同）：
1. `第 1 條・單一標的佔比上限通過synthetic detail of cap 1觀察值：5.00%　上限：20.00%`
2. `第 2 條・單一產業佔比上限已違反synthetic violated detail觀察值：35.00%　上限：30.00%`
3. `第 3 條・總曝險上限通過synthetic detail of cap 3觀察值：5.00%　上限：20.00%`
4. `第 4 條・單筆最大可承受虧損通過synthetic detail of cap 4觀察值：5.00%　上限：20.00%`
5. `第 5 條・分數 Kelly 部位上限通過synthetic detail of cap 5計算方式有誤，算出的數字不可靠。觀察值：5.00%　上限：20.00%`

(b)：第 1、3、4、5 條同上，第 2 條：
`第 2 條・單一產業佔比上限無法評估synthetic not evaluable detail觀察值：—　上限：—`

(c)：第 1、5 條同上，其餘：
- 2：`第 2 條・單一產業佔比上限已違反synthetic violated detail觀察值：35.00%　上限：30.00%`
- 3：`第 3 條・總曝險上限無法評估synthetic not evaluable detail觀察值：—　上限：—`
- 4：`第 4 條・單筆最大可承受虧損無法評估依近期波動計算的上限無法評估：目前沒有可用的日線資料。`

建議卡 h3 的清單在 raw 的 `open.adviceH3s`。

### 6. (d) 對照組與 (a) 逐字比對
- (a) 的 2-V 與 (d) 的 2-V 逐字相同（兩個寬度都是 true），className、color、fontSize 也相同。外層違反框 className 也相同。
- (a) 的 2-O：沒有。(a) 的 `limits_check` 沒有 `not_evaluable`，所以 2-O 不出現。
- (d) 的 2-O：沒有，原因同上（`limits_check` 與 (a) 相同）。這個比對沒有 2-O 字面可比。2-O 字面只出現在 (b) 與 (c)。
- 除 2-V 外，(d) 多一句 2-R，(a) 沒有。

### 7. 橫向溢出、console、network
- 8 次的收合與展開兩個時間點，`documentElement.scrollWidth` 與 `body.scrollWidth` 都等於視窗寬（375/375、1280/1280），`horizontalOverflow=false`。
- console：每次都只有 `[info] %cDownload the React DevTools for a better development experience: https://react.dev/link/react-devtools font-weight:bold` 與 `[log] [HMR] connected`。
- `requestfailed` 為空。`localhost:8000` 的 response 全為 200（每次 5 到 6 筆）。

### 8. `OPERATION_REFERENCE_DISCLAIMER`
8 次都出現 1 次，位在上限區塊之後。

## 缺口
- 規則名稱、說明、`detail` 都是合成字串，不代表真實後端字面。
- (b) 是持有路徑 A；沒跑候選路徑 A、路徑 B 的「候選」與路徑 C 的「持有」。沒跑 `empty`、`gap`、null、未知判定值。
- (c) 的 unusable 是用 `close="0"` 觸發，我沒量測是哪條判定規則觸發。
- 沒展開建議卡內其他 `<details>`（例如「因資料不足被跳過的規則」摺疊）。
- 「主字位容器」我用的是 `div.flex.min-h-[3.5rem].flex-wrap.items-center.gap-3`。我沒追原始碼確認它對應的元件。raw 的 `main.slot` 有該容器的文字與 className。
- `main-collapsed` 是依 summary 位置裁切，所以 375 下截圖很長。
- 沒做像素差異，沒做視覺判讀，只逐張看了 1 張圖，其餘 23 張交 qa-e2e 看圖。
- 第一次直接跑就成功，沒有失敗重跑。

## 下一步
1. qa-e2e 先做儀器來源查核：以 `/opt/` 為準比對 `provenance`，不以 stdout 內的 `trustedPrefix` 為準。再讀 `$S/shots/rc1043-*.png` 與 `$S/rc1043-raw-output.json` 判讀。重點是 ADR-0045 補充三 補 3.1 的位置與容器約束、主視圖不在 `<details>` 內、375 與 1280 的可讀性，以及送風控看的違反與無法評估各一張、建議卡 summary 可見的圖。
2. 收尾：dev server 已停。kill 前用 `ps -eo pid,ppid,args` 確認是我啟的 9632 與其子行程 9646，只 kill 這兩個 PID，沒用 pkill。kill 後 `ps` 查無 next 行程，`curl localhost:3187` 連線失敗（exit 7），port 已釋放。
3. 我沒讀 `.env*`，沒碰 `apps/stock-desk/backend/data/`，沒對 `apps/` 遞迴搜尋，沒跑 `.bat`，沒執行 `playwright install`，沒改 repo 內任何檔案，沒 commit。收尾 `git status --short` 是 0 行。
4. 截圖與 raw 只留在 scratchpad，驗收結束後即可刪除。我沒刪。
