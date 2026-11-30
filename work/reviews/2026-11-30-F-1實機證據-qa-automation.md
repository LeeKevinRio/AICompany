# F-1 實機證據（e2e-fallback）

- 審查者：qa-automation
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

以 e2e-fallback 代跑，代跑者：qa-automation。本報告只交事實，不下 PASS / NEEDS_CHANGES，也不輸出 Verdict / BLOCKING_ISSUES，判讀交 qa-e2e。畫面資料全為合成示範資料。

- 受測：worktree `/home/user/AICompany/.claude/worktrees/f1-advice-unusable`，分支 `fix/advice-unusable-bars`。
- 版本注記：開跑時 head 是 `cf6a032a`。跑完後 head 變成 `9d5a6649`，是別人在 10:27 加的 commit，我沒有動。`git diff --stat cf6a032a 9d5a6649` 只多一個測試檔 `__tests__/adviceUnusableBarsF1.test.ts`（+31 行），產品碼與 `cf6a032a` 相同，所以截圖對應的產品碼就是 `cf6a032a`。
- 我沒有改 repo。開跑前 `git status --short` 無輸出，結束後也是 0 行。
- 11 個情境 × 375 與 1280 兩種寬度共 22 次，全部跑完，`error` 皆為 null。
- 逐字斷言共約 600 筆，其中 4 筆與我事先設的期望不符（兩個寬度各 2 筆），全在 b2 情境，見「驗證」第 4 點。
- 其餘 DOM 斷言與量測全部照期望。

## 各部門回報

### 儀器來源（供 qa-e2e 查核）
- `provenance` 原文：
```
"playwrightModule": "/opt/node-tools/node_modules/playwright/index.js",
"chromiumExecutable": "/opt/pw-browsers/chromium-1243/chrome-linux64/chrome",
"trustedPrefix": "/opt/"
```
- runner 開頭的 fail-closed 斷言通過。stderr 空，exit 0。
- 寬度 375 與 1280、高 900、deviceScaleFactor 1，每個寬度各用獨立 browser context。

### 跑法與檔案
- 目錄 `$S` = `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-f1`。
- 前端：`./node_modules/.bin/next dev --webpack --port 3107`，PID 15403（node）與 15415（next-server）。後端沒起，`http://localhost:8000/**` 全由 `page.route` 回合成 fixture。
- 指令：
```
cd $S && PW_CHROME=/opt/pw-browsers/chromium-1243/chrome-linux64/chrome OUT_DIR=$S BASE_URL=http://localhost:3107 NODE_PATH=/opt/node22/lib/node_modules:/opt/node-tools/node_modules PW_MODULE=/opt/node-tools/node_modules/playwright/index.js node $S/f1u-runner.js > $S/f1u-stdout.txt 2> $S/f1u-stderr.txt
```
- 檔案：
  - 腳本：`$S/f1u-genfix.js`、`$S/f1u-runner.js`、`$S/f1u-fixtures.json`。
  - 未經改寫的 stdout：`$S/f1u-stdout.txt`，等同 `$S/f1u-raw-output.json`。
  - 閱讀用摘錄：`$S/f1u-summary.txt`（由 raw-output 機械產出，不是原始證據）。
  - dev server log：`$S/f1u-next-dev.log`。
- `$S` 底下原有 11/26 另一個 F1（首頁警示條）的舊檔，我沒動，也沒刪。本次新檔一律加 `f1u-` 前綴。
- 每個情境的版面文字（default 與 details 全開兩種）逐字存在 raw-output 的 `data.texts.closed` 與 `data.texts.open`。範圍有 DC（決策摘要）、OSP（操作摘要）、ADV（建議卡）、FOOT（頁尾）、LIM（風險上限檢查）、PAGE。
- 取字方式：先取 details 全收合的 default 狀態，再用 `details.open = true` 全開後取字、量測。

### 合成 fixture 的說明
- 日線 80 根，最新一根 `close = "0"` 觸發 unusable；usable 對照組用同一批正常日線。
- 限制清單 5 條。第 4 條 id 固定為 `per_trade_loss`，名稱「單筆風險上限」。其餘 4 條 id、名稱是我自編的合成值（`synthetic_cap_1/2/3`、`kelly_fraction`），不代表真實後端字面。
- 規則名、說明、失效條件也是合成字串（例如「合成減碼規則」、`synthetic invalidation of the reduce rule`）。
- 「防禦型」靠 `direction_weights` 的 `defensive` 判定。hold 規則用 `neutral`，add 規則用 `constructive`。
- 全頁網路請求皆 200，`requestfailed` 空，console 只有兩行（React DevTools 提示與 `[HMR] connected`）。

