# 排程台缺口揭露：e2e-fallback 代跑證據

- 審查者／交件者：qa-automation
- 日期：2026-12-26
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 排程台缺口揭露：e2e-fallback 代跑證據（qa-automation，2026-12-26）

preview MCP 不可用，改用 Playwright 加預裝 Chromium，接真後端與真前端（非 mock）。

**結論：我不出實機驗收的 PASS／FAIL。** 我的角色紅線與 `e2e-fallback` skill 規定代跑者只交事實，Verdict 由 qa-e2e 出。下表的「一致／不一致」只是預期與實際的機械比對。已跑到的項目全部一致；「有待結算賣出指令」的狀態沒有實機驗到。

### 環境
- 分支 HEAD `1de2dd32`。跑完後 `git status --porcelain` 為空，沒改 code、沒 commit。`next dev` 改寫了 gitignore 內的 `frontend/.next`。
- 後端 `uv sync --frozen`，裝進 scratchpad venv，再用 `uv run --frozen --no-sync uvicorn`，綁 127.0.0.1:8000。DB 是 `/tmp/claude-0/s/335715294643/scratchpad/e2e-gap/data/e2e.db`。
- 前端 `next dev` 16.4.6，綁 127.0.0.1:3000，用既有 `node_modules`。
- 後端的對外 proxy 指向關閉的埠 127.0.0.1:9，行情抓取全部 connection refused，沒有連外。
- provenance：playwright 是 `/opt/node-tools/node_modules/playwright/index.js`，chromium 是 `/opt/pw-browsers/chromium-1243/chrome-linux64/chrome`，都在 `/opt/` 下。
- 我啟動的程序都已停掉。
- 資本額 1,000,000 是合成值。
- 預期字串由腳本直接解析風控檔的 B-1、B-2、B-3，比例填 30，不取自 `wording.py`。

### 情境結果
截圖目錄：`/tmp/claude-0/s/335715294643/scratchpad/e2e-gap/shots/`。deviceScaleFactor 2。

| 情境與步驟 | 預期 | 實際 | 比對 | 截圖（桌面／375px） |
|---|---|---|---|---|
| 1. 空 DB 開 `/playbook`（`unconfirmed`） | 揭露區塊在，7 段，位置正確 | 1 個區塊，`lead`、4 點、2 段 | 一致 | `1-unconfirmed-desktop.png`／`1-unconfirmed-mobile375.png` |
| 1b. 確認規則集畫面的鐵律① | 等於 B-3 | 兩種寬度逐字相同 | 一致 | `1-iron1-desktop.png`／`1-iron1-mobile375.png` |
| 2. 用 UI 填資本額並確認規則集（POST 回 200），得到空帳冊（`normal`） | 同情境 1 | 同上 | 一致 | `2-confirmed-empty-desktop.png`／`2-confirmed-empty-mobile375.png` |
| 2b. 開全部出清對話框，走兩步 | 對話框內沒有這塊 | 兩步都沒有該元素，也沒有任何一段文字。未確認狀態（桌面）與已確認狀態（桌面、375px）都查了 | 一致 | `2-confirmed-empty-desktop-dialog-1.png`、`-dialog-2.png`／`2-confirmed-empty-mobile375-dialog-1.png`、`-dialog-2.png` |
| 2c. 空帳冊送出全部出清（只做桌面） | 回條出現，揭露仍在 | POST 回 200，`total_shares` 0，凍結至 2027-01-22，揭露區塊 1 個 | 一致 | `2-confirmed-empty-desktop-after-submit.png`（送出只做一次，無 375px 版） |
| 3. 重新載入（`emergency_frozen`） | 揭露仍在 | 同情境 1 | 一致 | `3-frozen-desktop.png`／`3-frozen-mobile375.png` |

情境 1、2、3 另有只拍區塊的 `*-block.png`。

