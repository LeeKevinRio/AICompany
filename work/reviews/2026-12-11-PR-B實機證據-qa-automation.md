# PR-B 實機證據（e2e-fallback）

- 審查者：qa-automation
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
PR-B 的 e2e-fallback 證據已收齊：被測 `c2cf0561` 與基準 `b76dd267` 各跑 2 種寬度（375、1280）× 3 個情境，共 12 次載入，12 次皆成功。以下只交事實，不下 PASS 或 NEEDS_CHANGES，判讀交給 qa-e2e。

## 各部門回報（代跑者：qa-automation）

### 儀器來源（供 qa-e2e 做儀器查核）
- provenance：`playwrightModule=/opt/node-tools/node_modules/playwright/index.js`，`chromiumExecutable=/opt/pw-browsers/chromium`，`trustedPrefix=/opt/`。
- runner 保留 assertTrusted 的 fail-closed 斷言，兩條路徑都以 `/opt/` 開頭。
- 沒有執行任何安裝指令。
- `tested` 與 `baseline` 的 stdout 開頭都沒有 `e2e-fallback: ABORT`。

### 被測與基準的範圍
- `git diff --stat b76dd267 HEAD -- apps/stock-desk` 只有前端 5 個檔案：`dataStatusLabel.ts`、`DirectiveLedger.tsx` 與 3 個測試檔。後端沒有差異。
- 基準 `b76dd267` 是被測 `c2cf0561` 的祖先。
- 兩邊後端 stub 完全相同，所以兩邊的可見文字差異只來自前端。

### 三個情境
| 情境 | 內容 |
|---|---|
| `gap` | warnings 含 T1 無來源版、T1 帶來源版、T2（帶來源）、T3 無來源版、T7。帳冊 5 列：fresh+`MIXED_SOURCES_REASON` 全文、backup、cached_stale、未知值 `foo`、R3 跳過列（rule_summary 為 T9 新寫法）。結算區：S1 cached_stale 帶來源版，加 S1 無來源版（unavailable）。出清回執：`EMERGENCY_EXIT_NO_DATA_NOTE` 放在 `warnings[]`。 |
| `gap_t8` | warnings 含 T1 帶來源版、T2 無來源版、T3 帶來源版、T8。帳冊與結算區同 `gap`。出清回執：`EMERGENCY_EXIT_NO_DATA_NOTE` 接在 `message` 之後。 |
| `normal` | 對照頁：全部 fresh、warnings 為空，結算區只有摘要句和一筆已成交。沒有出清流程。 |

### 事實表（被測 tested；基準 base）

#### 1. 帳冊「資料狀態…・來源…」逐字
`<p>` 的 textContent 另外包含 DataMetaStatusBadge 的徽章文字，以下兩種都列出。

| 列 | 被測（含徽章文字） | 基準 |
|---|---|---|
| 2330 S1（fresh+MIXED） | `資料狀態 主要源・來源 twse` + MIXED 全文 | `資料狀態 fresh・來源 twse` + MIXED 全文 |
| 2317 P1（backup） | `資料狀態 備援源・來源 tpex` + 徽章「備援源」 | `資料狀態 backup・來源 tpex` + 徽章「備援源」 |
| 2454 R1（cached_stale） | `資料狀態 快取資料・來源 twse` + 徽章「快取資料（取得時間不明，可能未含最近交易日）」 | `資料狀態 cached_stale・來源 twse` + 同一徽章 |
| 2882 R1（`foo`） | `資料狀態 foo・來源 bar` + 徽章「foo」 | 相同 |
| 2603 R3（fresh） | `資料狀態 主要源・來源 twse` | `資料狀態 fresh・來源 twse` |
| normal 兩列 | `資料狀態 主要源・來源 twse` | `資料狀態 fresh・來源 twse` |

fresh 那列的 MIXED 全文同時出現，且與「資料狀態 主要源」在同一個 `<p>`。MIXED 全文的 `{sources}` 我填「twse、tpex」。

#### 2. RC-1633 十六項整頁掃描
範圍包含 warnings、`rule_summary`、結算區和出清回執。我另外掃了 `document.title`、屬性（aria-、data-、title 等，共 11 個，無命中）、DOM textContent（含隱藏）。展開前、展開後、出清回執後各掃一次。

| 版本 | 可見文字命中 | 屬性命中 | 隱藏 DOM 另增命中 | title 命中 |
|---|---|---|---|---|
| 被測，全部 12 次載入 | 0 | 0 | 0 | 0 |
| 基準，`gap` 與 `gap_t8`，375/1280 | `fresh`×2、`backup`×1、`cached_stale`×1 | 0 | 0 | 0 |
| 基準，`normal`，375/1280 | `fresh`×2 | 0 | 0 | 0 |