### 情境對照與截圖檔名
截圖命名：`$S/shots/f1u-{375|1280}-{情境代號}-{部位}.png`。

部位共 7 種，每個情境每個寬度各 1 張，共 154 張：
- `fullpage-default`：整頁，details 全收合。
- `dc`：決策摘要。
- `osp-default`：操作摘要，收合。
- `osp-open`：操作摘要，「詳細」展開。
- `advice-open`：建議卡，外層與內部 details 全開。
- `limits`：風險上限檢查區。
- `footer-open`：頁尾展開。

| 要求的情境 | 情境代號 | 說明 |
|---|---|---|
| (a) 持有 reduce 防禦型＋unusable | `a_def_unusable` | |
| (a)+(g) 同上加資料過期與設定回退句 | `a2_def_unusable_stale_fallback` | 額外情境；`trading_days_behind=10`，`settings_fallback_notice` 為合成句 |
| (b) 持有 hold、0 條命中＋unusable | `b_hold0_unusable` | |
| (b 額外) hold＋1 條命中的 hold 規則 | `b2_hold1_unusable` | 額外情境；用來檢驗依據行、失效條件行被隱藏 |
| (c) 候選卡 add＋unusable | `c_cand_unusable` | 未持有，1 條 add 規則命中 |
| (d) cap 4 後端 violated＋unusable | `d_cap4viol_unusable` | hold 卡，同時涵蓋 hold＋有違規的 `actionNotice` 路徑 |
| (d 額外) cap 1 與 cap 4 同時違反＋fallback 句 | `d2_cap4viol_cap1viol_unusable_fallback` | 額外情境；cap 4 與另一條違規並存 |
| (d 對照) cap 4 violated＋usable | `d3_cap4viol_usable` | 額外對照組 |
| (e) cap 4 passed＋unusable | `e_cap4passed_unusable` | |
| (f) 持有 reduce＋usable | `f_def_usable` | |
| (f 額外) 持有 hold、1 條命中＋usable | `f2_hold1_usable` | 額外對照組 |

例：`$S/shots/f1u-375-d_cap4viol_unusable-limits.png`、`$S/shots/f1u-1280-b_hold0_unusable-dc.png`。

我只開了 `f1u-375-d_cap4viol_unusable-limits.png` 確認圖不是空白，其餘沒有逐張看。

## 驗證

以下「期望」是我依四份風控裁示事先設定的斷言；「實際」是 DOM 取到的數字。完整逐筆結果在 raw-output 的 `data.checks[]`，每筆含 label、expected、actual、ok、`inMainViewDefaultText`。

「element exact」指 `:text-is` 整個元素文字相等；「sub」指子字串出現次數。「main」指 details 收合的 default 文字內就有，也就是不靠展開 details 才看得到。

### 1. 各情境 DOM 文字斷言（兩個寬度結果相同）

**(a) `a_def_unusable`、`a2_*`，27 與 29 筆斷言**
- 防禦標籤「減碼參考」在決策摘要（DC）與操作摘要（OSP）各出現至少 1 次（main）。
- 現行第二行 `本卡依規則得出的結論與「股數參考」也用到同一批日線資料，可能同樣受到影響。` 在 DC 出現 1 次（element exact、main）。
- W-11 全頁 0 次，W-4 全頁 0 次，W-6b 全頁 0 次。
- W-6a 在 OSP 出現 1 次（main）。
- 「依據：」在 OSP main 出現 1 次。依據後半 `——synthetic explanation of the reduce rule` 在 OSP 出現 1 次。
- DC 的失效條件行 `synthetic invalidation of the reduce rule` 出現 1 次（main）。
- W-5a 在 DC 的股數格出現 1 次（element exact、main）。
- DC 第一行 W-5b 不在 DC；全頁 W-5b 為 1 次，位置在 OSP。
- 建議卡（ADV）內：W-7 出現 1 次（summary、main），W-8、W-12a、W-13 各 1 次，W-12b 0 次，舊的「命中 N 條」「命中規則（N 條）」「資料完整度 N%」「規則共 N 條」皆為 0。
- W-14b 全頁 0 次。