情境 1、2、3 在兩種寬度的共同比對：
- DOM 的 7 段與該頁收到的 `/api/playbook/today` 之 `cash_floor_gap_notice` 逐字相同。
- DOM 的 7 段與風控定稿 B-1、B-2 逐字相同。
- 四點開頭依序是 `1. `、`2. `、`3. `、`4. `，沒有重複編號。區塊內沒有 `ol`、`ul`、`li`、`details`、`button`。
- 沒有收合或截斷：`lineClamp` 是 none、`overflow` 是 visible，各段的 scroll 尺寸沒有超出 client 尺寸。
- `main` 內順序是 h1 列、`role=status` 容器、揭露區塊、歸屬語、頁面摘要。
- 三句 `page_summary` 之內沒有揭露文字，API 其他欄位也不含 `lead`。
- 情境 2c 送出後，回條在揭露區塊上方。

### 量測值
| 項目 | 1280px | 375px |
|---|---|---|
| `scrollWidth`／`clientWidth` | 1280／1280 | 375／375 |
| 區塊左右緣、高度 | 144 到 1136，高 274 | 16 到 359，高 614 |
| 字級（7 段） | 14px | 14px |
| 文字色／背景色（RGB） | 229,229,229／20,20,20 | 同左 |
| 對比 | 14.625:1 | 14.625:1 |

鐵律①那一句字級 14px，顏色 `lab(84.92 0 -0.0000119209)`。它的對比比值我沒有計算。

### 後端停掉時
停掉我自己的後端程序群組後，`/health` 回 000。兩種寬度、兩種路徑結果相同：
- 路徑 A：頁面已載入，再觸發 focus refetch。
- 路徑 B：全新載入。

實際畫面：
- 揭露區塊消失（數量 0，路徑 A 在 refetch 前是 1）。
- `main` 全文是「排程台／全部出清／無法載入排程台資料：無法連線到後端服務」。
- 有紅色錯誤提示，「全部出清」按鈕仍在。
- 指令帳冊與其他內容也一併消失。

截圖：`4-backend-down-after-load-desktop.png`、`4-backend-down-after-load-mobile375.png`、`5-backend-down-fresh-desktop.png`、`5-backend-down-fresh-mobile375.png`。

### console／page error
- page error：0 筆。
- 後端運作中：console error 與 warning 0 筆，failed request 0 筆。
- 後端停掉後：console 有 8 筆 `Failed to load resource: net::ERR_CONNECTION_REFUSED`（兩種寬度各 4 筆）。對應 8 筆失敗請求，都是 `GET http://localhost:8000/api/playbook/today`。

### 無法驗證的項目
1. **有待結算賣出指令的狀態，以及揭露與該區塊的相對位置。**
   - 公開 API 建不出持股。進場指令需要非示範來源的日線，本次離線；專案的示範種子資料會被引擎排除。
   - 依 skill 第 4 節，我沒有自行塞假資料。空帳冊全部出清只回「未產生賣出指令」，`pending_exit_block` 是 null。
   - 此項只有前端單元測試的宣稱（見前端交件），不是實機證據。
2. **持有部位全部賣出並結算後的狀態。** 原因同上，情境 3 是空帳冊的凍結。
3. **`defense` 等其他模式。** 需要行情資料。
4. **30% 以外的比例。** 實機只跑到預設參數 0.30。

### 其他觀察（原樣列出，由 qa-e2e 判讀）
- 375px 整塊高 614px。
- 凍結與已確認空帳冊頁面上有離線造成的警示，例如「加權指數資料狀態為「資料不足」…」。
- 這兩個狀態的指令帳冊是「無」，歸屬語仍寫「此指令是你於 2026-12-26 自行設定的規則之機械執行結果…」。
- 截圖左側的圓形「N」是 `next dev` 的開發指示器，不是產品元件。它在部分 375px 全頁截圖上蓋住了揭露文字（例如 `3-frozen-mobile375.png` 第 3、4 點），要看完整文字請看 `*-block.png` 或上面的 DOM 比對。

### 腳本與原始輸出
- `/tmp/claude-0/s/335715294643/scratchpad/e2e-gap/scripts/`：`common.js`、`states.js`、`down.js`、`start.sh`。
- `/tmp/claude-0/s/335715294643/scratchpad/e2e-gap/logs/`：`states.json`（含對話框全文與量測原值）、`down.json`、`today-initial.json`、`backend.log`、`frontend.log`。
- 執行指令是 `node states.js`，之後 `node down.js <後端程序群組 ID>`。
