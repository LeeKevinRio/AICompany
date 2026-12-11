# RC-1640 實機證據（e2e-fallback）

- 審查者：qa-automation
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
RC-1696（原 RC-1654）的 e2e-fallback 實機證據已收齊。我只交事實，不下 PASS 或 NEEDS_CHANGES，判讀交 qa-e2e。

- 規模：6 個情境 × 375／1280 = 12 次載入，12 次都成功（0 ERROR）。每次先量展開前，再用 `details.open = true` 展開全部 `<details>` 後量一次。
- 被測前端：`/home/user/AICompany` 主 checkout 的 `apps/stock-desk/frontend`，HEAD `56e43ea4`。
  - 我在 scratchpad 用 `git worktree add --detach` 建乾淨樹，沒有在主 checkout 跑 `npm ci`。`node_modules` 以 `cp -a` 複製自舊 worktree `none-source`，沒有 install。兩邊 `package-lock.json` md5 相同（`4a1b7bf9664b583bc51ea346339ea465`）。
  - 收尾時主 checkout HEAD 已被別人推進到 `e1f7b858`（只新增一個 docs commit），我比對 `apps/stock-desk/frontend` 與 `56e43ea4` 的 diff 為空。主 checkout 另有 2 個別人留下的未追蹤檔，不是我建的。
- 後端：全程 stub（`page.route` 攔 `localhost:8000`），沒有外網，沒有讀 backend 以外的檔。
- 儀器：provenance 在 raw-output。
  - playwright 是 `/opt/node-tools/node_modules/playwright/index.js`。
  - chromium 是 `/opt/pw-browsers/chromium-1243/chrome-linux64/chrome`。
  - trustedPrefix 是 `/opt/`。
  - runner 開頭保留 assertTrusted。請 qa-e2e 以外部前綴 `/opt/` 自行比對。
- 未做的事：沒有改產品碼或測試，沒有 commit／push，沒有讀 `.env*`，沒有碰 `*.db`，沒有跑 `.bat`，沒有遞迴搜尋 `apps/`，沒有 playwright install。

## 各部門回報（事實表）

### 情境與我用的字串
全部是合成資料。

| 案名 | 內容 |
|---|---|
| `nc_A` | 無快取失敗，symbol=2330 / TW，bars、signals、advice 的 envelope reason 與 `data.reason` 全是 F |
| `nc_B` | 同上，bars 是 F；signals 與 advice 的 reason（envelope 與 `data.reason`）是「此為假設的端點句。來源回報：」加 NEW |
| `cool` | bars、signals、advice 的 reason 都是 NO_BARS 加「來源回報：」加冷卻句（minutes=0、cooldown_hours=1） |
| `stale` | 有快取的失敗頁，`status=cached_stale`，`source=cache`，bars 非空，reason 是 `RECENT_ATTEMPT_FAILED_REASON` |
| `normal` | 正常頁，`source=twse`，`status=fresh` |
| `lev_idx` | 持有 `00631L`（etf）、槓桿專章的指數資料缺失，詳見下方「對照頁與 index」 |

逐字字串（完整版存於 `strings.json`）：
- F＝「TW 2330 在指定區間內沒有可用的日線資料（主來源、備援與快取皆無）。來源回報：本機尚無此標的的日線資料，這次向來源取得資料也未成功。」
- NEW＝「本機尚無此標的的日線資料，這次向來源取得資料也未成功。」（由 F 去掉前半得到。product 線 `service.py` 沒有這個常數，所以不是從原始碼讀的。）
- 冷卻全文＝「TW 2330 在指定區間內沒有可用的日線資料（主來源、備援與快取皆無）。來源回報：本機尚無此標的的日線資料，最近一次向來源取得已於約 0 分鐘前未成功，冷卻期內暫不重試。冷卻期為 1 小時，冷卻期內系統不會自動重試；冷卻期結束後的下一次查詢才會重新向來源取得。」
  - 冷卻句取自 `data/service.py` 的 `COOLDOWN_NO_CACHE_REASON`，我只讀 :120-140。
  - NO_BARS_REASON 與「來源回報：」取自 `services/market.py`。
- `RECENT_ATTEMPT_FAILED_REASON`＝「最近一次向來源取得資料未成功，暫以本機快取回覆。」（`service.py` :98）
- index 全文（假設）＝「指數 ^TWII 在指定區間內沒有可用的日線資料（來源與快取皆無）。來源回報：」加 NEW。前半取自 RC-1652 裁定的引文，不是讀 `index.py`。

### 事實表（展開後）
兩種寬度的數字逐格相同，下表不分寬度。「F 次」指該案的 reasonSentence 全文出現次數。

