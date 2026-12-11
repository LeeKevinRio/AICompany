# PR-E 結算摘要句 e2e-fallback 實機證據

- 審查者：qa-automation
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
PR-E 的 e2e-fallback 實機證據已收齊，被測（`0a2eb641`）與基準（`8c5ed3f4`）各跑 3 情境 × 375／1280 兩種寬度，共 12 個畫面，全部正常載入。依指示只交事實，不下 PASS／NEEDS_CHANGES，判讀交 qa-e2e。

做法：production build（`next build --webpack`＋`next start`），所以沒有 dev overlay，RC-1794 的 suggested 已做到。後端 stub 字串用 ast 從兩邊 `wording.py` 唯讀取得。

## 各部門回報（事實表）

**儀器來源（stdout 開頭沒有 ABORT）**
- `provenance.playwrightModule` = `/opt/node-tools/node_modules/playwright/index.js`
- `provenance.chromiumExecutable` = `/opt/pw-browsers/chromium`
- `provenance.trustedPrefix` = `/opt/`（與既定前綴一致）
- 被測與基準兩份 raw-output 的 provenance 相同。

**1. 結算區摘要句逐字（元素內 ISO 日期＝只檢查摘要那一個 `<p>`，regex `\d{4}-\d{2}-\d{2}`）**

| 情境 | 版本 | 摘要句 | 摘要元素 ISO 日期數 |
|---|---|---|---|
| S1 延後結算 (A) | 被測 | 「T+1 結算：各筆指令依其預定執行日的開盤價判定，成交 2 筆、未成交（MISSED）0 筆；本次結算範圍內另有未結算 0 筆，預定執行日在範圍之外的指令不計入；實際成交結果以你的券商回報為準。」 | 0 |
| S1 | 基準 | 「T+1 結算：依 2026-12-11 開盤價判定，成交 2 筆、未成交（MISSED）0 筆、未結算 0 筆；實際成交結果以你的券商回報為準。」 | 1（`2026-12-11`） |
| S2 (B) 與區塊同頁 | 被測 | 「T+1 結算：本次結算沒有判定任何指令；本次結算範圍內維持待結算的指令有 1 筆，預定執行日在範圍之外的指令不計入；實際成交結果以你的券商回報為準。」 | 0 |
| S2 | 基準 | 「T+1 結算：依 2026-12-11 開盤價判定，成交 0 筆、未成交（MISSED）0 筆、未結算 1 筆；實際成交結果以你的券商回報為準。」 | 1（`2026-12-11`） |
| S3 (A) 與區塊同頁＋回執 | 被測 | 「…成交 1 筆、未成交（MISSED）0 筆；本次結算範圍內另有未結算 0 筆，預定執行日在範圍之外的指令不計入；實際成交結果以你的券商回報為準。」 | 0 |
| S3 | 基準 | 「T+1 結算：依 2026-12-11 開盤價判定，成交 1 筆、未成交（MISSED）0 筆、未結算 0 筆；實際成交結果以你的券商回報為準。」 | 1（`2026-12-11`） |

- 每頁摘要元素各 1 個。375 與 1280 的文字相同。
- 被測摘要都含「預定執行日在範圍之外的指令不計入」（`hasScopeClause=true`）；基準都沒有。

**S1 並列：** 結算區 `<ul>` 兩列 line 逐字為「2412第 1 批｜賣出｜100 股｜規則 P1｜依據資料日 2026-12-08｜預定執行日 2026-12-09｜參考價 100.00（依據交易日收盤價，不反映今日盤中變動）」，另一列為 2308，同格式。被測摘要在這兩列之上，不帶日期；基準摘要帶 `2026-12-11`，與列中的 `預定執行日 2026-12-09` 並列。

**2. (B) 與區塊同頁（S2）**
- 結算區的 `<p>` 有兩個：第 0 個是 S1 句「2330 預定執行日 2026-12-10 尚無日線開盤價（資料狀態「快取資料」／來源 twse），本筆未結算，維持待結算狀態。」，第 1 個是摘要。未結算列的 line 後面接同一句 S1 reason。
- 區塊標題「全部出清產生、尚未結算的賣出指令」，兩列：「2317第 1 批賣出 1000 股（預定執行日 2026-12-14 開盤以市價單送出）」、「2317第 2 批賣出 600 股（預定執行日 2026-12-14 …）」。
- 畫面座標（文件座標，px；被測／基準的 `settlementDocTop` 與 `docHeight` 不同，因為摘要換行數不同；區塊座標兩邊相同）：

