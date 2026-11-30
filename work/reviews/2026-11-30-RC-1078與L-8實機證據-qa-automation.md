# RC-1078 與 L-8 實機證據（e2e-fallback）

- 審查者：qa-automation
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
以 e2e-fallback 代跑，代跑者：qa-automation。本報告只交事實，不下 PASS / NEEDS_CHANGES，不輸出 Verdict / BLOCKING_ISSUES，判讀交 qa-e2e。畫面資料全為合成示範資料，`http://localhost:8000/**` 全由 `page.route` 回合成 fixture，後端沒起。

- A 組 RC-1078：6 情境 × 375／1280 共 12 次。worktree 開跑與收尾 HEAD 都是 `8fa91525`，`git status --short` 前後都是 0 行。
- B 組 L-8：4 情境 × 375／1280 共 8 次。worktree 開跑與收尾 HEAD 都是 `114d7fd8`，`git status --short` 前後都是 0 行。
- 20 次全部 `error` 為 null，stderr 空，exit 0。
- 我沒改任何程式或測試檔，沒 commit，沒 push。
- 沒讀 `.env*`，沒碰 `backend/data/`，沒對 `apps/` 做遞迴搜尋，沒安裝任何東西。
- 我只用 Bash 取數字與文字，沒用 Read 看任何一張截圖，56 張全部交 qa-e2e 看圖。
- 展開只動建議卡外層 `<details>`，20 次的 `outerDetailsOpenedBefore` 都是 false。
- 每次截 3 張（main-collapsed、advice-open、fullpage）。A 組 36 張，B 組 24 張，共 60 張。（上面「56」為筆誤，實際 60 張。）
- 網路請求全為 200，`requestfailed` 全為空。收合與展開兩個時間點 `horizontalOverflow` 全為 false。

## 各部門回報

### 儀器來源（以 `/opt/` 為準，由 qa-e2e 查核）
```
"playwrightModule": "/opt/node-tools/node_modules/playwright/index.js",
"chromiumExecutable": "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome",
"trustedPrefix": "/opt/"
```
兩組的 runner 開頭 fail-closed 斷言都通過，沒有 ABORT。

### 路徑與指令
`$S` = `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad`

- 前例 `e2e-rc1043/` 只參考沒改。我複製後另寫新檔：
  - `$S/e2e-rc1078/rc1078-genfix.js`（一次產出兩組 fixture）
  - `$S/e2e-rc1078/e2e-runner.js`（以 `GROUP` 環境變數切組；`$S/e2e-l8/e2e-runner.js` 是同一份副本）
  - `$S/e2e-rc1078/rc1078-fixtures.json`、`$S/e2e-l8/l8-fixtures.json`
- A 組 dev server：在 `/home/user/AICompany/.claude/worktrees/rc1078-two-o-cap4/apps/stock-desk/frontend` 跑 `./node_modules/.bin/next dev --webpack --port 3188`，PID 4358（node）與 4370（next-server）。
- A 組指令：
```
cd $S/e2e-rc1078 && GROUP=rc1078 PW_CHROME=/opt/pw-browsers/chromium-1243/chrome-linux64/chrome OUT_DIR=$S/e2e-rc1078 BASE_URL=http://localhost:3188 NODE_PATH=/opt/node22/lib/node_modules:/opt/node-tools/node_modules PW_MODULE=/opt/node-tools/node_modules/playwright/index.js node $S/e2e-rc1078/e2e-runner.js > $S/e2e-rc1078/rc1078-stdout.txt 2> $S/e2e-rc1078/rc1078-stderr.txt
```
- A 組 raw：`$S/e2e-rc1078/rc1078-raw-output.json`（`rc1078-stdout.txt` 同內容），dev log 為 `$S/e2e-rc1078/next-dev.log`。
- B 組 dev server：在 `.../l8-direction-labels/apps/stock-desk/frontend` 跑 `next dev --webpack --port 3189`，PID 4864（node）與 4876（next-server）。
- B 組指令：同上，`GROUP=l8`、`OUT_DIR=$S/e2e-l8`、`BASE_URL=http://localhost:3189`，腳本用 `$S/e2e-l8/e2e-runner.js`，輸出到 `$S/e2e-l8/l8-stdout.txt` 與 `l8-stderr.txt`。
- B 組 raw：`$S/e2e-l8/l8-raw-output.json`，dev log 為 `$S/e2e-l8/next-dev.log`。
- 第 4 條 id 依 `limitNotices.ts` 的 `VOLATILITY_CAP_ID = "per_trade_loss"`，fixture 的 `limits_check` 第 4 條 id 就是它。

