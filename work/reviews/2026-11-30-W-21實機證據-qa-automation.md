# W-21 實機證據（e2e-fallback，代跑者 qa-automation）

- 審查者：qa-automation
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

以 e2e-fallback 代跑，代跑者：qa-automation。本報告只交事實，不下 PASS / NEEDS_CHANGES，也不輸出 Verdict / BLOCKING_ISSUES，判讀交 qa-e2e。畫面資料全為合成示範資料：前端的 `http://localhost:8000/**` 全由 `page.route` 回合成 fixture，後端沒起。

- 受測 worktree 是 `/home/user/AICompany/.claude/worktrees/w21-xref-insufficient`。開跑前與收尾 HEAD 都是 `1f9baa0b`，`git status --short` 前後都是 0 行。我沒改任何程式或測試檔，沒 commit。
- 5 個情境 × 375 與 1280 共 10 次，全部跑完，`error` 皆為 null，stderr 空，exit 0。
- 網路請求全為 200，`requestfailed` 為空。console 只有 React DevTools 提示與 `[HMR] connected`，沒有 error。
- 展開方式：只展開「建議卡」外層 `<details>`。跑之前它是 `open=false`，各次 raw 的 `outerDetailsOpenedBefore` 都是 false。我沒有把頁面其他 `<details>` 全展開，這樣「在 `<details>` 外」的判斷才準。

## 各部門回報

### 儀器來源（供 qa-e2e 查核，以既定前綴 `/opt/` 為準）
```
"playwrightModule": "/opt/node-tools/node_modules/playwright/index.js",
"chromiumExecutable": "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome",
"trustedPrefix": "/opt/"
```
runner 開頭的 fail-closed 斷言通過。viewport 寬 375 與 1280、高 900、deviceScaleFactor 1，每個寬度各用獨立 browser context。

### 跑法與檔案
`$S` = `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-w21`

- dev server：在前端目錄跑 `./node_modules/.bin/next dev --webpack --port 3121`，PID 4761（node）與 4773（next-server）。
- 指令：
```
cd $S && PW_CHROME=/opt/pw-browsers/chromium-1243/chrome-linux64/chrome OUT_DIR=$S BASE_URL=http://localhost:3121 NODE_PATH=/opt/node22/lib/node_modules:/opt/node-tools/node_modules PW_MODULE=/opt/node-tools/node_modules/playwright/index.js node $S/w21-runner.js > $S/w21-stdout.txt 2> $S/w21-stderr.txt
```
- 腳本：`$S/w21-genfix.js`（fixture 產生器）、`$S/w21-runner.js`、`$S/w21-fixtures.json`。
- raw JSON：`$S/w21-raw-output.json`。`$S/w21-stdout.txt` 內容相同，只差檔尾換行。stderr 在 `$S/w21-stderr.txt`，dev server log 在 `$S/next-dev.log`。
- 第一次跑 10 次全部失敗，原因是 runner 的選擇器寫錯（在 `document.querySelector` 裡用了 `:text-is`）。修 runner 後重跑，上面是重跑結果。失敗那次的輸出已被覆蓋。受測 repo 沒動。

### 情境與 fixture
fixture 形狀參考測試檔的 `build()` 與 `makeCard`。路徑 A：`evaluated_rules=0`、無命中規則、無方向。路徑 B：命中規則 add 0.6 + reduce 0.4，`direction_weights` 為 constructive 0.6 與 defensive 0.4，`has_conflict=true`。路徑 C：`evaluated_rules=5`、無命中規則。`action` 與 `aggregated_action` 都是 `insufficient_data`。規則名稱與說明都是合成字串，不含任何 `HELD_ACTION_LABELS` 值。`quantity_range` 為 null，`blocked_notices` 與 `downgrade_notices` 為空陣列。`unusable` 的判定方式是最新一根日線 `close="0"`。

| 情境 | 代號（也是截圖檔名的一段） | 內容 | 日線 |
|---|---|---|---|
| (a) | `a_held_pathA_usable` | 持有、資料不足、路徑 A | usable |
| (b) | `b_held_pathB_opposing_violated_usable` | 持有、資料不足、路徑 B（constructive 與 defensive 並存），`limits_check` 第 2 條 `violated` | usable |
| (c) | `c_held_pathB_opposing_violated_unusable` | 同 (b) | unusable |
| (d) | `d_cand_pathC_usable` | 候選（`held=false`）、資料不足、路徑 C | usable |
| (e) | `e_held_hold_control_usable` | 持有、`action=hold`（非資料不足卡），1 條 neutral 規則 | usable |