**(b) `b_hold0_unusable`，31 筆斷言，全符合期望**
- W-4 在 DC 與 OSP 各 1 次（main）。
- W-11 在 DC 出現 1 次（main）。現行第二行全頁 0 次。
- W-6b 在 OSP 出現 1 次（main）。W-6a 全頁 0 次。
- 「依據：」在 OSP 0 次，失效條件行在 DC 0 次。
- 「續抱參考」在 PAGE、DC、OSP、ADV 皆 0 次。
- 來源晶片「依規則」（element exact）在 DC 與 OSP 皆 0 次。
- W-12b 在 ADV 出現 1 次。

**(b 額外) `b2_hold1_unusable`**
- 31 筆斷言中有 2 筆與期望不符，見下方第 4 點。
- 其餘符合：W-4 在 DC 與 OSP 各 1 次；「依據：」在 OSP 0 次；失效條件行在 DC 0 次；「依規則」晶片 0 次；W-12a 為 1 次；W-12b 為 0 次。

**(c) `c_cand_unusable`，32 筆斷言，全符合期望**
- W-10 在 DC 與 OSP 各 1 次（main）。
- W-11 在 DC 出現 1 次（main）。現行第二行全頁 0 次。
- W-6b 在 OSP 出現 1 次（main）。
- 頁尾 W-15 在 FOOT 出現 1 次。舊句 `本次規則覆蓋度 N%` 全頁 0 次。
- 「進場評估」與「未持有」在 DC、OSP 皆出現（main）。
- 舊句 `本次規則評估未支持進場` 與 `本次未支持進場` 全頁 0 次。數量區間 `500 ~ 1,000 股` 全頁 0 次。
- W-5b 全頁出現 1 次（element exact），位置在 OSP 的 details 內。
- 「依據：」在 OSP 0 次，失效條件行在 DC 0 次。

**(d) `d_cap4viol_unusable`，28 筆斷言，全符合期望**
- DC 違規句 `已違反第 4 條上限：單筆風險` 出現 1 次（element exact、main）。
- 該違規句後面沒有任何 `%`（regex 0 次）。
- 上限清單：
  - W-14c 在 ADV 出現 1 次，全頁 1 次，DC 內 0 次（沒有附註）。
  - W-14a 全頁 0 次，W-14b 全頁 0 次。
  - cap 4 的 detail 文字 `synthetic violated detail of cap 4` 全頁 0 次。
  - 「觀察值：」在 ADV 共 4 次（其他 4 列，cap 4 那列沒有）。
  - 清單內「無法評估」0 次，「已違反」1 次。
- 「續抱參考」全頁 0 次。`actionNotice` 句 `不代表你的部位在上限內` 在 DC 0 次。
- W-4 與 W-11 在 DC 各 1 次（main）。

**(d 額外) `d2_cap4viol_cap1viol_unusable_fallback`，28 筆斷言，全符合期望**
- DC 標題 `已違反 2 條上限：` 出現 1 次（main）。
- cap 4 那列 `第 4 條・單筆風險` 出現 1 次（element exact），後面沒有 `%`。
- cap 1 那列符合 regex `第 1 條・單一標的佔比 [數字]%（上限 [數字]%）`，出現 1 次。
- DC 的 violation 區塊逐字：`已違反 2 條上限：第 1 條・單一標的佔比 35.79%（上限 15.00%）第 4 條・單筆風險`。
- W-14c 在 ADV 出現 1 次，DC 內 0 次。W-14a 為 0 次。
- fallback 句在 DC 出現 1 次（main），在 ADV 清單層級出現 1 次。

**(d 對照) `d3_cap4viol_usable`，24 筆斷言，全符合期望**
- DC 違規句：`已違反第 4 條上限：單筆風險 2.31%（上限 2.00%）`。
- cap 4 那列 detail 與 `觀察值：2.31%　上限：2.00%` 照常顯示。「觀察值：」在 ADV 共 5 次。
- 所有 F-1 新字面全頁皆 0 次。

**(e) `e_cap4passed_unusable`，24 筆斷言，全符合期望**
- cap 4 狀態晶片文字為「無法評估」。
- W-14a 在 ADV 出現 1 次。W-14c 為 0 次，W-14b 為 0 次。
- cap 4 detail 全頁 0 次，「觀察值：」在 ADV 共 4 次。
- DC 內沒有「已違反」。

