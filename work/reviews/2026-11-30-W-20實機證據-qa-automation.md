# W-20 實機證據（e2e-fallback）

- 審查者：qa-automation
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

以 e2e-fallback 代跑，代跑者：qa-automation。本報告只交事實，不下 PASS / NEEDS_CHANGES，也不輸出 Verdict / BLOCKING_ISSUES，判讀交 qa-e2e。畫面資料全為合成示範資料（前端打 `http://localhost:8000/**` 全由 `page.route` 回合成 fixture，後端沒起）。

- 受測：worktree `/home/user/AICompany/.claude/worktrees/w20-opposing-note`，分支 `fix/opposing-directions-note`。開跑前與收尾 head 都是 `0227be59`。`git status --short` 前後都是 0 行，我沒改 repo、沒 commit。
- 5 個情境 × 375 與 1280 共 10 次，全部跑完，`error` 皆為 null，stderr 空，exit 0。
- 每次都先把所有 `<details>`（含建議卡外層）展開再取字、量測、截圖。
- 所有斷言都與你給的期望一致，沒有不符的項目。
- 網路請求全為 200，`requestfailed` 為空。console 只有 React DevTools 提示與 `[HMR] connected`。

## 各部門回報

### 儀器來源（供 qa-e2e 查核）
`provenance` 原文：
```
"playwrightModule": "/opt/node-tools/node_modules/playwright/index.js",
"chromiumExecutable": "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome",
"trustedPrefix": "/opt/"
```
runner 開頭的 fail-closed 斷言通過。寬度 375 與 1280、高 900、deviceScaleFactor 1，每個寬度各用獨立 browser context。

### 跑法與檔案
`$S` = `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-w20`

- dev server：在前端目錄跑 `./node_modules/.bin/next dev --webpack --port 3120`，PID 25658（node）與 25670（next-server）。
- 指令：
```
cd $S && PW_CHROME=/opt/pw-browsers/chromium-1243/chrome-linux64/chrome OUT_DIR=$S BASE_URL=http://localhost:3120 NODE_PATH=/opt/node22/lib/node_modules:/opt/node-tools/node_modules PW_MODULE=/opt/node-tools/node_modules/playwright/index.js node $S/w20-runner.js > $S/w20-stdout.txt 2> $S/w20-stderr.txt
```
- 腳本：`$S/w20-genfix.js`（fixture 產生器）、`$S/w20-runner.js`、`$S/w20-fixtures.json`。
- 原始輸出：`$S/w20-stdout.txt`，等同 `$S/w20-raw-output.json`。dev server log 在 `$S/next-dev.log`。
- 沒有逐筆抽樣檢視 `$S/w20-raw-output.json` 以外的摘要檔。下面的數字是我用一支小 node 腳本從 raw-output 機械印出，沒有改寫。
- 我只用 Read 開了 `$S/shots/w20-375-c_held_downgrade_unusable-direction-section.png` 確認不是空白，其餘 29 張沒有逐張看。該圖可見兩個方向列、`has_conflict` 句，以及 W-20 兩行橘黃色小字。

### 情境與 fixture
標「合成」的字串都是我自編。規則名、說明與降級提示都不代表真實後端字面。日線 80 根；unusable 情境的最新一根 `close = "0"`；usable 用同批正常日線。

| 情境 | 代號 | 內容 | 日線 |
|---|---|---|---|
| (a) | `a_held_def_heavier_usable` | 持有，action=reduce。defensive 1.5（reduce）、constructive 1.2（add）。`has_conflict=true`。 | usable |
| (b) | `b_held_downgrade_usable` | 持有，action=hold（`aggregated_action=add`）。constructive 2.0、defensive 1.5。`has_conflict=true`。`downgrade_notices=["另有 1 條防禦型規則同時命中（合成減碼規則），加碼建議改為觀望。"]` | usable |
| (c) | `c_held_downgrade_unusable` | 同 (b) | unusable |
| (d) | `d_cand_downgrade_usable` | 未持有（`held=false`），其餘同 (b) | usable |
| (e) | `e_def_neutral_control_usable` | 持有，action=reduce。defensive 1.5、neutral 1.0（hold）。`has_conflict=true`（刻意設成真，檢驗 W-20 只看方向相反）。 | usable |

### 截圖檔名
目錄 `$S/shots/`，共 30 張，命名 `w20-{375|1280}-{情境代號}-{部位}.png`。每個情境每個寬度 3 張：
- `fullpage`：整頁，details 全展開。
- `advice-open`：建議卡區塊（`h2「建議卡」` 所在 section）。
- `direction-section`：「命中規則方向」區塊（方向列表、`has_conflict` 句、W-20 都在這裡）。

例：`$S/shots/w20-375-c_held_downgrade_unusable-direction-section.png`、`$S/shots/w20-1280-e_def_neutral_control_usable-advice-open.png`。截圖只留在 scratchpad。

## 驗證

### 1. DOM 斷言（兩個寬度結果相同）