基準的命中位置全部在帳冊「資料狀態」行，也就是 PR-B 要修的位置。逐一列出：
- `資料狀態 fresh・來源 twse`：2330 列與 2603 列。`normal` 頁則是 2330、2317 兩列。
- `資料狀態 backup・來源 tpex`。
- `資料狀態 cached_stale・來源 twse`。

基準沒有其他命中。被測與基準在 warnings、`rule_summary`、結算區、回執都無命中。

#### 3. `<details>` 與展開
- 這頁沒有 `<details>`（count=0），所以展開前後內容完全相同。這是照實記錄。
- 出清對話框不是 details。

#### 4. 結算區與 S1
- 兩個版本、兩種寬度，結算區都出現 2 筆缺開盤價的列：S1 cached_stale 帶來源版與 S1 無來源版。
- 逐字：
  - `2330 預定執行日 2026-12-10 尚無日線開盤價（資料狀態「快取資料」／來源 twse），本筆未結算，維持待結算狀態。`
  - `2317 預定執行日 2026-12-10 尚無日線開盤價（資料狀態「資料不足」），本筆未結算，維持待結算狀態。`
- 同一段文字在結算區出現兩次：`warnings` 段落一次，`unsettled` 的 `<li>` 行尾（以「｜」接在 line 後面）一次。
- 結算區掃描 16 項無命中。
- S1 已被涵蓋。`normal` 頁結算區沒有缺開盤價列（`noOpenPriceCount=0`）。

#### 5. R3 跳過列
- 逐字：`R3 順延上限：同一批順延累計 3 次後跳過該批。｜M1 今日未評估（加權指數資料「資料不足」），本批順延第 3 次，累計達 3 次，跳過本批`
- 兩個版本，整頁「。，」出現 0 次（可見文字和隱藏 DOM 都是 0）。
- 只有一個逗號。

#### 6. 375 寬度的出清回執句尾
- 被測與基準各 2 個變體，共 4 筆，句尾「這筆會維持待結算。」的狀況相同：
  - 變體 A（放在 `warnings` 的 `<li>`）。
  - 變體 B（接在 `message` 的 `<p>` 後面）。
  - textContent 與 innerText 都以該句結尾。
  - 句尾文字的 client rect 全落在視窗內：A 的 `maxTailRight=235`，B 的 `maxTailRight=215`，視窗寬 375。
  - 被測與基準在句尾區段的幾何數值也相同（例如 A 的 rect x/y 都是 109/574）。
  - 該元素 `overflow=visible`、`lineClamp=none`、`textOverflow=clip`，沒有 clippingAncestors。
  - 回執 banner 的 scrollWidth 與 clientWidth 相等（341/341）。
- 變體 A 最後一個 `<li>` 全文：`2330第 1 批 300 股的出清賣出指令已產生，並已算入本回執的批數與股數合計。這檔資料狀態為「資料不足」，目前沒有可用的日線資料，指令沒有參考價；結算依預定執行日 2026-12-11 的開盤資料判定，若該日仍沒有開盤資料，這筆會維持待結算。`
- 回執出現後掃描 16 項，被測無命中；基準命中同上面第 2 項（來自帳冊）。

#### 7. console、網路、溢位
- console error 與 pageerror：12 次載入全為 0（每次有 2 筆非 error 的 console，內容未展開列出）。
- 非 200 請求（排除 204 預檢）：0。`requestfailed`：0。
- 被 stub 攔下的請求只有 `GET /api/playbook/today`，有出清流程的情境再加 `POST /api/playbook/emergency-exit`。
- 橫向溢位：375 寬 `docScrollWidth=375`，1280 寬 `docScrollWidth=1280`，展開前、展開後、回執後都是 `false`。

#### 8. 可見文字 diff（被測 vs 基準）
- 只有「資料狀態」行，在 `gap`、`gap_t8`、`normal` 與回執後的文字檔都一樣：
  - `fresh` → `主要源`
  - `backup` → `備援源`
  - `cached_stale` → `快取資料`
- 其他行全部相同，包含 warnings、rule_summary、結算區、回執、`foo` 列。
- 完整 diff 在 `text-diff.txt`。

### 截圖觀察（供判讀者參考）
- 帳冊與結算區近照是元素截圖，帳冊近照中間會疊進一條 sticky 狀態列（「正常」與「全部出清」按鈕）。
- 每張截圖都有 Next dev 的「N」指示器疊在畫面上。
- 這兩者都不是產品缺陷。

