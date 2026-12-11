# F-3 實機證據（e2e-fallback）

- 審查者：qa-automation
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
F-3 的 e2e-fallback 實機證據已產出。以下全是事實，我沒有下 PASS／NEEDS_CHANGES，判讀交 qa-e2e。

- 規模：20 個 fixture × 375／1280 × (F-3 與 base) = 80 次載入。截圖 F-3 188 張、base 166 張，另有補拍的 kl-open 圖，見下方輸出檔。
- 被測：worktree `f3-gap`，我開跑時 HEAD 為 `0922c8b9`。
- 事後發現：跑完時 HEAD 已是 `b6195fd8`。我沒有 commit，是別人在我跑的期間加了三個 commit。
  - `0922c8b9..b6195fd8` 的產品碼差異只有 `AdviceCardView.tsx` 的兩處 JSX 註解文字（RC-1594 的 verified／held only），另兩個 commit 只動測試。
  - 這不是執行期差異，但 qa-e2e 要知道證據是在跑的當下樹上取得的。
- base：`29c94621`，`git worktree add --detach` 建在 scratchpad。`package-lock.json` md5 與 F-3 相同（`4a1b7bf9664b583bc51ea346339ea465`），所以用 `cp -a` 複製 node_modules，沒有 install。
- 工作區：F-3 worktree `git status --short` 為 0 行。沒有改產品碼或測試，沒有 commit／push，沒有讀 `.env*`，沒有碰 `apps/stock-desk/backend/`，沒有對 `apps/` 遞迴搜尋，沒有跑 `.bat`。
- 儀器：provenance 寫在 raw-output，playwright `/opt/node-tools/node_modules/playwright/index.js`，chromium `/opt/pw-browsers/chromium-1243/chrome-linux64/chrome`，trustedPrefix `/opt/`。runner 開頭有 assertTrusted。請 qa-e2e 依外部前綴 `/opt/` 自行比對。

## 各部門回報（事實表）

說明：
- 全部是合成資料。台股 symbol 9705，美股 SYNU。
- bars 用自己重產的資料（open 100、high 110、low 95、close 100～106 循環，OHLC 同乘一個倍率，V-3 一致）。
- 「跳空」是在 bar 40 乘 1.2（k=1），或 bar 30、60 各乘 1.25（k=2）。k=1 時最近一處為 2026-10-11，變動 +21.2%；k=2 時最近一處為 2026-10-31，變動 +26.2%。
- 兩種寬度下所有「文字類」欄位逐字相同（`f3-facts.json` 逐案比對，差異清單皆空；唯一差異是 ^ 頁 W-e 元素的像素寬度）。下表不分寬度。
- 所有 80 次載入：console error 0、橫向溢位 false（展開前後都量）、非 200 的網路請求 0。
- 所有 80 次載入：內部名稱掃描（V-1～V-5、suspects、open/high/low/close/volume/date、G-n、unusable／usable／gap／empty／insufficient_data／status／null／undefined／NaN、W-n／RC-n／K-n／X-n／F-n、snake_case、camelCase；範圍是頁面全文含收合 details，加 aria-*／data-*／title／alt／placeholder／label／name／value 屬性值）命中 0。
- 頁面上唯一的 `title` 是 TradingView 圖表 logo 連結「Charting by TradingView」，F-3 與 base 相同。沒有 `role=tooltip`、`data-tooltip`。

### 情境 1：gap、台股（a1～a6）
- 技術分析區（gap 模式）：
  - `<details>`「詳細：七張指標卡與風險量測」收起。
  - K 線圖（canvas 7）保留，圖下沒有任何同層文字。
  - 指標卡列、一句結論都不存在。
  - W-1 在 `<details>` 外，主視圖。
- W-1 逐字（k=1）：「本區的指標不顯示：日線疑似跳空，最近一處是 2026-10-11，該日收盤價與前一根日線的收盤價相比變動 +21.2%。」k=2 時日期為 2026-10-31，變動為 +26.2%。
- 決策卡第一行，k=1：「「最新收盤」與「停損參考」兩格不顯示數字：2026-10-11 的收盤價與前一根日線的收盤價相比變動 +21.2%，可能是公司行動，也可能是價格本身的大幅變動。」
- 決策卡第一行，k=2：「…兩格不顯示數字：日線中有 2 處相鄰兩根的收盤價變動幅度較大，最近一處是 2026-10-31，變動 +26.2%，可能是公司行動，也可能是價格本身的大幅變動。」
- 決策卡第二行與標題：