| 情境 | W-20 出現次數 | 期望 | 原句「上方操作摘要的結論只代表權重較高的一方」 | `has_conflict` 句 | 降級提示 |
|---|---|---|---|---|---|
| (a) | 1 | 1 | 0 | 1 | 0（該情境沒設） |
| (b) | 1 | 1 | 0 | 1 | 1 |
| (c) | 1 | 1 | 0 | 1 | 1 |
| (d) | 1 | 1 | 0 | 1 | 1 |
| (e) | 0 | 0 | 0 | 1 | 0 |

- W-20 次數用三種方式數過，結果一致：`innerText` 子字串、`textContent` 子字串、`:text-is` 整個元素文字相等（(a)～(d) 為 1，(e) 為 0）。
- 原句次數用 `innerText` 與 `innerHTML` 兩種方式數，皆為 0。
- `has_conflict` 句逐字：`本次命中規則涵蓋一種以上動作，方向分布如上列所示。`
- DOM 順序（`compareDocumentPosition`），(a)～(d) 全部：
  - `has_conflict` 句在 W-20 之前：true。
  - 方向列表 `<ul>` 在 W-20 之前：true。
  - W-20 的 `previousElementSibling` 文字就是 `has_conflict` 句。
  - W-20 所在區塊標題為「命中規則方向」。
- (b)、(c)、(d)：降級提示在 W-20 之前（true），兩者同時存在，降級提示逐字為 `另有 1 條防禦型規則同時命中（合成減碼規則），加碼建議改為觀望。`（count 1）。
- (c) 的 W-13「以下規則明細是依本頁判定為不可用的日線資料得出的，可能受到影響，僅供追溯。」出現 1 次，(a)(b)(d)(e) 為 0，可佐證 (c) 確實走 unusable 分支。
- (e) 只有 `has_conflict` 句，W-20 與原句都不出現。

### 2. W-20 元素量測（(a)～(d) 全相同）
- `className`：`mt-2 text-xs text-amber-300`。tag 為 `P`。
- computed style：color `oklch(0.879 0.169 91.605)`、fontSize `12px`、fontWeight `400`、lineHeight `16px`、display `block`、whiteSpace `normal`、overflowWrap `normal`、wordBreak `normal`、overflowX `visible`、marginTop `8px`。
- `has_conflict` 句的 `className` 同為 `mt-2 text-xs text-amber-300`，color 與 fontSize 與 W-20 相同。
- W-20 的 `detailsAncestors` 為 1（只在外層建議卡 `<details>` 內，沒有再包別的 details）。

### 3. 版面與溢出

| 項目 | 375 | 1280 |
|---|---|---|
| W-20 width | 259px | 908px |
| W-20 height | 32px | 16px |
| 行數（Range client rects 與 height÷lineHeight 兩法一致） | 2 | 1 |
| rect left / right | 58 / 317 | 186 / 1094 |
| W-20 scrollWidth / clientWidth | 259 / 259 | 908 / 908 |
| 在 viewport 水平範圍內 | true | true |
| 任一祖先 scrollWidth 大於 clientWidth | false | false |
| 頁面 `documentElement.scrollWidth` / `body.scrollWidth` | 375 / 375 | 1280 / 1280 |

(a)～(d) 四個情境在每個寬度下數值相同。375 沒有橫向溢出。(e) 沒有 W-20，頁面同樣沒有橫向溢出（375/375、1280/1280）。

## 缺口
- 規則名、降級提示、方向權重數字都是合成，不代表真實後端輸出。
- (e) 的 `has_conflict=true` 是我為了對照而設，真實後端在 defensive 加 neutral 時是否一定為 true，我沒有查證。
- 沒有跑 RC-1005 第 5 點的「只有 constructive 加 neutral」對照，也沒有三方向（含 neutral）同時存在的情境。
- 沒有逐像素對照改動前版本，也沒有做視覺判讀（可讀性、與原句樣式是否相同的人工判斷）。我只交 className、computed style、bounding box 與截圖。W-20 與 `has_conflict` 句樣式的比對數字見上，其餘交 qa-e2e 看圖。
- 沒有核對 RC-1006 第 14 項（`page.tsx` 中操作摘要是否恆在建議卡上方）。我只在 fullpage 截圖留了證據，沒有量測兩者的 DOM 順序。

## 下一步
1. qa-e2e 先做儀器來源查核（比對既定前綴 `/opt/`，不以 stdout 內 `provenance.trustedPrefix` 為準），再讀 `$S/shots/w20-*.png` 與 `$S/w20-raw-output.json` 判讀。重點是 375 下 W-20 兩行換行的可讀性。
2. 收尾：dev server 已停。kill 前用 `ps -eo pid,ppid,args` 確認是我啟的 25658 與其子程序 25670，只 kill 這兩個 PID，沒用 pkill。kill 後 `ps` 查無 next 行程，`curl localhost:3120` 連線失敗（exit 7）。沒讀 `.env*`，沒碰 `apps/stock-desk/backend/data/`，沒對 `apps/` 遞迴搜尋，沒執行 `.bat`，沒改 repo 內任何檔案，沒 commit。
3. 截圖只留在 scratchpad，驗收結束後即可刪除。