## 驗證
- 執行方式：用絕對路徑 `PW_MODULE=/opt/node-tools/node_modules/playwright`，`PW_CHROME=/opt/pw-browsers/chromium`，`BASE_URL` 分別為 `http://localhost:3401`（被測）與 `http://localhost:3402`（基準），`LABEL=tested` 或 `base`，執行 `node runner.js`。
- 事實表由 `facts.py` 從 raw JSON 產生。我再人工核對了回執、帳冊、結算區截圖與 diff。
- 狀態：
  - 被測與基準的 dev server 已用 PID 結束，已確認無殘留 `next` 程序，3401 與 3402 已無回應。
  - 基準 worktree 已 `git worktree remove` 並 prune，目錄已不存在。
  - 被測 worktree 的 `git status --short` 為空。我另外刪了 dev server 產生、被 gitignore 的 `frontend/.next/`。
  - 沒有修改產品碼或測試，沒有 commit 或 push。
  - 沒有讀 `.env*`，沒有碰 `*.db`，沒有跑 `.bat`，沒有遞迴搜尋 `apps/`。
  - 沒有執行任何套件安裝指令。
  - 基準 worktree 的 `node_modules` 用 `cp -a` 複製（兩邊 `package-lock.json` 的 md5 相同，皆為 `4a1b7bf9664b583bc51ea346339ea465`）。

## 輸出檔絕對路徑
目錄 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-prb/`，以下為相對於它的檔名：
- `runner.js`、`genfix.js`、`extract.py`、`facts.py`（腳本原文）。
- `facts.txt`（事實總表，被測在前、基準在後）。
- `raw-output-tested.json`、`raw-output-base.json`（含 provenance 與未改寫的原始結果）。
- `stdout-tested.txt`、`stdout-base.txt`（執行 stdout）。
- `fixtures.json`、`strings.json`（stub 內容與定稿字面對照）。
- `wording-consts.json`（用 ast 從 `wording.py` 抽出的字面，不 import、不執行）。
- `mixed.json`（取自 `data/service.py` :108-111）。
- `text/`（`tested-*.txt`、`base-*.txt`，含 `-receipt` 版）。
- `text-diff.txt`（可見文字 diff）。
- `shots/tested/`、`shots/base/`：每個情境、每種寬度各有 `before`、`full`、`ledger`、`settlement`；`gap` 與 `gap_t8` 另有 `receipt-full`、`receipt-banner`。

## 假設清單
1. **回執的 `EMERGENCY_EXIT_NO_DATA_NOTE` 放哪裡**：我讀不到 `service.py`，不知道後端實際放在 `warnings[]` 還是接在 `message` 後，所以兩種變體都跑。`symbol`=2330，`batch_no`=1，`shares`=300（純整數），`status_label`=資料不足。
2. **MIXED 全文的 `{sources}`**：我自行填「twse、tpex」，實際格式沒讀。
3. **rule_summary 格式**：`rule_text｜事實段`。`rule_text` 的門檻值是我自訂的合成值，S1 的 `s1_ratio` 取 0.92，事實段是自編。格式依據 PR-C 風控審查轉存檔中 R3 範例的「｜」。R3 跳過列的 detail 取 `INDEX_GAP_DEFER_NOTE`（status_label=資料不足，count=3）去掉句尾「。」後套 `R3_SKIP_AFTER_LIMIT_NOTE`。這是新寫法，我沒有跑舊寫法的對照列。
4. **directive_line 與其餘後端字面**：`line` 由 `wording.directive_line` 的格式重組（股數用千分位、價格取 2 位小數）。`attribution`、`page_summary`、`mode_reason`、`exit_confirm.checks` 都取自 `wording.py` 常數。
5. **未提供的欄位**：`cap1_disclosure`、`pending_exit_block` 沒提供，所以這兩塊沒有渲染。
6. **response 形狀**：沿用 `types.ts` 的型別。
7. **S1 的 `execution_date` 與 `warnings` 構成**：S1 的預定執行日用 2026-12-10。`settlement.warnings` 由兩句 S1 加 `SETTLEMENT_SUMMARY` 組成，與型別註解一致。

## 未跑成的項目
- **舊資料列的過渡現象沒有驗**：RC-1775 提到 PR-C 之前寫入、帶「。，」的舊列（RC-1778），因 stub 不含 DB 舊列，這項未驗。
- **`data_status=insufficient_data`**：只在前端表外回原值，這次沒放這種列。
- **非 compact 的主視圖 chip**：playbook 頁沒有這個元件，所以不適用。
- **`<details>` 展開**：頁面沒有 `<details>`，展開前後掃描內容相同，「展開後」等同「展開前」。
- **後端真實回應**：沒有啟動後端。出清回執與 S1 字面來自 `wording.py`，沒有走真實後端路徑，這是 stub 範圍的限制。