### 截圖
目錄 `$S/shots/`，共 20 張，命名 `w21-{375|1280}-{情境代號}-{fullpage|advice-open}.png`。
- `fullpage`：整頁（dsf 1，沒另外縮小）。我把它當作「全頁縮圖」。若 qa-e2e 需要真正縮小的版本，要另外處理。
- `advice-open`：建議卡區塊，外層 `<details>` 已展開。

絕對路徑為 `$S/shots/` 下的 20 個檔名：
- `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-w21/shots/w21-375-a_held_pathA_usable-fullpage.png`，同目錄另有 `…-advice-open.png`。
- 其餘情境依同一規則：375 與 1280 各有 `b_held_pathB_opposing_violated_usable`、`c_held_pathB_opposing_violated_unusable`、`d_cand_pathC_usable`、`e_held_hold_control_usable` 與 `a_held_pathA_usable`，各兩張。
- 例：`/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-w21/shots/w21-1280-e_held_hold_control_usable-advice-open.png`。

我只用 Read 開了 `w21-375-c_held_pathB_opposing_violated_unusable-advice-open.png` 確認不是空白，其餘 19 張沒有逐張看。該圖可見：第一行小字（兩行）、「命中規則（條數不顯示）」、方向區塊的兩條「（命中動作：…）」、兩行橘黃小字、第 2 條「已違反」徽章、第 4 條「無法評估」。

## 驗證（raw 量測摘要，兩個寬度結論一致者合併；數字取自 raw JSON）

### 1. 建議卡展開容器第一個子元素
容器 className `space-y-3 border-t border-neutral-800 p-5`，有 3 個子元素。第一個子元素：

| 項目 | (a)(b)(c)(d) | (e) |
|---|---|---|
| tag / className | `P` / `text-xs text-neutral-400` | `P` / `text-xs text-neutral-400` |
| 文字 | `本次沒有產生結論；本卡以下的命中規則與跳過的規則不是結論，也不是操作建議。` | 原句：`結論、免責事項、反面論點、失效條件與建議數量區間，已完整列於上方操作摘要；本卡以下僅列命中規則、風險上限檢查與資料完整度等規則明細；規則明細本身不是結論。` |
| color | `oklch(0.708 0 none)` | 同左 |
| fontSize / lineHeight / marginTop | `12px` / `16px` / `0px` | 同左 |
| whiteSpace | `normal` | `normal` |

寬度與行數：

| 項目 | 375 | 1280 |
|---|---|---|
| (a)～(d) 元素寬度 | 301px | 950px |
| (a)～(d) 行數 | 2（Range rects 與 height÷lineHeight 兩法一致） | 1 |
| (e) 元素寬度 | 301px | 950px |
| (e) 行數 | 4 | 1 |

### 2. 出現次數與祖先 `<details>`
次數用 `innerText`、`textContent`、整元素 `:text-is` 三法數過，結果一致。

| 情境 | W-21 次數 | 原句 `ADVICE_CARD_XREF_TO_SUMMARY` 次數 | W-21 是否為容器第一個子元素 | W-21（或 (e) 的原句）祖先 `<details>` 數 |
|---|---|---|---|---|
| (a) | 1 | 0 | 是 | 1 |
| (b) | 1 | 0 | 是 | 1 |
| (c) | 1 | 0 | 是 | 1 |
| (d) | 1 | 0 | 是 | 1 |
| (e) | 0 | 1 | 原句是容器第一個子元素 | 1（`inSummary=false`） |

W-21 的祖先 `<details>` 就是建議卡外層那一個。

### 3. 橫向溢出
10 次全部：`documentElement.scrollWidth` 與 `body.scrollWidth` 都等於視窗寬（375/375 與 1280/1280），`horizontalOverflow=false`。

### 4. (b)(c) 的 LimitsCheckList 違反列
`li` 全文，兩種寬度與 (b)(c) 相同：
`第 2 條・單一產業佔比上限已違反synthetic violated detail觀察值：35.00%　上限：30.00%`

- (b)(usable) 其餘四列：1、3、4 為「通過」，第 5 條帶「計算方式有誤，算出的數字不可靠。」
- (c)(unusable) 第 4 條：`第 4 條・單筆最大可承受虧損無法評估依近期波動計算的上限無法評估：目前沒有可用的日線資料。`
- (a)(d)(e) 的第 2 條為「通過」。

### 5. (b)(c) 的區塊與方向文字
- blocked 區塊：`[role=alert]` 數為 0，「加碼建議被風險上限擋下」出現 0 次。
- 降級區塊：`div.border-amber-800` 數為 0。
- 「命中規則方向」`li` 全文，(b)(c) 皆為：
  - `建設性 60%`
  - `防禦型 40%`
  - `建設性：權重 0.60（命中動作：加碼參考）`
  - `防禦型：權重 0.40（命中動作：減碼參考、停損型減碼參考、分批獲利了結）`
