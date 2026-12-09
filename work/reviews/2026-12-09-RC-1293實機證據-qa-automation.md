# RC-1293 實機證據（e2e-fallback）

- 審查者：qa-automation
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
4 情境 × 375／1280 共 8 次已跑完，`error` 全為 null，stderr 0 byte，exit 0。只交事實，不下 PASS／NEEDS_CHANGES。
- 沒改產品碼或測試檔，沒 commit、沒 push。
- 沒讀 `.env*`，沒碰 `backend/data/`，沒對 `apps/` 遞迴搜尋，沒安裝任何東西。
- 我沒用 Read 看截圖，截圖交 qa-e2e 看圖。

## 各部門回報

**路徑與指令**（`$S` = `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad`）
- 輸出目錄：`$S/e2e-rc1293/`。
- 前例 `$S/e2e-notheld/` 未動，新檔都是複製後另寫。
- fixture 產生器：`$S/e2e-rc1293/rc-genfix.js`。
- fixture：`$S/e2e-rc1293/rc1293-fixtures.json`。
- runner：`$S/e2e-rc1293/rc-runner.js`。相對前例只加一段，在建議卡外層 `<details>` 展開後，取「命中規則方向」`<h3>` 所在區塊內所有 `li`、`p`，記錄 tag、class、`text-amber-300` 旗標、可見性與 outerHTML。
- 原始輸出：`$S/e2e-rc1293/rc1293-raw-output.json`（`rc-stdout.txt` 同內容）。
- stderr：`$S/e2e-rc1293/rc-stderr.txt`。
- dev log：`$S/e2e-rc1293/next-dev.log`。
- git 前狀態：`$S/e2e-rc1293/git-state.txt` 與 `$S/e2e-rc1293/status-before.txt`。
- 儀器來源：
  - `playwrightModule` = `/opt/node-tools/node_modules/playwright/index.js`
  - `chromiumExecutable` = `/opt/pw-browsers/chromium-1243/chrome-linux64/chrome`
  - `trustedPrefix` = `/opt/`
  - fail-closed 斷言通過。
- 指令：
```
cd /home/user/AICompany/.claude/worktrees/candidate-hide-conflict/apps/stock-desk/frontend && ./node_modules/.bin/next dev --webpack --port 3191
cd $S/e2e-rc1293 && node rc-genfix.js $S/e2e-rc1293
GROUP=rc1293 PW_CHROME=/opt/pw-browsers/chromium-1243/chrome-linux64/chrome OUT_DIR=$S/e2e-rc1293 BASE_URL=http://localhost:3191 NODE_PATH=/opt/node22/lib/node_modules:/opt/node-tools/node_modules PW_MODULE=/opt/node-tools/node_modules/playwright/index.js node $S/e2e-rc1293/rc-runner.js > rc-stdout.txt 2> rc-stderr.txt
```

**Fixture 表**
- 日線都是 80 根合成資料，最新收盤 102.00。`limits_check` 全 `passed`。
- 所有 `localhost:8000/**` 由 `page.route` 回合成 fixture。
- 未持有 `positions: []`；持有 1 筆（avg_cost 100）。

| 代號 | symbol | held／持倉 | advice action | matched_rules | direction_weights | has_conflict |
|---|---|---|---|---|---|---|
| s1_cand_def_stoploss | 9801 | false／無 | reduce | d1（reduce 0.4） | 防禦型 0.4，actions = reduce、stop_loss | true |
| s2_cand_def_takeprofit | 9802 | false／無 | reduce | d1（reduce 0.4） | 防禦型 0.4，actions = reduce、take_profit | true |
| s3_cand_multi | 9803 | false／無 | insufficient_data | c1（add 0.6）、d1（reduce 0.4） | 建設性 0.6（add）、防禦型 0.4（reduce、stop_loss、take_profit） | true |
| s4_held_multi | 9804 | true／1 筆 | insufficient_data | 同 s3 | 同 s3 | true |

- 你沒有指定 s1、s2 的 advice action，我用 `reduce`，這是我的選擇。s3、s4 用 `insufficient_data`，沿用前例的衝突卡。