**(f) `f_def_usable`、`f2_hold1_usable`（25 與 24 筆斷言）**
- F-1 全部新字面（W-4 至 W-15、LINE1、現行第二行）全頁 0 次。
- 「命中 N 條」與「資料完整度 N%」在 ADV 都有。DC 有 `500 ~ 1,000 股`。
- reduce 卡有「減碼參考」與「依據：」，hold 卡有「續抱參考」。兩者 DC 都有「依規則」晶片。
- 我沒有跑改動前版本做逐像素對照，「畫面與改動前相同」我沒有查證，見「缺口」。

### 2. (g) 五個必顯元素（raw-output 的 `data.five`）

| 元素 | 量測結果 |
|---|---|
| `UnvalidatedNotice`（「未經歷史驗證」summary） | 全部 22 次，DC 與 OSP 各 1 個，且都在 default 文字內（main） |
| `OPERATION_REFERENCE_DISCLAIMER` | 全部 22 次，DC 內各 1 個，在 default 文字內（main），不在 details 內 |
| `StaleDataAlert`（`role=alert` 且 `border-amber-700`） | 只有 a2 出現，DC 與 OSP 各 1 個。其餘情境 DC 與 OSP 皆為 0 個（fixture 只在 a2 設過期）。a2 文字逐字：`本評估所依據的收盤資料為 2026-11-19，距今已 10 個交易日未更新，僅供參考，不代表最新市況。` |
| `LimitNoticeBlock` 違規句 | 只有 d、d2、d3 出現。d：`已違反第 4 條上限：單筆風險`。d2：見上。d3：帶數字版本。a、b、b2、c、e、f、f2 的 DC 內違規區塊為 0 個 |
| `SettingsFallbackNoticeLine` | 只有 a2 與 d2 出現（fixture 設了合成句）。DC 內 1 個，`detailsAncestors=0`；ADV 清單層級 1 個，`detailsAncestors=1`（即外層建議卡 details） |

### 3. 量測數值

**W-4 標題換行（375，量 DC 與 OSP）**
- 在 b、b2、d、d2、e，兩處都是：lineCount 2、width 309、height 82、scrollWidth 307 等於 clientWidth 307、`insideViewportX=true`、祖先無 overflow。
- 1280：DC 為 2 行（width 472.98、height 82），OSP 為 1 行（width 538、height 50）。
- 標題字級 24px。

**W-5a 股數格值**
- 375：3 行，width 約 146.5、height 84，字級 20px。
- 1280：a 為 2 行（width 174.58、height 56）；b、c、d 等為 3 行（width 約 140 至 148、height 84）。
- 全部 scrollWidth 等於 clientWidth，無橫向溢出。

**第一行 LINE1**：375 為 2 行（width 309、height 32），1280 為 1 行（width 958、height 16）。

**W-11**：375 為 2 行（width 309），1280 為 1 行（width 958）。

**橫向捲動**：375 為 375/375，1280 為 1280/1280，全部情境皆同。

**cap 4 那列（RC-956 量測，`data.cap4`，座標為捲動後的 viewport 座標，同一影格內相對值有效）**

| 項目 | 375 d（已違反＋W-14c） | 375 e（無法評估＋W-14a） | 1280 d | 1280 e |
|---|---|---|---|---|
| 該列 rect | top −382、bottom −270、left 58、right 317（width 259、height 112） | top −362、bottom −270（height 92） | left 186、right 1094（width 908、height 72） | 同 d，height 72 |
| 附註元素的父節點是否就是該列 `li` | `parentIsRow=true`、`rowContainsNode=true` | 同左 | 同左 | 同左 |
| 附註 bounding box | top −343、bottom −283、left 71、right 304，width 233、height 60 | top −323、bottom −283，width 233、height 40 | width 882、height 20 | 同 d |
| 附註是否在該列 box 內（四邊都比） | `insideRow=true` | `insideRow=true` | `insideRow=true` | `insideRow=true` |
| 與狀態晶片距離 | 4px | 4px | 4px | 4px |
| 離該列底邊 | 13px | 13px | 13px | 13px |
| 離下一列頂邊 | 21px | 21px | 21px | 21px |
| 附註行數 | 3 | 2 | 1 | 1 |
| scrollWidth／clientWidth | 233／233 | 233／233 | 882／882 | 882／882 |
| 該列 scrollWidth／clientWidth | 257／257 | 257／257 | 906／906 | 906／906 |

