# 小修實機證據（fix/usability-small-ui）

> 以 `e2e-fallback` 代跑（代跑者：qa-automation）。本文只記事實與量測值，**不下 PASS／FAIL**，判讀權屬 qa-e2e。
> 畫面資料皆為**合成示範資料**（`demo_synthetic`，離線 demo seed）。
> 檔案位置註記：截圖、JSON、stdout、`run-evidence.js` 在主 checkout `/home/user/AICompany/work/reviews/2026-12-16-小修實機證據/`；
> 本 README 因 Write 工具限制只能寫在 worktree 副本，請 coordinator 複製到同一資料夾。

## 被測物

- 分支 `fix/usability-small-ui`，commit `2bbcd0eac5c80d0848bacf70af0dc07014c8849d`（detached checkout，worktree 無任何修改）。
- 前端：`npm ci && npm run build && npm start`（production build，:3000）。
- 後端：`uvicorn app.main:app --port 8000`，三顆 DB（`STOCK_DESK_DB_PATH`／`_MARKET_DB_PATH`／`_RESEARCH_DB_PATH`）指向 scratchpad 拋棄式暫存檔；
  `python -m app.demo.seed` 灌合成資料（3 持倉：2330、0050、00631L；3 條警示規則）；
  後端 `HTTP(S)_PROXY`／`ALL_PROXY` 指向 `127.0.0.1:9`（斷外網）。scheduler 未啟動。未讀 `.env*`、未碰 `backend/data/*.db`。
- 每個寬度（375／1280）各用**全新**暫存 DB 重跑一次完整腳本（C-1 會刪警示規則，故排在最後）。
- 瀏覽器開 `http://localhost:3000`（不是 127.0.0.1：後端 CORS 只放 localhost，第一次用 127.0.0.1 全部被 CORS 擋，該批證據已作廢並刪除）。
- Playwright 網路層對 `/api/playbook/(rebalance|emergency-exit|settle)` 做 abort；兩個寬度 `blockedAttempts` 皆為空（沒有任何請求嘗試送出）。

## 儀器

| 項目 | 實際值 |
| --- | --- |
| playwright 模組 | `/opt/node-tools/node_modules/playwright/index.js`（版本 1.63.0） |
| Chromium 執行檔 | `/opt/pw-browsers/chromium-1243/chrome-linux64/chrome`（`browser.version()` = 158.0.8127.36） |
| 信任前綴 | `/opt/`（runner 開頭 fail-closed 斷言通過；`provenance` 見 `stdout-*.txt`） |
| 未安裝任何瀏覽器／playwright | 是。僅對**受測專案**做 `uv sync --frozen`、`npm ci`（專案自身依賴，非儀器） |

注意：該 `chrome` 是一支 11 KB 的 sh wrapper（會啟動 `real/chrome-linux64/chrome`）；
skill 附錄所列的 `chromium-1194/chrome-linux/chrome` 路徑在本環境不存在，以探測結果為準。

viewport：375×812 與 1280×900；deviceScaleFactor 2。

## 檔案

- `run-evidence.js`：執行腳本（原文）。執行：`PW_CHROME=... OUT_DIR=<本資料夾> WIDTH=375|1280 BASE_URL=http://localhost:3000 API_URL=http://localhost:8000 NODE_PATH=/opt/node-tools/node_modules node run-evidence.js`
- `stdout-375.txt`／`stdout-1280.txt`：未改寫 stdout（含 provenance）；`stderr-*.txt` 為空。
- `measurements-375.json`／`measurements-1280.json`：同內容 JSON 檔。
- 截圖：`c1-*`、`b5-*`、`c4-*`、`reg-*`（命名見下）。

## C-1：警示規則錨點

首頁 `AlertStatusStrip` 依狀態有不同連結。我在同一個暫存 DB 依序構造 4 個狀態（API：evaluate／ack／PUT settings／DELETE rules），每個狀態重新載入首頁、點連結、量 `#alert-rules` 的 `getBoundingClientRect().top`（相對 viewport），並於 2.5 秒後再量一次（兩次相同）。

| 狀態 | 首頁顯示字面 | 連結文字／href | 375：top／scrollY／docHeight | 1280：top／scrollY／docHeight |
| --- | --- | --- | --- | --- |
| 1 有規則、無事件 | 「3 條規則已設定。這裡沒有列出待處理警示，不代表警示檢查已完成。」 | 頁面上**沒有**「管理警示規則」或「去設定」連結 | 不適用 | 不適用 |
| 2 有 3 則待處理警示 | 「3 條待處理警示」 | 「管理警示規則」`/settings#alert-rules` | 16／4313／5225 | 389／2426／3371 |
| 3 排程未啟用（PUT settings alerts.enabled=false） | 「排程目前未啟用，警示評估暫不會更新」 | 「管理警示規則」`/settings#alert-rules` | 16／4313／5225 | 389／2426／3371 |
| 4 無規則、無待處理事件 | 「尚未設定警示規則」 | 「去設定」`/settings#alert-rules` | 186／4143／5016 | 518／2297／3242 |