| 卡 | 第二行 | 標題／操作摘要 |
|---|---|---|
| 持有防禦型（action reduce，a1、a2） | 「本卡依規則得出的結論與「股數參考」也用到同一段日線，可能同樣受到上述變動影響。」 | 標籤「減碼參考」「依規則」保留；W-6a 在其下，依據行「synthetic rule d1」保留 |
| 持有非防禦型（hold，a3、a4） | 「本卡依規則得出的結論與「股數參考」也不顯示：它們用到同一段日線，可能同樣受到上述變動影響。」 | W-4「本次不提供操作評估：日線疑似跳空」；W-6b |
| 候選卡（a5、a6） | 同 W-11 gap 版，與非防禦型第二行相同 | 「進場評估／未持有」；W-6b；W-10「本次不提供評估結論：日線疑似跳空。」 |

- 股數格：「不顯示：日線疑似跳空」。最新收盤、停損參考兩格為「—」。
- 關鍵價位面板：主視圖（`<details>` 外）只有 W-2 加偽陰性句。
  - k=1 為 W-2 單處版，k=2 為多處版。
  - 沒有「查看計算依據」`<details>`，沒有數字。
  - `KEY_LEVELS_NO_DATA_STATEMENT` 0 次。
- 進場觀察六條：全部「—，無法判定」。主視圖只有 W-3「六條條件均無法判定：日線疑似跳空（相鄰兩根的收盤價變動幅度較大）。」，class `mt-3 text-sm text-neutral-300`。沒有計數句，`ENTRY_NO_DATA_STATEMENT` 0 次。
- 第 4 條：「無法評估」徽章，加 W-14a gap 版「依近期波動計算的上限無法評估：日線疑似跳空。」
- 建議卡：
  - summary「建議卡命中數不顯示：日線疑似跳空」。
  - 第一行 W-19 gap 版「免責事項請見上方操作摘要。」，class `text-xs text-neutral-400`。
  - 卡內 W-13 gap 版、W-12a「命中規則（條數不顯示）」、W-8 gap 版各 1 次。
- 頁尾：RC-803、RC-860 改寫各 1 次。
- 整頁（含收合 details）計數：W-1 1、偽陰性句 1、W-3 1、RC-763 第一行 1、W-22 0、`均線資料不足` 0。
- 與 base 對照：base 在同一批 bars 下是 usable。技術區有指標卡與一句結論，關鍵價位有數字，進場觀察是「6 條中成立 N 條」，第 4 條「通過」，頁尾是 RC-803／RC-860 舊句。W-1、RC-763、W-2、W-3 在 base 都是 0 次。

### 情境 2：可疑對在最近 252 根之外（b1，300 根，唯一可疑對在 bar 20，日期 2026-02-13，+21.1%）
- 面板：W-2 單處版加偽陰性句，各 1 次，沒有計算結果。
- 技術分析區：W-1 1 次，日期 2026-02-13、+21.1%。
- 決策卡：RC-763 第一行 1 次，第二行為 W-11 gap 版。
- 其餘欄位同 a3。

### 情境 3：gap 加第 4 條上限 violated（c1），對照 unusable 加 violated（c2）
- 第 4 條那一列的版面（兩版在 375 與 1280 的結構相同）：
  - W-14c 在獨立 `<p>`，不在含「已違反」徽章的 flex 容器（`noteInSameFlexDivAsChip` = false）。
  - 與徽章沒有垂直重疊（`chipNoteVerticalOverlap` = false），note 上緣比徽章下緣低 4px。
- 375 的實際版面：徽章換行到名稱下一行。徽章 rect left=71、top=3185、bottom=3207；W-14c rect left=71、top=3211、bottom=3271；header rect top=3157、bottom=3207。
- 1280 的實際版面：徽章在 header 列最右。徽章 rect left=1027、right=1081、top=2447、bottom=2469；W-14c rect left=199、top=2473、bottom=2493。
- 375 上，W-14c 與徽章不在同一水平列，而是徽章一行、W-14c 緊接其下一段；兩版（gap／unusable）幾何相同。
- gap 版文字：「這項違規是依疑似跳空的日線得出的，可能受到影響，但不代表沒有違反。」徽章「已違反」。
- unusable 版文字：「這項違規是依本頁判定為不可用的日線資料得出的，可能受到影響，但不代表沒有違反。」徽章「已違反」。
- 第 5 條在兩版都是「無法評估」。
- c3（gap、第 4 條 passed）：徽章「無法評估」，W-14a gap 版。