### Fixture 表
`unusable` 的做法同前例：最新一根日線 `close="0"`。`limits_check` 共 5 條，沒指定的都是 `passed`。

A 組（日線 80 根）：

| 情境（代號） | symbol | held | action／aggregated_action | 日線 | `limits_check` 差異 |
|---|---|---|---|---|---|
| 1 `a1_held_hold_unusable_cap4pass` | 9611 | 是 | `hold`（1 條 neutral 規則） | unusable | 全 `passed` |
| 2 `a2_held_hold_unusable_cap4pass_notEval2` | 9612 | 是 | `hold` | unusable | 第 2 條 `not_evaluable`，第 4 條 `passed` |
| 3 `a3_cand_add_unusable_cap4pass` | 9613 | 否 | `add`（1 條 constructive 規則） | unusable | 全 `passed` |
| 4 `a4_held_insufficient_unusable_cap4pass` | 9614 | 是 | `insufficient_data`（命中 add 0.6、reduce 0.4，`has_conflict=true`） | unusable | 全 `passed` |
| 5 `a5_held_hold_usable_cap4pass_control` | 9615 | 是 | `hold` | usable | 全 `passed` |
| 6 `a6_held_hold_unusable_cap4viol` | 9616 | 是 | `hold` | unusable | 第 4 條 `violated`（觀察值 0.35、上限 0.3） |

- 情境 3 的候選卡我用 `add`。你只說「一般判定」，沒指定動作。
- 情境 4 為了貼近路徑 B，我放了命中 add、reduce 的規則與方向。你只說 `insufficient_data` 持有。

B 組（日線 80 根，usable，`limits_check` 全 `passed`）：

| 情境（代號） | symbol | held | action | `direction_weights` | `has_conflict` |
|---|---|---|---|---|---|
| 1 `b1_cand_add_normal_3dirs` | 9621 | 否 | `add` | constructive 0.5（actions `add`）、defensive 0.3（`reduce`、`stop_loss`、`take_profit`）、neutral 0.2（`hold`） | true |
| 2 `b2_cand_insufficient_pathB_add_reduce` | 9622 | 否 | `insufficient_data` | constructive 0.6（`add`）、defensive 0.4（`reduce`、`stop_loss`、`take_profit`） | true |
| 3 `b3_held_3dirs_control` | 9623 | 是 | `add` | 同 1 | true |
| 4 `b4_held_insufficient_pathB_add_reduce_control` | 9624 | 是 | `insufficient_data` | 同 2 | true |

- 情境 4 是我多加的對照，因為你寫「同一組方向」，情境 1 與 2 的方向組不同，所以兩組都配了持有對照。
- 情境 2 與 4 的方向清單沒有 neutral 方向，所以 actions 裡沒有 `hold`。我沒去捏造 weight 為 0 的 neutral 項。
- 情境 3 的 action 我用 `add`，沒用 `hold`。

### 截圖
命名：`$S/e2e-rc1078/shots/rc1078-{375|1280}-{情境代號}-{main-collapsed|advice-open|fullpage}.png`、`$S/e2e-l8/shots/l8-{375|1280}-{情境代號}-{main-collapsed|advice-open|fullpage}.png`。

- `main-collapsed`：從頁面頂端截到建議卡 summary 下方 16px，建議卡維持收合，fullPage clip。
- `advice-open`：建議卡 `section` 元素截圖，外層 `<details>` 已展開。
- `fullpage`：整頁，建議卡收合，dsf 1，viewport 高 900。