| 寬度 | 區塊 top–bottom | 結算區 top–bottom（被測） | 結算區 top–bottom（基準） | 區塊在上、結算區在下的間距 | 同框跨度（被測／基準） |
|---|---|---|---|---|---|
| 375 | 318–945 | 2061–2375 | 2061–2355 | 1116 | 2057／2037 |
| 1280 | 240–567 | 1439–1625 | 1439–1605 | 872 | 1385／1365 |

- 兩種寬度下區塊都在結算區上方，viewport 高 900，`spanFitsInOneViewport=false`。也就是說「與區塊同頁」是同一頁，但不在同一螢幕。
- 同框截圖是把兩者之間的整段頁面一起截，所以很長。

**3. 「未結算 0 筆」與區塊並列的 N-185 結構（S3，在 UI 送出回執後量測；區塊 2330 第 1、2 批，預定執行日 2026-12-11）**
- 基準：摘要「…成交 1 筆…、未結算 0 筆；…」，同頁區塊列出兩筆尚未結算的出清賣單，且摘要沒有範圍說明。
- 被測：摘要為「…本次結算範圍內另有未結算 0 筆，預定執行日在範圍之外的指令不計入…」，同頁區塊同樣列出兩筆。畫面上兩者仍是並列。
- S2 基準的「成交 0 筆…未結算 1 筆」（`contains成交0筆=true`）同樣存在，被測改為「沒有判定任何指令」。

**4. RC-1633 十六項整頁掃描**
- 掃描範圍：`document.title`、可見文字（`innerText`）、DOM textContent（含 closed details，但本頁 `<details>` 為 0）、屬性（aria-*／data-*／title／alt／placeholder／label／name／value）。
- 結果：被測與基準，3 情境 × 2 寬度 × 開／關 details／送回執後，四個範圍的命中都是 0。S1 屬性數 13，S2／S3 屬性數 19，兩邊一致。
- 完整 JSON 在 `raw-output-tested.json`、`raw-output-base.json`。

**5. 375 寬度句尾幾何（`'回報為準。'`）**

| 情境 | 版本 | 行數 | 句尾 `[left,right]`，top | 元素高 | 溢出 |
|---|---|---|---|---|---|
| S1 | 被測 | 5 | `[299,341]` top 1520 與 `[33,61]` top 1540（句尾跨兩行） | 100 | 否 |
| S1 | 基準 | 3 | `[159,229]` | 60 | 否 |
| S2 | 被測 | 4 | `[327,341]` 與 `[33,89]` | 80 | 否 |
| S2 | 基準 | 3 | `[159,229]` | 60 | 否 |
| S3 | 被測 | 5 | `[299,341]` 與 `[33,61]` | 100 | 否 |
| S3 | 基準 | 3 | `[159,229]` | 60 | 否 |

- 其餘：`maxTailRight` 最大 341（viewport 375）、`scrollWidth=clientWidth=309`、`line-height 20px`、`white-space normal`、`text-overflow clip`、無 clipping ancestors、`textContentEndsWithTail=true`。
- 1280 寬度：被測 S1 摘要 2 行（句尾右緣 441），S2 為 2 行（右緣 1111.47），基準 S1 為單行。

**6. console、網路、橫向溢位**
- 24 個畫面（12 被測＋12 基準，兩種寬度）的 console error／pageerror 全為 0，console 全部訊息 0 則。
- 非 200／204 回應 0，requestfailed 0。
- 橫向溢位：375 與 1280 下 `docScrollWidth=bodyScrollWidth=innerWidth`，`horizontalOverflow=false`。
- stub 只收到 `GET /api/playbook/today` 與（S3）`POST /api/playbook/emergency-exit`。
- S3 UI 流程：4 個 checkbox 勾選、回執橫幅出現（`receiptShown=true`）。