### 情境 4：gap 加資料不足卡（d1 k=1、d2 k=2）
- 建議卡第一行 W-21：「本次沒有產生結論；本卡以下的命中規則與跳過的規則不是結論，也不是操作建議。」W-19 為 0 次。
- 決策卡主視圖有 RC-763 第一行（k=1 為單處版，k=2 為多處版）。沒有第二行（`line2` 為 null）。
- 三個數字格都是「—」。
- 另有一行「有 1 條上限無法評估，不代表已通過；見下方建議卡。」操作摘要為「資料不足／本次不提供操作評估」。
- 對照 base：同一資料下 base 是 usable，沒有 RC-763 第一行，第一行同為 W-21。

### 情境 5：gap 時展開頁尾（所有 gap 案例）
- 展開方式：我用 `details.open = true` 展開，不是點擊。
- RC-803 改寫：「…本條無法判定；台股日線中，有相鄰兩根的收盤價變動幅度較大時，本條也無法判定。」各 1 次，在同一個 `<li>` 內。
- RC-860 改寫：「…沒有可用日線時，本條也無法判定；台股日線中，有相鄰兩根的收盤價變動幅度較大時，本條也無法判定。」各 1 次，在同一個 `<li>` 內。
- 舊全句獨立出現的次數：RC-803 舊句 0，RC-860 舊句 0。
- 不截斷與無 tooltip：footer 內 `anyLiTruncated` = 0，footer 內無 title／tooltip 提示，每個 li 的 scrollWidth=clientWidth、scrollHeight=clientHeight、`text-overflow:clip`、`overflow:visible`。
- 完整可見量測：對 gap 案例逐一量 W-1、W-3、W-2／偽陰性句、RC-763 兩行、RC-803、RC-860，共 158 個元素，有任何截斷（scrollWidth／scrollHeight 超過 client、ellipsis、line-clamp、overflow hidden、不可見、右緣超出視窗）的元素 0 個。
- W-1 與 W-3 在主視圖：W-1 不在 `<details>` 內，W-3 在進場觀察主視圖段落。
- RC-1595（技術分析區圖下）：
  - 圖的父層除圖容器外沒有其他子元素（`belowChartSiblingTexts` = []）。
  - 技術分析區整段 textContent 掃 `均線資料不足|載入|稍後|計算中|讀取中|等待|暫時|請稍|pending|loading` 命中 0。
  - `[role=alert]`／`[role=status]` 0。
  - 全頁 `均線資料不足` 在所有 gap 案例都是 0 次。
  - 這個掃描只涵蓋技術分析區 section，不含頁面其他區塊。

### 情境 6：台股 usable 與非台股
- e1（台股持有）、e2（台股候選）：展開「查看計算依據」，子元素順序為 [R7「以下所有計算皆以未還原權值之原始收盤價進行…」, W-22, 停損參考…]。W-22 緊接 R7（`w22ImmediatelyAfterR7` = true），整頁 1 次。
- W-22 全文由「本面板所用的日線中，有相鄰兩根的收盤價變動幅度較大時，不計算關鍵價位；但」＋偽陰性句＋「偵測不到時，這些事件造成的失真會留在本面板的數字裡。」組成，爲獨立 `<p>`，className 為空字串。
- e3（美股 usable）、e4（美股、相鄰變動 +20%）：W-22 0 次、W-1 0、W-2 0、W-3 0、偽陰性句 0。
  - e4 呈現為 usable：關鍵價位有數字，進場觀察「6 條中成立 5 條」，第 4 條「通過」。
- usable 與 base 的整頁文字差異（所有 details 展開、F-3 vs base，逐行 diff 存檔）：
  - e1、e2 差異只有三處：W-22 新增 1 行、RC-803 改寫、RC-860 改寫。
  - e3、e4 差異只有 RC-803 與 RC-860 兩句改寫。
  - 美股頁尾也出現「台股日線中…」這句，這是常駐改寫。