**截圖**
- 路徑：`$S/e2e-rc1293/shots/rc1293-{375|1280}-{代號}-{類型}.png`，共 48 張。
- 類型有四種：
  - `main-decision`：決策摘要卡主視圖。
  - `main-keylevels`：關鍵價位面板主視圖。
  - `fullpage-collapsed`：全頁，全部收合。
  - `advice-open`：建議卡外層 `<details>` 展開。
- 另有兩種：
  - `keylevels-detail-open`：面板「查看計算依據」展開。
  - `fullpage-all-open`：全頁，另加頁尾「本頁揭露與計算依據」展開。
- 這兩種是前例沿用的額外展開，不在你這次指定的三種裡。
- 例：`$S/e2e-rc1293/shots/rc1293-375-s3_cand_multi-advice-open.png`。

**逐字文字**：建議卡「命中規則方向」`<h3>` 區塊內所有 `li`、`p`，依 DOM 順序。`[amber]` 表示 class 含 `text-amber-300`，沒標的都不含。每筆都是可見（`visible=true`）。

s1（375 與 1280 完全相同）
- `<li>` 防禦型 100%
- `<p>` 頁尾「建議卡」涵蓋本區資料來源、揭露事項與計算方式說明。
- `<li>` 防禦型：權重 0.40
- 沒有黃字。

s2（375 與 1280 完全相同）
- 三條與 s1 逐字相同，沒有黃字。

s3（375 與 1280 完全相同）
- `<li>` 建設性 60%
- `<li>` 防禦型 40%
- `<p>` 頁尾「建議卡」涵蓋本區資料來源、揭露事項與計算方式說明。
- `<li>` 建設性：權重 0.60
- `<li>` 防禦型：權重 0.40
- `<p>` [amber] 本次同時命中方向相反的規則，無論上方操作摘要呈現的是什麼，這兩個方向的規則都已命中。
- 黃字只有這一句。

s4（375 與 1280 完全相同）
- `<li>` 建設性 60%
- `<li>` 防禦型 40%
- `<p>` 頁尾「建議卡」涵蓋本區資料來源、揭露事項與計算方式說明。
- `<li>` 建設性：權重 0.60（命中動作：加碼參考）
- `<li>` 防禦型：權重 0.40（命中動作：減碼參考、停損型減碼參考、分批獲利了結）
- `<p>` [amber] 本次命中規則涵蓋一種以上動作，方向分布如上列所示。
- `<p>` [amber] 本次同時命中方向相反的規則，無論上方操作摘要呈現的是什麼，這兩個方向的規則都已命中。
- 兩句黃字都在。

事實摘要：
- 8 次裡「命中規則方向」區塊都只出現 1 個。
- 建議卡外層 `<details>` 起始都是收合（`wasOpen` false），都存在。
- 黃字「本次命中規則涵蓋一種以上動作…」只在 s4 出現。
- 黃字「本次同時命中方向相反…」在 s3、s4 出現。

**console／network／requestfailed**
- `requestfailed`：8 次全為空陣列。
- console 8 次都只有兩條，無 error、warning、pageerror：
  - `[info] %cDownload the React DevTools for a better development experience: https://react.dev/link/react-devtools font-weight:bold`
  - `[log] [HMR] connected`
- network 全為 200，全是 `localhost:8000`。未持有 5 條，持有（s4）6 條。
- `horizontalOverflow`：8 次的收合、面板展開、頁尾全開三個時間點全為 false。

**HEAD 與 PID**
- 受測 worktree HEAD 前後都是 `977b7e1dce81d6e463b5b518846290da0333c981`。
- `git status --short` 前後都是 0 行。
- dev server PID：22686（node／npm 父程序）與 22776（其子程序 next-server）。
- 收尾只執行 `kill 22776 22686`，`ps` 確認都已不在。沒用 pkill。

## 驗證
- 8 次 `error` 都是 null，stderr 為空。
- 48 張截圖已產生。
- 沒被權限擋下，沒有繞過。

## 下一步
- 截圖與逐字文字交 qa-e2e 判讀。原始 JSON 在 `$S/e2e-rc1293/rc1293-raw-output.json`，區塊 outerHTML 在每筆 `data.directionBlock.blocks[].outerHTML`。
- 沒有缺口。我沒看到需退回實作者的異常，但是否為異常由 qa-e2e 判斷。