| 情境 | 資料來源： | 資料不足 | 「資料不足，無法計算。」 | F 次（展開前→後） | 來源回報： | NEW 句 | 頁尾 NON_REALTIME_NOTICE | RC-1633 文字／屬性 |
|---|---|---|---|---|---|---|---|---|
| nc_A | 0 | 7 | 0 | 4→7 | 7 | 7 | 1（逐字） | 0／0 |
| nc_B | 0 | 7 | 0 | F 為 1→2；假設端點句為 3→5 | 7 | 7 | 1 | 0／0 |
| cool | 0 | 7 | 0 | 冷卻全文 4→7 | 7 | 0 | 1 | 0／0 |
| stale | 3 | 1 | 0 | RECENT 0→3 | 0 | 0 | 1 | 0／0 |
| normal | 3 | 1 | 0 | 不適用 | 0 | 0 | 1 | 0／0 |
| lev_idx | 3 | 2 | 0 | index 全文 3→3 | 3 | 3 | 1 | 0／0 |

- RC-1633 清單 16 項（`none`、`fresh`、`backup`、`cached_stale`、`unavailable`、`symbol_not_admitted`、`unit_mismatch`、`unit_missing`、`cache_unit_rejected`、`equity_path_index_symbol`、`EQUITY_PATH_INDEX_SYMBOL`、`insufficient_data`、`null`、`undefined`、`NaN`、`[object Object]`）：12 次載入的可見文字與屬性值命中數全部是 0。可見文字和屬性分開量，沒有重疊。
- 頁尾 `NON_REALTIME_NOTICE`：我在 runner 內以 `adviceWording.ts` :361 的字面做 `split` 比對，每次展開後出現 1 次。展開前為 0 次，因為它在收合的 `<details>` 內。
- 第 8 點（console error、非 200、橫向溢位）：12 次載入的 console error 是 0，非 200 請求是 0，requestfailed 是 0。`docScrollWidth` 等於 `innerWidth`（375 與 1280），展開前後都沒有橫向溢位。每個 holder 都量了 `clipped`，F 與假設端點句的 holder 全部是 false。字串全文都等於預期，沒有截斷。

### 第 1 點：主視圖日線區塊 InsufficientPanel（nc_A、nc_B）
- 技術分析區塊的 `p.border-amber-800` 在 nc_A 與 nc_B 都是 `TW 2330 …（主來源、備援與快取皆無）。來源回報：…也未成功。`，逐字等於 F（`equalsFull=true`）。
- 技術分析區塊內只有 1 個 InsufficientPanel。「資料不足，無法計算。」整頁 0 次。
- 整頁 F 全文展開後 7 次（nc_A），出現位置如下，都是完整字串：
  - 決策摘要頂部 `p`（region「2330」）：1 次。
  - 技術分析 InsufficientPanel：1 次。
  - 技術分析詳細 `<details>` 內，日線與指標兩個完整徽章：2 次。
  - 操作摘要 `p`：1 次。
  - 操作摘要詳細 `<details>` 內徽章：1 次。
  - 建議卡 `p`：1 次。
- 展開前可見 4 次，這 4 個是上列的 `p`。

### 第 2 點：compact 日線徽章
- 主視圖日線列與指標列的文字，展開前與展開後都只有「日線 / 資料不足」「指標 / 資料不足」，不含 reason。
- 技術分析詳細 `<details>` 內的完整徽章（兩個）：「資料不足」後接 reason。
  - nc_A：reason 是 F，逐字相同（`equalsFull=true`）。
  - nc_B：日線徽章 reason 是 F，指標徽章 reason 是假設端點句加 NEW。
- 「資料來源：」在 nc_A、nc_B、cool 展開前後都是 0 次。
- stale 與 normal 的「資料來源：」是 3 次，逐字如下：
  - stale 三行都是「資料來源：cache快取資料，資料截至 2026-11-19（可能未含最近交易日）最近一次向來源取得資料未成功，暫以本機快取回覆。」
  - normal 三行都是「資料來源：twse」。
  - 這是我的 fixture 帶的值（`source=cache`，`status=cached_stale`）。

### 第 3 點：指標、操作摘要、建議卡實際 reason
- nc_A：決策摘要頂部、操作摘要、建議卡、技術分析詳細內的指標徽章，都等於 F 全文。
- nc_B：
  - 決策摘要頂部、操作摘要 `p`、建議卡 `p`、操作摘要詳細徽章、技術分析詳細內的指標徽章，全部逐字等於「此為假設的端點句。來源回報：本機尚無此標的的日線資料，這次向來源取得資料也未成功。」（`equalsSigAdv=true`）。
  - 技術分析的日線 panel 與詳細內日線徽章是 F。