### 情境 7：unusable
- f1（V-3 觸發）：
  - 建議卡第一行是 W-19 unusable 版「免責事項請見上方操作摘要。」（base 為舊句「結論、免責事項、反面論點…規則明細本身不是結論。」）。
  - 其餘與 base 相同：技術區收起並顯示 `TECHNICAL_SECTION_NO_DATA_STATEMENT`，決策卡 RC-801 兩行，股數格「不顯示：目前沒有可用的日線資料」。
  - 全頁「疑似跳空」0 次。
- f2（V-3 加跳空同時存在）：呈現與 f1 逐項相同，只有 unusable 呈現，W-1、W-2、W-3、偽陰性句、RC-763 都是 0 次，「疑似跳空」0 次。

### 情境 8：RC-1586（`^TWII` TW、`^GSPC` US）
- 路徑：375 與 1280 各載入 `/position/%5ETWII?market=TW` 與 `/position/%5EGSPC?market=US`。bars／signals／advice 回 200＋`insufficient_data`＋reason＝W-e 全文；leverage 也回同一 reason。
- 我自擬的 fixture 假設：`data` 欄是我自擬的 DataMeta（`status:"unavailable"`、`source:"none"`、`bar_count:0`、日期 null）。真實後端的 `data` 內容我沒查（不可讀 backend），這是本情境最大的假設。
- (a) W-e 完整性：
  - W-e 共出現 4 處（決策卡、技術分析區、操作摘要、建議卡），每處元素 `textContent.trim()` 都與 W-e 全文完全相等（`exactEquals` 全為 true），沒有前後綴。
  - 375 下元素 scrollWidth=clientWidth（307／307 與 341／341），`text-overflow:clip`，無截斷。
  - 1280 下也無截斷。
- (b) 讀成「剛查過／有資料」的文字：
  - 沒有時間戳（卡片上不顯示 `as_of`，「資料截至 MM-DD」徽章不存在）。
  - 頁面上出現以下文字，原樣陳述：
    - 「資料來源：none資料不足」3 處。這由我 fixture 的 `data.source` 值 `none` 產生，真實值未知，請判讀端考量這是 fixture 假設。
    - 「資料截至：日線 日期不明｜指標 日期不明｜規則評估 日期不明」，在六項觀察條件的 `<details>` 內。
    - 技術分析區兩個「資料不足」徽章與「日線／指標」標籤。
    - 「未持有此標的，以最新收盤 — 試算；此數字不是任何進場暗示。」
    - 頁尾「以下本標的評估以系統手上最新一份資料計算，反映的是打開頁面當下、系統能取得的本標的資料，不代表市場當下狀況。」F-3 與 base 的這句相同。
  - 這些字是否構成誤讀，由風控／qa-e2e 判讀。
- W-22、W-2、偽陰性句、W-1、W-3：所有組合都是 0 次。進場觀察是「目前六條條件均無法判定。」（`ENTRY_NO_DATA_STATEMENT`）。
- 差異：與 base 的整頁文字差異只有頁尾 RC-803／RC-860 兩句改寫。console error 0，橫向溢位 false。

## 驗證
- 啟動：
  - F-3：port 3293，`next dev --webpack`，PID 鏈 5050→5074→5075→5099。
  - base：port 3294，PID 鏈 5052→5076→5077→5098。
  - 結束時只對這 8 個 PID 下 kill，確認程序消失、兩個 port 連線被拒，沒有用 pkill。
  - base worktree 已 `git worktree remove --force`，清單中無 base-wt。
- 路由：`page.route` 攔 `localhost:8000/**` 回 fixture，沒有外網。
- 螢幕檢視：我只逐張看了 6 張截圖（a3 375 full、c1 375 advice-open、h1 375 full、e1 375 kl-open 補拍、a2 1280 footer-open，外加內容相同的重看），畫面與文字事實一致。其餘只確認檔案產生。
- 截圖注意：畫面左下角偶有 Next dev 的「Rendering…」／N 圖示，是 dev server 指示器，不是產品內容。
- 兩個過程中的瑕疵，如實記錄：
  1. 第一版 runner 的 `kl-open` 截圖選擇器對 usable 版面（h2 不是 section 的直接子元素）逾時，所以 F-3 的 e1～e4、h1、h2 與 base 多案的 `kl-open` 圖沒有產生。
  2. 我用 v2 runner（只改選擇器與輸出目錄）對 F-3 的 e1～e4 與 base 的 e1、e2 補跑，補拍的圖在 `shots-klfix/`，這次補跑也有自己的 raw-output。
  3. h1／h2 本來就沒有關鍵價位面板，所以沒有 kl-open 圖。
  4. gap 案例的 `kl-open` 在第一版就成功。