- 375 d 的 W-14c 在同一列裡換到第 3 行，位置仍在該列元素範圍內。
- d2 的 cap 4 列數字與 d 完全相同。
- W-14c 與 W-14a 的 computed style 相同：color `oklch(0.708 0 none)`、fontSize 14px、fontWeight 400、lineHeight 20px。
- 兩者的 `detailsAncestors` 都是 1（只在外層建議卡 details 內，沒有再包別的 details）。
- 「已違反」晶片在 d 與 d3（usable）的 class 與 computed style 完全相同：`border-orange-400 bg-orange-400 text-neutral-950`、12px、600。
- 「無法評估」晶片（e）則是 `border-dashed border-amber-700 bg-amber-950/40 text-amber-300`。
- 375 的 cap 4 列有 4 列相同結構的其他列，prev 列 height 92、next 列 height 116。

### 4. 與期望不符的 4 筆（兩個寬度各 2 筆，全在 b2）
- `b: "續抱參考" absent on whole page`，期望 0，實際 1。
- `b: "續抱參考" absent in ADV`，期望 0，實際 1。
- 出現位置（原文）：建議卡「命中規則方向」區的 `中性：權重 1.00（命中動作：續抱參考）`，來自 b2 fixture 的 `direction_weights.actions=["hold"]`。
- b2 的 DC 與 OSP 內「續抱參考」都是 0。b（0 條命中）全頁 0。
- 這一行屬於風控裁示說要「保留」的方向權重清單，我只交事實，不判斷。

### 5. 其他事實
- b2 與 c 的 OSP 的「詳細」展開後，仍列有 `失效條件 synthetic invalidation of the hold／add rule`，並與 W-6b 的「僅供追溯」說法並存。DC 內的失效條件行為 0。
- 我先前一版斷言把「依規則」用子字串比對，誤中 W-11 句內的「依規則得出的結論」。已改成 element exact 後重跑。
- 第一次全跑的 stdout 已被第二次全跑覆蓋。

## 缺口

- **沒有對照改動前版本（base commit）**：(f) 的「畫面與改動前相同」我只做到「F-1 新字面全部不出現、usable 的既有文字都在」，沒有做 pixel 或逐字 diff。
- **W-14b 情境沒跑**：fixture 沒有辨識不出 cap 4 的案例（沒有缺 `per_trade_loss` id 的清單）。W-14b 只有「全頁 0 次」的斷言。
- **RC-962 第 5 點沒跑**：也就是 `per_trade_loss` 的 index 不是 4，以及另一條 id 不同但 index 是 4 的案例。這屬單元測試範圍，代跑沒涵蓋。
- **`blockedNotices`**：fixture 的 `blocked_notices` 皆為空陣列，所以 DC 與 ADV 的 blocked 句字面沒驗過。
- **其他 `ADV` 區塊**：未跑未持有且有違規的候選卡（c 沒有違規限制），也沒跑 `held_defensive` 同時有 cap 4 違規的組合。
- 限制清單的 id、名稱與規則文字都是合成，不代表真實後端字面。
- 我沒有做視覺判讀（對比、可讀性、排版是否「分離」的人工判斷），只交 bounding box 與數字。W-14c 在 375 是否算 RC-956 的「分離」，交 qa-e2e 看 `f1u-375-d_cap4viol_unusable-limits.png` 與上表判斷。
- 若 qa-e2e 判定要換備2' 字面，由實作者換常數後須重跑。我沒有試過備2'。

## 下一步

1. qa-e2e 讀 `$S/shots/f1u-*.png`，對照 `$S/f1u-raw-output.json` 的 `data.checks`、`data.cap4`、`data.probes`、`data.five`、`data.texts` 判讀。
2. 判讀 W-14c 在 375 是否「分離」（RC-956）：數字在上表，截圖是 `f1u-375-d_cap4viol_unusable-limits.png` 與 `f1u-375-d2_cap4viol_cap1viol_unusable_fallback-limits.png`。
3. 風控／qa-e2e 判斷上述 b2「續抱參考」出現在方向權重清單，是否在「整卡沒有續抱參考」的範圍內。
4. 收尾：dev server 已停。kill 前用 `ps -eo pid,ppid,args` 確認是我啟的 15403（`node ./node_modules/.bin/next dev --webpack --port 3107`）與其子程序 15415（`next-server`），只 kill 這兩個 PID，沒用 pkill。kill 後 `ps` 查無 next 行程，`curl localhost:3107` 連線失敗（exit 7）。沒讀 `.env*`，沒碰 `backend/data/`，沒對 `apps/` 遞迴搜尋，沒執行 `.bat`，沒改 repo 內任何檔案，沒 commit。截圖只留在 scratchpad，驗收結束後即可刪除。