- 這些位置我沒有發現截斷（`clipped=false`），也沒有出現額外的猜測原因字樣。`來源回報：` 後接的字串與 NEW 逐字相同。
- 我另外看到的另一種畫面：技術分析詳細內有一個 `p.border-amber-800`「資料不足：缺少比較基準指數的資料，無法計算 Beta。」，是前端 `BetaCard` 寫死的字，不含後端 reason，stale、normal、lev_idx 三頁都有。

### 第 4 點：建議卡
- 無快取失敗三案（nc_A、nc_B、cool）：建議卡區塊（h2「建議卡」到下一個 h2）的 textContent 只有「建議卡」加該 reason 全文，再加一個收合的 `▸本頁揭露與計算依據`。
  - 區塊內買進、賣出、加碼、減碼、停損、目標價、進場、出場、持有、觀望等關鍵字命中 0。
  - 帶單位的數字（元、%、股）命中 0。
  - 決策摘要頂部的最新收盤、停損參考、股數參考都顯示「—」。
- 免責聲明相關句，在展開後的位置與量測如下：
  - 決策摘要下方「依固定規則產生的操作參考，規則與價位未經歷史驗證；可能有誤，照做也可能虧損，是否採用由你決定。日線收盤資料，非即時。」
    - 位置：主視圖，不在 `<details>`。
    - class：`mt-3 text-sm text-neutral-300`。
    - fontSize：14px。
    - color：`oklch(0.87 0 none)`。
  - 頁尾「本工具提供的動作、股數與價位，是依固定規則與固定算式產生的操作參考。……」：14px，`oklch(0.708 0 none)`，class `mx-auto max-w-3xl`，在 `<details>` 內，展開後才可見。
  - 六項觀察條件的「本面板不是操作摘要結論的一部分；結論與免責事項見上方操作摘要。」：12px，`oklch(0.708 0 none)`，在 `<details>` 內。
  - 以上數字展開前後、375 與 1280 相同。
- 建議卡的有效版（stale、normal、lev_idx）：另有 `text-xs text-neutral-400`（12px、`oklch(0.708 0 none)`）說明句，在 `<details>` 內。這三頁的建議卡含「100%」「5.00%」「20.00%」「100.00%」等數字，來自 e1 fixture 的持倉建議，屬對照頁。
- 失敗頁的建議卡沒有自己的免責聲明元素，只有上述主視圖那一句。這是事實紀錄，不是判斷。

### 第 5 點：冷卻情境
- 畫面字面分鐘數是「約 0 分鐘前」，冷卻期「1 小時」。
- 全文逐字等於冷卻全文，出現位置同 nc_A 的 7 處（`equalsFull=true`）。

### 第 6 點：頁尾 NON_REALTIME_NOTICE
- 展開後 6 個情境、2 種寬度，各出現 1 次，逐字相同（比對方式見事實表下方說明）。

### 第 7 點：對照頁
- stale：reason 是 `RECENT_ATTEMPT_FAILED_REASON`，「資料來源：」3 次（內容見上），compact 徽章「快取資料」，bars 非空，「資料不足」只有 1 處（Beta 靜態句）。
- normal：「資料來源：twse」3 次，compact 日線與指標列沒有徽章（`fresh`），「資料不足」只有 1 處（Beta 靜態句）。

### 對照頁與 index／benchmark 盤點（第 6 點）
範圍：只讀 `app/position/` 與 `app/components/` 的 grep 結果。

- `TechnicalIndicatorsPanel.tsx` 的 `BetaCard`（:595-620）：只顯示前端寫死的「資料不足：缺少比較基準指數的資料，無法計算 Beta。」或重疊不足句，不顯示後端 reason。
- `LeverageChapterView.tsx`（ETF 專章）：顯示 `chapter.reason`、`detection.reason`、`holding.reason`、`drag.reason`、`theoretical.reason`、`erosion.reason`。
- `SectorMomentumCard.tsx` 顯示族群 reason，出現在 `app/page.tsx`（總覽頁），不在個股頁；它和 index 無關，我沒加跑。
- 我加跑了 `lev_idx`：持有 `00631L`（etf），leverage 專章 `chapter_status=insufficient_data`，`chapter.reason`、`drag.reason`、`erosion.reason` 都設為 index 全文（`theoretical.reason` 也設了，但 `drag.status` 不是 ok，畫面沒有渲染它）。實際畫面：
  - 「槓桿型 ETF 專章」：`p` 等於 index 全文。
  - 「Gap 拆解：觀測值與 Naive 期望的差距」：`p` 等於 index 全文。
  - 「橫盤情境侵蝕推估（erosion）」：`p` 等於 index 全文。
  - 三處各自在同一個 `<p>` 內完整出現，沒有拆開，沒有只取「來源回報：」之後的部分，`clipped=false`。