- 沒有做的事：
  - 沒有掃 class、style 屬性，也沒有掃 `<script>` 內的 Next flight data。
  - gap 欄位「展開頁尾」是以程式設 `open`，沒有做滑鼠點擊。
  - 沒有測第一輪就崩潰的情況：我的 20 個 fixture 全部載入成功。
- fixture 設計事實：
  - 候選卡是 `positions=[]`、advice `held=false`、action `add`。
  - 持有防禦型是 action／aggregated_action 都是 `reduce`，direction_weights 為 defensive。

## 下一步
1. 交 qa-e2e 判讀。請先做儀器來源查核（`provenance` 前綴 `/opt/`，兩個路徑都在其內），並在驗收摘要註明「以 e2e-fallback 代跑，代跑者：qa-automation」。
2. 需要判讀端或風控定性的事實：
   - 情境 3：375 下 W-14c 與「已違反」徽章不同列（上下相鄰，4px），兩版同構，請判斷要不要換備2'。
   - 情境 8：(a) 成立的事實是 W-e 4 處逐字相等；(b) 要看上面列的幾行文字（尤其頁尾「打開頁面當下」那句與我 fixture 產生的「資料來源：none」）。如需知道真實後端的 `data` 內容，需 dev-lead 提供（我不能讀 backend）。
   - HEAD 在我跑的期間從 `0922c8b9` 變成 `b6195fd8`，產品碼只差一處 JSX 註解。如要嚴格對齊，請 coordinator 決定是否重跑。
3. 截圖維持在 scratchpad 不外搬，驗收結束後可刪。

輸出檔，目錄 `$S` = `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-f3`：
- 事實：
  - 每情境每寬度 F-3 與 base 並列：`$S/facts.txt`
  - 結構化事實：`$S/f3-facts.json`
  - 總表（console、溢位、掃描、tooltip、截斷、各字面計數）：`$S/summary-table.txt`
  - usable 與 ^ 頁和 base 的逐行 diff：`$S/usable-and-caret-diff-vs-base.txt`
- 原始輸出：
  - `$S/f3-raw-output-f3.json`
  - `$S/f3-raw-output-base.json`
  - `$S/f3-raw-output-f3-klfix.json`
  - `$S/f3-raw-output-base-klfix.json`
  - `$S/f3-raw-output-f3-smoke.json`（開跑前的 2 案冒煙，保留）
- 腳本：
  - fixture 產生：`$S/f3-genfix.js`
  - runner（正式版）：`$S/f3-runner.js`
  - runner（kl-open 補拍版）：`$S/f3-runner-v2-klshot.js`
  - 整理事實：`$S/f3-facts.py`
- fixture：`$S/f3-fixtures.json`（衍生自 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-f2/f2-fixtures.json`）
- stdout／stderr：`$S/stdout-f3.txt`、`$S/stdout-base.txt`、`$S/stderr-f3.txt`、`$S/stderr-base.txt`
- dev server log：`$S/next-dev-f3.log`、`$S/next-dev-base.log`
- 截圖，檔名 `<情境>-<寬度>-{full,advice-open,kl-open,footer-open,allopen}.png`：
  - F-3：`$S/shots/f3/`
  - base：`$S/shots/base/`
  - 補拍的 kl-open：`$S/shots-klfix/f3/`、`$S/shots-klfix/base/`
- 案例對照：
  - a1／a2 持有防禦 k=1／k≥2
  - a3／a4 持有非防禦 k=1／k≥2
  - a5／a6 候選 k=1／k≥2
  - b1 可疑對在 252 根之外
  - c1 gap 加第 4 條 violated，c2 unusable 加第 4 條 violated，c3 gap 第 4 條 passed
  - d1／d2 gap 資料不足卡 k=1／k≥2
  - e1 台股持有 usable，e2 台股候選 usable，e3 美股 usable，e4 美股相鄰變動超過 11%
  - f1 V 規則 unusable，f2 V 加跳空
  - h1 `^TWII`，h2 `^GSPC`