A 組絕對路徑，每個前綴為 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-rc1078/shots/`。下列 6 個代號對 375 與 1280 各 3 張，共 36 張：
- `rc1078-{375,1280}-a1_held_hold_unusable_cap4pass-{main-collapsed,advice-open,fullpage}.png`
- `rc1078-{375,1280}-a2_held_hold_unusable_cap4pass_notEval2-{…}.png`
- `rc1078-{375,1280}-a3_cand_add_unusable_cap4pass-{…}.png`
- `rc1078-{375,1280}-a4_held_insufficient_unusable_cap4pass-{…}.png`
- `rc1078-{375,1280}-a5_held_hold_usable_cap4pass_control-{…}.png`
- `rc1078-{375,1280}-a6_held_hold_unusable_cap4viol-{…}.png`

B 組絕對路徑，前綴為 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-l8/shots/`。下列 4 個代號對 375 與 1280 各 3 張，共 24 張：
- `l8-{375,1280}-b1_cand_add_normal_3dirs-{main-collapsed,advice-open,fullpage}.png`
- `l8-{375,1280}-b2_cand_insufficient_pathB_add_reduce-{…}.png`
- `l8-{375,1280}-b3_held_3dirs_control-{…}.png`
- `l8-{375,1280}-b4_held_insufficient_pathB_add_reduce_control-{…}.png`

## 驗證（逐字文字，取自 raw JSON；375 與 1280 字面完全相同，下表不分寬度）

### A 組：主視圖與展開後第 4 條
「主視圖句子」是不在任何 `<details>` 內、含「上限無法評估」「已違反第」「條上限」「不代表你的部位在上限內」「加碼建議被」的葉節點文字。各情境主視圖都只有 1 個 `div.mt-3.space-y-2` 上限區塊，區塊文字與句子相同。

| 情境 | 主視圖主標題 | 主視圖上限區塊／句子（逐字） | 展開後第 4 條那一列 `li`（逐字） |
|---|---|---|---|
| 1 | `本次不提供操作評估：目前沒有可用的日線資料` | `有 1 條上限無法評估，不代表已通過；見下方建議卡。` | `第 4 條・單筆最大可承受虧損無法評估依近期波動計算的上限無法評估：目前沒有可用的日線資料。` |
| 2 | 同 1 | `有 2 條上限無法評估，不代表已通過；見下方建議卡。` | 同 1 |
| 3 | `進場評估` | `有 1 條上限無法評估，不代表已通過；見下方建議卡。` | 同 1 |
| 4 | `資料不足` | `有 1 條上限無法評估，不代表已通過；見下方建議卡。` | 同 1 |
| 5（對照，usable） | `續抱參考` | 無上限區塊，無任何符合的句子（空陣列） | `第 4 條・單筆最大可承受虧損通過synthetic detail of cap 4觀察值：5.00%　上限：20.00%` |
| 6 | `本次不提供操作評估：目前沒有可用的日線資料` | `已違反第 4 條上限：單筆最大可承受虧損` | `第 4 條・單筆最大可承受虧損已違反這項違規是依本頁判定為不可用的日線資料得出的，可能受到影響，但不代表沒有違反。` |

補充事實：
- 情境 1～4 與 6 的主標題 span 各有 2 個，字面相同（沿用前例，第二個應是操作摘要那張卡）。
- 建議卡 summary 的 `innerText`：
  - 情境 1～4 與 6：`▸\n建議卡\n命中數不顯示：目前沒有可用的日線資料`
  - 情境 5：`▸\n建議卡\n命中 1 條`
- 情境 6 的 2-V 句沒有觀察值與上限數字，這是畫面實際字面。
- 情境 2 的 2-O 計數為 2，情境 1、3、4 為 1。
- 情境 5 的第 4 條 `passed`，主視圖沒有 2-O。
- 2-M 句：這組沒有任何情境出現，因為沒有 2 條以上 `violated`。
- 各情境展開後 `limitsLiTexts` 完整 5 列在 raw 的 `results[].data.open.limitsLiTexts`。