- 此頁沒有「資料不足，無法計算。」，也沒有「資料來源：none」。

## 假設清單
1. signals 與 advice 在真實後端拿不到日線時的 reason：沒有讀其他 backend 檔。
   - `nc_A` 沿用 RC-1630 fixture 形狀，三個 envelope 都是 F。
   - `nc_B` 的「此為假設的端點句。」是我編的占位字，只用來測前端是否原樣轉送「端點句＋來源回報：＋NEW」。它不是真實字面。
2. 失敗頁的 envelope 形狀沿用 RC-1630：HTTP 200，`status=insufficient_data`，`data={status:"unavailable",source:"none",bar_count:0,…}`，bars 為 `[]`，signals 與 advice 為 null。`data.reason` 與頂層 reason 同值。
3. NEW 是從使用者給的 F 反推，不是讀 `fix/rc1636-no-cache-failure-reason` 分支。
4. index 全文的前半是 RC-1652 的引文，`index.py` 沒讀；`lev_idx` 的整個 leverage chapter 形狀是依前端 `types.ts` 手寫的合成值，真實後端的形狀沒驗證。
5. stale 的 envelope 外層 status 設為 `ok`，`data.status=cached_stale`，`data.source=cache`，這是我的設定；「RECENT_ATTEMPT_FAILED_REASON 的組合」我解讀為原字串直接放，沒有再串 `來源回報：`。
6. stale、normal 的 fixture 衍生自 e1 持倉建議，symbol 由 `9705` 換成 `2330`，所以建議卡內的數字是 e1 合成值。
7. 掃描對象是展開後的 `document.body.innerText` 與屬性值（`aria-*`、`data-*`、`title`、`alt`、`placeholder`、`label`、`name`、`value`），沒掃 class、style，也沒掃 `<script>` 內的 Next flight data。
8. `<details>` 用程式設 `open = true` 展開，不是滑鼠點擊。
9. 區塊歸屬（region）是我用「文件順序中最近的前一個 h1／h2／h3」判定，不是 DOM 容器，僅供定位參考。
10. 畫面左下角的 Next dev「N」指示圖示不是產品內容，會出現在截圖中。

## 未跑成的項目
- 沒有跑真實後端，也沒有測試 `^GSPC` 等其他 index 變體。
- 沒有逐張檢視截圖：我只看了 `nc_A-375-source.png` 一張，內容與文字事實一致；其餘截圖只確認檔案產生（36 張）。
- 「冷卻期內第二次點擊」是用 stub 直接回冷卻字串模擬，沒有真的點兩次。
- 沒有做 base 對照（本案前端零差異，brief 沒要求）。
- 沒有遇到無法完成的項目；沒有被阻擋的動作。

## 驗證（dev server 收尾）
- 啟動：`next dev --webpack -p 3395`，PID 5315（外層）與 5327（next-server）。
- 結束：`kill 5327`、`kill 5315`（沒有 pkill），`ps -p` 已無程序，3395 連線被拒。
- worktree `wt-rc1640` 已 `git worktree remove --force`，清單中無 rc1640。

## 輸出檔
目錄 `$S` = `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-rc1640`

- 事實表（含每案每寬度）：`$S/facts.txt`
- 原始輸出（provenance、展開前後全部量測、console 與 network 原文）：`$S/raw-output-tested.json`
- stdout／stderr：`$S/stdout.txt`、`$S/stderr.txt`（stderr 為空）
- 展開後整頁可見文字：`$S/text/tested-<案>-<寬度>.txt`
- 腳本：fixture 產生 `$S/genfix.js`；runner `$S/runner.js`；整理事實 `$S/facts.py`
- fixture：`$S/fixtures.json`；使用的字串：`$S/strings.json`
- dev server log：`$S/next-dev.log`
- 截圖，目錄 `$S/shots/tested/`，檔名 `<案>-<寬度>-{before,full,source}.png`，共 36 張：
  - `full`：展開後整頁。
  - `before`：展開前整頁。
  - `source`：日線區塊近照。有 InsufficientPanel 的案（nc_A、nc_B、cool）拍該 panel；其餘案（stale、normal、lev_idx）拍主視圖「日線 / 指標」徽章列，因為這些頁沒有 `p.border-amber-800` 在主視圖。

案名：`nc_A`、`nc_B`、`cool`、`stale`、`normal`、`lev_idx`。

請 qa-e2e 先做儀器來源查核（`provenance` 以外部前綴 `/opt/` 比對，兩個路徑都要在其內），並在驗收摘要註明「以 e2e-fallback 代跑，代跑者：qa-automation」。截圖維持在 scratchpad，驗收結束後可刪。