- 「（命中動作：…）」逐字有兩處：`（命中動作：加碼參考）`、`（命中動作：減碼參考、停損型減碼參考、分批獲利了結）`。
- (a)(d) 沒有「命中規則方向」區塊。建議卡 h3 為 `命中規則（0 條）`、`風險上限檢查`、`資料完整度`。
- (e) 有方向區塊：`中性：權重 0.50（命中動作：續抱參考）`。
- (b) 的建議卡 h3：`命中規則（2 條）`、`命中規則方向`、`風險上限檢查`、`資料完整度`。(c) 的第一個 h3 是 `命中規則（條數不顯示）`，其餘相同。
- (c) 另有：容器第三個子元素開頭為 `以下規則明細是依本頁判定為不可用的日線資料得出的，可能受到影響，僅供追溯。`，內部尚有 `因資料不足被跳過的規則（6 條）` 摺疊，我沒展開。

### 6. 決策卡主視圖與操作摘要（建議卡區塊以上）
- `OPERATION_REFERENCE_DISCLAIMER`：5 個情境、兩種寬度下都是 1 次，是 `P` `mt-3 text-sm text-neutral-300`，祖先 `<details>` 為 0，也不在建議卡區塊內。
- (a)～(d)：
  - 文字「資料不足」有 2 個 `SPAN`，className `inline-block rounded-md border border-neutral-700 bg-neutral-900 px-4 py-2 text-2xl font-bold text-neutral-100`，祖先 `<details>` 為 0，不在建議卡區塊內。
  - 「本次不提供操作評估」有 2 個 `SPAN`，className `text-sm text-neutral-400`，祖先 `<details>` 為 0。
  - 完整文字「資料不足，本次不提供操作評估」有 1 個 `P`（className 為 null），祖先 `<details>` 為 1，不在建議卡區塊內。我沒追查它屬於哪個元件，原始資料在 raw 的 `exactTitleElements`。
- (c) 另有一個 `P`（`mt-2 text-xs text-neutral-400`，祖先 `<details>` 0 個），文字：`「最新收盤」與「停損參考」兩格不顯示數字：目前沒有可用的日線資料。`。(a)(b)(d)(e) 沒有這行（`unusableLine1Elements` 為空）。
- (e)：三個標題字串元素都是 0。「操作摘要與決策卡的標題內容」我沒另外抽出，完整上方文字在 raw 的 `textAboveAdviceSection`。

### 7. console 與 network
console 無 error，`requestfailed` 為空，沒有非 200 的 response。

## 缺口
- 規則名稱、說明、skipped 規則名稱、限制說明都是合成，不代表真實後端字面。
- (c) 用 `close="0"` 讓前端判定 `unusable`。我沒量測是哪條判定規則觸發，只看到畫面出現 unusable 對應的 W-13 句與第 4 條「無法評估」。
- 沒有跑 `null`（無 ok bars envelope）、`empty`、`gap` 或未知判定值。
- 路徑 B「非相反方向」（constructive + neutral）、候選卡的路徑 A 與 B、`context_notes` 非空，都沒跑。fixture 只涵蓋任務單列的五個情境。
- 「全頁縮圖」我只給了 dsf 1 的 fullpage，沒做縮小圖。
- 沒有比對改動前版本的像素差異，也沒做視覺判讀（兩行換行的可讀性等），這些交 qa-e2e 看圖。
- 沒有逐張看圖：只開了 20 張截圖中的 1 張。

## 下一步
1. qa-e2e 先做儀器來源查核：以 `/opt/` 為準比對 `provenance`，不以 stdout 內的 `trustedPrefix` 為準。再讀 `$S/shots/w21-*.png` 與 `$S/w21-raw-output.json` 判讀。重點是 375 下 W-21 兩行換行，以及 (e) 對照組第一行是原句。
2. 收尾：dev server 已停。kill 前用 `ps -eo pid,ppid,args` 確認是我啟的 4761 與其子行程 4773，只 kill 這兩個 PID，沒用 pkill。kill 後 `ps` 查無 next 行程，`curl localhost:3121` 連線失敗（exit 7）。
3. 沒讀 `.env*`，沒碰 `apps/stock-desk/backend/data/`，沒對 `apps/` 遞迴搜尋，沒執行 `.bat`，沒執行 `playwright install`，沒改 repo 內任何檔案，沒 commit。
4. 截圖與 raw 只留在 scratchpad，驗收結束後即可刪除。我沒刪，因為清除 `shots/*` 的指令被安全檢查擋下。
