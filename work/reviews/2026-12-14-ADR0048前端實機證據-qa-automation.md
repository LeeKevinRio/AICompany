# ADR-0048 前端顯示層實機證據

- 審查者：qa-automation
- 日期：2026-12-14
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
ADR-0048 前端顯示層的實機證據已取得（以 e2e-fallback 代跑，代跑者 qa-automation）。被測 748e8821 與基準 36061b1d 各跑 3 情境 × 2 寬度（375、1280），共 12 組，全部跑完。本報告只交事實，不下 Verdict，判讀交 qa-e2e。

## 各部門回報（事實證據）

### 儀器 provenance（stdout 開頭，原文）
- playwrightModule：`/opt/node-tools/node_modules/playwright/index.js`（版本 1.63.0）
- chromiumExecutable：`/opt/pw-browsers/chromium-1243/chrome-linux64/chrome`
- trustedPrefix：`/opt/`
- 兩個路徑前綴都是 `/opt/`，沒有 ABORT，也沒有執行 `playwright install`。

### 環境偏離（請 qa-e2e 知悉）
1. 為避免在唯讀 worktree `adr0048-frontend` 內產生 `.next`，被測改用我自建的 detached worktree（同 commit 748e8821）。基準也是 detached worktree 36061b1d。
   - 兩者的 `package.json` 與 `package-lock.json` 與產品線完全相同（`git diff --quiet` 確認）。
   - `node_modules` 是用 `cp -a` 從 adr0048-frontend 複製。
   - 建置指令為 `next build --webpack`，`next start` 分別在 3101（基準）與 3102（被測）。
   - 唯讀 worktree 的 `git status` 為空。
2. 前端有 fail-closed 邏輯：`attribution` 為 null 時整個帳冊不渲染。stub 因此補了一句合成 attribution（`synthetic attribution sentence`），否則看不到帳冊。第一次跑就是因為這個 timeout，已如實記錄。
3. 所有畫面資料都是合成資料，包含：
   - `rule_summary`、`limit_note`
   - REBALANCE 的 `line`：`PORTFOLIO｜賣出｜0 股｜規則 REBALANCE｜依據資料日 2026-12-09｜預定執行日 —｜參考價 —`
   - 對照 S1 列：`2330`、`source=twse`、`fresh`、`data_reason=null`
   - 只有 `data_reason` 兩句是逐字取自後端測試：情境 2 為範例 2 的期望字串，情境 3 為 `REBALANCE_EMPTY_INPUT_REASON`。
   - 情境 2 的範例字串是 `data_status=backup` 配上範例 2 的 reason，兩者內容不一致（reason 內寫 2454「快取資料」），這是我的組合，不是後端實際產物。
4. 真實後端未啟動。除 `/api/playbook/today` 外，其他 localhost:8000 請求一律回 404。實際上頁面沒有發出其他請求（stubbedRequests 只有 today）。

### 每列狀態行可見文字（innerText 逐字）
三個情境在 375 與 1280 的文字相同，只有換行不同。

**基準 36061b1d，REBALANCE 列（一般 S1 列三情境皆為 `資料狀態 主要源・來源 twse`）：**
- 情境 1：`資料狀態 主要源・來源 playbook_rebalance`
- 情境 2：`資料狀態 備援源・來源 playbook_rebalance`，下方另有一個 `<span>` 徽章「備援源」，以及一個 `<span class="ml-1.5 text-sm text-neutral-400">` 內含完整 reason。
- 情境 3：`資料狀態 資料不足・來源 playbook_rebalance`，另有一個徽章「資料不足」與一個含完整 reason 的 span（基準情境 3 的 innerText 含 reason 全句）。

**被測 748e8821，REBALANCE 列：**
- 三情境第一行都是 `資料狀態 ` 加泛稱揭露句全文：
  `本列的部位市值依各持倉的收盤價與帳冊持股數推算，不是資料來源直接提供的數字。這些收盤價可能來自備援源、快取，或由多個來源拼接而成，各檔的狀態與來源可能不同。依據資料日可能與實際用到的收盤價日期不同：較早寫入的紀錄，依據資料日記的是執行 REBALANCE 當天的日期，可能晚於實際用到的收盤價日期。以上情形都可能使部位市值，以及由它算出的超額金額與新的 TOTAL_DEPLOY，和實際情況有落差。`
- 情境 1：只有這一行，`data_reason` 為 null。
- 情境 2：第二行（`\n` 換行）為完整 reason：`收盤價資料狀態：2454「快取資料」。1101、2330的資料說明：…本列依據資料日為其中最早的一天。`
- 情境 3：第二行為完整空輸入句：`本列計算時沒有計入任何持倉，沒有使用任何收盤價，因此沒有收盤價資料可揭露；關於持倉收盤價推算的說明不適用於本列。`

**被測，一般 S1 列：** 與基準逐字相同，`資料狀態 主要源・來源 twse`。

**是否出現關鍵字（`textContent` 檢查）：**
- 被測 REBALANCE 列：「主要源」、`playbook_rebalance`、「・來源」都沒有出現。
- 基準 REBALANCE 列：情境 1 出現「主要源」＋`playbook_rebalance`＋「・來源」。情境 2、3 出現 `playbook_rebalance`＋「・來源」，但不是「主要源」，而是各自的狀態標籤。
- 被測的泛稱揭露句：三情境、兩寬度皆完整可見，開頭為 `資料狀態 ` 加揭露句。
- 被測 `data_reason`：完整可見，無截斷。