- `#alert-rules` 的 computed `scroll-margin-top` = `16px`。
- 觀測備註（僅事實）：1280 寬度各狀態 top 為 389／389／518，不是 16；落地後 `docHeight - innerHeight - scrollY` 在 1280 狀態 2、3 為 3371-900-2426=45，狀態 4 為 3242-900-2297=45；375 狀態 4 為 top 186（5016-812-4143=61）。我沒有量測「捲動當下」的文件高度，無法判定是否為捲動後內容又增高所致，留給 qa-e2e 判讀。
- 直接開 `/settings`（無 hash，狀態 2 資料）：額外等待 0／800／2000／4000 ms 各量一次，
  375：`scrollY` 皆 0，`#alert-rules` top 皆 4329；1280：`scrollY` 皆 0，top 皆 2815。頁面未自動捲動。
- 截圖：`c1-{375,1280}-home-{1-rules-no-events,2-pending-events,3-scheduler-disabled,4-no-rules}.png`、`c1-{375,1280}-landing-{2-pending-events,3-scheduler-disabled,4-no-rules}.png`、`c1-{375,1280}-settings-nohash.png`。
- 只量了首頁 `AlertStatusStrip` 的三種連結；導覽列等其他入口沒有逐一找。

## B-5：庫存新增持倉表單（`/positions` →「新增」）

欄位以 `#market`、`#instrument_type`、`#currency`、`#quantity`、`#avg_cost` 讀值（`measurements-*.json` 的 `b5.steps`，兩個寬度結果相同）。

| 步驟 | market | currency | quantity | avg_cost | 截圖 `b5-{375,1280}-…` |
| --- | --- | --- | --- | --- | --- |
| 0 初始 | `""`（請選擇） | `""`（請選擇） | `""` | `""` | `0-initial` |
| (a) 選台股 | `TW` | `TWD`（TWD（新台幣）） | `""` | `""` | `a-select-TW` |
| (b) 改美股 | `US` | `USD`（USD（美元）） | `""` | `""` | `b-switch-US` |
| (c) 重開表單：選 TW | `TW` | `TWD` | `""` | `""` | `c1-fresh-select-TW` |
| (c) 手選 USD | `TW` | `USD` | `""` | `""` | `c2-user-picks-USD` |
| (c) 市場改 US | `US` | `USD` | `""` | `""` | `c3-market-back-US` |
| (c) 市場再改 TW | `TW` | `USD` | `""` | `""` | `c4-market-TW-again` |
| (c') 重開表單：選 US | `US` | `USD` | `""` | `""` | `c5-fresh-select-US` |
| (c') 手選 TWD | `US` | `TWD` | `""` | `""` | `c6-user-picks-TWD` |
| (c') 市場改 TW | `TW` | `TWD` | `""` | `""` | `c7-market-TW` |
| (c') 市場改 US | `US` | `TWD` | `""` | `""` | `c8-market-US` |

- 市場選項字面：「台股（TW）」、「美股（US）（資料來源未經真實環境驗證）」。
- 價格欄位的 id 為 `avg_cost`（腳本探測 `avg_cost|cost|price|entry_price`，只有 `avg_cost` 存在）。全程未送出表單。

## C-4：首頁市場選擇列

流程：首頁搜尋框輸入 `ZZZZ9`（目錄查不到）按 Enter →（點導覽列 `a[href="/positions"]`）→（點導覽列 `a[href="/"]`）→ 再輸入 `ZZZZ9` Enter 作對照。以 `document.body.innerText` 是否含提示句判斷選擇列。

| 步驟 | path | 選擇列存在 | 截圖 `c4-{375,1280}-…` |
| --- | --- | --- | --- |
| 1 首頁 Enter 後 | `/` | 是 | `1-picker-on-home` |
| 2 換到庫存頁 | `/positions` | 否 | `2-other-page` |
| 3 回首頁 | `/` | 否 | `3-back-home` |
| 4 首頁再輸入同代號 Enter（對照） | `/` | 是 | `4-reopen` |

- 選擇列字面（逐字）：「查無此代號對應的市場，請手動選擇。」「台股（TW）」「美股（US）（資料來源未經真實環境驗證）」「取消」。
- 兩個寬度結果相同。375 寬度選擇列在搜尋框下方換行顯示（見 `c4-375-1-picker-on-home.png`）。

## 回歸：console error 與 API ≥400

- 逐頁（`/`、`/position/2330?market=TW`、`/playbook`、`/positions`、`/settings`、`/backtest`）在兩個寬度：`newConsoleErrors` 皆為 0，`newApiGE400` 皆為 `[]`。
- B-5、C-4、C-1、回歸四段各自的 log（`b5Log`／`c4Log`／`c1Log`／`regressLog`）：兩個寬度 `consoleErrors` 0 筆、`apiGE400` `[]`、`failedRequests` `[]`。
- 截圖：`reg-{375,1280}-_*.png`（fullPage）。

## 環境註記與限制

- 截圖依任務指示放在主 checkout 的 `work/reviews/`；e2e-fallback 第 6 節原則為截圖僅放 scratchpad、不入 commit，請 coordinator 決定是否 commit 這批 PNG（內容皆為合成資料）。
- 暫存 DB 上的寫入：evaluate、ack 事件、PUT settings（alerts.enabled false 後改回 true）、DELETE 3 條警示規則；皆在拋棄式 DB。
- 第一次嘗試誤用 scratchpad 內已存在、含真實 TWSE 日線的舊 DB，seed 自行拒絕寫入，未造成變更；之後改用全新 DB。
- 程序：後端與前端皆依 PID 停止，結束後 `:8000`、`:3000` 無回應（已確認釋放）。