**7. 可見文字 diff（被測 vs 基準，整頁）**
- 每個頁面（3 情境 × 2 寬度，S3 另有回執後各一份）只差一行，即摘要句，其餘整頁文字完全一致。
- 完整 diff 在 `text-diff.txt`。

## 驗證
- 截圖：每情境每寬度有 `full`；結算區近照是 `*-settlement.png`；結算區＋區塊同框是 `*-settlement-with-block.png`（S1 沒有區塊，所以沒有同框張）。
- S3 另有送回執後版本（`*-receipt-full.png`、`*-receipt-settlement.png`、`*-receipt-settlement-with-block.png`、`*-receipt-banner.png`）。另有 `*-before.png`。
- 每個目錄 30 張，已抽看一張（`s2_B_with_block-375-settlement.png`）內容正常，不是空白。
- 已結束：被測 `next start` PID 28509（port 3423）、基準 PID 28511（port 3424），兩者都用 PID 結束並確認 `/proc` 不存在、port 連線被拒。基準 worktree 已 `git worktree remove` 並 prune。被測 worktree 的 `git status` 為 0 行。

## 輸出檔（絕對路徑，截圖只在 scratchpad）
根目錄：`/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-pre/`
- `runner.js`、`genfix3.js`、`extract.py`、`facts3.py`：腳本原文
- `fixtures-tested.json`、`fixtures-base.json`、`strings-tested.json`、`strings-base.json`、`wording-tested.json`、`wording-base.json`
- `raw-output-tested.json`、`raw-output-base.json`：未改寫原始輸出（含 provenance）
- `stdout-tested.txt`、`stdout-base.txt`、`facts3.txt`（逐項整理）
- `text/`：整頁可見文字；`text-diff.txt`
- `shots/tested/`、`shots/base/`：截圖
- `build-tested.log`、`build-base.log`、`next-tested.log`、`next-base.log`、`pid-tested.txt`、`pid-base.txt`

## 假設清單
1. 兩邊 `package-lock.json` 的 md5 相同（`4a1b7bf9664b583bc51ea346339ea465`），node_modules 用 `cp -a` 複製；PID 以 `/proc/<pid>/cwd` 對應確認。
2. 後端用 stub 取代（`localhost:8000` 以 Playwright route 攔截），資料皆為合成示範資料。
3. 判定列的預定執行日：S1 兩列是 2026-12-09，S2 未結算列是 2026-12-10，S3 判定列是 2026-12-10。
4. S3 沿用 RC-1794 結構（回執＋區塊 2330 兩批預定執行日 2026-12-11＋摘要未結算 0），頂部 warnings 為空，沒有帶上次的 gap 句與 A 句。理由是兩邊 `wording.py` 都沒有 `DATA_GAP_HOLDING_EXIT_COVERED_NOTE`，上次的 gap 句屬 PR-F 之前的版本。
5. S2 區塊用 2317 兩批，預定執行日 2026-12-14（較晚），符合「預定執行日較晚的出清賣單」。
6. 結算區是 `<section>` 內 `h2` 為「結算」，摘要元素以文字開頭「T+1 結算：」辨識。
7. 被測 build 讀的是 worktree 內 `0a2eb641` 的檔案，`next build` 產生的 `.next` 已在驗收後刪除；node_modules 仍留在被測 worktree（gitignored）。
8. 全程沒有 `playwright install`，也沒有改產品碼、測試、commit 或 push。

## 未跑成項目與提醒
- 無未跑成項目。S1 沒有區塊，所以沒有「同框」截圖，這是情境設計，不是失敗。
- 「與區塊同頁」在兩種寬度都不是同一個 viewport（區塊在結算區上方 872～1116 px 處）。判讀時若要看「同一螢幕」，需看 `*-settlement-with-block.png`（整段頁面拼起來），而不是單一 viewport 截圖。
- 被測摘要為了加上範圍說明，375 下由 3 行變 4～5 行；`:` 沒有被裁切，也沒有溢出，只是變長。
- 我沒有下 PASS／NEEDS_CHANGES，也沒有 `BLOCKING_ISSUES` 結論，判讀交 qa-e2e。