### 375 寬度量測（狀態 `<p>`）
容器右緣為 343，column 寬 307。所有量測欄位的值都是原樣記錄。

| 情境 | 被測 REBALANCE 列 | 基準 REBALANCE 列 |
|---|---|---|
| 1 | scrollWidth/clientWidth 307/307、不溢出、高 128（8 行）、揭露句句尾右緣 298.15625 | 307/307、高 16（1 行）、句尾右緣 276.6875 |
| 2 | 307/307、高 224（14 行）、揭露句 8 行右緣 298.15625、reason 7 行句尾右緣 228 | 307/307、高 160（10 行）、reason 7 行句尾右緣 266 |
| 3 | 307/307、高 176（11 行）、揭露句 8 行右緣 298.15625、reason 4 行句尾右緣 108 | 307/307、高 98、reason 3 行句尾右緣 238 |

- 1280 寬度下（容器 956/956、右緣 1120），被測行數：情境 1 為 3 行，情境 2 為 5 行，情境 3 為 4 行。
- 被測 REBALANCE 列揭露句在 1280 的句尾右緣為 582.15625。
- 行數由兩個來源交叉記錄：`height/lineHeight`（line-height 16px）與各 text node 的 distinct line tops。
- 所有組別 `overflowsX=false`，整頁 `scrollWidth == clientWidth`（375 與 1280 皆是），無橫向溢位。

### 計算樣式（`getComputedStyle`）
- REBALANCE 列（被測）：font-size `12px`、color `oklch(0.708 0 none)`、white-space `pre-line`、overflow `visible`、overflow-x `visible`、text-overflow `clip`、display `block`、overflow-wrap `break-word`、word-break `normal`、line-clamp `none`。
  - class：`mt-1 whitespace-pre-line break-words text-xs text-neutral-400`
- 一般列（被測與基準相同）：font-size `12px`、color `oklch(0.708 0 none)`、white-space `normal`、overflow `visible`、text-overflow `clip`、display `flex`、overflow-wrap `normal`。
  - class：`mt-1 flex flex-wrap items-center text-xs text-neutral-400`
- 基準 REBALANCE 列沿用一般列樣式（同上）。
- 基準的 reason span 以 class `text-sm`（不是 `text-xs`）顯示。
- 我沒有把 oklch 值換算成 rgb，原值照錄。

### 整頁文字 diff（`text-diff.txt`）
- 兩個版本之間的差異只有 REBALANCE 列狀態行：
  - 情境 1：基準 `資料狀態 主要源・來源 playbook_rebalance` 變為被測 `資料狀態 ` 加揭露句。
  - 情境 2、3：基準的 `資料狀態 備援源／資料不足・來源 playbook_rebalance` 加一行獨立的徽章文字（`備援源`／`資料不足`）被替換為揭露句。reason 行兩邊相同。
- 情境 1 的 375 與 1280 diff 內容相同，情境 2、3 亦同。
- 全頁其餘文字無差異。

### Console、網路、DOM 細節
- 12 組皆為 console error＝0、pageerror＝0，非 200 與 failed 請求＝0。
- 一般 S1 列的 text node 數：基準為 4 個，被測為 5 個（多一個 `資料狀態` 獨立 node，因 `DATA_STATUS_PREFIX` 改為常數）。可見文字逐字相同，僅記錄此事實。

### 截圖
- 24 張，在 `shots/` 下：`<build>-<scenario>-<width>-full.png` 與 `-ledger.png`。
- 我只看過 `test-s2_new_backup_long-375-ledger.png` 以確認畫面正常。

## 驗證（執行與清理）
- 指令：`PW_MODULE=/opt/node-tools/node_modules/playwright PW_CHROME=/opt/pw-browsers/chromium-1243/chrome-linux64/chrome OUT_DIR=<目錄> node runner.js`，exit 0。
- 輸出目錄 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-0048/`。
- 清理結果：
  - 我啟動的程序（PID 1816、1818、1840、1841、1842、1843）已結束，3101、3102 連線被拒絕。
  - 兩個臨時 worktree 已 `remove --force`，`git worktree list` 無殘留。
  - 未改任何已追蹤檔，未 commit、未 push。

## 下一步
交 qa-e2e 先查 provenance（兩路徑皆 `/opt/`），再依 `facts.txt` 與 `text-diff.txt` 判讀。可依需要補測：
- 其他 `data_status`（例如 `cached_stale`）。
- 真實後端產出的 REBALANCE 列。
- 本次情境 2 的 status 與 reason 內容不一致，如需要可改用一致的組合重跑。

### 檔案（皆在 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-0048/`）
- `facts.txt`
- `text-diff.txt`
- `stdout.txt`
- `raw-output-<base|test>-<s1_old_fresh|s2_new_backup_long|s3_empty_unavailable>-<375|1280>.json`
- `shots/`
- `runner.js`（腳本原文）
- `facts.py`
- `probe.js`
- `build-base.log`
- `build-test.log`
- `start-base.log`
- `start-test.log`