### B 組：「命中規則方向」每一列（`ul.space-y-1 > li` 的 textContent，逐字）

| 情境 | 列 1 | 列 2 | 列 3 |
|---|---|---|---|
| 1 候選 | `建設性：權重 0.50` | `防禦型：權重 0.30` | `中性：權重 0.20` |
| 2 候選路徑 B | `建設性：權重 0.60` | `防禦型：權重 0.40` | 無 |
| 3 持有對照 | `建設性：權重 0.50（命中動作：加碼參考）` | `防禦型：權重 0.30（命中動作：減碼參考、停損型減碼參考、分批獲利了結）` | `中性：權重 0.20（命中動作：續抱參考）` |
| 4 持有路徑 B 對照 | `建設性：權重 0.60（命中動作：加碼參考）` | `防禦型：權重 0.40（命中動作：減碼參考、停損型減碼參考、分批獲利了結）` | 無 |

- 該區塊內所有 `li`（含上方 100% 堆疊條的圖例）：
  - 情境 1：`建設性 50%`、`防禦型 30%`、`中性 20%`，再接上表三列。
  - 情境 2：`建設性 60%`、`防禦型 40%`，再接上表兩列。
  - 情境 3：圖例同情境 1，再接上表三列。
  - 情境 4：圖例同情境 2，再接上表兩列。
- 主標題：情境 1 `進場評估`，情境 2 與 4 `資料不足`，情境 3 `加碼參考`。
- 整個「命中規則方向」區塊的 `innerText` 在 raw 的 `results[].data.open.dirSectionInnerText`。

### console／network／requestfailed
- A 組 12 次：console 每次只有兩行原文，`[info] %cDownload the React DevTools for a better development experience: https://react.dev/link/react-devtools font-weight:bold` 與 `[log] [HMR] connected`。
- B 組 8 次：我當時印摘要時把這兩行濾掉了，所以只確認「這兩行以外沒有任何 console 輸出」，沒有 error 或 pageerror。原文在 raw 的 `results[].console`。
- `requestfailed` 20 次全為空。
- `localhost:8000` 的 response 全為 200：
  - A 組情境 3 是 5 筆，其餘 A 組是 6 筆。
  - B 組情境 1、2 是 5 筆，情境 3、4 是 6 筆。
- 各筆完整 URL 在 raw 的 `results[].network`。

## 缺口
- 規則名稱、說明、`detail` 都是合成字串。fixture 不代表真實後端回應，尤其 `limits_check` 的順序與 id 是我依 `NAMES` 表放的。
- 候選卡我用 `add`，沒跑候選的其他動作，也沒跑 A 組的候選＋第 2 條 `not_evaluable`。
- B 組的 `hold` 只出現在 neutral 方向（情境 1、3）。情境 2、4 沒有 `hold`，原因見上。
- 沒量 CSS 顏色與字級，這次的 runner 只取文字與版面溢出。2-O／2-V 的 className、color 沒有量。
- 沒展開建議卡內其他 `<details>`。
- 沒做像素差異，沒看圖。
- 我沒追原始碼確認「主視圖上限區塊」`div.mt-3.space-y-2` 對應哪個元件，只用「不在 `<details>` 內」篩選。
- 第一次直接跑就成功，沒有失敗重跑。

## 下一步
1. qa-e2e 先做儀器來源查核：以 `/opt/` 為準比對 `provenance`。再讀截圖與兩份 raw 判讀。
2. 收尾：dev server 都已停。
   - A 組先用 `ps -eo pid,ppid,args` 確認，kill 4370 與 4358，之後 `ps` 查無 next，`curl localhost:3188` 回 000。
   - B 組同樣確認後 kill 4876 與 4864，之後 `ps` 查無 next，`curl localhost:3189` 回 000。
   - 全程只 kill 自己啟的 PID，沒用 pkill。
3. 兩個 worktree 收尾 HEAD：A 組 `8fa91525`，B 組 `114d7fd8`，`git status --short` 都是 0 行。
4. 截圖與 raw 只留在 scratchpad，驗收結束後即可刪除。我沒刪。
