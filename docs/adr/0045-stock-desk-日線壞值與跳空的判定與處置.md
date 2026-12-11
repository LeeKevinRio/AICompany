# ADR-0045：stock-desk 日線壞值與跳空的判定與處置

- 狀態：proposed（第五次修訂，2026-11-30）
- 日期：2026-11-26（初稿）；2026-11-30（第四次修訂、第五次修訂）
- 決策者：
  - tech-architect：草案，第一～五次修訂
  - risk-compliance-officer：第 5 節「前端過渡期」、RC-882、RC-883 各點、2.4 的審查，有否決權。行為審查 RC-900～RC-908，修訂核對 RC-910～RC-918；第四次修訂已覆核（RC-940～RC-945，附條件），附條件由第五次修訂落實，coordinator 逐項核對，不再送風控（RC-945）
  - CEO：Options B／第 8 節已決定採 S1（2026-11-30，[CEO-S1]）；2026-11-30 已依 RC-943 告知疑似跳空的持續時間（第 8 節）；本 ADR 轉 accepted 仍由 CEO 核可
- 編號：ADR-0045（草案期間暫稱 ADR-δ）
- 適用範圍：只限 product/stock-desk。後端路徑相對於 `apps/stock-desk/backend/`，前端路徑相對於 `apps/stock-desk/frontend/`
- 題名變更：quant 前置定義原題為「公司行動偵測與排除」。本 ADR 把「壞值」和「跳空（疑似公司行動）」合成一套判準。公司行動在回測、事件研究、排程台的處置，不在本 ADR 範圍（見 Decision 7）
- 來源（皆在 `work/` 下）：
  - [Q] `reviews/2026-11-25-ADR-δ-ε前置定義-quant.md`
  - [DL] `reviews/2026-11-26-後端日線壞值行為調查-RC872-RC883-dev-lead.md`
  - [DL2] `reviews/2026-11-26-ADR-δ前提查證-code_digest-import圖-dev-lead.md`
  - [DL3] `reviews/2026-11-26-position.weight估值價來源查證-dev-lead.md`
  - [DL4] `reviews/2026-11-26-壞值狀態下條件行為與bars-lookback查證-dev-lead.md`
  - [RC87x] `reviews/2026-11-26-PR-α-risk-gate-RC870至RC876-風控.md`
  - [RC88x] `reviews/2026-11-26-PR-β-risk-gate-RC880至RC885-風控.md`
  - [RC90x] `reviews/2026-11-26-ADR-δ草案行為審查-RC900至RC908-風控.md`
  - [RC91x] `reviews/2026-11-26-ADR-δ修訂核對與CEO題目重寫-RC910至RC918-風控.md`
  - [RC94x] `reviews/2026-11-30-ADR-δ第四次修訂覆核-RC940至RC945-風控.md`
  - [QA] `reviews/2026-11-26-ADR-0030-rules_version推定確認-qa-reviewer.md`
  - [CEO] `dispatch/2026-11-26-CEO決策-高優先問題排程維持原本順序.md`
  - [CEO-S1] `dispatch/2026-11-30-CEO決策-日線錯價處理採整張卡只說資料不足.md`
- 字面規則：本檔只定**行為**（顯示、不顯示、附加說明）和識別名，**不定字面**。字面以 W-n 佔位（編號表見 5.6），由 creative-lead 起草、風控逐字審

## Context（背景）

1. **現況是兩套判準，而且彼此不一致。**
   - 前端：`evaluateDailyBarsUsability`（`app/lib/dailyBarsUsability.ts:41-47`）只要整批中任一根的 close、high、low 非有限或 ≤ 0，就判整批不可用。它不檢查 open、high<low、volume 和日期。
   - 後端：`/api/advice` 只檢查最新一根的收盤價（`app/api/advice.py:207`，`usable_price`），其他日線照常拿去算指標（`:208`）。
   - `PriceBar` 只驗 volume 為 `int` 且 ≥ 0，以及 `as_of`、字串欄位；OHLC 的正值和一致性完全沒驗（[DL2] D 節，`data/interface.py:65,77-82`）。
   - `quality._check_ohlc_consistency`（`app/data/quality.py:167-189`）有寫，但它所在的 `check_price_bars` 沒有接進 `api/`。
2. **放心型誤導已經實測重現**（[DL] §2）：
   - 持有、乾淨資料的卡是 `reduce`／high／12/12/2/1.0。
   - 只把第 -30 根的收盤價改成 0，就變成 `hold`／medium／12/12/0/1.0。前端因此顯示「續抱參考」「命中 0 條」「資料完整度 100.00%」。
   - 原因有三：
     - `data_completeness`（`engine.py:364`）只看規則輸入欄位是否為 None；
     - `_as_float`（`context.py:97-101`）不濾 NaN 和 Infinity；
     - 0 條命中且完整度 ≥ `MIN_COMPLETENESS_FOR_ACTION`（0.5，`engine.py:113`）時走 `hold`（`:366-375`）。
3. **規則集現況**（[DL2] E 節，`rules/default.yaml` 1.1.0）：
   - 12 條規則裡，只有 `concentration_watch`（`position.weight`）不靠歷史日線。
   - 沒有任何一條規則只靠 close，也沒有任何一條規則依成本計算停損。
   - 所有防禦型規則（第 4～10 條）都要用到歷史日線。
4. **比重的來源**（[DL3]）：
   - `position.weight` 不依賴 `/api/advice` 這批日線。它來自 portfolio summary 另外做的一次純快取讀取，回看 10 天，只取各持倉最新一根的 close（`valuation.py:484-517`）。
   - 守門只有 `usable_price`（`price_guard.py:31-48`）。
   - 已持有但沒估到值時，比重會被寫成 0.0，而不是 None（`book.py:639-655,1403`）。
5. **跳空（疑似公司行動）**：[Q] δ-1 定義了門檻 c = 10% + 1%，比較用嚴格大於，套用在相鄰兩根的收盤對收盤。[Q] δ-5 建議偵測到之後逐欄位拒算，記為 skipped 並附原因，不得當成 quiet，也不截斷視窗。
6. **風控要求本 ADR 明定的事**：RC-882 第 4～6 點、RC-883 第 1、3 點、RC-900～RC-907、RC-910～RC-918、RC-940～RC-944。
7. **時程與範圍限制**：
   - (a) CEO 決定（[CEO]）四項 high 問題的後端修正排在正式登記之後；dev-lead 不開登記前的 `app/` 修正。
   - (b) ADR-0030 補充六附記四（RC-721 Q-1～Q-8）：
     - 允許登記前的差異落在 `apps/stock-desk/frontend/`（類 A，不得是 `.py`，也不得是 Q-3 列的檔名）。
     - `apps/stock-desk/shared/` 在登記前只能屬於類 0（Q-4），所以**登記前不得在 `shared/` 新增檔案**。
   - (c) `code_digest` 範圍分兩層（[DL2] A～C 節）：
     - **digest 涵蓋的檔案**：`app/forecast`、`app/outlook`、`app/dirdef` 三個套件的全部 `*.py`，加上 `app/data/session_calendar.py`（`forecast/canonical.py:77-78,214-249`）。digest 只對這些檔案取雜湊，不追 import。
     - **會被 import 但不在 digest 內的檔案**：`app/data/interface.py`、`app/data/freshness.py`、`app/advice/banned_phrases.py`，以及 `app`、`app.data`、`app.advice` 三個 `__init__`。改了這些檔案，digest **不會變**，但 outlook 和 forecast 的語意會被改變，而跨 commit 的重算偵測不到。所以這一層比 digest 本身更不能碰。
     - **已查證不在兩層內的模組**：`app/data/quality.py`、`app/signals/*`、`app/advice/context.py`、`app/advice/engine.py`。
   - (d) 實作限制（[Q] 範圍聲明）：
     - 新模組不得 import `app.dirdef`、`app.sectors`、`app.data.session_calendar`，也不得被上述兩層的任何模組 import；
     - 偵測器不得寫在 `PriceBar` 或 `freshness.py`。
8. **CEO 決策**（[CEO-S1]，2026-11-30）：Options B 採 S1，也就是日線判定不是 `usable` 時，`/api/advice` 整張卡只說資料不足。只影響登記後的 B 系列；登記前的前端過渡處理（第 5 節）和 [CEO] 的排程都不變。同日依 RC-943 另行告知 CEO：S1 也適用於疑似跳空，而且持續約一年半（第 8 節）。

## Options（選項比較）

### A. 判準的唯一來源放哪一層

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| A1 只有後端判定，前端只讀 | 只有一份實作 | 要等登記後才做得了；`/api/bars` 和 `/api/advice` 是不同請求，各自要帶判定 | 過渡期前端沒有東西可用 |
| A2 規格寫在 ADR，前後端各自實作，以 golden fixture 加雙邊契約測試對齊 | 前端現在就能做；後端修好之後前端仍保留一層防線（RC-865 第 1 點） | 兩份實作 | 漂移，靠契約測試擋 |
| A3 只做前端 | 改動最少 | 後端 API 照樣輸出放心型結論 | 根因不除 |
| **A4（採用）：壞值用 A2；跳空在過渡期用 A2，登記後改成 A1** | 壞值有雙層防線；跳空需要的除權息事件和交易日曆只有後端有 | 過渡期前端的跳空判斷比較粗 | 過渡期偽陽性比較多，方向是 fail-closed |

### B. 日線不可用時，後端建議卡回什麼（登記後）——已決定：採用 S1（CEO 決策，2026-11-30）

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| **S1（採用，CEO 決策，2026-11-30）** 整張卡回 `insufficient_data`，`advice=None` | 最簡單；沿用既有的「沒有價格」路徑 | 卡片變成 `advice=None`，這張卡上的**風險上限檢查清單**（含持股比重是否超過上限）和**集中度提醒**都會消失。決策卡的 `no_price` 分支不畫上限區塊 | `reason` 字面如果籠統，使用者分不出這和平常的缺資料有何不同（要用 W-16）；疑似跳空時，整卡只說資料不足的狀態會持續約 540 個日曆天（Consequences） |
| S2（未採用）逐欄位拒算，並套用 RC-905／RC-911 的替代規則（摘要見附錄 A） | 保留 cap 1～3（依部位計算）和 `concentration_watch`；cap 4 無法評估。比重只讀各持倉最新一根的快取 close，**歷史日線有壞值不影響比重**（[DL3]） | 改動比較多；標題和 S1 一樣是「資料不足」；持有卡最多 1/12 可評估，候選卡 0/12 | 最新一根本身涉入時，兩案都整卡回資料不足（附錄 A）。比重和本卡日線是兩次獨立讀取，不保證一致，所以用 2.9 的一致性檢查，不一致就跳過比重規則 |
| S3 卡片維持 ok，只加註 | 改動最小 | 後端仍會輸出 `hold`／medium／100% | 只能當過渡期的現況，不能當終態 |

- 兩案在標題層面相同，差別只在上限清單和集中度提醒（RC-905 第 4 點）。S2 多保留的集中度提醒，只在「歷史日線有錯、最新一根正常、兩次讀取一致」時才出現。
- tech-architect 原本傾向 S2，理由是上限清單本身就是風控揭露；但實際多保留的東西很少，所以交 CEO 決定。**CEO 於 2026-11-30 選 S1**（[CEO-S1]，第 8 節）。CEO 已知的代價：資料有錯時，這張卡上的風險上限檢查清單和持股比重偏高的提醒也不會出現。
- 題目沒有講到的代價（真實公司行動也會觸發、持續約一年半），已依 RC-943 於 2026-11-30 告知 CEO（第 8 節）。
- 本表保留作決策紀錄；S2 的條文不在正文（附錄 A）。

### C. `data_completeness`

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| **D1（採用）定義不改；受影響的欄位改回 None；evaluation 加註判定狀態和判定版本** | 定義穩定 | 數字的意思仍然是「輸入欄位可得的比例」 | 低 |
| D2 重新定義成「乘上品質係數」 | 一個數字表達兩件事 | 混淆兩種概念 | 語意漂移 |
| D3 定義不改，也不把欄位改回 None，只另加品質欄位 | 改動小 | 壞資料下仍會顯示 100% | 放心型誤導 |

### D. 前端過渡期，決策卡標題與操作摘要

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| T1 保留標籤，附加說明 | 改動最小 | 「續抱參考」仍是標題 | 已實測會被壞值翻出來（不接受，RC-900 第 1 點） |
| **T2（持有卡採用）非防禦型標籤換成無判定說明；防禦型保留並加註** | 壓掉放心型和建構型標籤，防守訊號保留 | 依方向分流 | 多一次可能不必要的減碼，用加註緩解 |
| **T3（候選卡採用）所有結論都換成無判定說明** | 候選卡沒有部位可保護，保留防禦標籤沒有價值；組成句本身就是放心句（`adviceWording.ts:151-153`） | — | 低 |

### E. 入場閘門怎麼表示「0 根」（RC-882 第 6 點三案）

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| (i) 閘門多收一個 bar 數參數 | 共用函式的契約不變 | 閘門有兩個輸入 | 呼叫端可能漏傳 |
| **(ii)（採用，RC-904 核可）共用判定新增 `empty` 狀態** | 判定本身就能回答；代理可以拿掉 | 觸及 RC-872 第 3 點 | 低 |
| (iii) 擴大 `page.tsx` 的範圍 | — | 判斷散落在頁面 | 違反 RC-767 |

### F. open 要不要納入

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| O1 不納入 | 不變 | 和後端 quality 的定義不一致 | 判準不一致 |
| O2 只要求有限且 > 0 | 簡單 | 抓不到 open 落在區間外 | 中 |
| **O3（採用，RC-903 核可）有限、> 0，而且落在 [low, high]，等號放行** | 和 `quality._check_ohlc_consistency` 同一套定義 | 會多拒算 | 偽陽性率待查證 |

### G. 後端在哪裡套用判定

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| G1 改 `compute_signals`，讓它接收判定、在內部拒算 | 所有消費端自動一致 | 排程台、回測等本 ADR 範圍外的消費端會被**靜默**改變行為，越過第 7 節的邊界，也可能牽動 ADR-0040 的 engine 零差異約束 | 範圍外的行為改變沒有經過審查 |
| **G2（採用）在呼叫端用單一函式套用；`build_advice` 的判定參數必填** | 每個消費端的處置都明示；範圍外的消費端不受影響 | 新增的消費端可能忘了套用 | 用必填參數加 AST 測試擋（K-11） |

### H. `position.weight` 的估值價格要不要套用判定

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| H1 不處理 | 零改動 | 最新 close 是正數但錯誤，或兩次讀取不一致時，比重會靜默出錯 | 集中度提醒出現假的「沒命中」 |
| H2 在估值路徑（`valuation.py`）套用整份判定 | 全產品一致 | 估值是全產品共用的（持倉頁、整書總額、各上限），會改變全產品的估值語意，屬於 ADR-0010 D-1、ADR-0016 的範圍；而且估值只讀 10 天、只看最新一根，沒有可以判定的整批日線 | 範圍外的行為改變 |
| **H3（採用）在建議卡層做兩項窄幅檢查（2.9）** | 只影響本標的這張卡；估值模組零差異；能擋住「最新一根有錯」和「兩次讀取不一致」 | 擋不住分母裡其他持倉的錯價 | 殘留風險，見 Consequences |

### I. S1 下引擎的 `bars_verdict` 參數與閘門（第四次修訂新增）

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| I1 參數和 RC-911 的彙總閘門（第三次修訂 2.4 第 4 點 (i)～(vii)）原樣保留 | 不必再送風控；非 api 的呼叫端在可疑日線下仍可能得到防禦結論 | 目前已知沒有任何呼叫端會走到這段邏輯（`/api/advice` 在 S1 下先短路；`alerts/snapshot.py` 不呼叫 `build_advice`），要維護一段沒人用的複雜邏輯和九組組合測試；日後新的呼叫端拿到的結論，會和建議卡的整卡資料不足不一致 | 同一份判定兩種處置，語意漂移 |
| **I2（採用，RC-940 已覆核）保留必填參數；判定不是 usable 時拒絕評估；範圍外的呼叫端用明示的豁免哨兵** | 每個呼叫端都必須取得判定，忘不掉；不可用時全產品只有一種處置，和 CEO 的 S1 一致；邏輯最簡單；範圍外呼叫端的行為不變，而且豁免可以 grep、可以用 AST 測試盤點 | 呼叫端要自己先檢查判定；豁免哨兵是新的介面 | 呼叫端沒先檢查就呼叫時，該次請求得不到結論（fail-closed），由逐呼叫端測試擋；呼叫端捕捉例外後可能拿去降級輸出，由 2.4 第 3 點禁止，寬泛的 `except` 由 K-11 擋 |
| I3 參數和閘門都拿掉，只靠 `/api/advice` 的短路 | 改動最少 | 回到 Options G 的風險：新增的呼叫端可能忘了套用判定，在可疑日線下輸出放心型結論；G2 靠 K-11 擋，拿掉就沒有了 | 引擎在壞資料下給結論的根因，沒有在引擎層擋住 |

- 拒絕評估用例外，不回傳一個 action 為 `insufficient_data` 的空殼 advice。S1 的語意是「沒有 advice 物件」；回傳空殼，消費端可能把空的 `matched_rules`、`limits_check` 畫成「命中 0 條」「上限通過」，這正是本 ADR 要關掉的放心型路徑。

## Decision（決策）

### 1. 單一判準 `bars-verdict-v1`

**1.1 結果狀態**（前後端同名）：
- `usable`
- `unusable`：附原因列表，每筆含 date、field、code
- `gap`：附疑似跳空的相鄰對列表，依日期遞增；每筆含 (d₋, d)、觀測變動、是否有已知事件。字面要用的 `{d}`、`{x}`、`{k}` 依 RC-767 方案 P，取最近一筆
- `empty`：0 根

**1.2 判定順序固定**：
1. 0 根 → `empty`；
2. 整批套用 V 規則，任一根違反 → `unusable`；
3. 市場是 TW 才套用 G 規則，有疑似跳空 → `gap`；
4. 否則 → `usable`。
- 非 TW 市場永遠不判 `gap`。

**1.3 欄位層級規則 V**（整批判定；絕不丟掉壞的那幾根、改用剩下的計算）：
- **V-1**：close、high、low、open 都必須是有限數。
- **V-2**：close、high、low、open 都必須 > 0。
- **V-3**：high ≥ low，open 和 close 都落在 [low, high]，**等號放行**。這條和 `quality._check_ohlc_consistency` 是同一套定義。
- **V-4**：volume 必須存在、是有限整數，而且 ≥ 0；缺值或空字串判 `unusable`。這和後端 `PriceBar` 的驗證一致（`interface.py:65,77-82`）。
- **V-5**：日期嚴格遞增，不得重複。
- **V-6（明定不納入）**：未來日期、幣別不符、資料新鮮度。

**1.4 跳空規則 G（只限 TW）**：
- **G-1 常數**：c = 10% + 1%，嚴格大於。新模組自己定義常數，用測試交叉釘住它和 ADR-0016 F7、`sectors/definition.py:69-70` 相等。
- **G-2 精確比較**：對每一對相鄰 bar，判定 |P(d) − P(d₋)| × 100 > 11 × P(d₋)。後端用 `Decimal`，前端用 BigInt 縮放整數。
- **G-3 過渡期前端版**：只用原始收盤價，g 一律取 1。
- **G-4 登記後後端版**：照 [Q] δ-1 第 1～4 步（已知除權息事件改比參考價、因子不可用直接判疑似、g ≥ 2 用次方換算、日曆查不到時 g 取 1）。交易日曆用 `services/market.py` 的 `TradingCalendarSource`。
- **G-5 適用與例外**：照 [Q] δ-3，查證之前一律照常套用。US 和 ^TWII 不適用。

**1.5 唯一來源與對齊方式**：
- 規範來源是本節條文；參考實作是登記後的後端模組（2.1）；前端唯一的實作是 `app/lib/dailyBarsUsability.ts`。
- 對齊方式：
  - (a) **golden fixture**：過渡期放在 `apps/stock-desk/frontend/app/lib/__tests__/fixtures/`；登記前**不得**放進 `shared/`。登記後搬到 `apps/stock-desk/shared/`，前後端都讀同一份檔，並釘住 SHA。
  - (b) 兩端都匯出 `BARS_VERDICT_VERSION = "bars-verdict-v1"`，契約測試斷言兩者相等。
  - (c) 判準任何一處變動，版本號就要升，fixture 也要同步更新，然後送風控。
  - (d) 登記後，前端最終採用的判定是兩端之中較嚴的那個，嚴格程度由嚴到寬是 **`unusable`＝`empty` ＞ `gap` ＞ `usable`**。`empty` 和 `unusable` 同屬不可用。兩端都屬不可用時，只有前端這批是 0 根才用 `empty`，其餘一律用 `unusable`。`gap` 只採後端的結果。

**1.6 `computeKeyLevels` 的 null 契約**：
- 判定狀態 ∈ {`empty`、`unusable`、`gap`} 時回 null，其他狀態絕不回 null。`gap` 這一項依 RC-804。
- 這個變動和日後任何再變動都要送風控（RC-882 第 2 點），由 F-T2 鎖住。
- `gap` 時，關鍵價位和進場觀察只能出現 W-2、W-3 的 gap 版，**不得**出現 RC-860 舊全文（進場觀察規則條常駐頁尾 `ENTRY_BASIS_RULES.qualifier` 改寫前的全文，見補 5.7 (c)；2026-12-11 依 RC-1518 修訂，原寫「RC-860 的『沒有可用日線』句」）。由 F-T9 鎖住。

### 2. 後端處置（登記後才實作，依 [CEO]）

**2.1 判定模組**：
- 新套件，名稱暫定 `app/barverdict/`，提供 `evaluate_daily_bars(bars, *, market, events, calendar) -> DailyBarsVerdict`，並匯出 `BARS_VERDICT_VERSION`。
- 不得寫在 `PriceBar`、`freshness.py`（見 Context 7(c)），不得 import `app.dirdef`、`app.sectors`、`app.data.session_calendar`，也不得被 Context 7(c) 那兩層的模組 import。
- V-3 呼叫 `quality.py` 公開化之後的 OHLC 一致性函式。這個函式就是現有的 `_check_ohlc_consistency`，改名公開，判斷邏輯不變。`quality.py` 已查證不在 digest 範圍內，可以修改。
- `quality.py` 維持「只偵測、只回報」，要不要拒算由判定模組決定。

**2.2 套用位置（採 Options G2）**：
- 在 api 層呼叫端套用：`api/bars.py`、`api/signals.py`，以及另一支 PR 的 `alerts/snapshot.py`。
- `api/advice.py` 在判定不是 `usable` 時，依 2.4 第 1 點直接整卡回 `insufficient_data`，不經 `apply_bars_verdict`；判定是 `usable` 時，`apply_bars_verdict` 不改動任何欄位。
- 由同一個函式 `apply_bars_verdict(signals, verdict)` 把受影響的欄位改成 None 並附原因代號。
- `compute_signals` 不改。`app/signals/*` 已查證不在 digest 範圍內，所以這純粹是設計取捨，理由見 Options G。

**2.3 各 endpoint**：
- `/api/bars`：維持 ok ⇔ 至少一根；新增 `bars_verdict` 欄位，只是附加，壞值時照樣回傳原始 bars。
- `/api/signals`：帶同一個 `bars_verdict`。`unusable` 時各指標回 `insufficient_data` 並附原因代號；`gap` 時依 2.5 逐欄位處理。
- `/api/advice`：在同一批 `loaded.bars` 上算判定，回應帶 `bars_verdict`。判定不是 `usable` 時照 2.4 整卡處置。F-1 的最新收盤價守門（`advice.py:207`）保留（2.4 第 2 點）。
- **回應層級 `bars_verdict` 的最小內容**（三個 endpoint 相同；RC-905 第 3 點 (a)、RC-944 第 2 點）：
  - `status`：1.1 的四種狀態之一；
  - `version`：值等於 `BARS_VERDICT_VERSION`；
  - 1.1 規定的原因列表（`unusable`）或可疑對列表（`gap`）。
  - S1 下 `advice=None` 時沒有 `evaluation`，判定版本只能從這裡追溯。所以 `/api/advice` 不論判定狀態、不論 `advice` 是不是 None，都要帶 `status` 和 `version`（K-17）。
  - `gap` 時可以帶選配的預估解除日（名稱暫定 `estimated_clear_date`，計算規則見 2.4 第 2 點）。

**2.4 建議卡狀態（採 S1，CEO 決策，2026-11-30，[CEO-S1]）**

1. **整卡處置**：判定不是 `usable` 時，`/api/advice` 整張卡回 `insufficient_data`、`advice=None`。不進引擎、不評估比重、不產生上限清單。
   - `unusable` → 原因代號 `daily_bars_unusable`，`reason` 字面 W-16a（壞值）。
   - `gap` → 原因代號 `corporate_action_suspected`，`reason` 字面 W-16b（疑似跳空）。**不論可疑的那一對落在視窗哪裡（任何 k）**，都整卡處置；2.5 的逐欄位時距不用在 `/api/advice`。
   - `empty` → 沿用現行沒有日線的路徑和它的 `reason`，本 ADR 不改。W-16 不用在 `empty`，因為「沒有資料」對 `empty` 是實話。
   - 判定為 `usable` 時照常進引擎，2.9 的兩項檢查照舊適用。
2. **原因代號與 `reason` 字面**：
   - `reason` 必須帶第 1 點的原因代號，取代現行 `advice.py:244` 的 `reason is None`（RC-916 第 2 點）。凡是因判定回 `insufficient_data`，`reason` 都不得是 None。
   - **W-16a、W-16b 的共同要求**：
     - 不得沿用「資料不足，無法計算。」這類籠統句，也不得讓人讀成「沒有資料」或「什麼事都沒發生」，否則使用者看不出這和平常的缺資料有什麼不同（RC-905 第 4 點的 S1 條件）。
     - 要讓人知道**這張卡的風險上限檢查和持股比重提醒，這次同樣沒有評估**（RC-943 第 1 點）。否則這兩樣消失，會被讀成「沒有問題」，而這個狀態可能持續約一年半（Consequences）。
   - **W-16a（壞值，`unusable`）**：要說明是歷史日線有誤；不得暗示短期內會恢復，也不承諾會自動修正（RC-943 第 3 點，本版採納）。
   - **W-16b（疑似跳空，`gap`）**：
     - 要說明某一天的漲跌幅超過門檻、被判定為**疑似**公司行動，所以這次不評估；`{d}` 依 1.1 取最近一筆。
     - 要寫成「疑似」，不得叫它「資料錯誤」：那一天可能是真的公司行動，也可能是真實的大幅漲跌（RC-916、RC-943 第 2 點）。
     - 不得暗示短期內會恢復，例如不得出現「暫時」「稍後再試」這類字眼；要讓人知道這個狀態會持續到可疑的那一天移出計算範圍為止（RC-943 第 2 點）。
     - 預估日期是選配。要顯示的話，必須由後端依實際載入的視窗計算：以 `OBSERVATION_LOOKBACK_DAYS` 為唯一來源（不得另寫 540），以最近一筆可疑對裡較早的那一天為準。結果放在回應層級 `bars_verdict` 的選配欄位（2.3），畫面要標明是預估。前端不得自行推算。
     - 可疑那一天就是最新一根（k = 0）時，字面要讓人知道是最新一天，K 線圖照樣顯示當天的價格，由 W-1 指出這件事（RC-916 第 1 點）。
   - **W-16c（不認得的原因代號時的退回句）**：前端遇到不認得的原因代號時使用。不得讓人讀成「沒有資料」，也不得用「資料不足，無法計算。」（RC-942）。`empty` 沿用現行路徑，不算不認得的代號。
   - W-16 要在所有呈現這張卡狀態的位置顯示，見 2.10 第 2 點。
   - `advice.py:207` 的最新收盤價守門保留，當第二道防線。它和判定同時成立時（例如最新一根收盤價是 0），`reason` 以判定的原因代號為準。依 V-1、V-2，這道守門不應在判定為 `usable` 時單獨觸發；B-2 用測試釘住兩者一致。
   - **第三次修訂的 2.4 第 2 點「最新一根涉入判定」不再保留為獨立條文。** S1 下只要判定不是 usable 就整卡處置；「最新一根違反 V 規則」和「`gap` 且 k = 0」都只是其中的特例，處置沒有不同。那一點對原因代號和字面的要求（RC-916 第 1、2 點）已併入本點。保留成獨立條文，反而會讓人以為「最新一根沒有涉入時，卡片仍會進引擎」。
3. **引擎前置條件**（採 Options I2；取代第三次修訂 2.4 第 4 點的 RC-911 引擎閘門 (i)～(vii)；RC-940 已覆核）：
   - `build_advice` 保留 keyword-only 而且必填的 `bars_verdict` 參數，沒有預設值。
   - 收到的判定不是 `usable` 時，`build_advice` **拒絕評估**：拋出專用例外（名稱暫定 `BarsVerdictNotUsable`），不評估規則，不回傳任何 advice 物件。
   - 第三次修訂「照現行規則彙總、彙總方向是防禦才輸出」的 (i)～(vii) 整段刪除。(vii) 的原則以更嚴的形式保留：判定不是 usable 時，**任何呼叫端都拿不到結論**。
   - **呼叫端分類**：
     - `/api/advice`：傳入真實判定。依第 1 點，判定不是 usable 時在呼叫引擎之前就已整卡處置，所以這道前置條件在這裡是第二道防線，正常不會觸發；觸發代表第 1 點的短路被繞過。萬一收到 `BarsVerdictNotUsable`：只捕捉這個例外，回第 1 點的整卡處置（原因代號依該次判定，不得是 None），並記一筆 error 級日誌，讓「短路被繞過」這件事查得到。
     - `alerts/snapshot.py`：目前不呼叫 `build_advice`（tech-architect 2026-11-30 對該檔 grep 確認）。B-3 如果改成呼叫，必須先自己檢查判定，判定不是 usable 時呈現自己的「不評估」狀態。
     - 排程台、回測、事件研究（第 7 節，不在本 ADR 範圍）：如果呼叫 `build_advice`，傳入**豁免哨兵** `BARS_VERDICT_EXEMPT`（名稱暫定，型別和 `DailyBarsVerdict` 不同），引擎對它維持現行行為。限制見下面「豁免哨兵的限制」。
     - 除此以外的呼叫端，一律傳入真實判定。
   - **捕捉例外的限制**（適用所有呼叫端，RC-940）：
     - 捕捉 `BarsVerdictNotUsable` 之後，只能呈現該呼叫端自己的「不評估」狀態。對 `/api/advice` 來說，就是第 1 點的 `insufficient_data`、`advice=None`，加上原因代號。
     - 不得改輸出其他結論、先前快取的 advice，或空殼物件。
     - 不得用寬泛的 `except` 包住 `build_advice`：bare `except`、`except Exception`、`except BaseException`，以及 `BarsVerdictNotUsable` 任何父類別的 handler 都禁止；只能明列 `BarsVerdictNotUsable`（K-11）。
     - B-2 加一則測試：用測試替身繞過第 1 點的短路，讓不是 usable 的判定進到 `build_advice`。斷言回應不是帶 advice 的 200，而是第 1 點的整卡處置，原因代號依該次判定。
   - **豁免哨兵的限制**（RC-940）：
     - 只能出現在 K-11 AST 測試允許清單列出的呼叫點，每一個呼叫點都要有第 7 節的書面豁免依據。
     - 不得用在直接回應個股頁或警示的路徑：允許清單的呼叫點不得位於 `app/api/`、`app/alerts/` 底下，也不得經由共用函式讓個股頁或警示的回應拿到在哨兵下算出的結論。
     - 任何 PR 只要新增或修改允許清單，PR 說明就要附風控核可紀錄，沒附就退件（K-11）。
     - 不可由外部輸入構造（RC-940 suggested，本版採納）：哨兵是專用類別的模組層級單例，不是字串、數字或 enum 值，也不是任何 request／response model 可以接受的欄位值；引擎用物件同一性（`is`）辨識它。6.1 有測試釘住。
   - B-2 的 PR 說明要列出 `build_advice(` 在 `backend/app` 底下的全部呼叫端，逐一標明屬於上面哪一類。不得寫死傳 `"usable"`，也不得在 `app/barverdict/` 和測試以外自行構造 `usable` 判定（K-11）。
4. **數量區間**（RC-912 的 S1 版）：S1 下 `advice=None`，卡上沒有 `quantity_range`；引擎依第 3 點在不可用判定下不產生任何輸出，所以第三次修訂的 (iv)「`quantity_range` 回 None」不必再另外規定。前端條件見 2.10 第 1 點。
5. **上限清單與集中度提醒**：S1 下判定不是 usable 時，這張卡的風險上限檢查清單（cap 1～4，含依比重計算的上限）、`LimitNoticeBlock` 的違規句和 `concentration_watch` 都不會出現。這是 CEO 已知的代價（[CEO-S1]）。它們不得以「通過」或「沒命中」的形式出現；W-16 要說明它們這次同樣沒有評估（第 2 點）；前端處理見 2.10 第 3 點。
6. **不受 S1 影響的部分**：2.9 第 2 點 (a-2) 的一致性檢查、2.9 第 3 點（B-5）照原排程進行（[CEO-S1]「效力與範圍」）。這兩項只在判定為 usable、卡片進引擎時才有作用。

S2（逐欄位拒算）的第 1～5 點和轉 accepted 前提 (a)～(d) 未採用，不在正文；摘要和全文出處見附錄 A。

**2.5 跳空的逐欄位時距 H_f 與邊界**：
1. 只有可疑的那一對落在某欄位的有效範圍內，該欄位才拒算。不截斷視窗，也不只用事件之後的子視窗。
2. **邊界（明文規定）**：
   - 記號：
     - 視窗是 t₀ < … < tₙ，tₙ 是最新一根；
     - 可疑的那一對是 (t_{j−1}, t_j)，k = n − j，也就是可疑那一天之後還有幾根；
     - R_f 是欄位 f 在 tₙ 的計算**實際讀到**的 bar 索引集合，包括 TR、漲跌幅所需的前一根收盤。
   - 規則：**{j−1, j} ⊆ R_f 時，該欄位受影響**。只讀到其中一根不算。
   - R_f 是連續視窗 [n − W_f + 1, n] 時，等價於 **k ≤ W_f − 2**。例如：MA20 的 W = 20，k ≤ 18 受影響；MA60 的 W = 60，k ≤ 58 受影響。
   - W_f 以實作實際讀到的範圍為準，由 B-4 的性質測試釘住：擾動第 i 根，欄位值會改變 ⇔ i ∈ R_f。
3. 遞迴類（Wilder RSI、Wilder ATR、MACD 的 EMA、KD 平滑）在 H_f 凍結之前，R_f 視為整個視窗；回撤一律是整個視窗。凍結的公式照 [Q] δ-5，數值等 dev-lead 用測試驗證「殘餘影響 < 1%」之後，以本 ADR 補充凍結。
4. **適用範圍**：S1 下 `/api/advice` 不做逐欄位處理（2.4 第 1 點），本節只用在 `/api/signals`，以及其他經 `apply_bars_verdict` 的呼叫端（例如 B-3 警示）。第三次修訂「完整度剛好 0.5 對 `add` 沒有影響」的論證依附在已刪除的引擎閘門上，本版拿掉；`/api/advice` 判定為 `gap` 時根本不進引擎，沒有這個邊界問題。B-4 的測試照第 2 點的精確定義放置可疑的那一對。
5. `unusable` 不做逐欄位處理，一律整批拒算。

**2.6 `data_completeness` 與版本**：
- 採 D1，定義不改。
- `evaluation` 新增 `bars_verdict_status` 和 `bars_verdict_version`。S1 下 `advice=None` 時沒有 `evaluation`，判定版本由回應層級的 `bars_verdict.version` 追溯（2.3）。
- **不升 `rules_version`**：ADR-0004 的 `rules_version` 是規則 YAML 的 semver，本 ADR 不改規則檔；沒改規則檔卻升版，畫面上的「固定規則集（版本 X）」會誤導使用者。
- 判定為 `usable`、2.9 第 2 點 (a-2) 的一致性檢查通過、而且本標的沒有 2.9 第 3 點所說的未估值持倉時，輸出由回歸鎖保證和現況逐欄相同（6.1）。這三個條件之外的差異，就是本 ADR 有意造成的行為改變，記在「變更紀錄」。

**2.7 `_as_float` 與 `last_defined`**：
- `_as_float` 遇到非有限值回 None（`context.py:97-101`）。
- `signals/frame.py:97-102` 的 `last_defined` 不改，這是設計取捨：判定拒算加上 `_as_float` 過濾，就足以擋住 advice 這條路徑；`/api/signals` 在 `unusable` 時已整體回 `insufficient_data`；改 `last_defined` 會影響範圍外的消費端。

**2.8 候選卡覆蓋度句（F-4）**：第三次修訂的要求（S2 下「因依賴持倉資料而被跳過」這個成因會變成假話，F-4 要改寫）**作廢**。S1 下判定不是 usable 時 `advice=None`，不會出現那種只評估一部分的覆蓋度。F-4 只要確認：`advice=None` 的卡不顯示覆蓋度百分比，也不顯示任何把原因歸給持倉資料的成因句。前端過渡期的 W-15 處置照 5.7 保留。

**2.9 `position.weight` 的估值價格**（採 Options H3；本節第 2 點 (a-2) 和第 3 點在 S1 下照舊適用，[CEO-S1]）
1. **範圍**：`portfolio/valuation.py`、`portfolio/summary.py` 零差異；判定不套用到估值路徑本身。
2. **建議卡層的兩項檢查**（只作用在本標的這張卡）：
   - (a-1) 判定不是 usable 時，照 2.4 第 1 點整卡走 `insufficient_data`，比重不進引擎。不限於最新一根涉入的情形。
   - (a-2) **一致性檢查**：本標的每一筆已估值的持倉，估值價格的交易日和 close，都必須等於本卡日線最新一根的交易日和 close。
     - **日期**：只比交易日。`valuation.price.as_of` 如果帶時間或時區，先依該市場交易所的時區轉成交易日再比較，轉換規則和資料層判定交易日的規則相同。
     - **close**：兩邊都轉成 `Decimal` 後，用數值相等比較，所以 `"100"` 和 `"100.0"` 相等。原始值本來就是 `Decimal` 或十進位字串的，直接轉換；某一邊是 float 的，一律用 `Decimal(repr(x))` 轉換，**不得**用 `Decimal(float)` 的二進位展開。
     - **fail-closed**：型別不合、任一邊是 None、轉換時拋出例外，一律判為**不一致**，不得當成相等（RC-914 第 1 點）。
     - 只要有一筆不一致，本卡的 `position_market_value_twd`，以及由它算出的 `position.weight`，都當成 None。結果：`concentration_watch` 記為 skipped，原因代號 `valuation_bar_mismatch`（字面 W-17）；讀這個值的上限走 ADR-0023 的 not_evaluable 路徑，畫面依 2.10 第 3 點顯示。
     - 判定為 usable 時本檢查必做；判定不是 usable 時，卡片已依 2.4 整卡處置，本檢查沒有作用對象。
     - **頻率前提**（RC-914 第 3 點）：不一致的實際頻率，由 qa-e2e 或 data-engineer 最晚在 B-2 合併前查證，結果送風控。頻率偏高的話，先修資料讀取，不得放寬比較條件。
   - 實作位置在 `api/advice.py` 或 `advice/book.py` 組裝本卡 context 的那一步，不得改估值模組。
3. **已持有但沒估到值時回 None，不回 0.0**：
   - 條件：本標的已持有，而且至少一筆持倉沒有估到值（`valuation.status != "ok"` 或 `market_value_twd` 是 None）。全部沒估到、只估到一部分，**都**適用。
   - 處置：`position_market_value_twd` 回 None；`concentration_watch` 記為 skipped，用既有的「缺少輸入欄位」原因；`SYMBOL_UNVALUED_NOTE` 保留。
   - **未持有時照舊是 0，不得因為這次修改變成 None**，否則候選卡的完整度定義會跟著改變（RC-915 第 3 點）。
   - 改的是 `advice/book.py`，不在 digest 範圍內。登記後以獨立的 B-5 實作。
   - **B-5 開工前要先做的事**（RC-915 第 1、2 點）：
     - dev-lead 列出 `backend/app` 裡讀 `position_market_value_twd` 或 `position_weight()` 的全部消費端。每一個碰到 None 時，都要走「無法評估」，而且畫面上看得到；不得當成 0，也不得默默不顯示。清單送風控。
     - 查證有沒有 accepted ADR 定義過 0.0 的語意。有的話，本點改寫成補充或取代那一條之前，要先送風控。
4. **殘留風險**：分母 `total_equity_twd` 加總了全部持倉的最新快取 close（`summary.py:160-175`）。其他持倉的 close 如果是正數但錯誤，仍會汙染本標的的比重。這不在本 ADR 範圍，交 ADR-0016 或 portfolio 另案處理。其他持倉沒估到值時，分母偏小、比重偏高，方向是保守的，不另外處理。

**2.10 F-4（前端改讀後端判定）要符合的條件**
1. **數量區間**（RC-912 的 S1 版，RC-942 已核可）：
   - 判定不是 usable 而 `advice=None` 時，數量格沿用現行 `no_price`／`no_action` 的慣例印「—」，不借用 C-0、Q-a、Q-b 或任何成因句（`DecisionCard.tsx` 中 `quantityText` 的建構處）。F-4 不得改變這個慣例；如果 F-4 讓這種卡出現數量區間的缺席說明，只能用 W-5。
   - 卡片仍有 advice 物件、但前端自己的判定不是 usable 時（前端比後端嚴，見 5.7），`resolveQuantityAbsenceCause` 一律改用 W-5，不得推出 C-0、Q-a、Q-b（RC-912 原條件）。
2. **W-16 要顯示得到**（RC-942）：
   - 涵蓋所有會呈現這次 `/api/advice` 狀態的位置：決策卡的 `InsufficientPanel`、操作摘要，以及建議卡的 summary 和 details。frontend-engineer 在 F-4 的 PR 說明列出完整的位置清單，不得少於這四處。
   - 每一處都必須顯示後端原因代號對應的 W-16a 或 W-16b，不得用通用句「資料不足，無法計算。」或其他通用的資料不足句頂替。
   - W-16 要出現在主視圖，不得只收在 `<details>` 裡。
   - 遇到不認得的原因代號時，退回 W-16c；不得退回會讓人讀成「沒有資料」的字面，包括 `empty` 路徑的句子。
   - `advice=None` 的卡預期走 `no_price` 分支（第 3 點）。
   - 由 F-T12 和 K-18 釘住。
3. **上限清單與違規句**（RC-941 已核可範圍界定）：
   - S1 下 `advice=None` 的卡沒有上限清單，也沒有 `LimitNoticeBlock` 的違規句：`DecisionCard.tsx` 中 `limitNotices` 的建構處，只在卡片有 advice 物件、而且是 held／candidate 時，才從 advice 建構。這是 CEO 已知的代價。
   - 因此，5.1 最後一列「`LimitNoticeBlock` 的違規句照常顯示」和 K-13，適用於卡片仍有 advice 物件的情形。後端依 S1 回 `advice=None` 時這一項不存在，不算違反 5.1。
   - **`advice=None` 的卡的底線**（RC-941；直接寫明，不再送清單）。必須有：
     - (a) `OPERATION_REFERENCE_DISCLAIMER`：放主視圖，樣式約束照現行；
     - (b) 資料時間戳徽章（`buildDataAsOfBadge`）：`unusable`、`gap` 時一定有日線，徽章必須出現；
     - (c) `StaleDataAlert`：出現條件和現行相同。
     - `UnvalidatedNotice` 和 `SettingsFallbackNoticeLine` 不要求出現在這種卡上：卡上沒有結論，也不會發生「加碼被降成續抱」。
     - 畫面上不得出現任何「通過」「未超過上限」「沒有命中」之類的字樣（2.4 第 5 點）。
     - 由 F-T11 和 K-18 釘住，列入 K-16 的保護對象。
     - frontend-engineer 在 F-4 開工前只要確認兩件事，寫在 F-4 的 PR 說明，不必送風控：`advice=None` 確實走 `no_price`；`no_price` 時 `model.staleDataNotice` 的來源照常運作。
   - 判定為 usable、卡片有 advice 物件，而依比重計算的上限因 2.9 改成不評估時，畫面那一列要顯示「無法評估」，不得直接消失（RC-914 第 4 點）。原本要和 S2 前提 (c) 一起送風控，S2 未採用，改成單獨送風控。
4. **跳過原因的標題**：S1 下建議卡不會出現原因是 `daily_bars_unusable` 或 `corporate_action_suspected` 的跳過項目，所以 W-9 未採用。但 2.9 (a-2) 的 `valuation_bar_mismatch`（W-17）會出現在 `AdviceCardView.tsx:263`「因資料不足被跳過的規則」這個標題底下，所以標題送風控的要求改掛在 W-17。
5. 前端的過渡處置照 5.7 保留。

### 3. 動能、量能、規則三類的跳空處理（RC-882）

| 類別 | 過渡期（前端，判定 = `gap`） | 登記後（後端判定加 H_f） |
|---|---|---|
| 動能（RSI） | 一律 unavailable，由 `gap` 直接關閉閘門 | 依 2.5 判斷受影響時拒算，指標狀態帶 `corporate_action_suspected` |
| 量能（volume z） | 一律 unavailable，做法同上 | 依 2.5 判斷受影響時拒算；已知的配股或分割日也拒算 |
| 規則（防禦型沒有命中） | 一律 unavailable，做法同上 | **S1**：判定不是 usable 時 `/api/advice` 回 `advice=None`，規則條件一律 unavailable。**另保留 (b) 作讀取時的 fail-closed 防線**：`evaluation.skipped_rules` 裡只要有任何一條規則的原因是 `daily_bars_unusable` 或 `corporate_action_suspected`，就判 unavailable，不論那條規則是什麼方向（S1 下正常不會出現這兩個代號） |

**為什麼選 (b)、不選 (a)「跳過項目補上 `action` 欄位」**（RC-907 第 2 點；RC-910 第 31 項已核可；第四次修訂：S1 下 (b) 的觸發情形正常不會出現，保留作防線，以下是原本的決策理由）：
1. `direction_weights` 只彙總命中的規則，跳過項目也沒有 `action`。(a) 要改 API，只能放在 F-4；(b) 不改 API，B-2 就能落地。
2. (b) 不必在前端推斷被跳過規則的方向。
3. 以現行規則來看，兩條回撤規則在 `gap` 時一定被跳過；在 `unusable` 下，所有歷史欄位都被跳過。所以 (a) 能多分辨出來的情形，在這兩種狀態下都不存在。
4. 兩者都是 fail-closed。代價是：日後如果出現只跳過中性規則的情形，(b) 會多判 unavailable。

**(b) 防線觸發時的畫面**（RC-942 suggested，本版採納）：`daily_bars_unusable` 或 `corporate_action_suspected` 萬一出現在跳過清單，前端用已核可的「無法評估」類字面，不得顯示原始代號，也不得留白。

### 4. 入場閘門與共用判定的介面（過渡期）

- 採 E(ii)：`DailyBarsUsability` 新增 `empty`、`gap`。
- `isBarsGateOpen` 只收判定一個參數，只有 `status === "usable"` 才開啟，拿掉 `levels`。
- **窮舉處理**：所有讀 `DailyBarsUsability.status` 的消費端，都用窮舉的 switch 加 `never` 檢查；runtime 遇到未知值的 default 分支比照 `unusable` 處理。
- `entryObservation.ts:69-72` 換成新註解，**必須保留以下語意**：
  - (a) 允許清單：null、undefined、未知狀態都關閉；
  - (b) `empty` 是直接訊號；
  - (c) `gap` 依本 ADR 第 3 節關閉，不是由 `computeKeyLevels` 順帶決定；
  - (d) 這個檔不掃描任何 bar 值；
  - (e) 後端狀態只能讓結果更嚴；
  - (f) 後端修好之後閘門照樣保留，`:141-148` 那段不得刪。
- `dailyBarsUsability.ts:13-19` 和 `:37-40` 兩段註解都要改寫，新註解要寫明入場閘門刻意採用允許清單。
- 兩處長度檢查保留，當雙重防線：
  - `DecisionCard.tsx` 中 `showUnusableBarsNotice` 建構處的 `bars.length > 0`；要拿掉，必須在 F-2 裡單獨列出並送風控。
  - `computeKeyLevels` 自己的 `bars.length === 0` 檢查保留。
- 共用函式的簽名改成 `evaluateDailyBarsUsability(bars, market)`。

### 5. 前端過渡期（登記前可做，只動 `apps/stock-desk/frontend/`，符合附記四類 A）

**5.1 呈現矩陣**。表中「不變」表示和現在的 head 逐字、逐結構相同。`gap` 一律用各 W 的 gap 版。

| 呈現面 | `usable` | `unusable` | `gap` | `empty`／null |
|---|---|---|---|---|
| 技術分析區（`page.tsx`） | 不變 | 不變（RC-695） | K 線保留；指標數值、疊加線、指標卡、一句結論都不顯示；附 W-1 | null：不變；`empty`：收起，沿用 `TECHNICAL_SECTION_NO_DATA_STATEMENT` |
| 關鍵價位（`KeyLevelsPanel`） | 不變 | 不變 | 不計算，只附 W-2，不得出現 RC-860 的句子 | 不變 |
| 進場觀察六條 | 不變 | 不變（PR-β） | 六條都是 unavailable；面板只用 W-3，不得出現 RC-860 舊全文（所指見補 5.7 (c)；2026-12-11 依 RC-1494、RC-1518 修訂） | 不變 |
| **持有卡**：決策卡標題、操作摘要標題（T2） | 不變 | 動作屬 defensive（從 `direction_weights` 讀），標籤保留，附現行第二行；其他情形（含方向未知），標題換成 W-4，決策卡第二行改用 W-11。**兩種分支的操作摘要都附 W-6** | 同左，gap 版 | 不變 |
| **候選卡**（`kind === "candidate"`）的組成句（T3） | 不變 | `compositionText` 加 `supportiveDisclaimer`，以及 `notSupportiveText`，一律換成 W-10。「進場評估」、未持有徽章、`UnvalidatedNotice` 保留。決策卡 `MainSlot` 和操作摘要 `SummaryBody` 兩處都改；**操作摘要附 W-6** | 同左，gap 版 | 不變 |
| 「依據：{規則名}」行連同回撤附註（`OperationSummaryPanel.tsx:298-308`）、決策卡失效條件行連同揭露句（`DecisionCard.tsx` 中 `invalidationRule`、`invalidationDisclosure` 的建構和渲染處）、`RULE_SOURCE_CHIP` | 不變 | 標題被換掉時（持有非防禦型、候選卡）**都不顯示**；防禦型標籤保留時**照常顯示** | 同左 | 不變 |
| 操作摘要 `<details>` 內的反面論點和失效條件清單 | 不變 | 保留，三種分支都由 W-6 加註涵蓋 | 同左 | 不變 |
| **數量區間**（任何顯示 `quantity_range` 的地方），以及 `restoresComplianceWarning` | 不變 | **一律不顯示**，不論方向；改顯示 W-5。違規本身仍由 `LimitNoticeBlock` 顯示 | 同左 | 不變 |
| 建議卡 summary 的「命中 N 條」（`page.tsx:580`） | 不變 | 不顯示數字，改顯示 W-7 | 同左 | 不變 |
| 建議卡 details 的評估那一行（`AdviceCardView.tsx:254-259`） | 不變 | 整行不顯示，改顯示 W-8；候選卡同樣處理 | 同左 | 不變 |
| 建議卡「命中規則（N 條）」標題，以及 0 條時的「目前沒有規則命中。」（`AdviceCardView.tsx:172-175`） | 不變 | 不顯示數字，也不顯示「目前沒有規則命中。」，改用 W-12（W-7 系列） | 同左 | 不變 |
| 建議卡本體最上方的說明行 | 不存在 | 加一行 W-13，放在卡片本體，不得包在 `<details>` 裡。命中規則清單、方向權重、跳過清單保留 | 同左 | 不存在 |
| 上限清單（`LimitsCheckList`）的 cap 4（依 ATR）那一列 | 不變 | **狀態欄一律不得顯示通過**，改成「無法評估」的狀態，旁邊附 W-14 說明句。cap 4 要用上限清單資料裡固定的編號或 id 辨識，不得靠字面或排列位置；辨識不出來時，整份清單附 W-14（fail-closed）。其他各列不變 | 同左 | 不變 |
| 候選卡頁尾的覆蓋度句（`adviceWording.ts:181-187`，經 `operationSummary.ts:396-399,448` 進到 `PageFooterDisclosures`） | 不變 | 不顯示百分比，改用 W-15 | 同左 | 不變 |
| **任何狀態、任何方向都必須照常顯示**：`UnvalidatedNotice`、`OPERATION_REFERENCE_DISCLAIMER`、`StaleDataAlert`、`LimitNoticeBlock` 的違規句、`SettingsFallbackNoticeLine` | 不變 | 照常顯示，不得移除或弱化 | 同左 | 不變 |

- 最後一列適用於卡片有 advice 物件的情形；`advice=None` 的卡的底線見 2.10 第 3 點（RC-941）。

**5.2 動作方向的判斷**：
- 只從卡片自己的 `direction_weights[].actions` 讀；卡片的 action 沒有出現在任何 defensive 項目裡，就視為非防禦型。
- 防禦型動作只會來自規則命中（`engine.py:366-406`），所以這條規則不會誤傷真的防禦訊號。

**5.3 PR 切分與期限**：
- **F-1**：5.1 表中 `unusable` 欄的全部內容，只用現有的 `usable`／`unusable` 判定。
  - **觸發檔案**：`AdviceCardView.tsx`、`page.tsx`、`DecisionCard.tsx`、`OperationSummaryPanel.tsx`、`operationSummary.ts`、`adviceWording.ts`、`oneLinerWording.ts`、`decisionCardWording.ts`、`LimitsCheckList.tsx`、`PageFooterDisclosures.tsx`。F-1 必須是下一支動到其中任一支檔的 PR。
  - **絕對期限**：F-1 最晚要在 F-2 或 F-3 開分支之前合併。
  - W 字面還沒定稿時，碰到觸發檔案的 PR 不得搶先合併，要等 F-1。
  - **實作前**：frontend-engineer 確認 `LimitsCheckList.tsx` 裡 cap 4 能不能用編號或 id 辨識。辨識不出來，就照 5.1 的 fail-closed 做法處理。
  - 決策卡整卡快照（RC-874）要隨 F-1 進來，在改動之前產生基準；沒有風控核可，不得 `-u`。
  - F-1 不夾帶其他語意，numstat 要能逐檔對帳。
- **F-2**：V-3～V-5、`empty` 狀態、閘門改成直接訊號、窮舉 switch、RC-873 鎖、RC-882 第 3 點的契約鎖、golden fixture。F-2 進來時要重跑 F-T7。
- **F-3（就是 PR-γ／H1）**：`gap` 狀態和 5.1 表中 `gap` 欄的全部內容、(g) 的測試、F-T9。
- F-2 最晚要和 F-3 一起進來。
- **後端（登記後）**：
  - B-1：特性測試和判定模組；
  - B-2：`/api/advice`、`/api/signals` 的套用和引擎前置條件（2.4 第 3 點），含 2.9 第 2 點；
  - B-3：警示；
  - B-4：H_f 和 G-4；
  - **B-5**：已持有但沒估到值時回 None（2.9 第 3 點），不受 CEO 第 8 節的選擇影響；
  - F-4：前端改讀後端判定，條件見 2.10，測試見 6.3。

**5.4 預期會改的檔**（實作前由 frontend-engineer 用 grep 確認）：
- `app/lib/` 底下：`dailyBarsUsability.ts`、`keyLevels.ts`、`entryObservation.ts`、`entryObservationWording.ts`、`oneLinerWording.ts`、`decisionCardWording.ts`、`operationSummary.ts`、`adviceWording.ts`
- `app/position/[symbol]/` 底下：`page.tsx`、`DecisionCard.tsx`、`OperationSummaryPanel.tsx`、`AdviceCardView.tsx`、`KeyLevelsPanel.tsx`、`LimitsCheckList.tsx`、`PageFooterDisclosures.tsx`
- 以及對應的測試
- `adviceWording.ts` 只能新增 W 常數，以及提供給呼叫端的選擇函式；`HELD_ACTION_LABELS` 和既有的已核可字面不改。

**5.5 必須零差異**：
- `app/lib/api.ts`、`queries.ts`、`types.ts`、`ruleDirection.ts`、`indicatorBands.ts`
- `apps/stock-desk/shared/`、`apps/stock-desk/backend/`、任何 `.py`
- `__snapshots__/`：沒有風控核可，不得 `-u`

**5.6 W 編號表**（連號；gap 版和 a、b、c 變體都是同一個編號的變體）

| W | 呈現面 | 出處 | 起草時點 |
|---|---|---|---|
| W-1 | 技術分析區 gap 說明 | 5.1 | F-3 |
| W-2 | 關鍵價位 gap 說明 | 5.1 | F-3 |
| W-3 | 進場觀察面板 gap 版 | 5.1 | F-3 |
| W-4 | 持有卡非防禦型的標題替代句（決策卡、操作摘要） | 5.1 T2 | F-1 |
| W-5 | 數量區間不顯示時的說明，不得借用「未提供股數」或 Q-a、Q-b | 5.1 | F-1 |
| W-6 | 操作摘要在不可用狀態下的附加說明，**持有防禦型、持有非防禦型、候選卡三種分支都出現**，也涵蓋 `<details>` 內的反面論點和失效條件。三種分支要用不同句子的話，編成 W-6a、W-6b、W-6c，每個分支都要有 | 5.1 | F-1 |
| W-7 | 建議卡 summary 命中數的替代句 | 5.1 | F-1 |
| W-8 | 建議卡 details 評估那一行的替代句 | 5.1 | F-1 |
| W-9 | **未採用（S1，第四次修訂）**。原為：後端跳過原因，連同 `AdviceCardView.tsx:263` 的標題。標題送審改由 2.10 第 4 點掛在 W-17 | 第三次修訂 2.4 第 5 點（已刪） | — |
| W-10 | 候選卡組成句的替代句（T3） | 5.1 | F-1 |
| W-11 | 標題被換掉時，決策卡第二行的版本 | 5.1 | F-1 |
| W-12 | 「命中規則（N 條）」和「目前沒有規則命中。」的替代句（W-7 系列） | 5.1 | F-1 |
| W-13 | 建議卡本體最上方的說明行 | 5.1 | F-1 |
| W-14 | cap 4 在「無法評估」狀態旁邊的說明句，不是掛在「通過」旁邊的附註；辨識不出 cap 4 時，掛在整份清單上 | 5.1 | F-1 |
| W-15 | 候選卡頁尾覆蓋度句的替代句 | 5.1 | F-1 |
| W-16 | 整卡因判定回 `insufficient_data`、`advice=None` 時的 `reason`（S1，2.4 第 1、2 點），顯示在 2.10 第 2 點列的所有位置的主視圖。三個變體都不得讓人讀成「沒有資料」，不得沿用「資料不足，無法計算。」。W-16a 壞值，用在 `unusable`：說明歷史日線有誤；說明這張卡的上限檢查和比重提醒這次同樣沒有評估；不暗示短期內恢復、不承諾自動修正。W-16b 疑似跳空，用在 `gap`（任何 k）：寫成「疑似」、不叫「資料錯誤」；說明上限檢查和比重提醒這次同樣沒有評估；不暗示短期內恢復（不用「暫時」「稍後再試」）；說明會持續到那一天移出計算範圍；預估日期只能用後端算出的值，並標明是預估；k = 0 時要讓人知道是最新一天。W-16c：不認得的原因代號時的退回句。不用在 `empty` | 2.4、2.10 | B 系列 |
| W-17 | 跳過原因 `valuation_bar_mismatch` | 2.9 第 2 點 | B 系列 |
| W-18 | **未採用（S1，第四次修訂）**。原為：防禦型有命中、但彙總結果不是防禦方向而輸出 `insufficient_data` 時的說明 | 第三次修訂 2.4 第 4 點 (iii)（已刪） | — |

- F-1 要用的 W-4～W-8、W-10～W-15 優先起草；W-1～W-3 隨 F-3；W-16（含 a、b、c）、W-17 屬於登記後的 B 系列，現在不起草（RC-918 第 2 點）；W-9、W-18 未採用，保留編號不重用。

**5.7 登記後前端保留**：後端修好之後，前端的 T2、T3 和 5.1 各格處置照樣保留（RC-865 第 1 點、RC-900 第 9 點）；要拿掉，必須另外送風控（K-16）。

### 6. 測試

**6.1 後端（全部放在登記後的後端 PR）**

dev-lead 列的 13 項：

| # | 內容 | PR | 備註 |
|---|---|---|---|
| 1～3、5、6 | ok ⇔ 有日線、FRESH 加空陣列、無來源／被拒絕／區間外、PriceBar 的 finite 和 volume 驗證、快取 NaN 列 | B-1（先寫特性測試） | 只釘住現況 |
| 4 | 最新收盤價為 0 時的不對稱 | B-1 先釘住現況，B-2 改成新的預期 | 新預期：`/api/bars` 是 ok 加 `unusable`；`/api/advice` 是 `insufficient_data`、`advice=None`，**而且 `reason` 帶原因代號 `daily_bars_unusable`**（2.4 第 1、2 點）；兩者的回應層級 `bars_verdict` 都帶 `status` = `unusable` 和 `version` = `BARS_VERDICT_VERSION`（2.3） |
| 7、11、13 | 完整度的定義、候選卡最高 11/12、「沒命中就是續抱」的來源 | B-1 釘住；B-2 改寫第 13 項在判定不是 usable 時的預期 | — |
| 8 | context 出現 NaN／Inf | B-2 | — |
| 9、10 | 持有卡由 reduce 翻成 hold；壞值位置 × 欄位的參數化，含 RC-883 第 3 點的兩項 | B-2 | S1：判定不是 usable 時，一律整卡 `insufficient_data`、`advice=None`、`reason` 帶原因代號（2.4 第 1 點），不再出現 `hold` |
| 12 | `/api/bars` 和 `/api/advice` 的判定一致 | B-2 的目標測試（現在會紅） | — |

**S1 處置與引擎前置條件測試（B-2，required；取代第三次修訂的 RC-905／RC-911 組合測試）**：
- `/api/advice`：
  - 判定狀態：`unusable`（壞值分別在最新一根、視窗中段、最舊一根）；`gap`（可疑的那一對分別在 k = 0、視窗中段、視窗最舊處）。
  - 命中 fixture：三組資料，在乾淨資料下分別會得到 `reduce`（防禦型命中）、0 條命中的 `hold`、`add`。
  - 斷言：每一種組合都是 `insufficient_data`、`advice=None`；`reason` 的原因代號是 `daily_bars_unusable`（`unusable`）或 `corporate_action_suspected`（`gap`），不是 None；回應不含規則命中、上限清單、`quantity_range`；**回應層級 `bars_verdict.status` 等於該判定狀態，`bars_verdict.version` 等於 `BARS_VERDICT_VERSION`**（RC-944 第 2 點）。
  - 最新收盤價是 0（判定和 `advice.py:207` 守門同時成立）：`reason` 的代號是 `daily_bars_unusable`。
  - `empty`：照現行沒有日線的路徑（特性測試釘住）；回應層級 `bars_verdict.status` 是 `empty`，而且帶 `version`。
  - **繞過短路**（RC-940）：用測試替身讓不是 usable 的判定進到 `build_advice`。斷言回應不是帶 advice 的 200，而是 `insufficient_data`、`advice=None`，原因代號依該次判定，不是 None。
- `build_advice`：
  - 傳入 `unusable` 或 `gap` 判定：拋出 `BarsVerdictNotUsable`，沒有回傳值。
  - 傳入 `usable` 判定：和現況逐欄相同（回歸鎖）。
  - 傳入豁免哨兵：和現況逐欄相同。
- **哨兵不可構造**（RC-940 suggested，本版採納）：用請求參數（例如 query 字串 `"exempt"`、哨兵的 `repr` 字串）和 JSON 反序列化（含 `DailyBarsVerdict` 的 model 驗證）都得不到會被引擎判為豁免的物件；另外新建一個哨兵類別的實例，也不會被判為豁免。

**2.9 的測試（B-2、B-5）**：
1. 歷史日線有壞值、最新一根正常、兩次讀取一致：S1 下整卡 `insufficient_data`、`advice=None`、`reason` 帶 `daily_bars_unusable`；不出現 `concentration_watch` 和上限清單（鎖住 CEO 已知的代價）。
2. 最新一根 low = 0：整卡 `insufficient_data`，`reason` 帶 `daily_bars_unusable`。
3. `gap` 而且 k = 0：整卡 `insufficient_data`，`reason` 帶 `corporate_action_suspected`。
4. 估值價格的交易日和本卡最新一根不同：比重是 None，`concentration_watch` 記為 skipped（`valuation_bar_mismatch`）。
5. 交易日相同但 close 不同（例如差十倍）：同第 4 項。
6. 兩者完全相同：和現況逐欄相同（回歸鎖）。
7. 已持有，全部持倉都沒估到值：`position_market_value_twd` 是 None，`concentration_watch` 記為 skipped，讀這個值的上限走 not_evaluable，`SYMBOL_UNVALUED_NOTE` 存在。
8. 已持有，部分持倉沒估到值：同第 7 項。
9. 沒有持有：比重照舊是 0，不得變成 None（RC-915 第 3 點）。
10. B-5 開工前列出的每個消費端，各有一則 None 路徑測試。
11. **同一個值的不同表示**：close 為 `"100"` 和 `"100.0"`，或 `Decimal("100")` 和 float `100.0`，判為一致（RC-914 第 2 點）。
12. **型別不合**：例如一邊是 None、非數字字串，或無法轉換的物件，判為不一致；轉換時拋出例外也判為不一致（RC-914 第 2 點）。
13. `as_of` 帶時區、轉換後是同一個交易日：判為一致。
- 回歸鎖依 2.6 的三個條件建立 fixture。

**其他後端測試**：
- golden fixture 契約測試；G-1 常數交叉相等；
- OHLC 函式公開化前後結果相同；`apply_bars_verdict` 不改動輸入物件；
- H_f 性質測試（B-4）；
- `evaluation` 帶 `bars_verdict_version`（判定為 usable、有 advice 時）；
- 回應層級 `bars_verdict` 在 `/api/bars`、`/api/signals`、`/api/advice` 都帶 `status` 和 `version`；
- 如果 B 系列實作了預估解除日：值由 `OBSERVATION_LOOKBACK_DAYS` 和最近一筆可疑對推算，測試釘住計算方式，而且不得出現字面值 540；
- K-11 的 AST 測試：含豁免哨兵的允許清單、允許清單不在 `app/api/` 和 `app/alerts/` 底下、包住 `build_advice(` 的 `try` 沒有寬泛的 `except`。
- 不在登記前加後端特性測試：會加重 Q-2 的歸類負擔，也不符合 [CEO] 的意圖。

**6.2 前端過渡 PR（vitest）**：
- **F-T1（RC-873）**：把九個禁用詞套用到 `dailyBarsUsability.ts` 所有匯出的字串常數，只掃常數值。
- **F-T2（RC-882 第 3 點）**：`computeKeyLevels` 回 null ⇔ 判定 ∈ {`empty`、`unusable`、`gap`}。
- **F-T3**：V 規則逐條正反例，含 volume 缺值和空字串（預期 `unusable`），以及 O = H = L = C 判 `usable`。
- **F-T4**：G 規則的 11% 邊界、非 TW、判定順序。
- **F-T5**：閘門簽名只有一個參數、允許清單；`gap`、`empty`、`unusable`、null、undefined、未知值都關閉；(g) 的 gap 案例；「ok 加 []」。
- **F-T6**：golden fixture 和 `BARS_VERDICT_VERSION`。
- **F-T7**：5.1 矩陣逐格測試。
  - fixture：持有 `hold`／medium／12/12/0/1.0、候選 `add`／12/11/1、持有 `reduce`、被降級的 `hold`、`take_profit`、`stop_loss`、持有 `add`、只有 `concentration_watch` 命中的 `hold`（斷言標題被換掉）。
  - 每格都斷言 5.1 最後一列的五個元素仍然存在；三種分支的操作摘要都有 W-6。
  - cap 4 列的狀態不是「通過」；cap 4 辨識不出來時，整份清單掛 W-14。
  - `usable` 時逐字和現況相同。F-2 進來時要重跑。
- **F-T8（RC-874）**：決策卡整卡快照。
- **F-T9（RC-903 第 4 點）**：`gap` 時關鍵價位和進場觀察只出現 W-2、W-3，不出現 RC-860 舊全文（所指與擴充見補 5.8「F-T9 補充」；2026-12-11 依 RC-1494、RC-1499、RC-1518 修訂）。
- **F-T10（RC-908 第 2 點）**：`ruleDirection` 和 `operationSummary.ts:189` 的 `DEFENSIVE_ACTIONS` 在五種動作上的結果相同。
- **e2e**：qa-e2e 在 375 和 1280 兩種寬度，涵蓋 5.1 每一欄。

**6.3 F-4（登記後前端改讀後端判定，vitest）**：
- **F-T11（RC-941）**：`advice=None` 的卡，用 `daily_bars_unusable` 和 `corporate_action_suspected` 兩組 fixture；`StaleDataAlert` 另做會出現和不會出現兩種條件。
  - 斷言 2.10 第 3 點的 (a) `OPERATION_REFERENCE_DISCLAIMER` 在主視圖、(b) 資料時間戳徽章、(c) `StaleDataAlert`（出現條件和現行相同）都存在；
  - 斷言整張卡渲染出的文字裡，沒有任何放心型字樣，至少包括「通過」「未超過上限」「沒有命中」「命中 0 條」「目前沒有規則命中」；
  - 不斷言 `UnvalidatedNotice`、`SettingsFallbackNoticeLine` 存在。
  - 字樣清單只能增加；要刪減或放寬，比照 K-16 附風控核可。
- **F-T12（RC-942）**：對 2.10 第 2 點清單上的每個位置（至少決策卡 `InsufficientPanel`、操作摘要、建議卡 summary、建議卡 details）：
  - 兩個原因代號分別顯示 W-16a、W-16b；
  - W-16 在主視圖：不在任何 `<details>` 的子樹裡，或者主視圖另有一份；
  - 沒有出現「資料不足，無法計算。」；
  - 不認得的原因代號顯示 W-16c，不出現 `empty` 路徑的句子。
- F-T11、F-T12 和 F-T7、F-T9 一樣受 K-16 保護。

### 7. 不在本 ADR 範圍

- **排程台**：要套用本判準，必須另立 ADR 申請 ADR-0040、N172-C3、C-B11 的豁免。排程台如果呼叫 `build_advice`，依 2.4 第 3 點傳入豁免哨兵，並在本節書面列出豁免依據；這個呼叫點要列進 K-11 的允許清單，PR 說明要附風控核可紀錄。
- **回測、事件研究**：處置方式照 [Q] δ-5 的方向，另以補充定案；如果它們呼叫 `build_advice`，處理方式同上。
- **含息路徑**：交給 ADR-ε。
- **全書估值的品質**：分母的錯價問題（2.9 第 4 點），交 ADR-0016 或 portfolio 另案。

### 8. CEO 決定（已決定）

- **決定**：Options B 採用 S1「整張卡只說資料不足」。
- **日期**：2026-11-30（題目於 2026-11-26 擬定）。
- **題目出處**：[RC91x] 的 RC-917，coordinator 照原文以 AskUserQuestion 送出（一題、三選項，含「先不決定」）。題目全文不在本 ADR 重複。
- **決策紀錄**：`work/dispatch/2026-11-30-CEO決策-日線錯價處理採整張卡只說資料不足.md`（[CEO-S1]）。效力範圍和 CEO 已知的代價，以該檔為準。
- **本 ADR 落實的位置**：Options B、2.4、2.8、2.10、附錄 A，以及變更紀錄的第四次修訂；W-16 的字面要求和持續時間的揭露見第五次修訂。
- RC-917 的送出條件（2.9 (a-2) 或 2.4 第 2 點被拿掉時，選項二要退回風控重寫）只管送題前的選項二。題目已作答、選項二未採用，這個條件不再適用。附帶說明：2.9 (a-2) 照舊保留；第三次修訂的 2.4 第 2 點已併入新的 2.4 第 2 點。
- 本決策不再追問（比照 RC-726）。
- **已告知（2026-11-30）**：依風控 RC-943（required，告知、不追問），coordinator 於 2026-11-30 照原文告知 CEO 以下幾件事：
  - S1 也適用於單日漲跌幅超過 11%、被判為疑似除權息或分割的台股；
  - 整卡只說資料不足的狀態，從那一天起持續約一年半（`/api/advice` 視窗 540 個日曆天，出處見 Consequences），這段期間上限檢查清單和比重提醒也不出現；
  - 另一個做法在這段期間會多保留哪些；
  - 維持原決定不必回覆，想改可以提出。
  - 紀錄見 [CEO-S1]「已告知」段，告知文字出處是 [RC94x] 的 RC-943。這次告知不改變上面的決定，也不算追問。

## Consequences（後果）

**好處**
- 前後端對「日線可不可用」只有一套規範。
- 「壞資料卻顯示續抱參考、命中 0 條、完整度 100%」這條路徑，前端在登記前就能關掉，包括命中規則標題、cap 4、候選卡組成句和頁尾覆蓋度句這些換了位置的同類內容；後端在登記後根除。
- 判定不是 usable 時，`/api/advice` 不輸出任何結論（`advice=None`，帶原因代號和 W-16），引擎也拒絕在不可用判定下評估。不可能輸出續抱或加碼，也不可能輸出任何從可疑日線推出的結論。
- 入場閘門不再依賴另一支函式的實作細節。

**代價與壞處**
- **過渡期偽陽性（交 PM）**：遇到分割或大額除息，關鍵價位、停損參考和指標可能連續約 540 個日曆天被收起。W-1、W-2 要讓使用者知道原因。
- **S1：上限清單、違規句和集中度提醒一起消失**（CEO 已知的代價）：判定不是 usable 時，這張卡上不會出現風險上限檢查清單、`LimitNoticeBlock` 的違規句和持股比重偏高的提醒，即使持股比重真的超過上限也一樣。W-16 要說明它們這次同樣沒有評估（2.4 第 2 點）。
- **S1：疑似跳空的影響時間變長**：
  - S2 只在可疑的那一對落在某欄位的讀取範圍內（k ≤ W_f − 2）時，拒算該欄位；S1 下只要可疑的那一對還在 `/api/advice` 載入的視窗裡，整張卡都只說資料不足。
  - 持續時間等於視窗長度，**目前 540 個日曆天（約一年半）**。出處：`/api/advice` 不帶 `lookback_days`，用 `app/api/advice.py:187` 的 `end - timedelta(days=DEFAULT_LOOKBACK_DAYS)` 載入；`DEFAULT_LOOKBACK_DAYS` 經 `app/api/signals.py:45` 等於 `app/signals/window.py:22` 的 `OBSERVATION_LOOKBACK_DAYS = 540`（日曆天，ADR-0020）。這段期間，上限清單和比重提醒都不會出現。
  - B-4 之前，任何超過 11% 的除權、分割都會這樣；B-4 之後，事件來源沒有收錄的公司行動仍會這樣。B-4 的 G-4 改用已知除權息事件的參考價，可以減少這種情形。
  - **`unusable` 在資料修正前也持續整個視窗**，差別是壞值可以靠修資料解除。
  - 可否接受、G-4 要不要提前，由 PM 評估（未決事項）。CEO 已於 2026-11-30 被告知（第 8 節）。
- **`gap` 時整卡回資料不足**（RC-916，S1 下擴及任何 k）：對新上市前幾天和沒有漲跌幅限制的商品來說，那一天可能是真的大跌，卡片偏偏在這時只說資料不足。不過只要判定是 `gap`，兩條回撤規則本來就會被跳過，這個代價不是 S1 才新增的。W-16b 和 W-1 要說明原因。
- **登記後 T2 的防禦標籤不會出現**：F-4 之後，後端判定不可用時回 `advice=None`，前端沒有可保留的防禦標籤。登記前過渡期會保留並加註的減碼、停損類標籤，登記後在這種情形下不會出現。T2 只剩前端判定比後端嚴時才會觸發。
- **引擎前置條件**：呼叫端沒先檢查判定就呼叫 `build_advice`，該次請求得不到結論：`/api/advice` 回整卡處置並記 error 日誌，其他呼叫端呈現各自的「不評估」狀態或失敗，不會降級輸出（2.4 第 3 點）。這是刻意的 fail-closed，由逐呼叫端的測試擋。
- **O3 和 V-4、V-5 會讓更多批次被判為不可用**。頻率查證暫緩，由 PM 追蹤；要放寬只能走 `bars-verdict-v2`，送風控。
- **T2**：留下的防禦標籤也可能來自壞值，靠 W-6 加註緩解；數量區間一律不顯示。
- **2.9 (a-2)**：就算判定是 usable，兩次讀取不一致時也會跳過比重規則和依比重計算的上限。頻率要在 B-2 合併前查證。
- **2.9 第 3 點**：已持有、只要有一筆持倉沒估到值，本標的的集中度提醒和依比重計算的上限就不評估。比起顯示假的 0%，這樣比較保守；代價是少一項檢查。
- **規則條件採 (b)**：日後如果只跳過中性規則，也會多判 unavailable。
- **殘留風險**：
  - 其他持倉的 close 是正數但錯誤時，仍會經由分母汙染比重；
  - 快取跳過 NaN 列造成 g = 2、門檻放寬，殘留的漏判照 [Q] δ-4 揭露；
  - **豁免呼叫端**（RC-940）：排程台、回測、事件研究維持現行行為，所以在它們各自的 ADR 定案前，仍可能從壞日線算出放心型結論。這些呼叫端的輸出如果會到使用者畫面，由 PM 列管。

**約束（逐條可檢查，交給 qa-reviewer）**
- K-1：前端只有 `dailyBarsUsability.ts` 一份 V 和 G 的判定。
- K-2：登記前任何 PR 的 diff 都不得含 `apps/stock-desk/backend/`、`apps/stock-desk/shared/` 或 `.py`。
- K-3：`isBarsGateOpen` 只收判定一個參數，而且是允許清單寫法。
- K-4：`computeKeyLevels` 的 null 條件 = {`empty`、`unusable`、`gap`}，由 F-T2 鎖住。
- K-5：import 圖測試沿用 `tests/import_graph.py` 的 `reachable_app_modules`／`offenders`，明列 `app.data.quality`、`app.signals`、`app.advice.context`、`app.advice.engine`、`app.barverdict` 都不得被 digest 範圍連到；`app.barverdict` 也不得 import `app.dirdef`、`app.sectors`、`app.data.session_calendar`。
- K-6：`compute_signals` 零差異；`interface.py`、`freshness.py`、`banned_phrases.py` 零差異。
  - **不修改 `app/advice/banned_phrases.py`**：`app/forecast/definitions.py:63` import 它的 `BANNED_PHRASES`，改了會同時改變 forecast 的登記掃描和渲染前掃描，不只影響 advice（[QA]）。真要改，另走 ADR-0030 的流程。
  - 本 ADR 所有後端 PR 的 diff，不得含 `app/forecast/`、`app/outlook/`（含 `app/outlook/rules/h3.yaml`、`h5.yaml`）、`app/dirdef/` 底下的任何檔案。qa-reviewer 用 staged diff 逐檔核對。
- K-7：G-1 的常數交叉釘住；比較是十進位精確運算，用嚴格大於。
- K-8：`/api/bars` 維持 ok ⇔ 至少一根；`bars_verdict` 只是附加欄位。
- K-9：跳過原因用原因代號，不併入「缺少輸入欄位」，不得記為 quiet。S1 下適用於 `/api/signals` 的各指標、經 `apply_bars_verdict` 的呼叫端，以及建議卡的 `valuation_bar_mismatch`。
- K-10：5.5 列的檔案零差異；快照沒有風控核可不得 `-u`。
- K-11：`build_advice` 的 `bars_verdict` 是 keyword-only 必填參數，沒有預設值；收到不是 `usable` 的判定時拋出 `BarsVerdictNotUsable`，不回傳 advice。
  - AST 測試斷言 `backend/app` 裡：
    - 沒有呼叫端傳字面值 `"usable"`；
    - `app/barverdict/` 以外沒有自行構造 `usable` 判定；
    - 豁免哨兵只出現在允許清單列出的呼叫點，允許清單的每一項都對應第 7 節的書面豁免依據；允許清單沒有任何一項位於 `app/api/` 或 `app/alerts/` 底下；
    - 同一函式內包住 `build_advice(` 呼叫的 `try`，沒有 bare `except`、`except Exception`、`except BaseException`，也沒有 `BarsVerdictNotUsable` 父類別的 handler。
  - 捕捉之後的行為由逐呼叫端測試核對（2.4 第 3 點）：只呈現該呼叫端自己的「不評估」狀態，不得改輸出其他結論、先前快取的 advice 或空殼物件。
  - **任何 PR 只要新增或修改哨兵的允許清單，PR 說明就要附風控核可紀錄，沒附就退件**（RC-940；qa 審查清單逐項核對，比照 K-16）。
- K-12：前端讀 `DailyBarsUsability.status` 的地方都是窮舉 switch，有 `never` 檢查，default 分支比照 `unusable`。
- K-13：判定不是 usable、卡片有 advice 物件時，5.1 最後一列的五個元素都存在（F-T7 斷言）。後端依 S1 回 `advice=None` 的卡，改依 K-18（2.10 第 3 點）。
- K-14：本 ADR 的所有 PR 中，`portfolio/valuation.py`、`portfolio/summary.py` 零差異；(a-2) 照 2.9 第 2 點的表示方式比較，型別不合、None、例外都判不一致。
- K-15：已持有、而且至少一筆持倉沒估到值時，`position_market_value_twd` 是 None，不得是 0.0；未持有時照舊是 0。
- K-16：登記後，凡是 PR 會移除或放寬 5.1 的前端處置（T2、T3 和各格），或刪除、弱化 F-T7、F-T9、F-T11、F-T12，以及 K-13、K-18 對應的測試（含 F-T11 放心型字樣清單的刪減），PR 說明都要附風控核可紀錄；沒附就退件（qa 審查清單逐項核對，鎖住 5.7）。
- K-17：`/api/advice` 判定為 `unusable` 或 `gap`（任何 k）時，回應是 `insufficient_data`、`advice=None`，`reason` 的原因代號是 `daily_bars_unusable` 或 `corporate_action_suspected`，不是 None；不論判定狀態，回應層級 `bars_verdict` 都帶 `status`（等於該判定狀態）和 `version`（等於 `BARS_VERDICT_VERSION`）（6.1 的 S1 處置測試）。
- K-18：後端依 S1 回 `advice=None`，而且原因代號是 `daily_bars_unusable` 或 `corporate_action_suspected` 時：
  - 2.10 第 2 點清單上的每個位置，都在主視圖顯示對應的 W-16a／W-16b，不出現「資料不足，無法計算。」；不認得的代號顯示 W-16c（F-T12）；
  - 卡上有 2.10 第 3 點的 (a)～(c)，而且沒有「通過」「未超過上限」「沒有命中」之類的字樣（F-T11）。

## 與既有 ADR 的關係

- **ADR-0030 補充六附記四**：不衝突。前端過渡 PR 屬於類 A；後端的 B 系列在登記之後才做。新模組和本 ADR 會改的後端模組都不在 digest 的兩層內（Context 7(c)）。
- **ADR-0030 的 `rules_version`（已確認，qa-reviewer，2026-11-26，[QA]）**：ADR-0030 第 143、151、212 行，以及 forecast 程式碼裡的每一處 `rules_version`，指的都是 outlook 規則檔（`app/outlook/rules/h3.yaml`、`h5.yaml`）的版本，和 advice 的 `default.yaml` 無關。**預測紀錄帳的 `rules_version` 和 advice 的 `rules_version` 是兩個獨立的命名空間，互不引用。**所以本 ADR 不需要在預測紀錄帳另外記錄判定版本，不升 advice 的 `rules_version` 也不會讓紀錄帳失去可比性。
- **邊界宣告**（[QA]）：本 ADR 不觸及 `app/forecast`、`app/outlook`、`app/dirdef`、`app/outlook/rules/h3.yaml`、`h5.yaml`，所以不改 `rules_sha256`、`code_digest`，也不觸發 ADR-0030 D-5 的 `gate_closed`。不修改 `app/advice/banned_phrases.py`，理由見 K-6。
- **ADR-0004（accepted）**：不升 `rules_version`，理由見 2.6。
- **ADR-0010 D-1（accepted）**：cache-only valuator 不改（K-14）；2.9 的檢查只作用在建議卡組裝那一步。
- **ADR-0016 F7（accepted）**：不衝突，F7 不改。
- **ADR-0020（proposed，觀察窗只有一個來源）**：不衝突，本 ADR 不改 `OBSERVATION_LOOKBACK_DAYS`。S1 下 `gap`、`unusable` 整卡處置會持續多久，取決於這個常數；日後改視窗長度，要同步更新本 ADR 的 Consequences，以及預估解除日的計算（如果有實作）。
- **ADR-0021、ADR-0023**：沿用 skipped 不得當成 quiet、not_evaluable 路徑。
- **ADR-0040（accepted）**：兩者是不同軸。不改 `is_usable`，也不沿用這個名字。
- **ADR-ε**：共用因子定義，各自決定。
- 2.9 第 3 點如果和某則 accepted ADR 定義的 0.0 語意衝突，以該 ADR 為準；B-5 開工前要查證，改寫前先送風控。
- 以上若和 accepted ADR 有衝突，一律以 accepted ADR 為準。目前沒有發現衝突。

## 未決事項

- **CEO**：
  - 本 ADR 轉 accepted。第 8 節已於 2026-11-30 決定採 S1（[CEO-S1]），不再追問。
  - 已向 CEO 告知疑似跳空的持續時間（2026-11-30，RC-943），已完成，不需要回覆（第 8 節）。
- **risk-compliance-officer**：
  - W 編號的逐字審：W-1～W-8、W-10～W-17，F-1 用的優先（W-9、W-18 未採用）。W-16 含 a、b、c，照 2.4 第 2 點的要求審；審 W-17 時一併看 `AdviceCardView.tsx:263` 的標題；
  - 2.10 第 3 點最後一小點（RC-914 第 4 點）的畫面；
  - B-5 的消費端清單和 0.0 語意查證結果；
  - 兩次讀取不一致的頻率結果；
  - 日後任何新增或修改豁免哨兵允許清單的核可（K-11）。
- **dev-lead**：
  - H_f 凍結的數值，以及各欄位實際的 W_f（2.5，S1 下用在 `/api/signals` 和警示）；
  - B-2 開工前列出 `build_advice` 的全部呼叫端並分類（2.4 第 3 點）；
  - B 系列決定要不要實作預估解除日（2.4 第 2 點；選配，實作的話只能從 `OBSERVATION_LOOKBACK_DAYS` 推算）；
  - B-5 開工前列出讀 `position_market_value_twd` 或 `position_weight()` 的消費端清單；
  - 查證有沒有 accepted ADR 定義過 0.0 的語意。
- **frontend-engineer**：
  - F-1 實作前，確認 `LimitsCheckList.tsx` 裡 cap 4 能不能用編號或 id 辨識；
  - F-4 開工前確認兩件事，寫在 F-4 的 PR 說明，不必送風控：`advice=None` 確實走 `no_price`；`no_price` 時 `model.staleDataNotice` 的來源照常運作（2.10 第 3 點）；
  - 在 F-4 的 PR 說明列出所有會呈現 `/api/advice` 狀態的位置，至少四處（2.10 第 2 點，RC-942），F-T12 逐一涵蓋。
- **qa-e2e 或 data-engineer**：兩次讀取（`load_bars` 和 cache-only 估值）實際不一致的頻率，最晚在 B-2 合併前完成；`_cache_refuses` 在 cache_only 層拒收的條件。
- **data-engineer**：
  - 各資料源 OHLC（含 open）不一致的頻率（暫緩，PM 追蹤）；
  - [Q] ε-5 第 1、2、5、6 點。
- **product-manager**：
  - 過渡期偽陽性可否接受；F-1 的絕對期限；追蹤 OHLC 頻率查證；
  - S1 下疑似跳空讓整卡只說資料不足、持續約 540 個日曆天（約一年半），這個代價可否接受；
  - B-4 的 G-4 要不要提前。**風控立場（RC-943 第 5 點）**：最好和 B-2 一起進來，或比 B-2 早，這樣能減少因為真實除權息而整卡空白、上限檢查跟著消失約一年半的情形。最後由 PM 決定；
  - 列管豁免呼叫端（排程台、回測、事件研究）的輸出會不會到使用者畫面（RC-940，Consequences「殘留風險」）。
- **tech-architect**：排程台套用判準的 ADR；回測和事件研究的補充。

## 變更紀錄

- 2026-11-26 第一次修訂：依 RC-900～RC-908、[DL2]。
  - 2.4 第 4 點的引擎閘門改用 RC-905 第 1 點的替代規則；
  - 新增 H_f 邊界；
  - `evaluation` 增加 `bars_verdict_version`；
  - 5.1 擴大；W 編號整理；
  - 第 8 節改用 RC-906。
- 2026-11-26 第二次修訂：依 [DL3]。
  - S2 前提 (b) 改成已查證；
  - 2.4 第 2 點加入 `gap` 且 k = 0 的情形；
  - 新增 2.9；
  - 回歸鎖改成附條件；
  - 新增 K-14、K-15、W-17。
- 2026-11-26 第三次修訂：依 RC-910～RC-918。
  - 2.4 第 4 點 (i) 改成照現行規則彙總、彙總結果是防禦方向才輸出（RC-911），新增 (vii) 原則和 W-18；
  - (iv) 確認；
  - 新增 2.10 F-4 條件；
  - W-6 涵蓋三種分支；
  - cap 4 的辨識和 fail-closed；
  - 2.9 (a-2) 的表示方式和 fail-closed，以及頻率前提；
  - 2.9 第 3 點的 RC-915 條件；
  - W-16 擴及 S1、S2；
  - 新增 K-16；
  - ADR-0030 的推定列入未決事項；
  - 第 8 節換成 RC-917。
- 2026-11-30 第四次修訂：依 [CEO-S1]、[QA]。
  - Options B 標明採用 S1、S2 未採用；新增 Options I；
  - 2.4 改寫成 S1 的處置；原第 2 點併入新的第 2 點，不再獨立；
  - RC-911 的引擎閘門 (i)～(vii) 改成拒絕評估的前置條件；`bars_verdict` 必填參數保留；新增豁免哨兵；
  - S2 的條文和前提移出正文，附錄 A 只留摘要；
  - 2.2、2.3、2.5 第 4 點、2.8、2.9、2.10、第 3 節規則列、第 7 節配合調整；
  - W-9、W-18 標未採用；W-16 改成 S1 適用；
  - 6.1 的 RC-905／RC-911 組合測試換成 S1 處置與引擎前置條件測試；2.9 測試第 1 項改寫；
  - K-6 補 `banned_phrases.py` 的理由和 diff 範圍；K-9、K-11、K-13 改寫；新增 K-17；
  - ADR-0030 `rules_version` 的推定改成已確認，補上邊界宣告；
  - 第 8 節改成已決定。
- 2026-11-30 第五次修訂：依 RC-940～RC-945（[RC94x]）。
  - 2.4 第 3 點：捕捉 `BarsVerdictNotUsable` 之後不得降級輸出、禁止寬泛的 `except`；`/api/advice` 捕捉後回整卡處置並記 error 日誌；哨兵不得用在個股頁和警示的路徑、允許清單異動要附風控核可、哨兵不可由外部輸入構造；
  - 2.3、2.6：回應層級的 `bars_verdict` 帶 `status`、`version`；
  - 2.4 第 2 點、5.6：W-16a、W-16b 都要說明上限檢查和比重提醒同樣沒有評估；W-16b 用「疑似」、不暗示短期內恢復、說明會持續到移出計算範圍、預估日期只能由後端計算；W-16a 不暗示恢復；新增 W-16c；
  - 2.10 第 2 點：W-16 涵蓋所有呈現位置、放主視圖；第 3 點：`advice=None` 的底線 (a)～(c) 直接寫明；
  - 第 3 節補 (b) 防線觸發時的畫面；`DecisionCard.tsx` 的行號引用改成符號名稱；5.3 B-2 改稱引擎前置條件；
  - 6.1 補斷言和測試；新增 6.3（F-T11、F-T12）；K-11、K-13、K-16、K-17 改寫；新增 K-18；
  - Consequences：寫明 540 個日曆天和出處、`unusable` 同樣持續整個視窗、新增豁免呼叫端殘留風險；
  - 與既有 ADR 的關係新增 ADR-0020；第 8 節補「已告知」；標頭、未決事項更新。
- 引擎行為的變動記在本節，`rules_version` 不升。第四次修訂的引擎前置條件只在判定不是 usable 時改變行為；判定為 usable 時和現況逐欄相同（6.1 回歸鎖）。第五次修訂不改變判定為 usable 時的任何行為。

## 附錄 A：未採用方案 S2（摘要）

- **狀態**：未採用（CEO 決策，2026-11-30，[CEO-S1]）。
- **處理方式**：S2 的 2.4 第 1～5 點和轉 accepted 前提 (a)～(d) 從正文刪除，不逐字搬到本附錄。全文保存在 `work/reviews/2026-11-26-ADR-δ草案第三次修訂-tech-architect.md` 合併稿的 2.4。
- **理由**：
  1. ADR 正文是實作約束。未採用的條文留在正文，或逐字放進附錄，都可能被誤讀成要實作的規定，例如有人照「S2 第 4 點」去實作彙總閘門。
  2. 決策經過已經由 Options B 的比較表和第 8 節記下，全文在 `work/` 可以追溯。
- **摘要**（供日後回顧）：
  - 判定不可用時逐欄位拒算，只保留不靠歷史日線的 `concentration_watch`，以及依部位計算的 cap 1～3；
  - 引擎依 RC-905 第 1 點、RC-911 照現行規則彙總，彙總方向是 defensive 才輸出防禦動作，信心上限 low，其他情形一律 `insufficient_data`；
  - 最新一根涉入判定時整卡回資料不足；
  - 前提：(a) 引擎替代規則寫入；(b) 比重的估值價格來源已查證（[DL3]）；(c) F-4 決定上限違規句是否留在主視圖；(d) 跳過原因、W-9 和 `AdviceCardView.tsx:263` 的標題送風控。
- **如果日後要改採 S2**：不得直接恢復上述條文。要另立 ADR 取代本 ADR 的 2.4，重新送風控（RC-905 第 1、2、4 點，RC-911，RC-912，RC-914 第 4 點，RC-916 都要重新核對），並送 CEO 決定。

---

## 補充一：建議卡交叉引用句、blocked／降級提示與方向相反說明句（RC-975、RC-976、RC-985）

- 狀態：proposed（隨本 ADR；本 ADR 轉 accepted 時一併生效）
- 日期：2026-11-30
- 決策者：tech-architect 草案；risk-compliance-officer 審查，有否決權；CEO 隨本 ADR 核可
- 來源：
  - [RC97x] `work/reviews/2026-11-30-F-1-risk-gate-RC970至RC977-風控.md` 的 RC-975、RC-976、RC-977「列管」
  - F-1 已合併的實作（`product/stock-desk`）：`app/position/[symbol]/page.tsx`、`app/position/[symbol]/AdviceCardView.tsx`
- 本補充不改正文任何一句。正文和本補充衝突時以本補充為準；本補充沒寫到的，照正文。

### 補 1. Context（背景）

1. **RC-975**：建議卡展開內容的第一行是 `ADVICE_CARD_XREF_TO_SUMMARY`。字面說結論、免責事項、反面論點、失效條件和建議數量區間「已完整列於上方操作摘要」。F-1 依 5.1 實作 `unusable` 欄之後，這句的指涉在下列情形不成立：
   - 持有非防禦型、候選卡：上方摘要沒有結論，也沒有數量區間；
   - 持有防禦型：依 5.1「數量區間：一律不顯示，不論方向」，上方摘要同樣沒有數量區間。
   5.1 沒有這一列，所以 F-1 依 5.3 沒有處理。
2. **RC-976**：建議卡本體有兩塊提示：
   - blocked 提示：紅色 `role="alert"` 區塊，標題「加碼建議被風險上限擋下」，下面逐句列出 `blocked_notices`；
   - 降級提示：琥珀色區塊，逐句列出 `downgrade_notices`。
   F-1 在不可用判定下照常顯示這兩塊。風控暫判保留（偏防禦、位在 W-13 之下的追溯區，和 RC-971 同一套邏輯），但 5.1 沒有明文。決策卡依 RC-970 在持有非防禦型和候選卡隱藏 blocked 句，那是決策卡（結論面）的處置，不延伸到建議卡。
3. 後端依 S1 回 `advice=None` 時，頁面走 `insufficient_data` 分支，不渲染建議卡展開內容，所以這三列不存在。這三列只在卡片有 advice 物件時才有作用：登記前是過渡期；登記後只在前端判定比後端嚴時（5.7）。
4. **RC-985、RC-995**（風控審本補充草案時新增）：`AdviceCardView.tsx` 中 `hasOpposingDirections` 為真時的說明句「本次同時命中方向相反的規則，上方操作摘要的結論只代表權重較高的一方。」有兩個問題：
   - 在持有非防禦型和候選卡的不可用判定下，指涉的結論不存在；
   - 依 dev-lead 2026-11-30 讀 `engine.py` 的查證，即使在 `usable` 下，也只有防禦方向嚴格最重時這句才成立：建設方向較重時，action 一律被改成 `hold`（完整度不足時是 `insufficient_data`），同一張卡的降級提示還會寫「加碼建議改為觀望」；中性方向最重時是 `hold`；防禦和建設同分時，依偏防禦的規則判給防禦方。
   5.1 沒有這一列。

### 補 2. Decision（決策）

**補 2.1 5.1 呈現矩陣新增三列**（「不變」的定義和 5.1 相同：和現在的 head 逐字、逐結構相同。分支名稱：持有防禦型、持有非防禦型、候選卡，判斷方式照 5.2）

| 呈現面 | `usable` | `unusable` | `gap` | `empty`／null |
|---|---|---|---|---|
| 建議卡展開內容第一行的交叉引用句（`page.tsx` 渲染 `ADVICE_CARD_XREF_TO_SUMMARY` 處） | 不變 | 三種分支一律不顯示 `ADVICE_CARD_XREF_TO_SUMMARY`，同一位置改顯示 W-19，不依分支切換。位置（展開內容第一行）、層級（不另外包 `<details>`）、樣式都照現行 | 同左，W-19 gap 版 | 不變 |
| 建議卡本體的 blocked 提示區塊（`AdviceCardView.tsx` 中 `hasBlockedNotices` 的渲染處：`role="alert"`、標題、逐句 `blocked_notices`）和降級提示區塊（同檔 `downgrade_notices` 的渲染處） | 不變 | **不變**：三種分支照常顯示。顯示條件、字面、`role`、樣式都和 `usable` 相同，不得隱藏、移位或弱化，不配 W。DOM 順序在 W-13 之後 | 同左 | 不變 |
| 建議卡「命中規則方向」區塊裡的方向相反說明句（`AdviceCardView.tsx` 中 `hasOpposingDirections` 為真時渲染「本次同時命中方向相反的規則，上方操作摘要的結論只代表權重較高的一方。」之處） | **改為 W-20**（例外，見表後說明） | 同左 | 同左 | 同左 |

- 判定狀態為未知值時（K-12 的 default 分支），各列比照 `unusable` 欄（RC-980）。
- 第二列是**刻意保留**，依據是 RC-976。它和決策卡依 RC-970 隱藏 blocked 句是兩個不同呈現面的不同處置，不算不一致。日後要改成隱藏或弱化，比照 K-16 附風控核可。
- 第二列「不變」的前提（RC-981）：`blocked_notices`、`downgrade_notices` 的字串不含由日線算出的數值，特別是 id 為 `per_trade_loss` 的上限依 ATR 算出的觀察值（RC-948 的清單列、RC-960 的決策卡違規句在 `unusable` 時都已隱藏這類數字）。dev-lead 已於 2026-11-30 查證前提成立：三種字串模板只帶規則條數、規則名稱、上限序號和上限名稱，沒有任何由日線算出的數值；`per_trade_loss` 的 blocked 句是否出現雖然取決於依 ATR 算出的違反判定，但和上限清單依 RC-949 照常顯示的「已違反」一致（RC-994）。日後後端在這兩組字串加入任何由日線算出的數值時，第二列的「不變」失效，要先送風控。
- 這三列適用於卡片有 advice 物件的情形；`advice=None` 時不存在，不算違反 5.1（同 2.10 第 3 點的邏輯）。
- 第三列是本補充唯一改動 `usable` 欄的地方（RC-995）。原句在 `usable` 下也不成立，屬現行缺陷，不是日線判定造成的。所以所有判定狀態、三種分支都改成同一句 W-20：顯示條件 `hasOpposingDirections` 不變；位置、樣式照現行；不依判定狀態、分支或 `direction_weights` 切換；不得以直接拿掉代替。這一列不受 5.1「`usable` 逐字不變」和 F-T7「`usable` 時逐字和現況相同」的限制，但只限這一句。

**補 2.2 W 編號表新增**（接在 W-18 之後；W-9、W-18 照舊不重用）

| W | 呈現面 | 出處 | 起草時點 |
|---|---|---|---|
| W-19 | 建議卡交叉引用句在不可用判定下的替代句，取代 `ADVICE_CARD_XREF_TO_SUMMARY`；三種分支共用一句；有 unusable 版和 gap 版 | 補充一 補 2.1 | F-3 |
| W-20 | 建議卡方向相反說明句的替代句，取代 `AdviceCardView.tsx` 中 `hasOpposingDirections` 的原句；所有判定狀態、三種分支共用一句，不分 unusable 版和 gap 版 | 補充一 補 2.1 第三列 | W-20 小 PR（補 2.3） |

W-19 的行為要求（只定行為，不定字面；creative-lead 起草，風控逐字審）：
1. 三種分支都要成立：
   - 不得說上方操作摘要有結論（持有非防禦型、候選卡沒有），也不得說沒有結論（持有防禦型有）；
   - 不得說數量區間列在上方（三種分支都不顯示）。
2. 保留交叉引用的功能：要引導讀者到上方操作摘要看免責事項。三種分支都有 `OPERATION_REFERENCE_DISCLAIMER`（5.1 最後一列）。frontend-engineer 在 F-3 的 PR 說明確認：`unusable`、`gap` 下三種分支的 `OPERATION_REFERENCE_DISCLAIMER` 都渲染在操作摘要裡，不是只在決策卡或頁尾。不成立時先回報風控，W-19 不得引導讀者到操作摘要看不存在的免責事項。
   （前提已由補充二 補 2.6 更正）
3. 如果提到反面論點和失效條件，不得用「完整」「全部」「所有」這類說法，以免和 W-6 的加註（這些內容可能受影響）衝突。
4. 不得暗示任何結論或操作方向；要通過現行的禁用詞掃描。
5. gap 版用在 `gap`。如果和 unusable 版同字，creative-lead 要明示，由風控確認。
6. W-19 常數新增在 `app/lib/adviceWording.ts`（5.4 允許新增 W 常數）；`ADVICE_CARD_XREF_TO_SUMMARY` 的已核可字面和它的定義檔 `app/lib/sectionTaglines.ts` 都不改。
7. W-19 不必重述原因。如果提到原因：unusable 版不得暗示短期內恢復或承諾自動修正；gap 版要寫成「疑似」，不得稱為資料錯誤（比照 W-16a、W-16b 的原則）。
8. 判定狀態為未知值時用 unusable 版（K-12）。

W-20 的行為要求（只定行為，不定字面；creative-lead 起草，風控逐字審；RC-985、RC-995）：
1. 下列每一種情形都要成立：三種分支；所有判定狀態；引擎的每一種結果，包括防禦方向嚴格最重、建設方向較重而被改成 `hold` 或 `insufficient_data`、中性方向最重、防禦和建設同分。
2. 不得說或暗示上方的結論來自權重較高的一方，或來自任何特定一方；不得說明結論怎麼選出來（例如「較重」「多數」「較強」「權衡」）。
3. 不得說上方操作摘要有結論，也不得說沒有結論。
4. 保留不確定性揭露：要讓讀者知道本次同時命中方向相反的規則，而且上方即使有結論，另一方向的規則仍然命中，不因此消失；可以引導讀者看本區上列的方向分布。
5. 不得和同一張卡的降級提示（例如「……加碼建議改為觀望。」）矛盾；不得指出哪一方權重較高；不得暗示任何結論或操作方向；要通過現行的禁用詞掃描。
6. 不提原因、不分判定狀態，所以沒有 gap 版；W-19 第 5、7、8 點不適用。
7. W-20 常數新增在 `app/lib/adviceWording.ts`；原句是 JSX 裡的字面，由 W-20 取代；同一區塊的其他已核可字面（包括 `has_conflict` 那一句）不改。

**補 2.3 PR 歸屬**（補充 5.3）
- **F-3**：補 2.1 第一列的 `unusable` 欄和 `gap` 欄（W-19 兩個版本）、F-T13 全部、F-T14 的 `gap` 案例，以及 F-T15 的 `gap` 案例。
  - F-2 **不得**實作第一列和第三列；F-3 不得實作第三列，除非依下方 W-20 小 PR 的規定併入。
  - W-19 沒有定稿前，F-3 不得合併（和 W-1～W-3 一起把關）。
- **F-2**：F-T14 的 `usable`、`unusable`、`empty`、null、未知值案例（只加測試，不改產品程式碼）；W-20 小 PR 比 F-2 先合併時，F-2 另加 F-T15 的 `empty`、未知值案例。
  - F-2 已經送審或已經合併時，改隨 F-3，由 coordinator 在 F-3 的任務單註記。
- **W-20 小 PR**（RC-995，名稱由 coordinator 定）：補 2.1 第三列全部（W-20）和 F-T15（W-20 小 PR 合併時已存在的判定狀態；其餘狀態由引入它的 PR 補上，見補 2.4）。只動 `AdviceCardView.tsx` 那一句、`adviceWording.ts` 的 W-20 常數和對應測試。
  - 不綁 F-2、F-3：W-20 定稿後就單獨送審合併；最晚隨 F-3，F-3 先準備好時併入 F-3。
  - PR 說明逐項列出因為這句而改變的既有斷言和快照；這句以外的 `usable` 輸出零差異；快照只能對只差在這句的那幾張 `-u`，附 diff 送風控。
  - PR 說明附上對 `app/` 逐檔 grep「權重較高」「較高的一方」的結果；有其他宣稱時先回報風控，不得一起改。
  - W-20 沒有定稿前不得合併。
- 理由：
  1. 第一列需要新字面。F-2 是判定機制（V-3～V-5、`empty`、閘門、窮舉 switch），夾帶呈現字面會讓 F-2 卡在逐字審，numstat 也不好逐檔對帳。
  2. F-3 本來就要做 5.1 所有列的 `gap` 欄，會動到同一批呈現面。第一列的兩欄一起做，`page.tsx` 只改一次，W-19 也能和 W-1～W-3 一起審。
  3. 第二列不改程式。F-2 為了 K-12 要把 `page.tsx` 讀判定狀態的地方改成窮舉 switch，這正是最可能意外改到 `barsUnusable` 語意的地方，所以鎖定測試要在 F-2 先進來。
  4. 風控要求最晚隨 F-3，三列都符合。
  5. 第三列改在獨立小 PR：原句在 `usable` 下也不成立，是線上的現行缺陷，不應等 F-3 的 W-1～W-3 字面；它只動一句、和判定機制無關，numstat 容易逐檔對帳。

**補 2.4 測試**（補充 6.2）
- **F-T13（RC-975）**：
  - fixture 沿用 F-T7 的持有 `reduce`、`take_profit`、`stop_loss`（防禦型），持有 `hold`／0 條命中、持有 `add`、被降級的 `hold`、只有 `concentration_watch` 命中的 `hold`（非防禦型），以及候選 `add`。
  - `usable`、`empty`、null：展開內容第一行逐字等於 `ADVICE_CARD_XREF_TO_SUMMARY`，而且不含 W-19。
  - `unusable`：每一組 fixture 的建議卡展開內容都不含 `ADVICE_CARD_XREF_TO_SUMMARY` 的字串；第一行是 W-19；W-19 是建議卡外層 `<details>` 展開內容容器的第一個子元素；它的祖先裡只有建議卡外層那一個 `<details>`。
  - `gap`：同上，用 W-19 gap 版。
  - 未知判定值：同 `unusable`，用 W-19 unusable 版。
  - W-19（兩個版本）加入 `componentWordingScan.test.ts` 逐字釘住的禁用詞掃描清單。
- **F-T14（RC-976）**：
  - fixture：
    - 持有和候選各一組「`add` 因上限被擋、改成 `hold`」（有 `blocked_notices`）；
    - 一組有降級提示（含 `BUDGET_FROM_DEFAULT_NOTICE`）；
    - 一組兩塊都沒有。
  - 同一筆 advice 在 `usable`、`unusable`、`empty`、null、未知值（F-3 起加 `gap`）下：
    - blocked 區塊和降級區塊的顯示與否、`role="alert"`、標題字面、逐句內容、class 都相同；
    - 不可用時，兩塊在 DOM 順序上都位於 W-13 之後。
  - 同一組 fixture 下，決策卡依 RC-970 照樣隱藏 blocked 句（既有 M-2 斷言不改，在這裡並列，鎖住兩邊刻意不同的處置）。
- **F-T15（RC-985、RC-995）**：
  - fixture（除最後一組外，都要讓 `hasOpposingDirections` 為真）：
    - 持有，防禦方向嚴格最重（action 為防禦型，例如 `reduce`）；
    - 持有，建設方向較重而被改成 `hold`，帶「……加碼建議改為觀望。」的降級提示；
    - 持有，建設方向較重而因完整度不足成為 `insufficient_data`；
    - 持有，中性方向最重（`hold`）；
    - 持有，防禦和建設同分（判給防禦方）；
    - 候選，建設方向較重而被改成 `hold`；
    - 只有 defensive 加 neutral 的一組。
  - 每一組在 `usable`、`unusable`、`empty`、null、未知值、`gap` 下（W-20 小 PR 合併時還不存在的狀態，由引入它的 PR 補上：`empty`、未知值由 F-2 補，`gap` 由 F-3 補）：
    - 前六組：不含原句；同一位置是 W-20；同一筆 advice 在各判定狀態下 W-20 逐字相同；
    - 最後一組：原句和 W-20 都不出現。
  - W-20 加入 `componentWordingScan.test.ts` 的禁用詞掃描清單。

**補 2.5 K 條款**（接在 K-18 之後）
- **K-19**：判定為 `unusable`、`gap` 或未知值（未知值用 unusable 版）、卡片有 advice 物件時，三種分支的建議卡展開內容都不含 `ADVICE_CARD_XREF_TO_SUMMARY`，同一位置有 W-19（`gap` 時用 gap 版）。`usable`、`empty`、null 時逐字是 `ADVICE_CARD_XREF_TO_SUMMARY`，不含 W-19（F-T13）。
  （資料不足卡另依補充二 補 2.3）
- **K-20**：
  - W-19 的選擇只依共用判定狀態，不依分支，也不讀 `direction_weights`；
  - W-19 常數定義在 `app/lib/adviceWording.ts`；
  - `ADVICE_CARD_XREF_TO_SUMMARY` 的定義檔 `app/lib/sectionTaglines.ts` 在 F-2、F-3 零差異。
  - （資料不足卡另依補充二 補 2.3）
- **K-21**：任何判定狀態下，建議卡 blocked 區塊和降級區塊的顯示條件、字面、`role`、樣式都和 `usable` 相同；不可用時位於 W-13 之後（F-T14）。涵蓋 `usable`、`unusable`、`gap`、`empty`、null、未知值。
- **K-22**：卡片有 advice 物件而且 `hasOpposingDirections` 為真時，任何判定狀態、三種分支都不含原句，同一位置是 W-20；W-20 不依判定狀態、分支或 `direction_weights` 切換；`hasOpposingDirections` 為假時兩者都不出現；`hasOpposingDirections` 本身不改（F-T15）。
- **K-16 的保護對象擴及** F-T13、F-T14、F-T15 和 K-19～K-22。要移除或放寬補 2.1 三列的處置，PR 說明要附風控核可紀錄。**擴及的部分從各測試進入 `product/stock-desk` 起就適用，不以登記為條件。**

### 補 3. 與 F-1 已合併行為的關係
- **RC-976**：F-1 的現行行為就是補 2.1 第二列的「不變」。本補充只是把它明文寫進去，不改任何產品程式碼，也不影響 RC-977 的核可。
- **RC-975**：要改的是 `page.tsx` 渲染 `ADVICE_CARD_XREF_TO_SUMMARY` 的那一行。
  - 改的範圍：`unusable` 和 `gap` 兩欄，**持有防禦型、持有非防禦型、候選卡三種分支都改**。持有防禦型不在 RC-975 原本點名的範圍，納入的依據是 5.1 的數量區間列。
  - 在哪支 PR 改：F-3。
  - 不改的部分：`usable`、`empty`、null，以及常數本身。
  - F-3 合併前，F-1 的現行輸出（不可用時照樣顯示原句）依 RC-975 列管維持不變，不得另外開 PR 搶先修改。
  - （資料不足卡另依補充二 補 2.3）
- **RC-985、RC-995**：`AdviceCardView.tsx` 中 `hasOpposingDirections` 原句的渲染處，在所有判定狀態、三種分支都改成 W-20，放 W-20 小 PR（補 2.3）。原句在 `usable` 下也不成立，屬現行缺陷，所以不等 F-3；但 W-20 沒有定稿前，不得另外開 PR 用其他字面替換或直接拿掉。

### 補 4. Consequences（後果）
- 好處：
  - 交叉引用句不再指向畫面上不存在的東西；
  - blocked／降級提示的保留有明文依據和測試鎖定；
  - W-19 只依判定狀態選擇，W-20 不依判定狀態也不依分支，`page.tsx`、`AdviceCardView.tsx` 都不用多接分支；
  - 方向相反說明句不再和引擎的實際結果、同一張卡的降級提示矛盾。
- 壞處：
  - F-3 合併前，落空的交叉引用句還會留在畫面上。F-2 的 V-3～V-5 會讓更多批次被判為 `unusable`，所以 F-2 合併到 F-3 合併之間，出現的次數會增加。風控已接受最晚隨 F-3。
  - W-19 是一句共用句，持有防禦型的讀者從這句看不出上方其實有結論。
  - 建議卡保留「加碼建議被風險上限擋下」，決策卡隱藏，兩邊不對稱；而且紅色 `role="alert"` 在視覺上比 W-13 醒目。依 RC-976 接受。
  - 登記後在 S1 下，這三列只在前端判定比後端嚴時才有作用。
  - W-20 小 PR 合併前，方向相反說明句在所有判定狀態下（含 `usable`）都可能和引擎的實際結果不符，也可能和同一張卡的降級提示矛盾。這是現行缺陷，依 RC-995 以獨立小 PR 盡快修正，不等 F-3。
  - W-20 不能說明結論怎麼選出來，持有防禦型、防禦方向嚴格最重的讀者，少了「結論來自權重較高一方」這項資訊。

### 補 5. 未決事項
- risk-compliance-officer：
  - 範圍、第二列寫法和前提、`hasOpposingDirections` 那一句，已由 RC-980～RC-986、RC-994～RC-996 裁示；
  - 待辦：W-19 兩個版本和 W-20 的逐字審。
- creative-lead：依補 2.2 的行為要求起草 W-19（unusable 版和 gap 版）和 W-20（單一版本），送風控逐字審；W-20 優先。
- frontend-engineer：F-3 開工前，grep `ADVICE_CARD_XREF_TO_SUMMARY` 的全部使用處，確認只有 `page.tsx` 一處；並在 F-3 的 PR 說明確認 W-19 第 2 點的免責事項位置。

## 補充二：資料不足卡的交叉引用句，以及 W-19 免責前提的更正（RC-1014、RC-1016 第 9 項、RC-1019）

- 狀態：proposed（隨本 ADR；本 ADR 轉 accepted 時一併生效）
- 日期：2026-11-30
- 決策者：tech-architect 草案；risk-compliance-officer 審查，有否決權（RC-1030～RC-1044，APPROVE_WITH_NOTES）；CEO 隨本 ADR 核可
- 來源：
  - [RC101x] `work/reviews/2026-11-30-W-19字面逐字審-RC1010至RC1019-風控.md` 的 RC-1014、RC-1016 第 9 項、RC-1019
  - [RC103x] `work/reviews/2026-11-30-ADR-0045補充二審查-RC1030至RC1038-風控.md`
  - [RC104x] `work/reviews/2026-11-30-ADR-0045補充二審查補件-RC1039至RC1044-風控.md`
  - [DL] `work/reviews/2026-11-30-資料不足卡四項事實查證-dev-lead.md`
- 本補充不改正文任何一句；補充一只依補 2.3 加四行註記，其他文字不改。正文、補充一和本補充衝突時，以本補充為準；本補充沒寫到的，照正文和補充一。

### 補二 1. Context（背景）

1. **資料不足卡的定義與成因**：`/api/advice` 的 `status` 是 ok、`advice` 不是 null，而且 `advice.action` 等於 `insufficient_data` 的卡，本補充稱為「資料不足卡」。依 dev-lead 2026-11-30 讀 `engine.py:372-375` 的查證（讀碼推得，沒有實機重現），引擎有三條路徑會得出這個 action：

   | 路徑 | 條件 | 命中規則 | 方向權重 | `has_conflict` |
   |---|---|---|---|---|
   | A | 全部規則都被跳過 | 0 條 | 空 | false |
   | B | 資料完整度 < 0.5，而且彙總結果是 `add`（建設方向權重最重） | 至少 1 條 | 不是空的，第一個是建設方向；可能同時有防禦或中立 | 命中的動作超過一種時為 true |
   | C | 資料完整度 < 0.5，有可評估的規則，但沒有任何命中 | 0 條 | 空 | false |

   - 三條路徑共通：
     - `blocked_notices`、`downgrade_notices` 都是空的；
     - 信心一律是 low；
     - `limits_check` 照樣計算（`engine.py:389`），可能含違反。
   - 路徑 B 在上限閘門（`engine.py:393`）之前，就已經把 `add` 改成 `insufficient_data`，所以沒有任何加碼被擋下。
   - 完整度剛好等於 0.5，或完整度 < 0.5 但勝出方向是防禦或中立時，不會得出 `insufficient_data`。
   - 路徑 B 和補充一 補 1 第 4 點「建設方向較重時……完整度不足時是 `insufficient_data`」一致。

2. **操作摘要**：資料不足卡不論持有或候選，操作摘要一律產生 `kind === "no_action"`（`operationSummary.ts:411-419`，判斷排在持有、候選分叉之前）。`status` 是 `insufficient_data` 或 `advice` 是 null 時，會先走 `no_price`（`operationSummary.ts:400-407`），和建議卡互斥。
   - `no_action` 只渲染這些：
     - 標題（資料不足）；
     - 「未評估」小字；
     - `StaleDataAlert`；
     - 「詳細」：只有資料來源那一行和舊標籤。
   - 不渲染免責句（CEO 2026-09-19），也沒有反面論點、失效條件、數量區間、W-4、W-5、W-6。

3. **建議卡**：`page.tsx:576` 只要 `status` 是 ok 而且 `advice` 不是 null，就渲染建議卡，而且展開內容裡無條件渲染 `AdviceCardView`（`page.tsx:614`），所以資料不足卡會有建議卡。外層 `<details>` 沒有 `open` 屬性，預設收合（`page.tsx:577`）。依 [DL]，`AdviceCardView` 在資料不足卡上的渲染如下：
   - 三條路徑都會出現：
     - 「命中規則（N 條）」標題：路徑 A、C 顯示「目前沒有規則命中。」；不可用時換成 W-12；
     - 風險上限清單（`LimitsCheckList`），違反照常標示；
     - 評估那一行：不可用時換成 W-8；
     - 跳過清單：收在 `<details>` 裡。
   - 一定不出現：blocked 區塊、降級區塊。
   - 方向權重區只在路徑 B 出現。區內的 `has_conflict` 句可能出現；`hasOpposingDirections` 為真時顯示 W-20（W-20 小 PR 已合併，`6bd2b60c`；風控在工作樹核對過，`AdviceCardView.tsx:242-250` 渲染的是 `ADVICE_OPPOSING_DIRECTIONS_NOTE`，原句已經不存在）。
   - `AdviceCardView` 本身不渲染免責句。

4. **RC-1019**：建議卡展開內容第一行的 `ADVICE_CARD_XREF_TO_SUMMARY`，在資料不足卡上，所有判定狀態下都不成立：它點名的結論、免責事項、反面論點、失效條件、建議數量區間，上方操作摘要都沒有。這是現行缺陷，不是日線判定造成的，和 RC-995 同類。

5. **RC-1014**：補充一的 K-19 要求「三種分支」都顯示 W-19。照 5.2 的字面，持有的資料不足卡算持有非防禦型，所以 W-19 會出現在資料不足卡上，指向一句不存在的免責句。

6. **補充一 補 2.2 W-19 第 2 點的起草錯誤**：這一點把操作摘要裡的免責句寫成 `OPERATION_REFERENCE_DISCLAIMER`。實際情形如下：
   - 操作摘要 held、candidate 的「詳細」渲染的是該卡的 `disclaimer` 欄位，經 `RequiredElements.disclaimer` 原樣傳遞（`operationSummary.ts:334`）。
   - 依 [DL]：
     - 後端 `DISCLAIMER` 是 `Final` 常數（`engine.py:71-74`），每張卡都無條件帶入（`engine.py:432`），API 層原樣傳遞（`api/advice.py:284`），不會是空字串；
     - 前端常數 `OPERATION_REFERENCE_DISCLAIMER`（`riskRemediationWording.ts:97-98`）和它逐字相同，兩邊有一致性測試；
     - 這個前端常數只在 `DecisionCard.tsx:608` 渲染，不受任何條件控制，四種 kind（含 `no_action`）都在決策卡主視圖，不在 `<details>` 內。

### 補二 2. Decision（決策）

- **補 2.1 判斷條件只有一個來源**：「是不是資料不足卡」由一個判斷函式定義，操作摘要的分支和建議卡的選句都呼叫它。判斷條件的寫法不得在任何地方再出現第二份。

- **補 2.2 選句順序**：建議卡展開內容第一行，先看判斷函式。
  - 是資料不足卡：顯示 W-21，不論判定狀態（`usable`、`unusable`、`gap`、`empty`、null、未知值）。
  - 不是：照補充一 補 2.1 第一列和 K-12 的窮舉 switch 處理。`usable`、`empty`、null 顯示原句；`unusable`、未知值顯示 W-19 unusable 版；`gap` 顯示 W-19 gap 版。
  - 選句的輸入只有判斷函式的結果和判定狀態；不讀 `direction_weights`、`held`，也不讀 5.2 的分支。

- **補 2.3 修改補充一的適用範圍**：補 2.1 第一列和 K-19 說的「三種分支」，限定為非資料不足卡。K-20「W-19 的選擇只依判定狀態」改成：W-19 只用在非資料不足卡，在這個範圍內選哪一版只依判定狀態。
  - 這是 5.1「`usable` 逐字不變」和 F-T7「`usable` 時逐字和現況相同」的例外，只限資料不足卡的這一行。
  - 補充一下列各處，在資料不足卡上以本補充為準：補 2.1 第一列；補 2.5 的 K-19、K-20；補 3 RC-975 那一點的「在哪支 PR 改：F-3」「不改的部分：`usable`……」和「F-3 合併前……不得另外開 PR 搶先修改」（W-21 小 PR 是依本補充開的 PR，不算搶先修改；非資料不足卡照舊）；補 4 好處第三點「W-19 只依判定狀態選擇」。
  - tech-writer 只在補充一的四處後面各加一行註記，不改補充一其他文字：補 2.2 W-19 第 2 點後面加「（前提已由補充二 補 2.6 更正）」；K-19、K-20、補 3 RC-975 那一點後面各加「（資料不足卡另依補充二 補 2.3）」。四行都送風控核對。

- **補 2.4 資料不足卡在 5.1、5.2 的定位：** 資料不足卡不屬於 5.2 的三種分支。5.1 裡依 5.2 分支處置的各列（T2 的決策卡標題和操作摘要標題、W-11、依據行和失效條件行、W-6、W-5、數量區間），對資料不足卡在所有判定狀態下都照現行，也就是 F-1 已合併的行為：標題維持資料不足和「未評估」小字，不換 W-4，不加 W-6、W-5、W-11，也不另配 W。理由是這種卡沒有可以替換的結論，也沒有需要加註的反面論點和失效條件。RC-1013 的前提和 RC-1016 第 10 項，都只適用三種分支。
  - 本點成立的前提（RC-1033）：
    (1) 資料不足卡的決策卡主視圖，在所有判定狀態下都渲染 `OPERATION_REFERENCE_DISCLAIMER`，不在任何 `<details>` 內；
    (2) 判定為 `unusable`、未知值時，資料不足卡的決策卡主視圖照常有現行的不可用說明第一行；判定為 `gap` 時有 F-3 定稿的 gap 版，或同等的主視圖說明（未知值由 F-2 依 K-12 負責，`gap` 由 F-3 負責）；
    (3) 決策卡和操作摘要對資料不足卡的標題說法一致。
    任何一項不成立，本點失效，先回報風控。
  - 前提的查證狀態：
    - (1)：dev-lead 2026-11-30 已查證（`DecisionCard.tsx:608`，在 `DecisionCardBody` 唯一的 return 內，不受條件控制，四種 kind 都渲染，不在 `<details>` 內）。
    - (2) 的 `unusable` 部分、(3)：風控 2026-11-30 讀碼確認成立（RC-1039；`DecisionCard.tsx:427-433`、`:210-221`、`:438`），未另經 dev-lead 覆核。
      - （查證狀態另依補充三 補 3.12）
    - (2) 的未知值部分：由 F-2 確認；`gap` 部分：由 F-3 確認。
  - 5.1 最後一列和 K-13 用在資料不足卡時，意思是「和同一張卡在 `usable` 時相同」：`OPERATION_REFERENCE_DISCLAIMER` 和 `StaleDataAlert`（出現條件照現行）在所有判定狀態下都照常出現；`UnvalidatedNotice`、`LimitNoticeBlock`、`SettingsFallbackNoticeLine` 在現行 `no_action` 的決策卡本來就不渲染（`DecisionCard.tsx:246、272、470-474、597`），不可用時維持一樣，不算違反 K-13。這是把現行行為寫明，不是放寬；`LimitNoticeBlock` 在資料不足卡上不渲染的問題，另列 RC-1043。
    - （`LimitNoticeBlock` 一項，自 RC-1043 小 PR 合併起另依補充三 補 3.5）

- **補 2.5 W-21 的行為要求**（只定行為，不定字面；creative-lead 起草，風控逐字審）：
  1. 下列情形都要成立：持有、候選；所有判定狀態；命中 0 條或有命中；`hasOpposingDirections` 為真或為假；有沒有 W-13 都一樣。
  2. 不得說上方操作摘要有結論、免責事項、反面論點、失效條件或數量區間。W-21 不做指路：不得引導讀者到任何位置（上方、下方、頁尾、決策卡）找這五項。
  3. 要保留揭露：本卡以下的規則明細不是結論，也不是操作建議。字面如果點名區塊，只能點名在三條路徑、每一個判定狀態下都會渲染的區塊：命中規則（不含條數）、風險上限檢查、跳過的規則；不得點名方向分布或方向權重（只在路徑 B 出現）、資料完整度或評估那一行（`unusable`、`gap` 時由 W-8 取代），也不得點名命中條數（由 W-12 取代）。不得讓讀者把風險上限檢查的結果（包括「違反」）讀成無效、不適用或可以忽略。
  4. 可以說本次沒有產生結論，但不得和操作摘要、決策卡的資料不足標題和「未評估」小字矛盾；不得說「沒有資料」；不得暗示之後會恢復、什麼時候恢復，或會自動補上；不得提資料不足的門檻或數字。
  5. 不暗示任何方向；不用「完整」「全部」「所有」；要通過現行的禁用詞掃描。
  6. 不提原因，沒有 gap 版，只有一個版本。不可用時和 W-13、W-8、W-12 並存；`hasOpposingDirections` 為真時和 W-20 並存；都不得互相矛盾，也不重述它們。`usable` 時沒有 W-13，W-21 不得假設讀者看過任何不可用說明。
  7. 常數新增在 `app/lib/adviceWording.ts`，用字串字面定義。`ADVICE_CARD_XREF_TO_SUMMARY` 和 `sectionTaglines.ts` 零差異。W-21 常數用字串字面定義，不得是其他常數的別名。
  8. 位置、元素、樣式照現行第一行：展開容器的第一個子元素，`<p className="text-xs text-neutral-400">`，不另外包 `<details>`。

- **補 2.6 W-19 第 2 點的前提更正**：「操作摘要裡有免責事項」指的是 held、candidate 的「詳細」裡，渲染出該卡 `disclaimer` 欄位的逐字內容，而且這個內容 trim 之後不是空字串。不再要求它等於 `OPERATION_REFERENCE_DISCLAIMER`。資料不足卡不顯示 W-19，所以不在這個前提的範圍。
  - production 端「後端一定給出固定、非空的免責句」：dev-lead 2026-11-30 已查證，風控確認成立（RC-1039）。F-3 的 PR 說明要逐一引用三處出處：`engine.py:71-74`、`engine.py:432`、`api/advice.py:284`，不得只寫「已查證」。日後後端改成依條件給值，或可能給出空字串時，本點失效，先回報風控。

- **補 2.7 PR 歸屬**：
  - W-21 小 PR 只動下列範圍：
    - `page.tsx` 第一行的選句和相關註解；
    - `adviceWording.ts` 的 W-21 常數和選句函式；
    - `operationSummary.ts` 抽出判斷函式（純重構，行為零差異）；
    - 對應的測試。
  - 非資料不足卡的 `usable` 輸出要零差異；快照只能對只差在這一行的那幾張 `-u`，並附 diff 送風控。
  - W-20 小 PR 已合併（`6bd2b60c`）。W-21 小 PR 以含這個 commit 的 `product/stock-desk` 開分支；F-T15（含第 3 組）已經在 base 裡，W-21 小 PR 不得刪除或放寬 F-T15 和 K-22 的任何斷言。
  - W-21 小 PR 的說明附上 `LimitsCheckList` 違反列的實際字面，確認它不暗示有任何動作被擋下（RC-1041 條件 1）。不成立時先回報風控。
  - 最晚隨 F-3，F-3 不得比它早合併。
  - W-21 沒有定稿前不得合併。

- **補 2.8 測試 F-T16**：
  - fixture：持有和候選各一套，涵蓋引擎給出 `insufficient_data` 的三條路徑（dev-lead 2026-11-30 讀 `engine.py:372-375` 的查證）：路徑 A，全部規則被跳過、沒有命中；路徑 B，完整度 < 0.5、彙總為 `add`、有命中，再分 `hasOpposingDirections` 為真（沿用 F-T15 第 3 組）和為假兩組，其中至少一組的 `limits_check` 含 `violated`；路徑 C，完整度 < 0.5、可評估規則不是 0、沒有命中。另加一組有 `context_notes`。三條路徑的 `blocked_notices`、`downgrade_notices` 都是空陣列，`confidence` 都是 `low`。
  - 判定狀態：`usable`、`unusable`、`empty`、null、未知值、`gap`（W-21 小 PR 合併時還不存在的狀態，由引入它的 PR 補上：`empty`、未知值由 F-2 補，`gap` 由 F-3 補）；
  - 斷言：
    - 建議卡展開容器的第一個子元素逐字是 W-21；
    - 不含 `ADVICE_CARD_XREF_TO_SUMMARY`，也不含 W-19；
    - W-21 在整頁恰好出現 1 次；
    - W-21 元素的 `className` 等於 `text-xs text-neutral-400`；
    - W-21 的祖先裡只有建議卡外層那一個 `<details>`；
    - 同一筆 advice 在各判定狀態下，W-21 節點逐字相同；
    - 資料不足卡的操作摘要在各判定狀態下的輸出，都和 `usable` 時相同（補 2.4）；
    - 每一組 F-T16 fixture 經 `buildOperationSummary` 得到 `kind === "no_action"`；每一組 F-T13 fixture 得到的 `kind` 都不是 `no_action`，而且建議卡不含 W-21；
    - 資料不足卡的決策卡主視圖在各判定狀態下都含 `OPERATION_REFERENCE_DISCLAIMER` 逐字，而且它的祖先沒有任何 `<details>`；
    - 資料不足卡的決策卡主視圖，在各判定狀態下，5.1 最後一列五個元素各自有沒有出現，都和 `usable` 時相同；
      - （自 RC-1078 小 PR 合併起另依補充四 補 4.5）
    - `hasOpposingDirections` 為真的那一組，同一張卡仍有 W-20（K-22），W-21、W-20 各出現 1 次；
    - 含 `violated` 的那組：`LimitsCheckList` 照常標示違反；建議卡沒有 blocked 區塊，也沒有降級區塊；
  - （F-T16 另有兩條斷言，見補充三 補 3.12）
  - W-21 加入 `componentWordingScan.test.ts` 的禁用詞掃描清單；負面子字串清單由風控在逐字審時定。

- **補 2.9 K 條款**（接在 K-22 之後）：
  - **K-23**：資料不足卡在任何判定狀態下，第一行都是 W-21，而且不含原句和 W-19；決策卡主視圖含 `OPERATION_REFERENCE_DISCLAIMER`；非資料不足卡不含 W-21（F-T16）。
  - **K-24**：判斷函式只有一個來源，選句順序照補 2.2（原始碼掃描）。
  - **K-16 的保護對象擴及** F-T16、K-23、K-24。

- **補 2.10 對實作的約束**（qa-reviewer 逐條核對）：
  - C-1：W-21 小 PR 的 numstat 只能出現 `page.tsx`、`adviceWording.ts`、`operationSummary.ts`、測試檔，以及依補 2.7 經風控核可 `-u` 的快照檔；`sectionTaglines.ts`、`OperationSummaryPanel.tsx`、`DecisionCard.tsx`、`AdviceCardView.tsx` 零差異。
  - C-2：`operationSummary.ts` 匯出唯一的判斷函式，`buildOperationSummary` 和選句都呼叫它。用原始碼掃描檢查：`page.tsx` 原始碼中帶雙引號的 `"insufficient_data"` 出現次數，不得多於 W-21 小 PR 的 base（base 目前 3 處，都是對 `status` 的比對，在第 400、420、570 行，這 3 處零差異）；`adviceWording.ts` 原始碼不得出現帶雙引號的 `"insufficient_data"`。
  - C-3：選句函式的簽名只收兩個參數：判斷函式的結果（boolean）和判定狀態；不收 card、`held`、`direction_weights`、分支或摘要 model。判斷函式由 `page.tsx` 呼叫，再把結果傳進選句函式。
  - C-4：W-19 原本的選句函式（RC-1016 第 6 項）簽名不變，只在「不是資料不足卡」那一層被呼叫。
  - C-5：`page.tsx` 不得出現 W-21 的字面；W-21 的常數右邊是字串字面。
  - C-6：`OperationSummaryPanel.tsx` 的 `no_action` 分支在 W-21 小 PR 和 F-3 都零差異；除非 CEO 對 2026-09-19 的裁定（「資料不足」的操作摘要不放免責句）另有裁定，並以 ADR 修訂寫明。
  - C-7：RC-1016 第 9 項的斷言照補 2.6 改寫。不得保留 `model.required.disclaimer === OPERATION_REFERENCE_DISCLAIMER`；不得對 `no_action` 的 model 存取 `required`。
  - C-8：F-3 的 PR 說明要附 W-21 小 PR 已合併的 commit，或寫明已經併入。

### 補二 3. Consequences（後果）
- 好處：
  - 資料不足卡的第一行在所有判定狀態下都說實話；
  - W-19 不會再指向不存在的免責句；
  - CEO 2026-09-19 的裁定原封不動；
  - 判斷函式只有一個來源，選句不會和操作摘要的分支漂移；
  - 資料不足卡的上限清單照常標示違反，由 F-T16 鎖住。
- 壞處：
  - 多一句字面要起草、要逐字審；
  - K-20 不再是「只依判定狀態」，選句變成兩層；
  - 5.1 `usable` 多一個只限這一行的例外；
  - F-3 的合併要等 W-21 小 PR；
  - 資料不足卡的操作摘要裡仍然沒有免責句，最近的免責是決策卡主視圖的 `OPERATION_REFERENCE_DISCLAIMER`（對所有 kind 都渲染，含 `no_action`；由 F-T16、K-23 鎖住；前提見補 2.4）和全站頁尾；
  - 資料不足卡的決策卡主視圖仍然沒有上限違規句，違反只出現在預設收合的建議卡裡（RC-1043，另案處理）；
    - （自 RC-1043 小 PR 合併起另依補充三 補 3.5）
  - W-21 小 PR 合併之前，原句在資料不足卡上照樣不實（現行缺陷，限期修正）；
  - RC-1016 第 9 項要改寫，F-3 任務單要跟著更新。

### 補二 4. 未決事項
- risk-compliance-officer：W-21 的逐字審和負面子字串清單已完成（RC-1045～RC-1055）。定稿字面不寫進本 ADR：W-21 小 PR 合併前以 RC-1045 為準，合併後以 `adviceWording.ts` 的 `ADVICE_CARD_XREF_INSUFFICIENT_DATA` 和釘住它的 `toBe` 測試為單一來源；字面要改，須再經風控逐字審。
- F-2、F-3：依補 2.4 確認前提 (2) 的未知值部分和 `gap` 部分。
- creative-lead：W-21 已起草，經風控定稿（RC-1045），本項結案。
- RC-1043（資料不足卡的決策卡主視圖沒有上限違規句）：另案處理，不在本補充的範圍，也不擋 W-21。
  - （自 RC-1043 小 PR 合併起另依補充三 補 3.5）

## 補充三：資料不足卡的決策卡主視圖顯示上限違規句（RC-1043）

- 狀態：proposed（隨本 ADR；本 ADR 轉 accepted 時一併生效）
- 日期：2026-11-30
- 決策者：tech-architect 草案；risk-compliance-officer 審查，有否決權（RC-1060～RC-1070，APPROVE_WITH_NOTES；修訂稿核對 RC-1071～RC-1079，APPROVE_WITH_NOTES）；CEO 隨本 ADR 核可；風控判定為加嚴揭露，不需要 CEO 裁定，已知會 CEO（RC-1069）
- 來源：
  - [RC1043] `work/reviews/2026-11-30-ADR-0045補充二審查補件-RC1039至RC1044-風控.md` 的 RC-1043
  - [RC106x] `work/reviews/2026-11-30-ADR-0045補充三與RC-1043評估審查-RC1060至RC1070-風控.md`
  - [RC105x] `work/reviews/2026-11-30-ADR-0045補充二落檔核對-RC1056至RC1059-風控.md` 的 RC-1058、RC-1059
  - [C5] `work/reviews/2026-10-26-風控五項整改字面逐字審-風控.md` 的 C-4～C-7、C-15、T1
  - [C6] `work/reviews/2026-10-26-風控整改2R與README裁定-風控.md` 的新 C-6
  - [RC905] `work/reviews/2026-11-26-ADR-δ草案行為審查-RC900至RC908-風控.md` 的 S2 前提 (c)
  - [DL] `work/reviews/2026-11-30-資料不足卡四項事實查證-dev-lead.md`
  - [DL1065] `work/reviews/2026-11-30-RC-1065前提1書面確認-dev-lead.md`
  - [RC107x] `work/reviews/2026-11-30-ADR-0045補充三第三版核對-RC1071至RC1079-風控.md` 的 RC-1071～RC-1079
- 本補充不改正文、補充一、補充二的文字。衝突時以本補充為準。「資料不足卡」的定義照補充二 補二 1 第 1 點。本補充引用的前端程式路徑都相對於 `apps/stock-desk/frontend/`；後端程式路徑寫成從 repo 根目錄起算的完整路徑。

### 補三 1. Context（背景）

1. **決策卡現況**：決策卡只在 `card !== null` 而且 `model.kind` 是 `held` 或 `candidate` 時，才呼叫 `buildLimitNotices(card, model.kind, showUnusableBarsNotice)` 建立 `LimitNoticeBlock`（`app/position/[symbol]/DecisionCard.tsx:470-474`），渲染位置在 `app/position/[symbol]/DecisionCard.tsx:586`。所以資料不足卡在所有判定狀態下（含 `usable`），主視圖都沒有 2-V／2-M 和 2-O。
   - 主視圖順序（RC-1062）：
     1. 主字位（`:540`；`no_action` 是 `model.reason`，加上「本次不提供操作評估」）；
     2. 數字格（`:549-566`）；
     3. RC-801 不可用說明第 1 行（`:573-577`，`no_action` 只有這一行）；
     4. `LimitNoticeBlock`（`:586`）；
     5. `SettingsFallbackNoticeLine`（`:597`，只有 held、candidate）；
     6. `OPERATION_REFERENCE_DISCLAIMER`（`:608`）。
     
     以上行號都指 `app/position/[symbol]/DecisionCard.tsx`。
   - `buildLimitNotices` 的 `kind` 參數型別是 `"held" | "candidate"`（`app/lib/limitNotices.ts:91`）。被擋句和 2-R 都由 `kind === "held"` 控制（`:114`、`:117`）；2-R 還要求 action 在 `NOTICE_ACTIONS` 裡，而 `NOTICE_ACTIONS` 只含 `"hold"`（`:39`）。RC-960 的 cap 4 數值隱藏，由第三個參數 `showUnusableBarsNotice` 帶入。

2. **違反目前只在收合區**：
   - 資料不足卡的 `limits_check` 在三條路徑都照樣計算，可能含違反（補充二 補二 1 第 1 點）。
   - 違反只出現在建議卡的上限清單裡。建議卡在決策卡下方（`app/position/[symbol]/page.tsx:247` 對 `:577`），外層 `<details>` 沒有 `open` 屬性，預設收合（`app/position/[symbol]/page.tsx:577`）；收合時 summary 仍顯示「建議卡」標題（`app/position/[symbol]/page.tsx:583`）。
   - W-21 定稿刻意不點名風險上限檢查，也不承擔上限揭露（RC-1045、RC-1053）。所以在本補充之前，資料不足卡的主視圖沒有任何上限揭露或指路（RC-1066）。

3. **成因**：
   - 2026-10-26 C-5 寫成「held 與 candidate 都要顯示」，起草不明確。同一批定稿裡，C-4 明文排除 `no_action`，C-7 明文涵蓋每一種 kind，只有 C-5 兩者都沒寫。
   - 實作照正面列舉讀成只限 held、candidate，是合理的讀法，不算實作錯誤；frontend 交件自評通過。
   - C-6（原版和 2026-10-26 修訂版）只管 2-R 和加碼被擋句，違規句不受它限制。
   - 這個缺口風控在 RC-905 S2 前提 (c)（2026-11-26）已經點出，但 CEO 選 S1 之後沒有跟進。
   - 這是現行缺陷，和 RC-995、RC-1019 同類，不是日線判定造成的。沒有 CEO 裁定涉入：那一批 CEO 涉入的只有 5-K，以及「違反上限要不要改主動作」。

4. **前端型別和後端行為的落差**（[DL1065] 第 3 點）：
   - 前端型別允許「`status` 是 `insufficient_data`，而 advice 不是 null」的組合：`status`（`app/lib/types.ts:366`）和 `advice`（`app/lib/types.ts:677`）是兩個獨立欄位，型別或前端程式都沒有規定兩者互斥。
   - 這種組合下，操作摘要是 `no_price`，但 `card !== null`；頁面不渲染建議卡（`app/position/[symbol]/page.tsx:570-576`）。
   - 後端 `get_advice` 目前不會產生這種組合：只有兩個回傳點，`apps/stock-desk/backend/app/api/advice.py:238-258` 的 advice 寫死為 None，`:279-295` 的 `status` 是 ok。
   - 本補充不依賴後端的這個行為，所以補 3.10 D-3 以 kind 明列，不以 `card !== null` 判斷。

### 補三 2. Decision（決策）

- **補 3.1 顯示**：2026-10-26 C-5「held 與 candidate 都要顯示」，讀為：決策卡 `model.kind` 為 `held`、`candidate`、`no_action` 時都要顯示；`no_price` 不顯示。
  - 資料不足卡（持有和候選）的決策卡主視圖，顯示 2-V／2-M 和 2-O。顯示條件、排除第 5 條、簡稱和數值格式、字級、「不得收進 `<details>`」，都和 held、candidate 相同（C-5）。不新增任何字面。
  - `no_price` 維持排除：這種卡頁面上沒有建議卡可以指（`app/position/[symbol]/page.tsx:570-575` 只渲染 `InsufficientPanel`），2-O 的指涉不成立；而且這一類是 CEO 選 S1 時已經接受的代價。
  - 結構約束（RC-1064）：
    - `LimitNoticeBlock` 在資料不足卡上的位置和容器，和 held、candidate 相同：留在數字格（以及 RC-801 第 1 行）之後；
    - 不得移進主字位；
    - 不得和標題、「本次不提供操作評估」包進同一個容器或同一列；
    - 不得加「因此」「所以」「由於」這類連接字。

- **補 3.2 單一來源**：資料不足卡的違規句，和 held、candidate 用同一個建構函式（`buildLimitNotices`）產生，不得另外寫一份條件或字面。判定狀態的處理，包括 `unusable` 時依 RC-960 經 `showUnusableBarsNotice` 隱藏由日線算出的數值，以及 `gap`、未知值照 F-2、F-3 為 held、candidate 定的處置，都自動適用，不得另外分歧。

- **補 3.3 不顯示的部分**：
  - 2-R：照新 C-6，資料不足卡不顯示（由 `buildLimitNotices` 內既有的 `kind === "held"` 和 `NOTICE_ACTIONS` 判斷決定）。
  - 加碼被擋句：由 kind 決定，比照 candidate。`buildLimitNotices` 只在 `kind === "held"` 時產生被擋句，`no_action` 一律不產生。引擎三條路徑的 `blocked_notices` 都是空陣列，只當作佐證。
  - `UnvalidatedNotice`、`SettingsFallbackNoticeLine`：照補充二 補 2.4，維持不渲染（RC-1040）。

- **補 3.4 2-O「見下方建議卡」的指涉前提**：
  - 2-O 在資料不足卡上成立。「見下方建議卡」是位置指引，不是宣稱內容已經展開可見。held、candidate 的建議卡同樣預設收合（`app/position/[symbol]/DecisionCard.tsx:588-596` 的註解），資料不足卡和它們一致，不算新的弱化。
  - 前提三項，任何一項不成立，本點失效，先回報風控：
    (1) 決策卡畫違規句的條件（補 3.10 D-3 的 kind 列舉），蘊含 `app/position/[symbol]/page.tsx:576` 的「`status === "ok"` 而且 advice 不是 null」。
    (2) 建議卡渲染在決策卡下方，收合時 summary 仍顯示「建議卡」標題。
    (3) 展開內容含 `LimitsCheckList`，而且 2-O 計入的每一條上限，在清單上都標示為無法評估。這是單向包含，清單上「無法評估」的條數可能比 2-O 的計數多，不會少，成因有二：第 5 條（`kelly_fraction`）依 C-5、D-4 以 id 排除在 2-O 之外，它在清單上仍可能標示無法評估；判定為 `unusable` 時，後端判為通過的第 4 條在清單上也標示無法評估，2-O 不計入它（另案列管，RC-1078）。兩者都是 held、candidate 的現行行為，不是本補充造成的。
    - （自 RC-1078 小 PR 合併起另依補充四 補 4.5）
  - 前提的查證狀態：dev-lead 2026-11-30 已書面確認三項都成立（[DL1065]），小 PR 說明要附上這份確認（RC-1070 合併條件 4）。
    - (1)：`app/lib/operationSummary.ts:400-419`（`no_price` 的守衛排在唯一的 `no_action` 分支之前），加上 `app/lib/types.ts:329`、`:366`、`:676`（`AdviceResponse` 的 `status` 只有 ok 和 `insufficient_data` 兩個值）。held、candidate 同樣在守衛之後，D-3 列的三種 kind 都滿足。這項蘊含依賴前端型別的二值聯集；後端 `status` 的型別定義沒有查證。執行期出現第三種 status 時，依補 3.9 第二項處理。
    - (2)：`app/position/[symbol]/page.tsx:577`、`:583`。
    - (3)：`app/position/[symbol]/AdviceCardView.tsx:255-262`（無條件渲染 `LimitsCheckList`），`app/position/[symbol]/LimitsCheckList.tsx:72`，`app/lib/format.ts:333-334`。

- **補 3.5 對既有條文的影響**：
  - 補充二 補 2.4 最後一點把 `LimitNoticeBlock` 列為「在現行 `no_action` 的決策卡本來就不渲染」。自本補充的小 PR 合併起，這一項由本補充取代：5.1 最後一列「`LimitNoticeBlock` 的違規句照常顯示」和 K-13，對資料不足卡完整適用。同一點裡的 `UnvalidatedNotice`、`SettingsFallbackNoticeLine` 不變。
  - 補充二「補二 3 壞處」裡「資料不足卡的決策卡主視圖仍然沒有上限違規句……（RC-1043，另案處理）」那一點，以及「補二 4」的 RC-1043 那一項，自本補充的小 PR 合併起由本補充取代。
  - 補充二 F-T16「五個元素各自有沒有出現，都和 `usable` 時相同」照舊成立，不用改。
  - 這是 5.1「`usable` 逐字不變」和 F-T7 的例外，只限資料不足卡的決策卡違規句。
  - 2-R 的顯示動作集合沒有變，不觸發 2026-10-26 失效條件 T1 的增補條款（「2-R 的顯示動作集合再變動，就要重送風控」）。

- **補 3.6 PR 歸屬**：
  - 另開一支獨立小 PR，只動 `app/position/[symbol]/DecisionCard.tsx`、`app/lib/limitNotices.ts` 和對應測試，numstat 依補 3.10 D-1。
  - 非資料不足卡的輸出零差異；決策卡快照只能對資料不足卡那幾張 `-u`，並附 diff 送風控。
  - 不綁 F-2、F-3、W-21 小 PR，也不擋它們，先後不限。後合併的那支要 rebase，補上 F-T17 的 `gap` 案例，或重送快照 diff（RC-1066、RC-1070 第 8 點）。
  - PR 說明附上：
    - 資料不足卡實際的主視圖順序，確認違規句位在數字格之後、`OPERATION_REFERENCE_DISCLAIMER` 之前（C-7 的位置規定）；
    - C-5 修訂讀法的原文引用；
    - 資料不足卡快照 `-u` 的 diff；
    - [DL1065] 的書面確認（補 3.4）。
  - 註解：
    - `app/position/[symbol]/DecisionCard.tsx:470` 的註解（現在寫「no_action / no_price have no limit block」），以及 `app/lib/limitNotices.ts` 檔頭、`kind` 參數的說明，要改寫成引用 C-5 修訂讀法。
    - 依 2026-10-26 C-15，旁邊標註「風控 2026-11-30 補充三修訂 C-5 讀法（RC-1060）；失效條件 T1」。
    - 註解本文依章程用英文；追溯標記照 C-15 的既有寫法。
  - 合併條件：RC-1070 列的八項全部成立。

- **補 3.7 測試 F-T17**：
  - fixture：
    - 持有和候選的資料不足卡，三條路徑各一組；`limits_check` 分成只有違反、只有無法評估、兩者都有、都沒有四種；
    - 每一組另配一張 held `hold` 對照卡，帶相同的 `limits_check`。
  - 判定狀態：`usable`、`unusable`、`empty`、null、未知值、`gap`（還不存在的狀態，由引入它的 PR 補上）。
  - 斷言：
    - 資料不足卡主視圖的 2-V／2-M、2-O，有沒有出現、逐字內容、容器 class，都和同一判定狀態下的對照卡相同。比對範圍只限這三種句子和容器 class；對照卡有違反時會出現 2-R，所以不得擴大成整個區塊逐字相同；
    - 不在任何 `<details>` 內；
    - 沒有 2-R，也沒有加碼被擋句；
    - `unusable` 時，由日線算出的數值隱藏方式和對照卡相同；
    - `unusable` 時，資料不足卡主視圖的順序是：數字格 → RC-801 第 1 行 → `LimitNoticeBlock` → `OPERATION_REFERENCE_DISCLAIMER`；
    - `LimitNoticeBlock` 不是主字位容器的後代（RC-1064）；
    - 有 `limits_check` 不是空的那幾組：頁面層級渲染時，建議卡存在，展開內容含 `LimitsCheckList`（鎖住補 3.4 前提 (1)、(3)）；
    - 含無法評估的那幾組：2-O 計入的每一條上限，在清單上都標示「無法評估」；只斷言這個包含關係，不得斷言兩邊條數相等（`unusable` 時清單可能多出第 4 條，補 3.4 前提 (3)）；
      - （自 RC-1078 小 PR 合併起另依補充四 補 4.5）
    - 都沒有違反、也沒有無法評估的那組：`LimitNoticeBlock` 容器本身不渲染；不出現任何違規句，也不出現「通過」之類的字樣（F-T11 清單）；
      - （自 RC-1078 小 PR 合併起另依補充四 補 4.5）
    - 原始碼掃描：資料不足卡的違規句和 held、candidate 走同一個建構函式。
  - 既有的 `limitNotices.test.ts`、`decisionCard.test.ts`：held、candidate 的斷言零刪除、零放寬，只准新增。資料不足卡原本「不渲染上限區塊」的斷言，算風控授權的行為變更，qa 要標成「行為變更（風控 RC-1060）」。

- **補 3.8 K 條款**（接在 K-24 之後）：
  - **K-25**：資料不足卡的決策卡主視圖，在任何判定狀態下，2-V／2-M、2-O 的顯示都和相同 `limits_check` 的 held 卡一致；2-R 和加碼被擋句不出現（F-T17）。`buildLimitNotices` 以 `model.kind` 原值傳入，`no_action` 不換算成 held 或 candidate（原始碼掃描）。
  - **K-16 的保護對象擴及** F-T17、K-25。

- **補 3.9 失效條件**：下列任何一項發生，本補充失效，先回報風控：
  - 引擎改成可以對資料不足卡產生 `blocked_notices`；
  - `no_action` 不再蘊含 `status` ok、advice 不是 null；
  - 資料不足卡不再渲染建議卡或上限清單。
  
  2026-10-26 的 T1 照舊適用：2-V／2-M、2-O 的觸發條件變了，就要同批重審。

- **補 3.10 對實作的約束**（qa-reviewer 逐條核對）：
  - D-1：小 PR 的 numstat 只能出現 `app/position/[symbol]/DecisionCard.tsx`、`app/lib/limitNotices.ts`、測試檔，以及經風控核可 `-u` 的快照檔；`page.tsx`、`OperationSummaryPanel.tsx`、`AdviceCardView.tsx`、`adviceWording.ts`、`riskRemediationWording.ts` 零差異。
  - D-2：不得新增或修改任何字面常數。
  - D-3：建構違規句的程式裡，判斷「要不要建立違規句」的條件只能有一份。條件改成 `card !== null` 而且 `model.kind` 是 `held`、`candidate`、`no_action` 其中之一（以 kind 明列，不得寫成只看 `card !== null` 或 `model.kind !== "no_price"`）；`buildLimitNotices` 的 `kind` 參數型別放寬為含 `"no_action"`，直接傳入 `model.kind`。不得依 `card.held` 或其他欄位把 `no_action` 換算成 `held` 或 `candidate` 再傳入。不得另外寫一條只給 `no_action` 的分支；`buildLimitNotices` 內既有的 `kind === "held"` 判斷不改，`no_action` 的被擋句和 2-R 因此一律不產生。
  - D-4：負責 2-R 的 `NOTICE_ACTIONS`（只含 `"hold"`）零差異。

- **補 3.11 W 編號表新增**（接在補充一 補 2.2 的 W-20 之後；RC-1058 suggested）

  | W | 呈現面 | 出處 | 起草時點 |
  |---|---|---|---|
  | W-21 | 建議卡交叉引用句在資料不足卡上的替代句，取代 `ADVICE_CARD_XREF_TO_SUMMARY` 和 W-19；所有判定狀態、持有和候選共用一句，不分 unusable 版和 gap 版。定稿字面不寫進本 ADR，單一來源見補充二 補二 4（RC-1058） | 補充二 補 2.2、補 2.5 | W-21 小 PR |

- **補 3.12 補充二前提查證狀態的更新**（RC-1059）：
  - 補充二 補 2.4「前提的查證狀態」裡「(2) 的 `unusable` 部分、(3)」那一點，狀態更新為：W-21 小 PR 將以 F-T16 新增斷言鎖住（RC-1059）。W-21 小 PR 合併後，以這兩條斷言為準。
  - 補充二 補 2.8 F-T16 的斷言新增兩條（RC-1059；第一條的斷言依據依 RC-1072 更正）：
    - 判定為 `unusable` 時（未知值由 F-2 補）：資料不足卡的決策卡主視圖，含現行不可用說明第一行的逐字內容（以 `buildDecisionCardUnusableBarsLine1(KEY_LEVELS_LADDER_RUNG_CLOSE, KEY_LEVELS_STOP_CARD_TITLE)` 的回傳值做斷言；渲染處 `app/position/[symbol]/DecisionCard.tsx:573-577`，顯示條件 `:427-433`）。不另外斷言第二行不出現，免得把較少的揭露鎖死；
    - 所有判定狀態：決策卡和操作摘要對資料不足卡的標題，都逐字等於 `HELD_ACTION_LABELS.insufficient_data`，小字都逐字等於 `INSUFFICIENT_DATA_NO_EVALUATION`。
  - 這兩條任何一條不成立，依補充二 補 2.4「本點失效，先回報風控」處理。它們屬於 F-T16，受 K-16 保護。

### 補三 3. Consequences（後果）
- 好處：
  - 部位已經超過使用者自訂上限時，資料不足卡的主視圖會揭露，不再只出現在收合的區塊裡；本補充是資料不足卡唯一在主視圖揭露上限的地方（RC-1066）；
  - 決策卡四種 kind 中，有建議卡的三種，上限揭露一致；
  - 不用新字面；`buildLimitNotices` 的邏輯不用改，只放寬型別；
  - D-3 以 kind 明列，不依賴後端「不會給出 `insufficient_data` 而 advice 不是 null」的現行行為。
- 壞處：
  - 要動決策卡，並更新資料不足卡的快照；
  - `usable` 欄多一個例外；
  - 剩餘風險：
    - 違規句和「資料不足」出現在同一張卡上（中間隔著數字格），可能被讀成「因為違反才資料不足」；
    - 主字位的「本次不提供操作評估」和 2-O 的「上限無法評估」都用了「評估」，也有混讀的可能。
    
    風控判定先不處理，由實機驗收觀察：qa-e2e 在 375 和 1280 兩種寬度，各截一張含違反和無法評估的資料不足卡，送風控看。風控判斷需要時，退回 creative-lead 起草，再走逐字審。起草限制：不得宣稱上限檢查和資料不足互相獨立，不得淡化違反，不得指路；
  - 主視圖 2-O 的計數可能比清單上「無法評估」的條數少：第 5 條依 C-5、D-4 不計入 2-O；判定為 `unusable` 時，後端判為通過的第 4 條在清單上標示無法評估，2-O 也不計入（另案列管，RC-1078）。資料不足卡沿用 held、candidate 的這兩項現行行為；
    - （自 RC-1078 小 PR 合併起另依補充四 補 4.5）
  - 補充二補 2.4、補二 3、補二 4 各有一處，會在小 PR 合併後被本補充取代，閱讀時要對照兩份補充。

### 補三 4. 未決事項
- `unusable` 時，主視圖 2-O 不計入前端降成無法評估的第 4 條（補 3.4 前提 (3)）：風控已另案列管（RC-1078），交 tech-architect 評估；不在本補充的範圍，也不擋本補充的小 PR。
  - （RC-1078 的處置見補充四）
- qa-e2e：照補三 3 和 RC-1070 第 7 點截圖，送風控觀察。
- 後合併的 PR（本補充小 PR、F-3、W-21 小 PR 之一）：補 F-T17 的 `gap` 案例，或重送快照 diff。

## 補充四：判定為 unusable 時，決策卡主視圖 2-O 計入清單上降成無法評估的第 4 條（RC-1078）

- 狀態：proposed（隨本 ADR；本 ADR 轉 accepted 時一併生效）
- 日期：2026-11-30
- 決策者：tech-architect 草案；risk-compliance-officer 審查，有否決權（RC-1110～RC-1127，APPROVE_WITH_NOTES；即 2026-10-26 T1 對 2-O 觸發條件的重審）；CEO 隨本 ADR 核可；風控判定為加嚴揭露，不需要 CEO 裁定，已知會 CEO（RC-1121）
- 來源：
  - [RC1078] `work/reviews/2026-11-30-ADR-0045補充三第三版核對-RC1071至RC1079-風控.md` 的 RC-1078
  - [DL1065] `work/reviews/2026-11-30-RC-1065前提1書面確認-dev-lead.md` 第 2、4 點
  - [C5] `work/reviews/2026-10-26-風控五項整改字面逐字審-風控.md` 的 2-O 定稿、C-5、T1
  - [RC111x] `work/reviews/2026-11-30-RC-1078評估與補充四草案審查-RC1110至RC1122-風控.md` 的 RC-1110～RC-1122
  - [補三] 本 ADR 補充三的補 3.4、補 3.7、補三 3
  - [DLP1] `work/reviews/2026-11-30-RC-1078前提P-1書面確認-dev-lead.md`
  - [RC112x] `work/reviews/2026-11-30-補充四審查補件-P-1與A1A2-RC1123至RC1127-風控.md` 的 RC-1123～RC-1127
- 本補充不改正文、補充一、補充二、補充三的文字。衝突時以本補充為準。本補充引用的前端程式路徑都相對於 `apps/stock-desk/frontend/`；後端程式路徑寫成從 repo 根目錄起算的完整路徑。

### 補四 1. Context（背景）
1. 2-O 的計數只看後端狀態：`id !== "kelly_fraction"` 而且 `status === "not_evaluable"`（`app/lib/limitNotices.ts:97-99`）。第三個參數 `barsUnusable` 只用來隱藏違規句的數值（RC-960，`:94`、`:104`、`:109`），不影響 2-O。
2. 判定為 `unusable` 時，上限清單把 id 為 `per_trade_loss` 的第 4 條，在 violated 以外的任何狀態下都標成「無法評估」，並附 W-14a（`app/position/[symbol]/LimitsCheckList.tsx:55-58`、`:72`、`:75-81`）。後端判為 `passed` 的第 4 條因此在清單上是「無法評估」，2-O 卻不計入它。
3. 只有第 4 條是這種情形時，held、candidate 的決策卡主視圖完全沒有上限區塊（`app/position/[symbol]/DecisionCard.tsx:471-474`、`:586`）。補充三小 PR 合併後，`no_action` 也一樣。2-O 是為了防止讀者把「沒提到」讀成「通過」而採用的（2026-10-26）；這裡的誤讀會讓讀者以為單筆風險在上限內，也就是多承擔風險。
4. 本 ADR 的正文、補充一、補充二都沒有核可過「2-O 不計入第 4 條」；補充三只把它記為現行行為並另案列管（補 3.4 前提 (3)，RC-1078），也不是核可。5.1 的 cap 4 列只規範清單；RC-960 只規範違規句的數值。

### 補四 2. Decision（決策）
- **補 4.1 計數**：決策卡 2-O 計入的上限，是下列兩類的聯集，每一條最多計一次：
  (a) 現行：id 不是 `kelly_fraction`，而且 `status === "not_evaluable"`；
  (b) 新增：`buildLimitNotices` 的第三個參數為 true，id 等於 `VOLATILITY_CAP_ID`，而且狀態不是 `violated`（A2，風控 RC-1111 選定；和 `app/position/[symbol]/LimitsCheckList.tsx:58` 的分類一致）。
  - 狀態為 `violated` 的第 4 條照舊走 2-V／2-M，數值照 RC-960 隱藏，不計入 2-O。
  - 第 5 條依 C-5、D-4 照舊以 id 排除。
- **補 4.2 C-5 讀法修訂**：2026-10-26 C-5 的「2-O 只要有至少 1 條 not_evaluable 就顯示」，讀為「至少 1 條符合補 4.1 的上限」。2-O 字面、位置、字級、有沒有違反時的兩個版本都不變，不新增字面。
- **補 4.3 單一來源**：判定只寫在 `buildLimitNotices` 內，第 4 條只用 `VOLATILITY_CAP_ID` 辨識。觸發的布林值，就是現行隱藏 RC-960 數值的同一個第三參數，不另外新增參數。held、candidate、`no_action`（補充三小 PR 合併起）一體適用。
- **補 4.4 判定狀態**：`usable`、`empty`、null 時，2-O 的計數和現行逐字相同。`gap` 由 F-3 負責、未知值由 F-2 依 K-12 負責：在清單把第 4 條標成無法評估的同一組狀態下，讓第三參數為 true。
- **補 4.5 對既有條文的影響**（自本補充小 PR 合併起）：
  - 補充二 補 2.8 F-T16「5.1 最後一列五個元素各自有沒有出現，都和 `usable` 時相同」：`LimitNoticeBlock` 一項改為單向。判定為 `unusable`（含 F-3、F-2 擴及的狀態）時，`usable` 時有出現的，照樣要出現；`usable` 時沒有出現、但符合補 4.1 (b) 的，要出現，而且只多出 2-O。測試要依 fixture 斷言確定的有或沒有，不得寫成可有可無。其他四個元素照舊和 `usable` 時相同。
  - 補充三 補 3.7 F-T17「都沒有違反、也沒有無法評估的那組」，其中「無法評估」依補 4.1 的分類判斷：判定為 `unusable` 時，第 4 條不是 `violated` 就算無法評估，該 fixture 在這些判定狀態下不屬於「都沒有」那組，改依 F-T18 斷言 1 驗證。F-T17 的其他斷言（含和對照卡相同、包含關係、不得斷言條數相等）照舊。
  - 補充三 補 3.4 前提 (3)、補 3.7 F-T17 包含斷言的括號、補三 3 壞處裡第 4 條這個成因，在決策卡和清單同時判定 `unusable` 時不再成立；第 5 條的成因照舊，F-T17「不得斷言兩邊條數相等」保留。
  - tech-writer 加六行註記，不改原文，送風控核對：補充二 補 2.8 F-T16「五個元素」那一點、補充三 補 3.4 前提 (3)、補 3.7 F-T17 包含斷言那一點、補 3.7 F-T17「都沒有違反、也沒有無法評估」那一點、補三 3 壞處「主視圖 2-O 的計數可能比清單上……」那一點，各加「（自 RC-1078 小 PR 合併起另依補充四 補 4.5）」；補三 4 第一項加「（RC-1078 的處置見補充四）」。
  - 不是 5.1「`usable` 逐字不變」或 F-T7 的例外。
- **補 4.6 PR 歸屬**：獨立小 PR，不併進補充三小 PR、W-21 小 PR、F-3，先後不限，後合併的那支 rebase 後補齊 F-T18 案例。
- **補 4.7 合併前提 P-1**：凡是決策卡 `showUnusableBarsNotice` 為 true，清單的 `barsUnusable` 也是 true。不成立時本補充暫停，退回 tech-architect 重評，不得只改 `limitNotices.ts` 就合併。
  - 查證狀態：dev-lead 2026-11-30 已書面確認成立（[DLP1]）。兩者在同一次 render 讀同一個 `dailyBarsUsability`（`app/position/[symbol]/page.tsx:147-155`、`:247-254`、`:614-620`；`app/position/[symbol]/AdviceCardView.tsx:256-261` 原樣傳給清單），`app/position/[symbol]/DecisionCard.tsx:428-433` 的條件只會更嚴。反方向不一定成立，見補四 3 的殘餘風險。advice 為 `insufficient_data` 或 null 時，`model.kind` 是 `no_price`，決策卡不建立上限區塊（[DL1065]；補充三 補 3.4 前提 (1)），不構成反例。

- **補 4.8 測試 F-T18**：
  - fixture：
    - held `hold`、candidate `add`，補充三小 PR 合併起加 `no_action`；
    - 第 4 條的狀態分 `passed`、`violated`、`not_evaluable`，另加一個型別聯集以外的值（`LimitStatus` 目前只有這三個值，`app/lib/types.ts:520`；以型別斷言注入，模擬執行期的未知值），斷言它和 `passed` 一樣計入 2-O，清單也標示無法評估；
    - 其他上限分無異常、另 1 條 `not_evaluable`、另 1 條 `violated`、第 5 條 `not_evaluable`；
    - 另加一組 `limits_check` 不含第 4 條 id。
  - 判定狀態：`usable`、`unusable`、`empty`、null、未知值（F-2 補）、`gap`（F-3 補）。
  - 斷言：
    1. `unusable`、第 4 條 `passed`、其他無異常：`notEvaluableNotice` 等於 `buildNotEvaluableLimitsNotice(1, false)` 的回傳值（不寫死字面），`hasAny` 為真；決策卡主視圖渲染 `LimitNoticeBlock`，不在任何 `<details>` 內。
    2. 同上，另有 1 條 `not_evaluable`：計數是 2。另有 1 條 `violated`：等於 `buildNotEvaluableLimitsNotice(1, true)`。
    3. `unusable`、第 4 條 `not_evaluable`：計數是 1，不重複計算。
    4. `unusable`、第 4 條 `violated`：不計入 2-O；2-V 的數值照 RC-960 隱藏。
    5. 只有第 5 條 `not_evaluable`：2-O 是 null（D-4 不變）。
    6. `usable`、`empty`、null：`buildLimitNotices` 的回傳值和 base 深度相等（逐字不變）。
    7. `held_replaced`、candidate 不可用分支（RC-950）：2-O 照樣出現。
    8. 頁面層級：2-O 計入的每一條，在清單上都標示「無法評估」（包含關係）。決策卡和清單都判定 `unusable` 時，2-O 的計數等於清單上 id 不是 `kelly_fraction` 的無法評估條數。
    9. 不含第 4 條 id 的那組：2-O 照現行計算，清單照 W-14b，不斷言主視圖有區塊。
    10. 原始碼掃描：`limitNotices.ts` 裡 `"per_trade_loss"` 只出現在 `VOLATILITY_CAP_ID` 的定義；不以 `index`、名稱或位置辨識第 4 條。
  - 既有的 `limitNotices.test.ts`、`decisionCard.test.ts`：斷言零刪除、零放寬。原本「`unusable` 時沒有上限區塊」的斷言或快照，要標成「行為變更（風控 RC-1078）」。

- **補 4.9 K 條款**（接在 K-25 之後）：
  - **K-26**：決策卡建立上限區塊時（held、candidate；補充三小 PR 合併起依補充三 D-3 含 `no_action`），`buildLimitNotices` 第三參數為 true（`unusable`；F-3 起含 `gap`，F-2 起含未知值），而且 id 為 `VOLATILITY_CAP_ID` 的上限狀態不是 `violated`，主視圖 2-O 就計入這一條，每條最多計一次；第三參數為 false 時，回傳值和現行深度相等。2-O 計入的每一條，清單上都標示無法評估（F-T18）。
  - **K-16 的保護對象擴及** F-T18、K-26。

- **補 4.10 失效條件**：下列任何一項發生，本補充失效，先回報風控：
  - 後端 `LIMIT_IDS` 的第 4 條 id 不再是 `per_trade_loss`，或 `VOLATILITY_CAP_ID` 改值；
  - 第 4 條的觀察值不再依日線、ATR 計算（和 RC-960 同一個失效條件）；
  - `LimitsCheckList` 在判定不可用時，對第 4 條的分類改變，或 RC-949 對 violated 的處理改變；
  - `LimitStatus` 的型別聯集（`apps/stock-desk/backend/app/advice/limits.py:68`、`app/lib/types.ts:520`）新增或改變值；
  - P-1 不再成立；
  - 2-O 字面改變，或第 5 條改成不以 id 排除。
  - 2026-10-26 T1 照舊適用：2-V／2-M、2-O 的觸發條件再變，就要同批重審。本補充本身就是 2-O 觸發條件的變更，風控核可本補充，就是這次的重審。

- **補 4.11 對實作的約束**（qa-reviewer 逐條核對）：
  - E-1：numstat 只能出現 `app/lib/limitNotices.ts`、測試檔，以及經風控核可 `-u` 的快照檔。`LimitsCheckList.tsx`、`DecisionCard.tsx`、`page.tsx`、`AdviceCardView.tsx`、`OperationSummaryPanel.tsx`、`riskRemediationWording.ts`、`adviceWording.ts`、`types.ts`、`apps/stock-desk/backend/` 零差異。
  - E-2：不新增、不修改任何字面常數。2-O 一律經 `buildNotEvaluableLimitsNotice` 產生。
  - E-3：第 4 條只用 `VOLATILITY_CAP_ID` 辨識，不靠名稱、`index` 或排列位置。
  - E-4：`buildLimitNotices` 不新增參數。補 4.1 (b) 的觸發，用的就是 RC-960 隱藏數值所用的同一個第三參數。
  - E-5：2-O 的計數用單一 `filter` 求出，不另外 concat 或 push。`violated` 的上限一律不計入 2-O。
  - E-6：`NOT_EVALUABLE_EXCLUDED_LIMIT_ID` 和 2-V／2-M 依狀態過濾（D-4）零差異。
  - E-7：不改寫、不複製後製 `card.limits_check` 的任何狀態值，`buildLimitNotices` 維持純函式。
  - E-8：第三參數為 false 時，回傳值和 base 深度相等（F-T18 斷言 6）。
  - E-9：`app/lib/limitNotices.ts:50` 的 `notEvaluableNotice` 說明、2-O 的過濾式和檔頭，改寫成反映補 4.1。註解本文用英文，旁邊加追溯標記，字串逐字為「風控 2026-11-30 補充四修訂 2-O 計數（RC-1078）；失效條件 T1、補 4.10」。
  - E-10：PR 說明附 P-1 的書面確認、`unusable` 快照的 `-u` diff，以及風控對補充四的核可紀錄。

### 補四 3. Consequences（後果）
- 好處：
  - 主視圖不再漏掉清單上已經標成無法評估的第 4 條，畫面和清單分類一致；
  - 不用新字面，只動 1 支檔，`usable` 零差異；
  - 資料不足卡自動一致。
- 壞處：
  - 2-O 的計數依賴前端判定，C-5 讀法修訂；
  - 第 4 條的分類在兩處各寫一份，靠 F-T18 斷言 8 防止漂移；
  - F-T16、F-T17 各多一個例外，閱讀時要對照三份補充；
  - 要更新 `unusable` 的快照。
- 殘餘風險：
  - 清單找不到第 4 條 id、改附 W-14b 時，主視圖仍可能沒有上限區塊；
  - 登記後後端依 S1 回 `advice=None`，這個情境只剩「前端判定比後端嚴」時才會出現；
  - P-1 的反方向（清單判定 `unusable`、決策卡第三參數為 false）時，清單仍可能多出第 4 條；依現行碼兩者同源（`app/position/[symbol]/page.tsx:147-155`、`:253`），只差在 bars 是空陣列或 `no_price`，預期不發生。

### 補四 4. 未決事項
- F-3、F-2：依補 4.4，讓第三參數在 `gap`、未知值時為 true，並補 F-T18 的對應案例。
- 後合併的 PR（本補充小 PR、補充三小 PR、F-3 之一）：rebase 後補齊 F-T17、F-T18 的案例。

## 補充五：F-2／F-3 分界與 F-2 判定的落地細節、`computeKeyLevels` 的判定來源、RC-768 常駐揭露，以及 RC-762／RC-763 的事實核對（RC-767、RC-768）

- 狀態：proposed（隨本 ADR；本 ADR 轉 accepted 時一併生效）
- 日期：2026-12-09（同日依風控 RC-1438 修訂；再依 RC-1452～RC-1459 補修；2026-12-11 依 RC-1550、RC-1568 補修；同日依 RC-1574、RC-1577 修訂 X-7 (c)、(g)，並依 F-3 任務單合併條件 7 補記補 5.10）
- 決策者：tech-architect 草案；risk-compliance-officer 審查，有否決權（RC-1430～RC-1438，APPROVE 附 required，沒有 VETO：補 5.1 選甲案、補 5.4 裁定；補 5.2 第 4、7～9 點已知悉，附條件，見 RC-1437；修訂版落檔核對 APPROVE（RC-1450），附 required 補修 RC-1452、RC-1453、RC-1455，五項未決經 RC-1455～RC-1459 確認，見 [RC145x]）；quant-researcher 已確認補 5.5（2026-12-09，一致）；CEO 隨本 ADR 核可。W-22 收在「詳細」內的殘留風險，由 CEO 2026-09-19 的既有責任歸屬涵蓋，不另外升級（RC-1431）。gap 版字面：風控以 RC-1490 逐字定稿 19 項、以 RC-1510 定稿 RC-860 改寫（兩次都是 APPROVE_WITH_CHANGES，沒有 VETO；落地條件 RC-1491～RC-1499、RC-1513～RC-1518，見 [RC149x]、[RC151x]）；RC-1550 補修落檔核對 APPROVE（RC-1560～RC-1569，[RC156x]）；RC-1568 補寫落檔核對 APPROVE（RC-1570～RC-1579，沒有 VETO，[RC157x]）；補 5.10 待風控看 diff（[F3單] 合併條件 7）
- 來源：
  - [RC76x] `work/reviews/2026-11-26-前端調整字面逐字審RC760至RC772-風控.md` 的 RC-762、RC-763、RC-765 第 4 點、RC-767、RC-768、RC-770 H1
  - [RC80x] `work/reviews/2026-11-26-RC772補起草逐字審RC800至RC809-風控.md` 的 RC-800、RC-802、RC-803、RC-804、RC-806、RC-808、RC-809
  - [RC143x] `work/reviews/2026-12-09-ADR-0045補充五審查-RC1430至RC1438-風控.md` 的 RC-1430～RC-1438
  - [RC145x] `work/reviews/2026-12-09-ADR-0045補充五修訂版落檔核對-RC1450至RC1462-風控.md` 的 RC-1450～RC-1459
  - [Q55] `work/reviews/2026-12-09-ADR-0045補5.5偽陰性句核對-quant.md`
  - [TA1209] `work/reviews/2026-12-09-F-2與F-3開工評估與F-2任務單草稿-技術架構.md` 第四段第 1、3 點
  - [TA-F2] `work/reviews/2026-12-09-F-2停止回報TA裁決.md`（即 F-2 任務單檔尾「追加（12-09，TA 裁決）」T-1～T-6）
  - [F2單] `work/dispatch/2026-12-09-任務單-F-2-前端判定機制.md` 第 1a、1f 節
  - [DL1209] `work/reviews/2026-12-09-Bar.date格式查證-dev-lead.md`
  - [FE-TWII] `work/reviews/2026-12-09-TWII與gap面板渲染查證-frontend.md` 第 1、2 題
  - [DL-TWII] `work/reviews/2026-12-09-TWII後端行為查證-dev-lead.md`
  - [RC151x] `work/reviews/2026-12-09-RC-860改寫逐字審-RC1510至RC1519-風控.md` 的 RC-1510～RC-1519（RC-860 改寫定稿 RC-1510；測試寫法、負面清單、RC-863 調整、落地條件、失效條件、正文第 190 行改寫：RC-1513～RC-1518）
  - [RC149x] `work/reviews/2026-12-09-F-3疑似跳空gap版字面逐字審-RC1490至RC1502-風控.md` 的 RC-1490～RC-1502（19 項定稿表 RC-1490；落地條件 RC-1491～RC-1499；自我更正 RC-1502）
  - [RC148x] `work/reviews/2026-12-09-ADR-0045補充五補修落檔核對-RC1480至RC1488-風控.md` 的 RC-1480～RC-1488
  - [RC154x] `work/reviews/2026-12-09-W-e原因句逐字審-RC1540至RC1550-風控.md` 的 RC-1540、RC-1550
  - [RC156x] `work/reviews/2026-12-11-RC1550補修落檔核對-RC1560至RC1569-風控.md` 的 RC-1560～RC-1569（RC-1568：本次補寫事項的追蹤）
  - [RC157x] `work/reviews/2026-12-11-RC1568補寫落檔核對-RC1570至RC1579-風控.md` 的 RC-1570～RC-1579（RC-1574：X-7 (c) 已達成；RC-1577、RC-1579：X-7 (g) 後半句）
  - [F3單] `work/dispatch/2026-12-11-任務單-F-3-疑似跳空gap.md`（「TA 解讀」T-1～T-8；檔尾「追加（12-11，TA 裁決）」節：T-2 修正版、停止條件 9 修正版、H-9～H-12、對實作的約束）
  - [TA-T2] `work/reviews/2026-12-11-F-3-T-2價格解析裁定-技術架構.md`
  - [DL-SER] `work/reviews/2026-12-11-後端價格序列化格式查證-dev-lead.md`
  - [FE-F3] `work/reviews/2026-12-11-F-3實作交件-frontend.md`
  - [TA-F3] `work/reviews/2026-12-11-F-3實作交件三點裁定與ADR-0045補記清單-技術架構.md`（T-7 圖下註記、I-1、疑點 3、`ENTRY_RANGE_QUALIFIER` 的裁定）
  - [RC109x] `work/reviews/2026-11-30-ADR-0045補充三落檔核對-RC1090至RC1094-風控.md` 的 RC-1092、RC-1093
  - [RC111x] `work/reviews/2026-11-30-RC-1078評估與補充四草案審查-RC1110至RC1122-風控.md` 的 RC-1115
  - [RC114x] `work/reviews/2026-11-30-ADR-0045補充四落檔核對-RC1140至RC1144-風控.md` 的 RC-1141、RC-1143
  - [RC92x] `work/reviews/2026-11-30-ADR-δ-F-1畫面字面逐字審-RC920至RC934-風控.md`（F-1 unusable 版字面的定稿出處）
  - [RC95x] `work/reviews/2026-11-30-W-14c字面逐字審-RC953至RC959-風控.md`（W-14c）
  - [RC101x] `work/reviews/2026-11-30-W-19字面逐字審-RC1010至RC1019-風控.md` 的 RC-1011、RC-1012 附記、RC-1017 第 7 項
- 本補充不改正文、補充一～四的文字；例外是正文 1.6（第 190 行）、5.1 進場觀察列、6.2 F-T9 三處「RC-860」所指的字樣，2026-12-11 依 RC-1518 修訂（讀法見補 5.7 (d) 第 10 點）。衝突時以本補充為準；本補充沒寫到的，照正文和補充一～四。前端程式路徑都相對於 `apps/stock-desk/frontend/`；後端程式路徑寫成從 repo 根目錄起算的完整路徑。

### 補五 1. Context（背景）

1. **RC-768 和 5.1 衝突**：RC-768 把「台股正常狀態下，關鍵價位面板有一句常駐揭露」列為 H1（F-3）的合併條件，理由是偵測上線之後，「偵測到」時有說明、「沒偵測到」時不說話，這個沉默會被讀成「檢查過了，沒有公司行動」。5.1 規定關鍵價位面板在 `usable` 時「不變」，F-T7 也要求 `usable` 時逐字和現況相同。正文和補充一～四都沒有處理這個衝突。
   - 事實更正（RC-1430）：這句常駐揭露的字面，風控已經在 RC-804（2026-11-26，[RC80x]）另擬定稿。本補充初稿的來源清單漏列 [RC80x]，所以誤寫成「待 creative-lead 起草」。
2. **F-2、F-3 分界**：5.3 只列了 F-2、F-3 各自的大項。F-2 任務單草稿（[TA1209] 第三段）有三處是 TA 的解讀：`market` 參數歸 F-3、各測試的 gap 部分歸 F-3、unusable 原因的 code 格式（[F2單] 第 1a、1f 節標為「TA 解讀」）。1.3 已經寫明 V-1、V-2 要檢查 open，但現行 `app/lib/dailyBarsUsability.ts:41-47` 只查 close、high、low（Context 1）。
3. **`computeKeyLevels` 的判定來源**：現行 `computeKeyLevels(bars)` 在內部呼叫 `evaluateDailyBarsUsability(bars)`（`app/lib/keyLevels.ts:108`），呼叫端有四個：
   - `app/position/[symbol]/page.tsx:170`（`entryLevels`，進場觀察用）；
   - `app/position/[symbol]/DecisionCard.tsx:370`；
   - `app/position/[symbol]/KeyLevelsPanel.tsx:497`（面板）；
   - `app/position/[symbol]/KeyLevelsPanel.tsx:726`（`buildKeyLevelsFooterItems`）。

   頁面另外在 `page.tsx:147-150` 算一次判定。只有 V 規則時，判定只看 bars，重算不會得出不同結果。F-3 加入只限台股的 G 規則後，判定還要看 `market`。可是 `KeyLevelsPanel` 的 `market` 是選填 prop，`buildKeyLevelsFooterItems` 沒有 `market` 參數，漏傳就會被當成非台股、不判 gap。這不符合 RC-767「四處讀同一個結果，不得各自重算」。
4. **RC-76x、RC-80x 的事實核對**（RC-768：「ADR-δ 落檔時，由 quant 和 TA 只核對事實」；RC-80x 部分依 RC-1433 補列）：
   - RC-762 的出現條件要求「可疑的那一對落在面板實際會用到的日線範圍內（`RANGE_BARS = 252`）」。但 1.2 是整批判定，1.6 規定 `gap` 時一律回 null。`/api/bars` 預設回看 540 個日曆天（`apps/stock-desk/backend/app/api/bars.py:87`、`app/lib/api.ts:293`），推估約 370 個交易日，比 252 多，所以兩者會實際分歧。風控已經在 RC-1432 改了出現條件（補 5.4 第 1 點）。
   - RC-763 第一行以「`computeKeyLevels` 整體回 null」為前提，和 1.6 一致。
   - RC-763 的理由和 RC-770 H1 第 6 項，都以「股數參考照常顯示」為前提。5.1 數量區間列規定 `gap` 和 `unusable` 一樣，一律不顯示數量區間、改顯示 W-5。風控已經在 RC-1434 裁定（補 5.4 第 2 點）。
   - RC-763「不隱藏任何動作，只加註」的前提也不成立：5.1 規定 `gap` 時，持有非防禦型的標題換成 W-4 gap 版，候選卡的組成句換成 W-10 gap 版。偏差方向是保守的，防禦型照樣保留，quant δ-4「偽陽性收起停損訊號」仍然不會發生。只記錄更正，不改字面（RC-1435）。
   - RC-762 偽陰性句「隔得越久，連分割也可能偵測不到」：風控在 RC-762 寫明這是推論，要求請 quant 確認。quant 已經在 2026-12-09 回「一致」（補 5.5，[Q55]）。
   - **RC-804**（RC-768 常駐揭露句的定稿，即 W-22）有兩處前提和現況不符：
     - 出現條件寫了「跳空、但可疑的那一對落在本面板範圍外時也顯示」。在 1.2 整批判定下，這種情形不會發生。
     - 位置寫的是「緊接 R7 之後，在主視圖內」。但 R7 從 CEO 2026-09-19 起就收在面板 `<details>` 內（`app/position/[symbol]/KeyLevelsPanel.tsx:594-603`），兩項要求互相矛盾。風控在 RC-1431 更正為以「緊接 R7」為準。
     - 字面本身，風控用整批判定重新核對過，仍然成立（RC-1430）。
   - **RC-803**（`:110` 位階條件頁尾）寫了「台股日線在本條所用範圍內」。RC-803 自己訂了回審條件：「拒算範圍不等於本條所用的 252 根時，要退回」。整批判定已經觸發這一條：可疑對在 252 根之外時，位階照樣無法判定，頁尾卻沒有任何一項理由符合（RC-1433）。
   - **RC-800**（技術分析區加註）的前提是「指標照常顯示」，已經被 5.1 的 gap 欄推翻（指標收起，附 W-1；RC-900 第 10 點）。如果照用，「指標數值可能因此失真」和「放在一句結論之後」都會指向畫面上不存在的東西（RC-1433）。
   - **RC-806 第 2 點**（兩區範圍不一致時兩句共存）在整批判定下不會發生（RC-1433）。
   - **RC-808 PR-γ** 的第 2、3、4 點（RC-800；第 2 點依 RC-1452 補列）、第 6 點第 2 子項（「跳空但可疑對在本面板範圍外時顯示 RC-804」），都以上述被推翻的前提為前提（RC-1433）。
5. **RC-1092、RC-1093**：[TA1209] 第四段把它們列為待辦，但這個資訊已經過時。RC-1092 已經隨補充四的註記 commit 執行（RC-1141 核對，現在的第 1031 行）。RC-1093 已由 RC-1115 撤回，改由補 3.7 F-T17 包含斷言底下的註記處理（現在的第 1189 行；RC-1143 確認這樣處理完整）。
6. **F-2 開工前的停止回報與 TA 裁決**（[TA-F2]）：裁決以 T-1～T-5 附在 F-2 任務單檔尾，F-2 依此實作。其中原因列表的落地方式（判定物件只帶 `status`）、V-3 的檢查前提與歸屬、field 排序，和本補充的草稿版本不同；草稿的 V-3 歸屬也和裁決已核可的既有斷言 E-1 矛盾。本補充以 T-1 為準。T-6 另要求本補充補記 F-T7 的範圍（T-3）、V-5 的日期格式前提（T-4）和 `Number.parseFloat` 殘留（T-5 第 5 點）。dev-lead 隨後查證了 `Bar.date` 的真實格式（[DL1209]）。

### 補五 2. Decision（決策）

**補 5.1 RC-768 常駐揭露：風控選甲案（RC-1430），W-22 就是 RC-804 定稿**
- **裁定**：風控選甲案（RC-1430），寫成 5.1 的例外。
  - 5.1 關鍵價位列的 `usable` 欄改成：「不變；但符合本點條件時，多一句 W-22」。
- **W-22 字面**：就是 RC-804 定稿，不另外起草。
  - 字面的單一來源是 [RC80x] RC-804。本 ADR 不重抄全文，比照補充二對 W-21 的做法。
  - 組字方式照 RC-804「組字方式」那一點：前綴字面，加上 RC-762 偽陰性句常數，再加後綴字面。偽陰性句只有一份常數，不會漂移（RC-1430、RC-1436）。
- **顯示條件**（全部成立才顯示）：
  - (1) 判定狀態是 `usable`；
  - (2) 符合 G 規則的適用條件（1.2 第 3 步、G-5）。判斷式只寫一份，放在 `app/lib/dailyBarsUsability.ts`，G 規則、RC-762 的出現條件（補 5.4 第 1 點）和 W-22 都呼叫它；
  - (3) 面板走的是有計算結果的分支。
- 不論 `anchorSource`（含 holding-unknown）、`stopHidden`、`adviceInsufficient` 是什麼值，都照上面的條件顯示。
- **不顯示**：`unusable`、`empty`、null、`gap`、未知值。
  - `gap` 時，由面板 W-2 下方的 RC-762 偽陰性句承擔揭露。
  - G-5 的 ^TWII 照共用判斷式不顯示。這點是必要的：^TWII 沒有偵測，第一分句會不實（RC-1430）。
- RC-804 原本的出現條件「跳空但可疑對在本面板範圍外時也顯示」，在 1.2 整批判定下不會再發生，刪除（RC-1430）。
- **RC-804 在整批判定下仍然成立**（風控核對，RC-1430）：
  - 「本面板所用的日線」就是傳進面板、拿去判定的那一整批（補 5.3）；
  - 第一分句是充分條件的說法，仍然為真。面板實際上更常拒算，偏差方向是保守的；
  - 「這些事件」的範圍由前綴限定在本面板的日線內。
- **位置**（RC-1431）：放在面板 `<details>` 內，緊接在 `KEY_LEVELS_HEADER_UNADJUSTED_NOTICE`（R7）之後。
  - RC-804「在主視圖內」是風控自己的前提錯誤，在 RC-1431 更正。理由有三：
    - 主題和 R7 相同；
    - CEO 2026-09-19 §4.1 把同類句子排除在主視圖之外；
    - 會把「沒說話」讀成「檢查過了」的人，是看過 gap 狀態的人，而 gap 狀態下 W-2 和偽陰性句都在主視圖。
  - 不重開 CEO 2026-09-19 的裁定，coordinator 不必確認裁定範圍，也不用升級 CEO。
  - 實作條件見補 5.7 (a) 第 7 點和 X-12。
- **殘留風險**：`usable` 時主視圖不揭露偵測的限制。這和 R7 收進「詳細」是同一類，風控 2026-09-19 的否決紀錄延伸涵蓋，責任歸 CEO，不是新的升級事項（RC-1431）。
- **suggested（low，RC-1431）**：面板的 `<details>` 比照頁尾加上 `print-expand`，列印和另存 PDF 時才會輸出。不是合併條件。
- 這是 5.1「`usable` 逐字不變」和 F-T7「`usable` 時逐字和現況相同」的例外，只限這一句。`KEY_LEVELS_HEADER_UNADJUSTED_NOTICE`、`KEY_LEVELS_BASIS_UNADJUSTED_XREF`、`CURRENT_DRAWDOWN_DESCRIPTION_3` 照 RC-762 逐字不變。
- 理由：偵測上線，就改變了「沒說話」的意思。這是本 ADR 造成的行為改變，不是現行缺陷，所以只能由 F-3 一起帶進來，不得比 F-3 早。偵測還沒上線時，這句話不成立。在 `usable` 狀態下一句揭露都沒有，就是隱藏不確定性（RC-1430）。
- 乙案（撤回常駐揭露）：未採用（RC-1430）。
- W-22 不得在 F-3 以外的 PR 實作。

**補 5.2 F-2、F-3 分界與 F-2 判定的落地細節**（補充 5.3；第 4、7、8、9 點即 [TA-F2] T-1、T-4、T-3、T-5 第 5 點的 ADR 版）
1. **`market` 參數歸 F-3**（即 [F2單] 第 1f 節）：第 4 節的簽名 `evaluateDailyBarsUsability(bars, market)` 由 F-3 和 G 規則一起加入。`market` 是必填參數，型別用 `Market`。F-2 維持 `evaluateDailyBarsUsability(bars)`，不得加入 G 規則或 `market`。
2. **測試的 gap 部分歸 F-3**：F-T2、F-T5（含 (g)）、F-T6 的 gap 和 G 規則案例，以及 F-T4 全部、F-T9 全部，都由 F-3 補。F-2 的 golden fixture 裡，判為 `usable` 的案例不得有任何相鄰兩根收盤變動超過 11%，免得 F-3 加入 G 規則後改變既有案例的預期。
3. **版本號**：`BARS_VERDICT_VERSION = "bars-verdict-v1"` 由 F-2 匯出。版本號對應的是第 1 節的規範，不是某一支 PR 實作到哪裡。F-2 只實作規範的一部分，F-3 補上 G 規則，第 1 節的條文沒有變，所以不屬於 1.5 (c) 的「判準變動」，版本號不升。前提是第 2 點成立：F-3 不改變 F-2 任何既有 fixture 案例的預期。
4. **unusable 原因列表**（落實 1.1「`unusable` 附原因列表，每筆含 date、field、code」；即 [F2單] 第 1a 節和 [TA-F2] T-1）：
   - **前端落地方式（採 A）**：
     - 前端判定物件 `DailyBarsUsability` 只帶 `status`。F-2 時固定為 `{ status: "usable" } | { status: "unusable" } | { status: "empty" }`，任何一種都不得帶 `status` 以外的欄位。
     - 原因列表由同檔 `app/lib/dailyBarsUsability.ts` 匯出，名稱與簽名固定：
       ```ts
       export type BarsViolationCode = "V-1" | "V-2" | "V-3" | "V-4" | "V-5";
       export type BarsViolationField = "open" | "high" | "low" | "close" | "volume" | "date";
       export interface BarsViolation {
         readonly date: string;
         readonly field: BarsViolationField;
         readonly code: BarsViolationCode;
       }
       export function listBarsViolations(bars: readonly Bar[]): readonly BarsViolation[];
       ```
     - **單一實作**：`evaluateDailyBarsUsability` 由 `listBarsViolations` 推出：0 根 → `empty`；列表非空 → `unusable`；否則 → `usable`。不得有第二份 V 規則掃描。
     - 理由：1.1「前後端同名」指的是四個狀態的名稱；2.3 回應層級 `bars_verdict` 的結構只約束後端 API，後端回應照 2.3 帶原因列表，本點不改。過渡期前端沒有任何呈現面讀原因（本 ADR 不定字面，第 3 節禁止顯示原始代號），把列表放在判定物件外，從結構上防止它流進元件 props。
     - `gap` 的可疑對列表是呈現輸入（W-1～W-3 的 `{d}`、`{x}`、`{k}`），放不放進判定物件由 F-3 另定，不受本點拘束。
   - `code` 是 "V-1"～"V-5" 的字串，含連字號。
   - 全部違反都列出，不得在第一筆違反時就提早返回。每筆代表一個（bar、code、field）組合，不重複。0 根和 `usable` 的批次都回 `[]`。
   - **排序固定**：先依該根在輸入陣列的索引遞增，再依 code 編號遞增（V-1 < … < V-5），最後依 field，順序固定為 open → high → low → close → volume → date。
   - **產生規則**：
     - V-1：open、high、low、close 各自用和 `computeKeyLevels` 相同的 `Number.parseFloat` 解析（見第 9 點），結果不是有限數 → 該欄一筆 V-1。
     - V-2：只在該欄通過 V-1 時才檢查，≤ 0 → 該欄一筆 V-2。同一欄不會同時有 V-1 和 V-2。
     - V-3：只在該根四個價格都通過 V-1 時才檢查；V-2 有沒有通過不影響。下面三項各自判斷、各自成一筆，等號放行：
       - high < low → field "high"；
       - open < low 或 open > high → field "open"；
       - close < low 或 close > high → field "close"。
       - 推論：high < low 時 [low, high] 是空區間，open、close 必定落在外面，所以該根固定有三筆 V-3；列表內順序依上方「排序固定」為 open、high、close，V-3 不是排序的例外。
       - 例：只有 open 是 "0"、其他正常時，記 `{field:"open", code:"V-2"}`、`{field:"open", code:"V-3"}` 兩筆（[TA-F2] E-1）。
     - V-4：`typeof volume === "number" && Number.isInteger(volume) && volume >= 0` 不成立 → 一筆 V-4，field "volume"。任何字串（含 `""` 和數字字串）、undefined、null、NaN、Infinity、1.5、負數都違反；**0 合法**（照 1.3 V-4「≥ 0」原文）。
     - V-5：照第 7 點。每根最多一筆，field "date"。
   - `date` 欄：該根的 `date` 是字串就原樣放入，不正規化；不是字串就放 `""`。
   - **使用限制**：非測試檔裡，只有 `app/lib/dailyBarsUsability.ts` 可以呼叫 `listBarsViolations`。原因列表不得傳進任何元件 props；code、field 都不得渲染到畫面上，包括 aria-label、title（RC-765 第 4 點擴及 `unusable`）。除了 `BARS_VERDICT_VERSION`，該檔不新增匯出字串常數；若新增，F-T1 九詞鎖一併涵蓋。
   - 這份列表和 2.4 的 `daily_bars_unusable` 是不同層級：前者是判定內的逐筆原因，後者是整卡的原因代號。
   - **前後端對齊**：golden fixture 每個案例記錄 `status`，`unusable` 時再記完整的原因列表。登記後，後端 2.1 的原因列表和 2.3 回應裡的原因列表，以同一份 fixture 做契約測試，code、field、產生規則和排序以本點為準（1.5 (a)）。
5. **V-1、V-2 含 open**：1.3 已經寫明。F-2 必須把 open 寫進 V-1、V-2 的檢查，不得以「V-3 已經隱含涵蓋 open」為由省略：非有限的 open 要記成 V-1，不得記成 V-3。F-T3 要有 open 的逐條正反例。
6. **G-5 的 ^TWII**（已查證；TA 2026-12-09 裁定）：
   - 查證結果：前端路由不檢查代號格式，個股頁可用 `/position/%5ETWII?market=TW` 開啟；站內沒有連結；搜尋框的 pattern 擋 `^`，目錄候選不擋（[FE-TWII]）。後端 `/api/bars`、`/api/signals`、`/api/advice` 對 `^TWII` 走個股 TW 路徑，准入放行，和指數路徑共用 cache 鍵，cache 有資料時回 `status="ok"` 帶 yfinance 指數 bars；advice 會出候選建議卡；個股路徑寫入的 attempt 可能讓指數路徑延後更新最長 1 小時（[DL-TWII]）。
   - 裁定：照 ADR-0047，個股路徑准入拒絕 `^` 開頭代號（TW、US 都適用）。三支 endpoint 對 `^` 代號回 200 加 `insufficient_data`、`bars=[]`，reason 是 W-e 全文。
   - 因此個股頁對 `^` 代號拿不到 `status="ok"` 的 bars：頁面不計算判定（`page.tsx:147-149`），關鍵價位面板不掛載（`page.tsx:533`）。G-5 的 ^TWII 例外在個股頁上沒有適用對象，由後端准入保證，不由前端判斷。
   - 第 4 節的簽名照補 5.2 第 1 點，不重新評估。前端不得加代號參數或 `isIndex`，不得在路由擋 `^`，也不得在 `app/lib/dailyBarsUsability.ts` 寫任何 ^TWII 特判（X-15）。
   - 補 5.1「G-5 的 ^TWII 照共用判斷式不顯示」保留為規範，在個股頁上由本點涵蓋。
   - RC-1491（RC-803 改寫）、RC-1517（RC-860 改寫）的 ^TWII 失效條件，改寫成補五 5 新條文的寫法，經風控確認後生效（X-7 (f)）。理由：查證顯示路由打得開，但照 ADR-0047，^TWII 頁上沒有日線。規則條件和位階條件因為沒有日線本來就無法判定，RC-803 改寫的前段、RC-860 改寫的 B 段（「沒有可用日線時」）是實話；在沒有日線的頁面上，C 段的前提不會成立，不會因為 ^TWII 不判 gap 而變成不實（RC-1550）。
   - 生效時點（RC-1550 required 第 2 項）：上述改寫自 P-IDX（ADR-0047 後端 PR）合併進 `product/stock-desk` 起生效。在那之前，RC-1491、RC-1517 原本的失效條件（「^TWII 如果能用 `market=TW` 開個股頁」；逐字引自 RC-1491、RC-1517，依 RC-1565 第 2 點更正）視為已經觸發，RC-803 改寫、RC-860 改寫不得落地。P-IDX 被 revert，同樣視為觸發。
7. **V-5 的日期格式前提**（[TA-F2] T-4；落實 1.3 V-5）：
   - **查證結果**（[DL1209]）：`/api/bars` 的 `Bar.date` 一律序列化成 10 字元的 `YYYY-MM-DD`，不帶時間或時區。出處：`apps/stock-desk/backend/app/api/bars.py:71` 的 `isoformat()`；來源 `PriceBar.date` 是 pydantic `date`（`apps/stock-desk/backend/app/data/interface.py:60`）；快取讀回時經 `date.fromisoformat` 再輸出（`apps/stock-desk/backend/app/data/cache.py:589`）。因此 T-4 (a) 生效。
   - **規則**（只寫在 `app/lib/dailyBarsUsability.ts`）：
     - 格式合格的定義：`typeof date === "string"`，而且符合 `/^\d{4}-\d{2}-\d{2}$/`。不檢查曆法上是否合法，不得用 `Date` 解析。
     - 格式不合格 → 該根一筆 V-5。這是 TA 對 V-5 的解讀：無法確認日期遞增時判為違反，方向更嚴（fail-closed）。
     - i > 0、第 i−1 根和第 i 根都格式合格、而且 `date[i] <= date[i-1]`（字串比較）→ 第 i 根一筆 V-5，也就是記在索引較大的那一根。前一根格式不合格時不比較。
   - **同日重複**（[DL1209]）：後端回應保證非遞減，不保證嚴格遞增。live 非增量路徑不去重（`apps/stock-desk/backend/app/data/service.py:353-412`；`apps/stock-desk/backend/app/data/providers/yfinance.py:338` 的註解），`apps/stock-desk/backend/app/data/quality.py:66` 的 `_check_duplicates` 沒有接上任何呼叫端。上游回傳同日兩列時，回應會出現相鄰的相同 `date`。這種批次依 V-5 判 `unusable`；前端不得去重，也不得丟棄任何一根（1.3）。後端要不要在源頭去重或拒絕，屬於改變 API 行為的新規格，不在本 ADR 範圍，另案由 product-manager 給驗收條件後決定；即使後端日後去重，前端 V-5 照樣檢查（1.5 (d)）。
   - 風控已知悉，接受（RC-1437）：判為不可用的批次變多、日期格式不合格判 `unusable`，兩者都是 fail-closed。前端去重、放寬 V-5 這類放寬，都必須走 `bars-verdict-v2` 再送風控（同 RC-900）。
   - **格式前提失效時**（T-4 (b)；補五 5 列為失效條件）：`Bar.date` 不再保證是固定寬度 `YYYY-MM-DD` 時，實作者不得自訂解析，相關 PR 不得合併，直到 TA 以 ADR 補充明定規則。TA 訂規則時遵守：
     1. 正規化必須是 ADR 明文規定、純函式、全域定義的函式，只寫在 `app/lib/dailyBarsUsability.ts` 一處；
     2. 比較的單位是交易所時區下的交易日，和 2.9 (a-2)「轉成交易日」同一套規則；
     3. 無法解析 → V-5（fail-closed）；
     4. 不得對非 ISO 字串使用 `new Date(string)`，因為它的解析方式由實作環境決定；
     5. 不丟棄任何一根；
     6. golden fixture 必須收錄真實格式的樣本；
     7. 正規化如果需要市場資訊，會牴觸第 1 點「F-2 不加 `market`」，這時要升級裁決（V-5 延到 F-3，或 F-2 提前加參數），不在單一 PR 內自行決定。
8. **F-T7 的範圍**（[TA-F2] T-3；釐清 6.2 F-T7「`usable` 時逐字和現況相同」）：
   - F-T7 是 5.1 矩陣的**呈現**逐格測試：給定同一個判定狀態，該格畫面要和 base 逐字、逐結構相同。
   - 它不凍結「日線資料 → 判定狀態」的對應。所以下面兩件事都不違反 F-T7：
     - `[]` 從 `usable` 改歸 `empty`（1.2 第 1 步）；
     - 違反 V-3～V-5 的批次改歸 `unusable`。
   - F-T7 `usable` 格用的 fixture，必須在 bars-verdict-v1 下仍判為 `usable`。判不過時，修 fixture 的輸入（F-2 任務單追加 T-2「輸入修正」），不改預期輸出。
   - 補 5.1 的 W-22 是 F-T7 `usable` 格唯一的例外（F-3 起）。
9. **V-1 的解析方式與殘留**（[TA-F2] T-5 第 5 點）：
   - 前端價格解析沿用 `Number.parseFloat`，和 `computeKeyLevels` 一致。因此 `"12abc"` 這類「數字後接非數字字元」的字串會被解析成 12，通過 V-1。這是既有行為。
   - 登記後後端用 `Decimal` 解析，會拒絕這類值，前後端在這一點會分歧。F-2 不收緊；列為登記時要對齊的未決事項（補五 6）。日後要收緊，依 1.5 (c) 升版並送風控。
   - golden fixture 不得收錄這類字串，免得把前後端的分歧鎖進契約。
   - 風控接受這是過渡期的已知殘留，附三個條件（RC-1437）：
     - (a) 任何面向使用者的字面，都不得宣稱「已檢查所有價格」這類全面驗證；
     - (b) B-1 登記時要收掉這個落差，最晚在 F-4 之前；
     - (c) X-11 照做。

**補 5.3 `computeKeyLevels` 的判定來源**（採方案 A；落實 RC-767；F-3 實作）
- 簽名改成 `computeKeyLevels(bars, verdict)`，`verdict` 是必填參數，型別 `DailyBarsUsability`。函式內不再呼叫 `evaluateDailyBarsUsability`，改用窮舉 switch 讀 `verdict.status`：`usable` 繼續往下算；`unusable`、`empty`、`gap`、default（未知值）回 null（K-12）。第 4 節的 `bars.length === 0` 檢查保留。
- 判定只算一次：個股頁在 `page.tsx` 呼叫一次 `evaluateDailyBarsUsability(bars, market)`，把同一個物件傳給以下四處：
  - `entryLevels`；
  - `DecisionCard`：`barsUsability` 改成必填 prop，不再有預設的 null；
  - `KeyLevelsPanel`：新增必填 prop；
  - `buildKeyLevelsFooterItems`：新增必填參數。
- `KeyLevelsPanel` 用同一個判定選分支：`gap` 時顯示 W-2 和偽陰性句（1.6、5.1），其他回 null 的狀態照現行顯示 `KEY_LEVELS_NO_DATA_STATEMENT`。`buildKeyLevelsFooterItems` 在 `gap` 時回 []，和現行 null 分支相同（5.1「不計算」）。
- `DecisionCard` 的 R-2-a（`no_price` 時不呼叫 `computeKeyLevels`）不變。
- `computeKeyLevels` 內不得再保留第二道 V 規則或 G 規則的檢查。內部再判一次只會更嚴，結果是同一頁上，面板寫「沒有可用日線」，技術分析區卻照常顯示，又是另一種不一致。
- F-2 維持任務單草稿的做法：`keyLevels.ts:108` 改成窮舉 switch，內部仍呼叫只看 bars 的 `evaluateDailyBarsUsability(bars)`。只有 V 規則時重算不會得出不同結果，所以這段過渡期可以接受；F-3 合併時結束。

**補 5.4 RC-762、RC-763 的風控裁定，以及 RC-800～RC-808 的連帶影響**（RC-1432、RC-1433、RC-1434、RC-1435）
1. **RC-762（W-2）的出現條件**（RC-1432，修改後同意）：
   - 新出現條件（兩項都成立）：
     - G 規則適用，用和 W-22 同一個判斷式（補 5.1 (2)、X-6）；
     - 判定為 `gap`（1.2 整批：V 規則通過之後才判斷跳空）。
   - 刪除「可疑對要落在面板用到的 252 根內」這一條。
   - RC-770 H1 第 4 項改成：「非台股（含 G-5 例外）、`no_price` 時，H1 字面不出現；`no_action` 時沒有第二行。」
   - 新增正向測試，見補 5.8 F-T19。以後有人加回範圍過濾，測試就會變紅。
   - 風控核對了兩件事：
     - 「因此不計算關鍵價位」在整批判定下仍然是實話。拒算的原因就是這批日線裡有這樣的變動，而面板無法分辨是公司行動還是真實行情；
     - 單處版、多處版都沒有寫到 252、「近 N 根」、「區間」或「本面板使用的範圍」，gap 分支旁邊也沒有任何字面在講範圍。
   - 讀者可能看到一年多以前的 `{d}`。這是殘留，方向是多拒算、不會產生放心型輸出，風控接受（見補五 4）。
   - RC-762「`{d}` 格式沒有查證」那一點，已經由 [DL1209] 查證是 `YYYY-MM-DD`，結案。
   - W-2 的字面（單處版、多處版、偽陰性句）就是 RC-762 定稿，不重新起草。
2. **RC-763 的「股數參考照常顯示」前提**（RC-1434，修改後同意）：
   - RC-763 第一行（單處版、多處版）不變。
   - **股數**：
     - W-5a gap 版放在決策卡股數格；
     - W-5b gap 版放在操作摘要「詳細」內；
     - a、b 兩版都要做。
     - 數量區間和 `restoresComplianceWarning` 在 `gap` 時不顯示（5.1 數量區間列）。
   - **第二行**：
     - 持有防禦型：逐字用 RC-763 第二行 A 版（RC-809 已定案，B 版作廢）。這不是新句子。它和 W-5a gap 版之間的落差（一句說可能受影響，一句說不顯示），比照 RC-926 接受，方向偏謹慎；
     - 持有非防禦型、候選卡：用 W-11 gap 版，由 creative-lead 起草。
   - **所有 gap 版字面的共同禁止事項**：
     - 不得含「目前沒有可用的日線資料」。gap 不是壞值（RC-801、RC-900 第 4 點），用這句就是錯誤歸因；
     - 不得斷定是公司行動。在決策卡上，建議用「上述變動」回指 RC-763 第一行（RC-1434）。
   - **gap 版的完整範圍**：5.1 的「同左，gap 版」涵蓋的不只決策卡。完整清單見補 5.7 (b)。不得有任何一格在 `gap` 時沿用 unusable 版的字面（RC-1434）。
   - RC-770 H1 第 6 項改成：「第一行出現時，兩格的值確實是『—』；股數格顯示 W-5a gap 版，不顯示數量區間和 `restoresComplianceWarning`；第二行，持有防禦型是 RC-763 A 版，持有非防禦型和候選卡是 W-11 gap 版。」
   - 本點更正 [TA1209] 第四段第 1 點的說法：當時寫成兩版第二行一律改成 `_HIDDEN` 的 gap 版，沒有區分分支。
   - RC-763「不隱藏任何動作，只加註」的前提不成立，只記錄、不改字面（RC-1435，見補五 1 第 4 點）。
3. **整批判定對 RC-800～RC-808 的連帶影響**（RC-1433）：
   - **RC-803 退回 creative-lead 改寫**：
     - 方向是拿掉「在本條所用範圍內」這類範圍限定；
     - RC-700～RC-705 核可的原句逐字保留，當前綴；
     - 照 RC-803 的原則，不寫門檻數字、不寫「公司行動」；
     - 改完送風控逐字審。這是 F-3 的合併前提（X-7）。
   - **RC-800 作廢**：
     - 不得當 W-1 用，W-1 要重新起草；
     - RC-800「依消費端分別回傳 `{d}`、`{x}`、`{k}`」的要求一起作廢。可疑對列表只有一份，字面取最近一筆（1.1）。
     - 保留一條，轉給 W-1：`gap` 狀態下，整頁剛好出現 1 次 RC-762 偽陰性句常數，由面板 W-2 下方那一句承擔。所以 W-1 不得再含偽陰性句。
     - W-1 的行為要求：
       - (a) 不得指向 `gap` 時畫面上不存在的元素，例如指標數值、指標卡、一句結論（5.1 gap 欄，RC-1433）；
       - (b) 不含偽陰性句（同上）；
       - (c) 遵守第 2 點「所有 gap 版字面的共同禁止事項」，以及 RC-765 第 4 點的斷定語禁止；
       - (d) 要說明原因（見正文 Consequences 中 S1 下 `gap` 整卡資料不足那一點）；
       - (e) 不寫門檻數字，變動幅度只用 `{x}`（RC-1453）。
   - **RC-806 第 2 點作廢**：兩區範圍不一致的共存情形不會發生。e2e 改附「可疑對在 252 根之外」的截圖：面板顯示 W-2，技術分析區顯示 W-1。
   - **RC-802（動能、成交量頁尾兩句）在 `gap` 下不觸發回審**（RC-1459）：
     - RC-802 的回審條件是「技術分析區那時仍然顯示 RSI 和量能的數字」（[RC80x] RC-802）；
     - 5.1 的 gap 欄規定指標數值、疊加線、指標卡、一句結論都不顯示，條件不成立；保留的 K 線圖顯示的是原始價量，不是 RSI 或 z 值，不構成觸發；
     - RC-802 兩句照舊，不改字面；失效條件見補五 5。
   - **RC-808 PR-γ 的測試**：
     - 第 1 點：`ENTRY_RANGE_QUALIFIER` 改成 RC-803 改寫的定稿全文，其餘斷言照舊；
     - 第 2、3、4 點（RC-800）作廢，改由 W-1 定稿時另外訂（第 2 點「RC-800 單處版、多處版都 `toBe`」原本漏列，RC-1452 補正）；
     - 第 6 點第 2 子項改成「任何位置的 gap 都不顯示 W-22」；
     - 第 5 點（W-22 由偽陰性句常數組字）、第 7 點（負面子字串）保留，見 F-T20；
     - 第 8 點（RC-770 H1 第 1～8 點）照補 5.4 第 1、2 點的新條文（RC-770 H1 第 4 項、第 6 項），見 F-T21（RC-1452）。
4. 補 5.4 的裁定已經完成。以下各項經風控逐字審定稿之前，F-3 不得合併（X-7）：W-1、RC-803 改寫、W-3（RC-1457）、補 5.7 (b) 的 gap 版（16 項，含 W-14c；RC-1455）。
   - 定稿紀錄（2026-12-09）：上列 19 項照主案核可，逐字定稿以 [RC149x] RC-1490 定稿表為單一來源（見補 5.7 (b) 表前、(c)）；另新增 RC-860 改寫（RC-1494），定稿 RC-1510（全文見補 5.7 (c)）。各項落地條件見補 5.7 (d)；F-3 能否合併仍照 X-7。

**補 5.5 RC-762 偽陰性句在 G-3 下是否成立（TA 推論；quant 已確認一致）**
- 句子的三個部分逐一對照：
  - 「只比較相鄰兩根日線的收盤價」：G-2、G-3 只用原始收盤價、只比相鄰兩根。成立。
  - 「比例小的減資、配股可能偵測不到」：G-3 的門檻固定是 11%，嚴格大於。例如配股 10%，調整因子約 0.909，變動約 −9.1%；沒有同方向的真實漲跌疊加時，偵測不到。成立。
  - 「隔得越久，連分割也可能偵測不到」：TA 推論**成立，但它是「有可能」的說法**。
- 推論過程：
  - 兩根之間缺了 g 個交易日時（來源缺漏、快取跳過 NaN 列、停止交易），觀測到的變動是「公司行動的調整因子」乘上「這 g 天累積的真實漲跌」。
  - G-3 的 g 一律取 1，門檻不會隨缺日放寬。所以要漏掉，必須有反方向的真實累積漲跌，把調整因子抵銷到 11% 以內。
  - 以 1 拆 2（因子 0.5）為例，真實累積漲幅要落在約 +78%～+122%。台股漲跌幅限制 10% 時，約需 7 個交易日以上連續接近漲停（1.1⁷ ≈ 1.95）。g 越大，可以累積的真實漲跌越大，能被抵銷的調整因子也越極端，所以「隔得越久」這個方向成立。
  - 拆得越細（例如 1 拆 10），要抵銷所需的天數越多，實務上幾乎不會發生。所以句子寫成「也可能」，沒有過度樂觀，也沒有誇大。
  - 恢復交易頭幾天沒有漲跌幅限制的情形（quant δ-3，未查證）會讓上面的天數下限變小，方向不變。
- 登記後的 G-4：[Q] δ-1 第 3 步的次方換算門檻不對稱，上界 (1 + c)^g − 1、下界 (1 − c)^g − 1。不需要反方向漲跌，缺日本身就可能漏掉分割：g = 7 時上界約 +108%、下界約 −56%，−50% 偵測不到；沒有真實漲跌時，g ≥ 6 起就會漏掉 1 拆 2（0.89⁶ − 1 ≈ −50.3%）。句子在 G-4 下更加成立。（12-09 依 quant 核對更正：原草稿把門檻寫成對稱的 ±107%；出處 `work/reviews/2026-12-09-ADR-0045補5.5偽陰性句核對-quant.md`。）
- quant 確認（12-09）：本點推論與 RC-762 偽陰性句**一致**（[Q55]）。本點結案，X-7 中「補 5.5 經 quant 確認」已經達成。
- 日後依補五 5 重新推論時，quant 照舊只回「一致」或「不一致」（RC-768）。回「不一致」時，W-22 和 RC-762 偽陰性句一起退回風控（RC-1436）。

**補 5.6 RC-1092、RC-1093 結案**：RC-1092 已執行（RC-1141），RC-1093 已撤回（RC-1115），本補充不改任何文字。

**補 5.7 W 編號表新增、W-22 行為要求，以及 gap 版完整清單**

(a) **W-22**（接在補 3.11 的 W-21 之後）

| W | 呈現面 | 出處 | 起草時點 |
|---|---|---|---|
| W-22 | 關鍵價位面板在台股 `usable` 時的常駐揭露句（RC-768） | 補充五 補 5.1；字面單一來源 [RC80x] RC-804 | 已定稿（RC-804）；F-3 實作 |

W-22 的行為要求（當作 RC-804 的驗收標準；風控已逐點核對，RC-804 全部符合，RC-1436）：
1. 要讓讀者知道：這個面板沒有出現疑似跳空說明，不代表本面板所用的日線裡沒有公司行動。範圍沿用 RC-762 偽陰性句（RC-768）。
2. 不得寫成「未偵測到公司行動」這類反向句（RC-768）；不得出現斷定語（RC-765 第 4 點）。負面子字串清單見 F-T20。
3. 不得暗示面板的數字已經還原權值，也不得和 R7 矛盾。
4. 不暗示任何結論或操作方向；要通過現行的禁用詞掃描。
5. 只有一個版本，不分判定狀態，不帶 `{d}`、`{x}`、`{k}`。
6. 常數放在 `app/position/[symbol]/KeyLevelsPanel.tsx`，和 R7 放在一起，照 RC-804 組字（前綴字面＋RC-762 偽陰性句常數＋後綴字面），渲染結果用 `toBe` 鎖全文（RC-1436；原本的「用字串字面定義」和 RC-804 的 required 衝突，以 RC-804 為準）。
7. 位置與樣式照 RC-1431：
   - 是獨立的 `<p>`，不得和 R7 串成同一個字串。R7 逐字不變，兩者各自用 `toBe` 鎖住；
   - 放在 R7（`KeyLevelsPanel.tsx:603`）和 R6 區塊（`:609`）之間，不得放進 `anchorSource !== "holding-unknown"` 那一塊；
   - 樣式沿用容器的 `text-xs text-neutral-400`，不得另外加會弱化的 class（更淡的色階、opacity、更小的字級）；
   - 不得 line-clamp、truncate、max-h、overflow、tooltip、hover-only、`sr-only`、`aria-hidden`，也不得加第二層摺疊；
   - 和 R7 同進同退：R7 日後如果回到主視圖或移到別處，W-22 一起移；R7 如果被刪除，W-22 送回風控重審。
8. 失效條件（RC-1436）：
   - quant 對補 5.5（含日後重新推論）回「不一致」時，W-22 和 RC-762 偽陰性句一起退回；
   - G 規則的適用範圍或比較方式改變（G-4、F-4）時，W-22 送回重審。

(b) **gap 版完整清單**（RC-1434；5.1「同左，gap 版」各格）

依 5.6，gap 版是同一個 W 編號的變體，不另外配號。每一項都要另立一個 gap 版常數，`gap` 分支不得渲染下表右欄的 unusable 版常數。常數行號是 TA 2026-12-09 讀到的現況。

**定稿字面（RC-1490；單一來源）**：下表 16 項 gap 版，連同 (c) 的 RC-803 改寫、W-1、W-3，共 19 項，風控已於 2026-12-09 照主案核可、一字不改。逐字定稿以 [RC149x] RC-1490 定稿表為單一來源，本 ADR 不重抄全文（比照補充二對 W-21、補 5.1 對 W-22 的做法）。半形空格與全形標點的寫法約定，以及 W-4、W-5a、W-7、W-12a 句尾不加「。」，都照該表表頭。W-14c gap 版 375 備2' 是同表預先核可的替代字面，只限補 5.7 (d) 第 7 點的觸發條件。不採用的版本照 RC-1490 的列舉，不得改用。落地條件見補 5.7 (d)，測試見 F-T21 擴充。

| W | 呈現面（`gap` 時） | 對應的 unusable 版常數（出處） | 起草者 |
|---|---|---|---|
| W-4 | 持有卡非防禦型（含方向未知）：決策卡標題、操作摘要標題（5.1 T2） | `HELD_UNUSABLE_BARS_HEADLINE`（`app/lib/adviceWording.ts:526`；[RC92x]） | creative-lead |
| W-5a | 決策卡「股數參考」格 | `QUANTITY_UNUSABLE_BARS_CELL`（`app/lib/decisionCardWording.ts:137`；[RC92x] RC-922） | creative-lead |
| W-5b | 操作摘要「詳細」內，取代股數成因句 | `QUANTITY_UNUSABLE_BARS_STATEMENT`（`app/lib/adviceWording.ts:529`；[RC92x]） | creative-lead |
| W-6a | 持有防禦型：操作摘要標題下方 | `OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE`（`app/lib/adviceWording.ts:532`；[RC92x]） | creative-lead |
| W-6b | 持有非防禦型、候選卡：操作摘要標題下方 | `OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY`（`app/lib/adviceWording.ts:536`；[RC92x]） | creative-lead |
| W-7 | 建議卡 summary 的命中數（`page.tsx:580`） | `ADVICE_HIT_COUNT_UNUSABLE_BARS`（`app/lib/oneLinerWording.ts:143`；[RC92x] RC-924） | creative-lead |
| W-8 | 建議卡 details 的評估那一行（`AdviceCardView.tsx:254-259`），候選卡同樣處理 | `ADVICE_EVALUATION_ROW_UNUSABLE_BARS`（`app/lib/adviceWording.ts:540`；[RC92x]） | creative-lead |
| W-10 | 候選卡組成句：決策卡 `MainSlot`、操作摘要 `SummaryBody`（5.1 T3） | `CANDIDATE_UNUSABLE_BARS_COMPOSITION`（`app/lib/adviceWording.ts:544`；[RC92x]） | creative-lead |
| W-11 | 決策卡第二行：持有非防禦型、候選卡 | `DECISION_CARD_UNUSABLE_BARS_SECOND_LINE_HIDDEN`（`app/lib/decisionCardWording.ts:144`；[RC92x] RC-926） | creative-lead |
| W-12a | 建議卡「命中規則（N 條）」標題 | `MATCHED_RULES_HEADING_UNUSABLE_BARS`（`app/lib/adviceWording.ts:547`；[RC92x]） | creative-lead |
| W-12b | 同一區塊 0 條時，取代「目前沒有規則命中。」 | `MATCHED_RULES_EMPTY_UNUSABLE_BARS`（`app/lib/adviceWording.ts:550`；[RC92x]） | creative-lead |
| W-13 | 建議卡本體最上方的說明行，不在 `<details>` 內 | `ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE`（`app/lib/adviceWording.ts:554`；[RC92x]） | creative-lead |
| W-14a | 上限清單 cap 4「無法評估」狀態旁 | `VOLATILITY_CAP_UNUSABLE_BARS_NOTE`（`app/lib/adviceWording.ts:558`；[RC92x]） | creative-lead |
| W-14b | 辨識不出 cap 4 時，整份上限清單下方（fail-closed） | `VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE`（`app/lib/adviceWording.ts:561`；[RC92x]） | creative-lead |
| W-15 | 候選卡頁尾的覆蓋度句 | `CANDIDATE_COVERAGE_UNUSABLE_BARS`（`app/lib/adviceWording.ts:574`；[RC92x]） | creative-lead |
| W-14c | 後端判 cap 4 為 violated 時，cap 4 狀態旁（風控確認列入，RC-1455；條件見表下） | `VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE`（`app/lib/adviceWording.ts:570`；[RC95x]） | creative-lead |

- 起草要求，全部 gap 版都適用：
  - 補 5.4 第 2 點的共同禁止事項（不得含「目前沒有可用的日線資料」、不得斷定是公司行動）；
  - RC-765 第 4 點的斷定語禁止；
  - 不得沿用 unusable 版的「依本頁判定為不可用的日線資料」這類說法。`gap` 不是不可用（1.5 (d)），W-6a、W-6b、W-13、W-14c 的 unusable 版都含這個說法；
  - 寫原因時用「疑似跳空」，不叫資料錯誤，不提持續時間或恢復（[RC101x] RC-1012 附記）；
  - 「上述變動」回指只用在決策卡上，回指 RC-763 第一行。其他呈現面旁邊沒有第一行，不得懸空回指；
  - 不寫門檻數字（同 RC-803），變動幅度只用 `{x}` 呈現（RC-1453）。理由：G-4 下門檻 (1±c)^g − 1 會隨缺日變動，寫單一數字就不實；而且 `{x}` 用一位小數顯示，11.04% 會顯示成 `+11.0%`，和「超過 11%」並列會被讀成互相矛盾。
- W-12a 的 unusable 版不含原因句。RC-1434 沒有列例外，預設也要改字。creative-lead 如果主張和 unusable 版同字，要在交件時明示理由，由風控在逐字審全表時一併裁定（比照補充一 W-19 第 5 點；RC-1458）。
  - 風控初步看法（RC-1458）：unusable 版「命中規則（條數不顯示）」不含歸因，原因由同一張卡的 W-13 交代（RC-920）；理由如果是「不含歸因，原因由 W-13 gap 版承擔」，傾向接受。
  - 前置條件（RC-1458）：核准同字時，仍要另立一個匯出的 gap 版常數（X-13）；F-T21、K-31 對 W-12a 明文開例外（見各條），改成斷言 `gap` 分支用的是 gap 版常數，避免測試和核准結果互相矛盾。
  - **裁定（RC-1497，2026-12-09）：核准同字**（「命中規則（條數不顯示）」）。理由和條件見補 5.7 (d) 第 6 點。
- W-14c 不在 RC-1434 的列舉內。TA 補列，風控確認列入（RC-1455）。理由：補 4.4 規定第三參數在 `gap` 時為 true，5.1 cap 4 列的 gap 欄是「同左」，所以 `gap` 時第 4 條的附註一定會出現；後端判 violated 時，沿用 W-14c unusable 版（含「依本頁判定為不可用」）是錯誤歸因，換成 W-14a gap 版（「無法評估」）又會和「已違反」徽章矛盾，正是 RC-953 處理掉的問題。W-14c gap 版的條件（RC-1455）：
  1. 保留「但不代表沒有違反」這層意思；
  2. 不得說「無法評估」；
  3. 和 W-14a gap 版不得同列並存；
  4. 放置位置、列內子節點、狀態欄斷言，比照 RC-953～RC-957 的測試要求（見 F-T21）。
  - 風控核可（RC-1498）：上述四項條件都成立；375 寬度備2' 的預先核可，以及和 unusable 版的連動規則，見補 5.7 (d) 第 7 點。
- W-13 gap 版、W-6a／W-6b gap 版必須和 W-19 gap 版（`ADVICE_CARD_XREF_GAP`，已定稿）在同一支 F-3 定稿並落地。W-13 gap 版如果不寫原因，或寫法和「疑似跳空」不一致，W-19 gap 版要送回重審（[RC101x] RC-1017 第 7 項）。
- creative-lead 一次起草全表，送風控逐字審，不得只交一部分（RC-1434）。

(c) **F-3 其他 `gap` 狀態字面**（參照用；不屬於 5.1「同左」各格）

| 項目 | 呈現面 | 狀態 | 起草者 |
|---|---|---|---|
| W-1 | 技術分析區 gap 說明 | 已定稿（[RC149x] RC-1490，2026-12-09；落地條件見 (d) 第 2 點）。原狀態：重新起草（RC-800 作廢，RC-1433）；行為要求見補 5.4 第 3 點 | 不起草 |
| RC-803 改寫 | 進場觀察 `:110` 位階條件頁尾（`ENTRY_RANGE_QUALIFIER`，依 RC-808 PR-γ 第 1 點；這是測試內的區域名稱，實際落點是 `buildEntryBasisRange(n).qualifier`，見補 5.10 第 9 點） | 已定稿（[RC149x] RC-1490，2026-12-09；落地條件見 (d) 第 1 點）。原狀態：退回改寫（RC-1433）；方向見補 5.4 第 3 點 | 不起草 |
| RC-860 改寫 | 進場觀察規則條的常駐頁尾（`ENTRY_BASIS_RULES.qualifier`，`app/lib/entryObservationWording.ts:136-137`，經 `buildFooterGuidance` 進到頁尾「進場觀察」那一組；`usable` 時也顯示；RC-1494） | 已定稿（[RC151x] RC-1510，2026-12-09，主案一字不改），全文：「未持有此標的，或持有狀態未定時，本條一律無法判定，不因未命中而視為成立；沒有可用日線時，本條也無法判定；台股日線中，有相鄰兩根的收盤價變動幅度較大時，本條也無法判定。」改寫前的原句（本 ADR 稱為 **RC-860 舊全文**）：「未持有此標的，或持有狀態未定時，本條一律無法判定，不因未命中而視為成立；沒有可用日線時，本條也無法判定。」不採備選（RC-1511）；落地條件見 (d) 第 8 點 | 不起草 |
| W-2 | 關鍵價位 gap 說明 | 已定稿（RC-762 單處版、多處版、偽陰性句）；出現條件依 RC-1432；RC-1438 下一步第 4 點的「W-2」是筆誤，不起草（RC-1456） | 不起草 |
| W-3 | 進場觀察面板 gap 版 | 已定稿（[RC149x] RC-1490，2026-12-09；落地條件見 (d) 第 3 點）。原狀態：依 5.6 隨 F-3 起草；TA 沒有找到起草紀錄。照 RC-900 的處置，不得說「無法取得」。風控同意列入 X-7 (c) 和起草清單（RC-1457）；附加要求：和進場觀察常駐頁尾在 `gap` 時同時出現時，不得互相矛盾，RC-802 的「無法取得」句、RC-803 改寫都算在內（RC-1457）；不寫門檻數字，變動幅度只用 `{x}`（RC-1453） | 不起草 |
| RC-763 第一行 | 決策卡三格下方第一行（單處版、多處版） | 已定稿，不變（RC-1434） | 不起草 |
| RC-763 第二行 A 版 | 決策卡第二行：持有防禦型 | 已定稿（RC-809、RC-1434） | 不起草 |
| W-19 gap 版 | 建議卡交叉引用句 | 已定稿（`ADVICE_CARD_XREF_GAP`，[RC101x]）；落地前提見 (b) | 不起草 |
| W-22 | 關鍵價位 `usable` 常駐揭露（`gap` 時不顯示） | 已定稿（RC-804） | 不起草 |

(d) **19 項 gap 版與 RC-860 改寫的落地條件**（[RC149x] RC-1491～RC-1499、[RC151x] RC-1513～RC-1518；全部 required；2026-12-11 依 RC-1568 補寫）

- 範圍：
  - 「19 項」是 RC-1490 定稿表的 19 項：RC-803 改寫、W-1、W-3，加上 (b) 的 16 項。W-14c gap 版 375 備2' 是預先核可的替代字面，不計入。
  - 「RC-860 改寫」另列一項，不併進 19 項，19 項的編號和統計不改（RC-1514）。
  - W-2、RC-763 第一行和第二行 A 版、W-19 gap 版、W-22 是既有定稿，不在本點範圍內。
- 實作逐字照 RC-1490 定稿表和 RC-1510，不得改字；任何修改都要重新送風控逐字審。測試寫法見 F-T21 擴充、F-T9 補充。

1. **RC-803 改寫**（RC-1491）：
   - 只能和 G 規則在同一支 F-3 落地，不得提早。G 規則上線前，後半句不是實話。現行 `app/lib/entryObservationWording.ts:110` 仍是 RC-700～RC-705 原句，RC-803 舊版從來沒有落地。
   - 「前綴逐字」不含原句句末的「。」，接「；」（裁定 1，先例是 RC-863 第 2 點）。F-T21「以 RC-700～RC-705 的原句開頭」照這個讀法。
2. **W-1**（RC-1492）：
   - `{d}`、`{x}` 取自唯一那份可疑對列表的最近一筆，和 W-2、RC-763 第一行是同一組（X-14）；`{x}` 用 `fmtPct`；
   - 放在主視圖、`<details>` 外；樣式不得弱於同位置現行收起句的 `text-sm text-neutral-400`；不截斷、不放 tooltip；技術分析區內剛好出現 1 次；
   - `gap` 分支不渲染 `TECHNICAL_SECTION_NO_DATA_STATEMENT`（W-1 的 unusable 對應常數，`app/lib/dailyBarsUsability.ts:28-29`，RC-764），該常數本身零差異；
   - W-1 常數不放進 `app/lib/dailyBarsUsability.ts`；日後如果放進去，F-T1 九詞鎖要一併涵蓋（補 5.2 第 4 點使用限制）。
3. **W-3**（RC-1493）：
   - 取代 `app/position/[symbol]/EntryObservationPanel.tsx:147` 的位置，在主視圖，剛好出現 1 次；樣式不得弱於 `text-sm text-neutral-300`；
   - `gap` 分支不渲染 `ENTRY_NO_DATA_STATEMENT`（W-3 的 unusable 對應常數，`app/lib/entryObservationWording.ts:94`），用全文做負面斷言；該常數本身零差異；
   - 不出現 `buildConditionCount` 的計數句；
   - `ENTRY_NO_DATA_STATEMENT`「目前六條條件均無法判定。」和 RC-860 是不同的句子（RC-862 把前者另外列為零差異常數）。
4. **(b) 中 W-11、W-12a、W-14c 以外的各項**（RC-1495）：
   - 每項都另外匯出 gap 版常數，不得是 unusable 版的別名（X-13）；
   - 可以用共用常數組字；跨模組相等要用測試鎖住（做法同 `app/lib/adviceWording.ts:519-521`）。
5. **W-11**（RC-1496）：
   - 顯示條件要和同一張卡的 RC-763 第一行從同一個布林值推出，不得另寫獨立條件；
   - 只在持有非防禦型、候選卡顯示；
   - `no_price`、非台股（含 G-5 例外）時，第一行和 W-11 都不出現；`no_action` 時沒有第二行（RC-770 H1 第 4 項新條文）；
   - 位置緊接在第一行正下方，同字級，在主視圖。
6. **W-12a：核准同字**（RC-1497，裁定 3）：
   - 理由：unusable 版本來就不含歸因；原因由同一張卡最上方的 W-13 gap 版、summary 的 W-7 gap 版承擔，兩處都寫「疑似跳空」；改字會讓同一張卡出現三處原因說法（RC-1012）。
   - 條件：另立一個匯出的 gap 版常數，右邊用字串字面，不得是 `MATCHED_RULES_HEADING_UNUSABLE_BARS` 的別名；F-T21、K-31 對 W-12a 的例外照 RC-1458 啟用，改成用原始碼掃描斷言 `gap` 分支引用的是 gap 版常數名稱。
   - 同字的前提是 W-13 gap 版渲染在同一張卡上；失效條件見補五 5。
7. **W-14c**（RC-1498，裁定 5）：
   - RC-1455 的四項條件都成立。RC-957 第 2、3、5 點照用；第 3 點的防漂移子字串換成「是依疑似跳空的日線得出的，可能受到影響」，要和 W-13 gap 版常數裡的同一段逐字相等；
   - **375 備2' 預先核可**：照 RC-956 的模式，預先核可 RC-1490 表列的 gap 版備2'。觸發條件和「分離」的定義照 RC-956；只是換到同列第二行不算分離；
   - **連動**：unusable 版和 gap 版在同一個列元素裡、版面相同，兩者要一起用主案，或一起用備2'，不得只換其中一個；換用時兩個常數都加 `toContain(limitStatusLabel("violated"))`；
   - qa-e2e 在 375 寬度要同時看 unusable 和 gap 兩組 fixture，確認 W-14c 那一列有沒有分離。
8. **RC-860 改寫**（RC-1494、RC-1510、RC-1515、RC-1516）：
   - 處理方式是改寫字面，**不得**用 `gap` 時隱藏規則條頁尾的方式處理，那會拿掉「不因未命中而視為成立」這句揭露（RC-1494）；
   - 只能隨 G 規則在同一支 F-3 落地，不得提早；現行 `app/lib/entryObservationWording.ts:137` 仍是 RC-860 原句（RC-1516 第 1 點）；
   - 同一支 F-3 要包含「`gap` 時規則條件 unavailable」的閘門變更，也就是 RC-862 (g) 的翻轉：`gap` 時規則條件一律 unavailable，不論 `held`、`matched_rules` 是什麼，而且 `observed`、`reference` 都是 null。RC-862 (g)「跳空狀態和現況相同」對規則條件已經被 5.1 進場觀察列取代（依 5.3 F-3、6.2 F-T5 的 (g)）；(g) 沒有翻轉的話，C 段就不是實話（RC-1515）；
   - 閘門變更和 RC-860 改寫放在**同一個 commit**，revert 時一起回去（比照 RC-862 第 7 點；RC-1516 第 2 點）；
   - RC-863 的既有鎖定（`app/lib/__tests__/componentWordingScan.test.ts`，行號是風控 2026-12-09 讀到的現況）：第 2 點 `:2119` 的 `toBe` 改成 RC-1510 全文，`:2120`、`:2121` 保留，`:2122` 的不含詞清單加上「疑似」；第 3 點 `:2126-2127` 的斷言不改，旁邊加上 F-T21 擴充的尾段同詞鎖；第 5 點和 RC-862 (g) 照上一項翻轉（RC-1515）；
   - e2e 沿用 RC-862：375 和 1280 兩種寬度，在 `gap` fixture 下展開頁尾，RC-860 改寫要完整可見，不截斷、不放 tooltip（RC-1516 第 5 點）。
9. **同進退**：
   - RC-803 改寫和 RC-860 改寫一起落地，或一起不落地；任何一句單獨落地，同詞就斷了（RC-1516 第 3 點）；
   - 兩者都還受補 5.2 第 6 點的生效時點牽制：P-IDX 合併進 `product/stock-desk` 之前，不得落地（RC-1550）；
   - W-13 gap 版、W-6a 和 W-6b gap 版、W-19 gap 版要同一支 F-3 落地（(b) 表下；RC-1500）。
10. **「RC-860 的句子」的所指與常駐頁尾**（RC-1494、RC-1499、RC-1502、RC-1518）：
    - 正文 1.6（第 190 行）、5.1 進場觀察列、6.2 F-T9 所說的 RC-860，指的是 **RC-860 舊全文**（見 (c)），不是 `ENTRY_NO_DATA_STATEMENT`。負面斷言要用 RC-860 舊全文，不得用「沒有可用日線」：RC-803 改寫和 RC-860 改寫都是常駐字面，裡面都有這個詞（RC-1518）。
    - 正文 1.6「只能出現 W-2、W-3 的 gap 版」和 F-T9「只出現 W-2、W-3」，指的是 `gap` 時的說明字面。常駐頁尾照常渲染，不受這個限制：RC-860 改寫、RC-803 改寫照常出現；趨勢（`app/lib/entryObservationWording.ts:116`）、拉回（`:121`）、動能和成交量（RC-802）四條頁尾是充分條件句，`gap` 時的殘留接受，不另案（RC-1494 裁定 6）。
    - 5.1 關鍵價位列「不得出現 RC-860 的句子」，以及 F-T19 原本寫的「不出現 RC-860 的句子」（源自 RC-1432）：關鍵價位面板本來就沒有 RC-860，屬於誤指（RC-1502）。兩處都改以 RC-1499 的負面全文清單為準，見 F-T9 補充、F-T19。
    - RC-1457 漏列 RC-860，以本點補正（RC-1502）。

**補 5.8 測試**（補充 6.2）
- **F-T9 補充（RC-1494、RC-1499、RC-1516 第 4 點、RC-1518；F-3）**：
  - 「RC-860 的句子」指的是 RC-860 舊全文（補 5.7 (c)、(d) 第 10 點）；
  - `gap` fixture：整頁不含以下全文：RC-860 舊全文、`ENTRY_NO_DATA_STATEMENT`、`TECHNICAL_SECTION_NO_DATA_STATEMENT`、`KEY_LEVELS_NO_DATA_STATEMENT`（RC-1499）；
  - `gap` fixture：RC-860 改寫全文剛好出現 1 次，證明沒有用隱藏頁尾的方式處理（RC-1494）；
  - `usable` fixture：RC-860 改寫全文同樣剛好出現 1 次，證明它是常駐字面；
  - **不得**拿「沒有可用日線」當負面子字串（RC-1518）；
  - 進場觀察面板在 `gap` 時只用 W-3 當說明；關鍵價位面板見 F-T19；
  - (g) 的 `gap` 案例（F-T5）：規則條件一律 unavailable，不論 `held`、`matched_rules` 是什麼，`observed`、`reference` 都是 null（RC-1515）。
- **F-T19（RC-767，補 5.3；RC-1432）**：
  - `computeKeyLevels` 的簽名有兩個參數，`verdict` 必填；
  - F-T2 改寫成以參數傳入判定：`usable` 而且 bars 非空時不回 null；`unusable`、`empty`、`gap`、未知值都回 null；
  - 頁面層級：同一次 render 裡，`entryLevels`、`DecisionCard`、`KeyLevelsPanel`、`buildKeyLevelsFooterItems` 拿到的判定是同一個物件（用 `toBe` 比參照）；
  - `gap` 時面板只有 W-2 和偽陰性句，footer 那一組是 []；
  - **null 分支（X-8；[FE-TWII] 第 2 題）**：現行 `app/position/[symbol]/KeyLevelsPanel.tsx:497-506` 在 `computeKeyLevels` 回 null 時，只輸出標題和 `KEY_LEVELS_NO_DATA_STATEMENT` 就提前返回。F-3 必須在這個 `levels === null` 的分支裡依判定選字面：`gap` 時輸出 W-2 和偽陰性句（在主視圖，不在 `<details>` 內），不輸出 `KEY_LEVELS_NO_DATA_STATEMENT`；`unusable`、`empty`、未知值照現行輸出 `KEY_LEVELS_NO_DATA_STATEMENT`（補 5.3）。測試用 `gap` fixture 渲染整個個股頁，斷言面板內 W-2 和偽陰性句各出現 1 次、`KEY_LEVELS_NO_DATA_STATEMENT` 0 次；如果實作只在有計算結果的分支加這兩句，這條測試必須是紅的；
  - **正向測試（RC-1432）**：可疑對比最近 252 根還舊的 fixture，面板出現 W-2（依 k 用單處版或多處版）和偽陰性句各 1 次，不出現 RC-1499 列的負面全文（RC-860 舊全文、`ENTRY_NO_DATA_STATEMENT`、`TECHNICAL_SECTION_NO_DATA_STATEMENT`、`KEY_LEVELS_NO_DATA_STATEMENT`；原寫「不出現 RC-860 的句子」，但關鍵價位面板沒有 RC-860，依 RC-1502 更正），footer 回 []；
  - 原始碼掃描見 X-2、X-3。
- **F-T20（RC-768、RC-804，補 5.1；RC-1436）**：
  - 台股 `usable`、面板有計算結果時，各 `anchorSource`（含 holding-unknown）以及 `stopHidden` 為真時，W-22 都恰好出現 1 次；
  - 非台股，以及 `unusable`、`empty`、null、`gap`（任何位置的 gap，含可疑對在 252 根之外；RC-808 PR-γ 第 6 點第 2 子項的新寫法）、未知值，都不出現 W-22；
  - ^TWII（補 5.2 第 6 點裁定）：前端不設 ^TWII 代號案例。改成：bars envelope 是 `insufficient_data`、`bars=[]`、reason 為任意字串時（ADR-0047 下 `^` 代號的形態），`KeyLevelsPanel` 不掛載，W-22、W-2、RC-762 偽陰性句都是 0 次。^TWII 本身的 envelope 由 ADR-0047 的後端 API 測試保證。
  - 位置斷言：W-22 是面板 `<details>` 內獨立的 `<p>`，緊接在 R7 節點之後，不在 `anchorSource !== "holding-unknown"` 守門的區塊內；
  - W-22 渲染結果 `toBe` RC-804 全文；R7 另外 `toBe` 原字面，兩者不在同一個文字節點；
  - 原始碼掃描：W-22 常數由 RC-762 偽陰性句常數組字，不以字串字面重抄偽陰性句（RC-808 PR-γ 第 5 點）；
  - W-22 的 `<p>` 不帶補 5.7 (a) 第 7 點列出的弱化 class 或屬性；
  - 三句既有常駐揭露逐字不變；除了 W-22，`usable` 的輸出和 base 逐字相同；
  - 負面子字串（RC-808 PR-γ 第 7 點，加上 RC-1436）：W-22、全部 H1 字面，以及補 5.7 (b) 全表的 gap 版、W-1、W-3、RC-803 改寫定稿（後四者依 RC-1454 擴及），都不含「偵測到公司行動」「確認」「已除權」「資料錯誤」「未偵測到」「沒有公司行動」「已檢查」「已還原」。W-22 加入 `componentWordingScan.test.ts` 的掃描清單；實際跑 `sharedForbiddenTerms.test.ts` 和 `componentWordingScan.test.ts`。19 項和 RC-860 改寫在八詞以外的完整負面清單、允許清單和正向斷言，見 F-T21 擴充（RC-1499、RC-1514）。
- **F-T21（RC-1433、RC-1434；F-3）**：
  - 補 5.7 (b) 每一格：`gap` fixture 渲染該格的 gap 版常數，不含對應 unusable 版常數的全文，也不含「目前沒有可用的日線資料」和「判定為不可用」（RC-1454）；持有防禦型、持有非防禦型、候選卡各一組；
  - W-12a 例外（RC-1458）：風控核准 W-12a gap 版和 unusable 版同字時，「不含對應 unusable 版常數的全文」對 W-12a 不適用，改成斷言 `gap` 分支用的是 W-12a 的 gap 版常數（同字時以原始碼掃描比對常數名稱）；其餘斷言照舊；
  - W-14c gap 版（RC-1455）：後端判 cap 4 為 violated 的 `gap` fixture，cap 4 狀態旁是 W-14c gap 版，不含「無法評估」，同一列不出現 W-14a gap 版；放置位置、列內子節點、狀態欄斷言比照 RC-953～RC-957；
  - 決策卡 `gap`（RC-770 H1 第 6 項新條文）：
    - 兩格是「—」；
    - 股數格是 W-5a gap 版；
    - 不出現數量區間和 `restoresComplianceWarning`；
    - 第二行，持有防禦型 `toBe` RC-763 A 版，持有非防禦型、候選卡是 W-11 gap 版；
    - `no_action` 沒有第二行；`no_price` 和非台股（含 G-5 例外）不出現 H1 字面（RC-770 H1 第 4 項新條文）；
  - `gap` 時整頁 RC-762 偽陰性句常數剛好出現 1 次；技術分析區顯示 W-1，不含 RC-800 單處版或多處版的任何一版（RC-1433）；
  - `ENTRY_RANGE_QUALIFIER`（測試內的區域名稱，所指是 `buildEntryBasisRange(n).qualifier`，見補 5.10 第 9 點）`toBe` RC-803 改寫定稿，以 RC-700～RC-705 的原句開頭，不含「公司行動」（RC-808 PR-γ 第 1 點）；
  - e2e（375、1280）：可疑對在 252 根之外的截圖，面板顯示 W-2，技術分析區顯示 W-1（RC-806 第 2 點的新寫法）。
- **F-T21 擴充：字面常數層（RC-1491、RC-1495～RC-1499、RC-1512～RC-1514、RC-1519；F-3）**：
  - 範圍：「19 項」和「RC-860 改寫」照補 5.7 (d) 的範圍。W-2、RC-763 第一行、W-22 本來就含「公司行動」「偵測」，不適用下列負面清單。
  - **全部不含**（19 項加上 RC-860 改寫）：
    - F-T20 八詞；
    - 「目前沒有可用的日線資料」「判定為不可用」；
    - 「公司行動」「除權」「還原」「偵測」「檢查」；
    - 「目前」「暫時」「稍後」「恢復」「修正」；
    - 「無法取得」；
    - 偽陰性句常數全文、「指標數值可能因此失真」。
  - 「沒有可用日線」：只對 RC-803 改寫以外的 18 項當負面詞；RC-803 改寫、RC-860 改寫不得列入，否則會誤殺前綴和 B 段。
  - **數字**：寫法限定為 `not.toMatch(/[0-9０-９]/)` 加上 `not.toMatch(/[%％]/)`，不得把中文數字（一、二、兩……）列為負面字元（RC-1512）。W-1、RC-803 改寫以外的 17 項掃常數；W-1 掃代入參數前的模板；RC-803 改寫拿掉「60 根」之後再掃；RC-860 改寫整句直接掃。
  - **只允許在特定項出現**：「上述變動」只在 W-11；「無法評估」只在 W-14a、W-14b，W-14c 不得含；「僅供追溯」只在 W-6b、W-13，W-6a、W-14c 不得含；RC-860 改寫這三個詞都不得含。
  - **正向**：RC-803 改寫、W-11、W-12a 以外的 16 項都含「疑似跳空」；RC-803 改寫、RC-860 改寫不含「疑似」「跳空」。
  - **結構鎖**：
    - W-4、W-5a、W-5b、W-7、W-8、W-10、W-12b、W-14a、W-14b、W-15：gap 版 === unusable 版把「目前沒有可用的日線資料」換成「日線疑似跳空」；
    - W-6a、W-6b、W-13、W-14c：gap 版 === unusable 版把「依本頁判定為不可用的日線資料」換成「依疑似跳空的日線」。
  - **RC-803 改寫**（RC-1491）：`toBe` 定稿全文；`startsWith("沒有可用日線、未滿 60 根或區間最高最低價相同時，本條無法判定；")`；不含「公司行動」「跳空」「疑似」；RC-863 第 3 點的同詞斷言保留（以「沒有可用日線」開頭）。
  - **RC-860 改寫**（RC-1513，取代 creative 建議的版本）：
    1. `expect(ENTRY_BASIS_RULES.qualifier).toBe(<RC-1510 全文>)`，右邊用字串字面；
    2. `startsWith("未持有此標的，或持有狀態未定時，本條一律無法判定，不因未命中而視為成立；沒有可用日線時，本條也無法判定；")`；現有對 A 段的 `startsWith`（`componentWordingScan.test.ts:2120`）保留；
    3. `not.toContain(<RC-860 舊全文>)`；
    4. 不含 RC-863 第 2 點的九詞（壞值、資料錯誤、損壞、後端、仍、照常、取得、跳空、公司行動），再加上「疑似」；
    5. **跨常數同詞鎖**：RC-860 改寫和 RC-803 改寫（`buildEntryBasisRange(252).qualifier`、`buildEntryBasisRange(null).qualifier`）都要 `endsWith("；台股日線中，有相鄰兩根的收盤價變動幅度較大時，本條也無法判定。")`。尾段字串定義成測試裡的常數，兩處共用；正式程式用字串字面或從共用常數組字都可以，第 1 點照樣鎖；
    6. 結構鎖：`toBe(RC860_OLD.slice(0, -1) + "；" + C_TAIL)`，`C_TAIL` 是第 5 點的尾段拿掉開頭的「；」。
  - **W-11**（RC-1496）：`gap` 加上 `no_price` 時，第一行和 W-11 都不出現；用原始碼掃描確認「上述變動」只出現在 W-11 gap 版和 RC-763 第二行。
  - **W-12a**（RC-1497）：gap 版常數右邊是字串字面，不是 `MATCHED_RULES_HEADING_UNUSABLE_BARS` 的別名；用原始碼掃描斷言 `gap` 分支引用的是 gap 版常數名稱。
  - **W-14c**（RC-1498）：防漂移子字串「是依疑似跳空的日線得出的，可能受到影響」和 W-13 gap 版常數裡的同一段逐字相等；換用 375 備2' 時，unusable 版、gap 版兩個常數都加 `toContain(limitStatusLabel("violated"))`。
  - **跨模組相等**（RC-1495）：gap 版用共用常數組字時，跨模組相等要用測試鎖住。
  - 測試不得鎖字數（RC-1519）。F-3 時要實際執行 `sharedForbiddenTerms.test.ts`、`componentWordingScan.test.ts`、`entryObservation*.test.ts`。
- **F-T3、F-T6 補充**（F-2；落實補 5.2 第 4、7、9 點）：
  - F-T3 每個反例同時斷言 `status`，以及 `listBarsViolations` 的完整列表（`toEqual`，含順序）。至少涵蓋以下各一組：
    - 同一根有多筆違反；
    - 多根各有違反；
    - high < low（該根三筆 V-3）；
    - 非有限的 open 只記 V-1，而且該根不檢查 V-3；
    - open = "0" 記 V-2 和 V-3。
  - V-4：volume = 0 判 `usable`，列表為 `[]`。
  - V-5：同日重複、遞減、格式不合格（例如帶時間、月日不補零）各判 `unusable`，列表照補 5.2 第 7 點。
  - 性質測試：對 F-T3 和 golden fixture 的全部案例，斷言 `status === "unusable"` ⇔ 非 0 根而且列表非空；0 根的列表是 `[]`。
  - F-T6：golden fixture 每個案例記錄預期 `status`，`unusable` 時再加上完整的原因列表；不得收錄「數字後接非數字字元」的價格字串。

**補 5.9 K 條款**（接在 K-26 之後）
- **K-27**：`computeKeyLevels` 只靠傳入的判定決定要不要回 null，內部不呼叫 `evaluateDailyBarsUsability`。個股頁的非測試程式碼只呼叫 `evaluateDailyBarsUsability` 一次，四個呼叫端讀同一個結果（F-T19）。
- **K-28**：W-22 只在台股、`usable`、面板有計算結果時出現，位置在面板 `<details>` 內緊接 R7；判斷 G 規則適用的式子和 G 規則、RC-762 出現條件共用同一個（F-T20）。
- **K-29**：unusable 原因列表的落地方式（判定物件只帶 `status`、判定由列表推出）、code、field、產生規則和排序照補 5.2 第 4 點，code 不渲染到畫面（F-T3、F-T6）。
- **K-30**：V-5 照補 5.2 第 7 點：格式合格才用字串比較，格式不合格記 V-5，不得用 `Date` 解析（F-T3）。
- **K-31**：`gap` 時，5.1「同左，gap 版」各格（補 5.7 (b)）只出現 gap 版字面，不出現 unusable 版字面、「目前沒有可用的日線資料」或「判定為不可用」（RC-1454）；W-12a 已經風控核准和 unusable 版同字（RC-1497），對 W-12a 改成用原始碼掃描斷言 `gap` 分支用的是 W-12a 的 gap 版常數（RC-1458、RC-1497）；整頁 RC-762 偽陰性句常數剛好 1 次（F-T21）；19 項和 RC-860 改寫的負面清單、允許清單、正向斷言和結構鎖，照 F-T21 擴充（RC-1499、RC-1514）。
- **K-32**：RC-860 改寫（補 5.7 (c)、(d) 第 8 點）：`ENTRY_BASIS_RULES.qualifier` 是 RC-1510 定稿；和 RC-803 改寫一起落地，或一起不落地；和「`gap` 時規則條件 unavailable」的閘門變更放在同一個 commit；`gap` 時頁面不含 RC-860 舊全文，RC-860 改寫照常剛好出現 1 次，不得用隱藏頁尾的方式處理（F-T9 補充、F-T21 擴充）。
- **K-16 的保護對象擴及** F-T19、F-T20、F-T21（含 F-T21 擴充）、F-T9 補充、K-27～K-32。擴及的部分從各測試進入 `product/stock-desk` 起就適用，不以登記為條件。

**補 5.10 F-3 實作細節（TA 解讀，2026-12-11）**（[F3單] 合併條件 7；出處 [F3單]「TA 解讀」T-1～T-8 與檔尾追加節、[TA-T2]、[DL-SER]；第 7 點的圖下註記、第 9 點、第 11 點是 [TA-F3] 對 [FE-F3] 的裁定）
- 本點補記 ADR 沒寫明、F-3 照任務單落地的細節，不改 1.1～1.6、G-1～G-5、5.1 和補 5.1～5.9 的決策。本點和上述條文看起來衝突時，先回報 tech-architect，不得自行擇一。
1. **T-1 可疑對列表**（補 5.2 第 4 點授權 F-3 自定）：
   - `DailyBarsUsability` 的 `gap` 成員是 `{ status: "gap"; readonly suspects: readonly SuspectedGap[] }`，列表唯讀、非空，依本根日期遞增；每筆含前一根日期、本根日期、觀測變動（百分比數值）。
   - G-3 沒有事件資料，不帶「是否有已知事件」欄位，也不得寫死 false 充數。
   - `usable`、`unusable`、`empty` 照舊只帶 `status`（補 5.2 第 4 點、X-9 只約束這三種成員）；既有 `toEqual({status:"usable"})` 這類斷言不改。
   - `{d}`、`{x}`、`{k}` 由 `app/lib/dailyBarsUsability.ts` 匯出的單一摘要函式推出：`k` 是列表長度，`d` 是最近一筆的本根日期、原樣輸出，`x` 是最近一筆的觀測變動。W-1、W-2、RC-763 第一行都呼叫這支函式，不得各自取值（X-14）。
   - 可疑對列表不得混入 `BarsViolation`；V 規則的 code、field 照舊不進任何 props 或畫面（K-29）。
2. **T-2 G-1、G-2 的比較方式**（[TA-T2]，取代 [F3單] 原 T-2；依據 [DL-SER]）：
   1. 常數以「10 + 1」的整數百分點定義在 `app/lib/dailyBarsUsability.ts`，型別是 number，不是字串常數；F-T1 的匯出字串常數清單不變。
   2. 判定式 |P(d) − P(d₋)| × 100 > 11 × P(d₋)，嚴格大於，逐一比較相鄰兩根的原始 close（G-3，g 一律取 1）。G 掃描只在 `listBarsViolations` 為空時才跑、只有一份，不重做 V-1、V-2。
   3. 精確語法（模組私有、不匯出）：`/^(\d+)(?:\.(\d+))?(?:[eE]([-+]?\d+))?$/`，涵蓋 `str(Decimal)` 對有限值的全部輸出形狀（plain decimal、尾端零、科學記號）；小寫 e、指數不帶正負號也收；mantissa 不收正負號。
   4. 精確路徑（同一對兩個 close 都是字串、都符合第 3 項語法、指數是 safe integer）：各拆成 `digits` 和 `e`（指數減小數部長度），對齊到 m = min(e₋, e) 後以 `BigInt(字串)` 比較；全程不經浮點，不設指數或補零長度上限。
   5. 契約外的值（同一對中任一 close 不是字串、不符合第 3 項語法，或指數不是 safe integer，例如 `"12abc"`、`"+100"`、`"12.5.3"`）：只有該對改用 V-1 同一支 `parsePrice` 的值，以浮點計算同一條判定式；不得因此判 `unusable`、不得略過、不得直接判可疑。依 [DL-SER]，這條路徑對真實 API 回應不可達，只為讓執行期有定義；golden fixture 不收錄這類值。
   6. 觀測變動 `{x}` 用 `parsePrice` 的值以浮點計算，型別 number；`SuspectedGap` 不得有 bigint 欄位，判定物件必須能 `JSON.stringify`。判定本身不得用浮點（第 5 項除外）。
   7. BigInt 只准 `BigInt(<string>)`；不得用 BigInt literal、不得對 bigint 用 `**`、不得用 `typeof BigInt` 偵測後退回浮點。
   8. 前提（已查證）：前端 `Bar.close` 是 `string`（`types.ts:482-491`）；後端以 `str(Decimal)` 序列化（[DL-SER]）；`tsconfig.json` target ES2017、lib 含 esnext；`next.config.ts`、`package.json`、`.browserslistrc` 都沒有瀏覽器目標設定。F-3 開工時在分支 HEAD 重做並寫進 PR 說明（[FE-F3]）。
   9. 後端序列化不改；正規化輸出列為登記時（B-1）可以考慮的項目，非必要。
   - **殘留**（風控 risk-gate 時知悉）：(a) 第 5 項的浮點路徑在 11% 邊界附近可能誤判，方向兩邊都有；(b) `"12abc"` 在 G 比較中讀成 12，是補 5.2 第 9 點殘留延伸到 G 規則，登記時一併對齊（補五 6）。
   - **失效條件**（[F3單] 停止條件 9 修正版）：後端可能給出不符合第 3 項語法的價格字串（例如改成 number、帶千分位、自訂 serializer、放行 NaN／Infinity），或 `Bar` 的 OHLC 不再是 string；建置目標出現不支援 BigInt 的瀏覽器，或無法確認；typecheck 不接受 `BigInt(string)`。任一發生時先回報 tech-architect，不得改用浮點判定，也不得修改 `tsconfig.json`、`next.config.ts`、`package.json` 來繞過。尾端零、長小數、科學記號本身不是觸發條件。
   - G 測資的寫法、golden fixture 必收案例、變異驗證項目，見 [F3單] 追加節的測試要求第 2、4、13 點增補。
3. **T-3 呈現值**：`page.tsx` 用一次窮舉 switch，把判定導出成單一呈現值 `null | "unusable" | "gap"`：`unusable` 和未知值 → `"unusable"`；`gap` → `"gap"`；`usable`、`empty`、null → null。它取代 F-1 的布林值 `barsUnusable`，以必填、沒有預設值的 prop 或參數傳給 `OperationSummaryPanel`、`AdviceCardView`（再傳給 `LimitsCheckList`）、`buildSummaryFooterItems`、W-7、`EntryObservationPanel`（W-3）。`DecisionCard`、`KeyLevelsPanel` 要用可疑對，收判定物件本身（補 5.3）。
4. **T-4 G 規則適用判斷式**（X-6）：`app/lib/dailyBarsUsability.ts` 匯出唯一的 `isGapRuleApplicable(market: Market)`。`evaluateDailyBarsUsability` 內部呼叫它；`page.tsx` 為了呈現另外呼叫一次，結果以必填 prop 傳給 `KeyLevelsPanel`，當作 W-22、W-2 的條件。`KeyLevelsPanel` 既有的選填 `market` 只給 F-7 價格單位徽章用，語意不變。
5. **T-5 `{x}` 的格式**：一律用 `KeyLevelsPanel.tsx` 既有的 `fmtPct`（RC-762、RC-1492），改成匯出、函式本體零差異；W-1、RC-763 第一行共用，不另寫格式化。
6. **T-6 常數位置**：W-2 單處版、多處版和 RC-762 偽陰性句常數放 `app/position/[symbol]/KeyLevelsPanel.tsx`，和 R7、`KEY_LEVELS_NO_DATA_STATEMENT` 放在一起，W-22 由偽陰性句常數組字；RC-763 第一行兩版和第二行 A 版放 `app/lib/decisionCardWording.ts`，兩格名稱由 `KEY_LEVELS_LADDER_RUNG_CLOSE`、`KEY_LEVELS_STOP_CARD_TITLE` 組字。
7. **T-7 技術分析區的 gap 模式**（細化 5.1「K 線保留；指標數值、疊加線、指標卡、一句結論都不顯示；附 W-1」）：
   - 保留：`PriceChart`（不傳 `movingAverages`，不畫疊加線）；`<details>` 本身；兩行「資料來源：…」和徽章；「共 N 根日線」那一行；頁尾導引句。
   - 不顯示：`IndicatorOverviewChipsRow`；signals 在 chips 位置的 Error／Insufficient 面板（比照 RC-764）；一句結論；`TechnicalIndicatorsPanel` 和它的骨架。
   - W-1 放在 local 分頁的主視圖、`<details>` 外。TradingView 分頁和 `DETAILS_SUMMARY_TECHNICAL` 零差異（比照 RC-766 第 2 點的過渡）。
   - **圖下註記**（2026-12-11 裁定）：`PriceChart` 在沒有均線資料、而且 `movingAveragesPending` 為假時，會自己在圖下印「均線資料不足，未繪製 MA5/20/60 疊圖。」。照字面不傳 `movingAverages`，這行就會出現：它不在上列保留清單內，而且「資料不足」是錯誤歸因（不畫疊加線的原因是疑似跳空，W-1 已經說明）。gap 分支改傳 `PriceChart` 既有的 `movingAveragesPending`（恆為真），它在 `PriceChart` 內唯一的效果就是壓掉這一行；`PriceChart` 零差異，沒有新字面。測試鎖：gap 整頁不含「均線資料不足」（`gapPageMatrix.test.ts`）。
   - 這是借用：`movingAveragesPending` 的原意是「signals 還在載入」。另加語意明確的新 prop 會牴觸「`PriceChart` 零差異」；照字面讓註記印出，會牴觸本點的元素清單。兩害取輕。
   - 殘留：`PriceChart` 圖容器的 `aria-label="日K線與均線圖"` 在 gap 時照舊（沒有疊加線也這樣念）。這是 `PriceChart` 的既有行為，signals 載入中、均線資料不足時本來就如此，F-3 不處理；日後改 `PriceChart` 時一併看。
   - 失效條件：`movingAveragesPending` 日後在 `PriceChart` 內多了壓掉註記以外的效果（例如骨架、載入中字樣），或被改名、移除時，gap 分支的處置要重新評估，先回報 tech-architect；不得讓 gap 時出現「均線資料不足」或任何「載入中」的暗示。
   - 發現上述以外的元素 → 停止回報 tech-architect。
8. **T-8 F-T7 的 `usable` 例外**：補 5.2 第 8 點「W-22 是 usable 格唯一的例外」的範圍是 5.1 各列。頁尾「進場觀察」組裡的 RC-803 改寫、RC-860 改寫是常駐字面，`usable` 時也會出現（RC-1514、補五 4）；整頁和 base 逐字比對時，這兩處是核可差異，其他任何 `usable` 差異 → 停止回報。
9. **`ENTRY_RANGE_QUALIFIER` 的所指**（2026-12-11 確認）：補 5.4 第 3 點（RC-808 PR-γ 第 1 點）、補 5.7 (c)、F-T21 和 [F3單] 寫的 `ENTRY_RANGE_QUALIFIER`，不是正式程式的匯出常數，而是 `app/lib/__tests__/componentWordingScan.test.ts` 裡的測試區域名稱（F-3 前 `:2095`）。實際落點是 `app/lib/entryObservationWording.ts` 內 `buildEntryBasisRange(n)` 回傳的 `qualifier`（F-3 前 `:110`）。F-3 依位置和語意在這裡改成 RC-803 改寫；`n` 是 null 或數值時都回同一句，和 F-T21 擴充 RC-860 改寫第 5 點列的 `buildEntryBasisRange(252).qualifier`、`buildEntryBasisRange(null).qualifier` 一致。不必為此新增匯出常數。
10. **允許修改的既有斷言 H-9～H-12**（`app/lib/__tests__/dailyBarsVerdict.test.ts`；[F3單] 追加節。H-1～H-8 見 [F3單] 本文的表）：
    - H-9（行為變更，1.2）：property 中 `unusable`、`empty` 兩行不變；`usable` 那行改成「status 是 `usable` 或 `gap` ⇔ 非空且列表為空」；另加「`gap` ⇒ `isGapRuleApplicable(c.market)` 成立」。
    - H-10（行為變更，1.1）：codes 那行不變；status 集合改成四種（含 `gap`）。
    - H-11（原始碼形狀斷言，補 5.2 第 2 點）：11% 浮點守門只跑 F-2 既有案例，斷言本體逐字不變；G 案例改由直接斷言保護。
    - H-12（原始碼形狀斷言，補 5.2 第 9 點）：格式守門對 F-2 既有案例沿用 `/^-?\d+(\.\d+)?$/`；G 案例改用 `/^\d+(\.\d+)?$/` 或 `/^\d(\.\d+)?E[-+]\d+$/`，四個價格同一字串；「數字後接非數字字元」照樣擋。
    - H-1～H-12 以外，F-3 不得改任何既有斷言的預期；改寫後的斷言照舊受 K-16 保護。
11. **輸入修正與補傳的裁定**（2026-12-11）：
    - (a) I-1，`app/lib/__tests__/keyLevels.test.ts` 錨點性質測試：波動度陣列最後一項 0.6 改 0.2，**接受**。每日收盤變動是 (u − 0.5) × vol、u ∈ [0, 1)，vol = 0.2 時嚴格小於 10%，下限截斷只會縮小變動，所以 400 組都不會被判 `gap`，不靠種子運氣；預期不變，沒有改用 US。代價：台股下的極端波動序列不再覆蓋；這類序列在台股本來就判 `gap`、`computeKeyLevels` 回 null，由 F-T2、F-T19 鎖住。建議（非合併前提）另加一組 `market` 為 `"US"`、vol 0.6 的同一性質測試，補回極端波動下的不等式覆蓋；這是新增案例，不屬於 I-1 禁止的「改用 US 規避」。
    - (b) I-1，`app/lib/__tests__/riskRemediationItem4.test.ts`「基準是最新一根收盤」：加一根中間棒，**接受，附條件**：中間棒收盤從 111 改成 110（第 19 根 open 同步改成 110），讓兩段變動（10%、約 9.1%）都離開 11% 邊界。目前 100→111 恰好落在門檻上，這支測試會和 G 規則的邊界綁在一起，例如變異 `>` 改 `>=` 時，會為了和本測試無關的原因變紅。預期 120 和 0.92 不變，仍屬 I-1，合併前改。
    - (c) `quantityAbsenceCause`、`ruleInvalidationDisclosure`、`limitNotices` 三支測試補傳 `barsUsability: null`：**接受**，歸入 X-4「只補傳，不改預期」。三支的 `makeBars(80)` 收盤最高 106、high 固定 105，違反 V-3，F-2 起判 `unusable`；F-3 前 `DecisionCard` 內部重算後 `computeKeyLevels` 本來就回 null，預設判定 null 又讓 unusable 呈現不出現。補傳 null，輸出和 F-3 前逐位元相同；補傳 `evaluateDailyBarsUsability(bars, "TW")` 會多出 unusable 呈現、改到預期，違反 X-4。
      - 另案（不併入 F-3，不擋合併）：這三支測試鎖住的是「有日線、卻沒有判定」的組合，個股頁不會出現（判定只在日線 envelope 為 ok 時計算，其他情形傳給決策卡的日線是 null）。F-3 合併後由 frontend-engineer 另開測試 PR：把 fixture 修成通過 V 規則和 G 規則（或改成明確的 `unusable` fixture），改傳 `evaluateDailyBarsUsability(bars, "TW")`，再依各測試原意判斷預期要不要改；要改預期，先經 tech-architect 分類。順帶盤點其他用 null 或手寫判定物件、而日線本身違反 V 規則或 G 規則的 fixture。屬 F-2 遺留；不改任何字面時不必送風控。
12. **qa-reviewer 逐條核對**（[F3單] 追加節「對實作的約束」，加上本點）：
    - `app/lib/dailyBarsUsability.ts` 沒有 `\b\d+n\b` 形式的 literal，沒有 `BigInt(Number`、`BigInt(parse`、`BigInt(Math`、`BigInt(` 後面直接接數字，沒有 bigint 的 `**`，沒有 `typeof BigInt`；
    - 精確語法 regex 不匯出，F-T1 的匯出字串常數清單不變；
    - 第 2 點第 5 項的浮點路徑只用 V-1 那支 `parsePrice`，降級以「對」為單位，沒有整批改用浮點；
    - G 掃描在 `listBarsViolations` 為空之後才跑，只有一份；`SuspectedGap` 沒有 bigint 欄位；
    - `tsconfig.json`、`next.config.ts`、`package.json` 零差異；
    - gap 分支的 `PriceChart` 不收 `movingAverages`、收 `movingAveragesPending`，`PriceChart` 元件零差異（第 7 點）。
13. **risk-gate 知悉事項**（[F3單] 合併條件 5 (3)）：第 1～8 點；第 2 點殘留 (a)(b)；第 7 點的圖下註記處置和 `aria-label` 殘留；RC-1501 的殘留；台股相鄰收盤大變動的批次會收起技術指標、關鍵價位和進場條件。

### 補五 3. 對實作的約束（qa-reviewer 逐條核對）
- X-1：F-2 的 diff 不得含 `market` 參數、G 規則、`gap` 狀態、W-22，也不得改 `computeKeyLevels` 的簽名或 `KeyLevelsPanel.tsx`。
- X-2：F-3 起，非測試程式碼裡呼叫 `evaluateDailyBarsUsability(` 的地方，只有 `app/position/[symbol]/page.tsx` 一處。新增呼叫點要先經 tech-architect 同意，並列進允許清單。
- X-3：在 `app/lib/dailyBarsUsability.ts` 以外的非測試檔，不得構造 `DailyBarsUsability` 的值。原始碼掃描：`status: "usable"`、`status: "unusable"`、`status: "empty"`、`status: "gap"` 這幾種字面只出現在該檔。測試檔建立判定時，優先呼叫 `evaluateDailyBarsUsability`。
- X-4：`DecisionCard` 的 `barsUsability`、`KeyLevelsPanel` 的判定 prop、`buildKeyLevelsFooterItems` 的判定參數都是必填，沒有預設值。既有測試因此要補傳判定的，只能補傳，不得改預期輸出。每一處都列進 PR 說明。
- X-5：`DecisionCard` 的 R-2-a 守門零差異：`no_price` 時不呼叫 `computeKeyLevels`。
- X-6：G 規則適用與否的判斷式只有一份，在 `app/lib/dailyBarsUsability.ts`。W-22 的顯示條件、RC-762 的出現條件都呼叫它，不得另寫 `market === "TW"`。
- X-7：F-3 的合併前提（RC-1438 第 6 點擴及）：
  - (a) 補 5.4 經風控裁定：已達成（RC-1432、RC-1434）；
  - (b) 補 5.5 經 quant 確認：已達成（2026-12-09，一致，[Q55]）；
  - (c) 下列字面經風控逐字審定稿：RC-803 改寫、W-1 重新起草、補 5.7 (b) gap 版清單的每一項（16 項，含 W-14c；RC-1455）、W-3（RC-1457）、RC-860 改寫（RC-1494、RC-1518）。定稿紀錄：前四者合計 19 項，見 [RC149x] RC-1490 定稿表；RC-860 改寫見 [RC151x] RC-1510，全文見補 5.7 (c)。本項已達成（RC-1490、RC-1510；RC-1574 確認）；
  - (d) W-19 gap 版的落地前提（補 5.7 (b)）成立；
  - (e) ADR-0047 的後端 PR 已合併進 `product/stock-desk`；W-e 經風控逐字審定稿是該 PR 的合併前提（W-e 已定稿：RC-1540，見 ADR-0047 D-3）；
  - (f) 風控已確認 RC-1491、RC-1517 的 ^TWII 失效條件改寫（補五 5）：已達成（RC-1569），自 P-IDX 合併進 `product/stock-desk` 起生效（補 5.2 第 6 點）；
  - (g) 補 5.7 (d) 的落地條件、F-T9 補充、F-T21 擴充、K-32 都照做；本補充 2026-12-11 依 RC-1568 補寫的部分，已經風控看過 diff（RC-1568；RC-1577 確認）。前半句的 F-3 實作細節（TA 解讀）見補 5.10。
  - (h) 補 5.10 已在 F-3 合併前落檔，風控看過 diff（[F3單] 合併條件 7）；
  - W-2（RC-762）、RC-763 第一行和第二行 A 版、W-19 gap 版、W-22（RC-804）都已定稿，不再起草。
  - (c)～(h) 任一項沒有達成，F-3 不得合併。
- X-8：F-3 的 PR 說明附上：
  - 四個呼叫端改動前後的對照，附行號；
  - ADR-0047 後端 PR 的合併 commit，以及該 PR 中 `/api/bars`、`/api/signals`、`/api/advice` 對 `^TWII`（TW）回 `insufficient_data` 的測試名稱；
  - X-4 補傳判定的測試清單；
  - 個股頁在 `gap` 狀態下面板一定會渲染的查證（RC-1433「整頁剛好 1 次」以此為前提）。查證結果（[FE-TWII] 第 2 題，2026-12-09）：外層唯一的守門是 `page.tsx:533` 的 `bars.data && bars.data.status === "ok"`，gap 判定也只在同一個條件下才算，所以有 gap 判定時面板一定掛載；但面板內的 `KeyLevelsPanel.tsx:497-506` 在 `computeKeyLevels` 回 null 時會提前返回，只輸出標題和 `KEY_LEVELS_NO_DATA_STATEMENT`。F-3 必須把 W-2 和偽陰性句放進這個 null 分支（`gap` 時取代 `KEY_LEVELS_NO_DATA_STATEMENT`），用 F-T19 的 null 分支測試鎖住；PR 說明附上該分支改動前後的對照和行號；
  - F-T21 的 e2e 截圖。
- X-9（F-2，補 5.2 第 4 點）：
  - `DailyBarsUsability` 的 `usable`、`unusable`、`empty` 成員都只有 `status`（F-3 起 `gap` 成員另帶唯讀、非空的可疑對列表，見補 5.10 第 1 點）；
  - 非測試檔裡呼叫 `listBarsViolations(` 的只有 `app/lib/dailyBarsUsability.ts`；
  - 該檔只有一份 V 規則掃描，`evaluateDailyBarsUsability` 由 `listBarsViolations` 推出；
  - 原因列表不出現在任何元件 props 裡。
- X-10（F-2，補 5.2 第 7 點）：
  - `app/lib/dailyBarsUsability.ts` 不得出現 `new Date(`、`Date.parse(`；
  - V-5 只用固定的格式 regex 加字串比較；
  - PR 說明附上 [DL1209] 的出處（檔案:行號）。
- X-11（F-2，補 5.2 第 9 點）：
  - V-1 用 `Number.parseFloat`，F-2 不得自行收緊或放寬；
  - golden fixture 不含「數字後接非數字字元」的價格字串。
- X-12（F-3，W-22；RC-1431、RC-1436）：
  - W-22 常數在 `app/position/[symbol]/KeyLevelsPanel.tsx`，由前綴字面、RC-762 偽陰性句常數、後綴字面組成；
  - 渲染成獨立的 `<p>`，位於 R7 和 R6 區塊之間，不在 `anchorSource !== "holding-unknown"` 區塊內；
  - 沒有補 5.7 (a) 第 7 點禁止的 class 或屬性；
  - R7 原始碼和渲染結果零差異。
- X-13（F-3，gap 版；RC-1434）：
  - 補 5.7 (b) 每一項都是各自匯出的 gap 版常數；
  - `gap` 分支不渲染表中右欄的 unusable 版常數；
  - unusable 版常數本身零差異。
- X-14（F-3，RC-800 作廢；RC-1433）：
  - 非測試原始碼不得出現 RC-800 的字面，以「指標數值可能因此失真」做 Grep 判斷；
  - RC-808 PR-γ 第 2、3、4 點（RC-800）不實作，包括第 2 點「RC-800 單處版、多處版都 `toBe`」（RC-1452）；
  - 不得依消費端分別計算 `{d}`、`{x}`、`{k}`，可疑對列表只有一份。
- X-15（F-3，補 5.2 第 6 點）：
  - `evaluateDailyBarsUsability` 的簽名照補 5.2 第 1 點，不得多出代號或 `isIndex` 參數；
  - 前端非測試程式碼不得出現 `TWII` 字樣，也不得有 `startsWith("^")`，或比對 `%5E` 的特判（原始碼掃描）；
  - `app/position/[symbol]/page.tsx` 取 symbol 的地方不加格式檢查。

### 補五 4. Consequences（後果）
- 好處：
  - 個股頁只有一份判定，`market` 漏傳的 fail-open 在型別層就擋下來；
  - F-2、F-3 的分界、原因列表的格式有明文，golden fixture 前後端可以對齊；
  - 原因列表放在判定物件外，從結構上不會流進元件；既有的判定 `toEqual` 斷言和型別字面值都不用改；本補充和 F-2 的實作依據（[TA-F2] T-1）一致；
  - RC-762、RC-763、RC-800、RC-803、RC-806、RC-808 的過時前提在 F-3 合併前浮上檯面，不會帶著錯的前提定稿；
  - 偵測上線後，「沒說話」不會被讀成「檢查過了」；W-22 沿用已定稿的 RC-804，不必重新起草，偽陰性句只有一份常數；
  - gap 版清單完整列出，不會有任何一格在 `gap` 時沿用壞值的歸因。
- 壞處：
  - `KeyLevelsPanel`、`buildKeyLevelsFooterItems`、`DecisionCard` 的介面都要改，F-3 的 diff 變大，渲染這幾個元件的既有測試要補傳判定；
  - F-2 到 F-3 這段期間，`computeKeyLevels` 仍會在內部重算，只是只有 V 規則時結果相同；
  - 採 A 的代價：呼叫端同時要狀態和原因時要掃描兩次（資料只有數百根，可以忽略）；F-3 的 `gap` 可疑對如果放進判定物件，和 `unusable` 的做法不對稱；
  - high < low 的那一根固定記三筆 V-3，列表比較長；規則固定，前後端仍可對齊；
  - live 路徑上游回傳同日重複時，整批依 V-5 判 `unusable`，頻率沒有查證；
  - V-1 沿用 `Number.parseFloat`，`"12abc"` 這類值在過渡期會通過 V-1，登記前前後端的解析有落差；
  - 5.1 的 `usable` 欄多一個例外；W-22 放在「詳細」裡，`usable` 時主視圖不揭露偵測的限制，效果有限，責任歸 CEO 2026-09-19（RC-1431）；
  - 整批判定下，可疑對可能比面板的 252 根還舊（可能是一年多以前的 `{d}`），W-2 照樣出現，讀者可能以為那一天落在面板的計算範圍內；方向是多拒算，風控接受（RC-1432）；
  - F-3 的字面量大增：gap 版 16 項（含 W-14c，RC-1455）、W-1、W-3、RC-803 改寫都要起草和逐字審，F-3 的合併前提從補 5.4、補 5.5 換成這批字面（X-7）；
  - 持有防禦型的第二行（RC-763 A 版，說「可能受影響」）和 W-5a gap 版（說「不顯示」）之間有落差，方向偏謹慎，比照 RC-926 接受（RC-1434）。
  - RC-860 改寫是常駐字面，`usable` 時規則條頁尾也多出 C 段；RC-803 改寫、RC-860 改寫和規則條件閘門（RC-862 (g) 翻轉）綁在同一支 F-3，閘門和 RC-860 改寫又在同一個 commit，revert 的單位變大（RC-1516）；
  - 規則條以外的四條常駐頁尾（趨勢、拉回、動能、成交量）在 `gap` 時照常渲染，殘留接受，不另案（RC-1494 裁定 6）；台股使用者可能把「疑似跳空」讀成正常行情的跳空缺口，殘留接受，實測發現有人誤讀時再送風控（RC-1501）。

### 補五 5. 失效條件（任何一項發生，相關的點失效，先回報 tech-architect）
- 1.2 改成依範圍判定：補 5.4 第 1 點（RC-1432 的出現條件）、第 3 點（RC-1433 的作廢和改寫方向）都失效，送風控重審。
- 個股頁以外的頁面需要 `computeKeyLevels`：照 X-2 在該頁頂層算一次判定，先經 tech-architect 同意。
- 台股漲跌幅限制改變，或查證到恢復交易頭幾天沒有漲跌幅限制，而且影響補 5.5 的天數下限：補 5.5 重新推論。quant 回「不一致」時，W-22 和 RC-762 偽陰性句一起退回風控（RC-1436）。
- G 規則的適用範圍或比較方式改變（含 G-4 上線、F-4 改讀後端判定）：W-22 送回風控重審（RC-1436）。
- R7 回到主視圖或移到別處：W-22 一起移；R7 被刪除：W-22 送回風控重審（RC-1431）。
- 個股頁在 `gap` 狀態下面板不一定渲染：RC-1433「整頁剛好 1 次偽陰性句」的承擔方式失效，W-1 送回風控。
- 個股頁對任何 `^` 開頭代號取得 `status="ok"` 的日線時（不論是否進入判定；RC-1550 required 第 1 項），補 5.2 第 6 點的裁定失效，第 4 節簽名要重新評估；W-22、RC-803 改寫、RC-860 改寫、W-1、W-3 送回風控（RC-1491、RC-1517 改寫後的條件；本項只改寫兩者的 ^TWII 那一項，RC-1491、RC-1517 其餘失效條件不受本改寫影響，見本節「RC-1491、RC-1517 其餘失效條件」；RC-1568）。可能的情形包括：
  - ADR-0047 的准入被移除或放寬；
  - 新增不經准入就取得日線的個股 endpoint；
  - 把 `^` 代號轉到指數路徑；
  - 個股頁改讀會回指數日線的 endpoint。
- **RC-1491、RC-1517 其餘失效條件**（不受上一項 ^TWII 改寫影響；2026-12-11 依 RC-1568 補寫，原文見 [RC149x] RC-1491、[RC151x] RC-1517）：
  - 5.1 改成 `gap` 時位階條件照常判定：RC-803 改寫送回風控（RC-1491）；
  - 5.1 改成 `gap` 時規則條件照常判定：RC-860 改寫送回風控（RC-1517）；
  - **G-5 例外**：1.4 G-5 目前是查證之前一律照常套用。日後 [Q] δ-3 的例外對任何台股代號生效時，C 段（「台股日線中，有相鄰兩根的收盤價變動幅度較大時，本條也無法判定」）對那些代號不成立；
  - **G-4 或 F-4**：G 規則的比較方式改變時（G-4 登記後的後端版上線、F-4 改讀後端判定），C 段「相鄰兩根的收盤價變動幅度較大」就不再等於觸發條件：已知除權息事件會改成和參考價比較，原始收盤價大幅變動時不一定判 gap，句子卻說無法判定；因子不可用時會直接判疑似，沒有大幅變動也可能判 gap；
  - 上面 G-5 例外、G-4 或 F-4 兩項，任一發生時，**RC-803 改寫、RC-860 改寫、W-3、W-1** 都要送回風控重審（RC-1517；RC-1491 當初漏列這兩項，RC-803 改寫一樣適用）。觸發點和上方 W-22 的 G-4、F-4 條件（RC-1436）相同，發生時一併送審。
- W-13 gap 版日後改掉原因說法，或被拿掉：W-12a 同字的前提不成立，W-12a 送回風控（RC-1497，比照 RC-1018）。
- F-4 改成讀後端判定：補 5.3 的判定來源依 1.5 (d) 重新評估。
- 後端 `Bar.date` 不再保證固定寬度 `YYYY-MM-DD`（例如 `apps/stock-desk/backend/app/api/bars.py` 改了序列化方式，或 `Bar.date` 改型別）：補 5.2 第 7 點的規則失效，改照該點「格式前提失效時」處理。
- 任何呈現面需要讀 `unusable` 的逐筆原因：補 5.2 第 4 點「判定物件只帶 `status`」和使用限制要重新評估，先經 tech-architect 和風控；第 3 節禁止顯示原始代號照樣適用。
- 5.1 gap 欄改成顯示任何指標數值：補 5.4 第 3 點「RC-802 在 `gap` 下不觸發回審」的判斷失效，RC-802 兩句退回風控（RC-1459）。
- 補 5.10 列的失效條件（第 2 點 T-2 的價格格式與建置目標前提、第 7 點 `movingAveragesPending` 的語意）：照該點處理，先回報 tech-architect。

### 補五 6. 待決事項
- risk-compliance-officer：
  - 新增：W-e 逐字審，含 US 的 `^` 代號改用 W-e 的知悉（ADR-0047）：已完成，RC-1540 定稿（`work/reviews/2026-12-09-W-e原因句逐字審-RC1540至RC1550-風控.md`）；
  - 新增：確認 RC-1491、RC-1517 的 ^TWII 失效條件改寫（補 5.2 第 6 點、補五 5）：已確認（RC-1569，X-7 (f) 成立，自 P-IDX 合併起生效）；
  - 本補充修訂版的落檔核對：已通過（RC-1450）；RC-1452、RC-1453、RC-1455 三處補修已核對完畢（RC-1480，[RC148x]）；RC-1550 補修已核對完畢（RC-1560，[RC156x]）；
  - 新增：2026-12-11 依 RC-1568 補寫的部分（正文第 190 行、5.1 進場觀察列、F-T9 的 RC-860 所指；補 5.7 (b) 表前、(c)、(d)；X-7 (c)、(g)；X-8；F-T9 補充、F-T19、F-T21 擴充、K-31、K-32；補五 5），落檔後看 diff 確認：已確認（RC-1570～RC-1573 內容核對；coordinator 依 RC-1579 補記 `b9920895` 的 git diff，RC-1577 確認；X-7 (g) 後半句成立）；
  - 逐字審：RC-803 改寫、W-1、W-3、補 5.7 (b) gap 版全表（16 項）：19 項已照主案定稿（RC-1490）；新增的 RC-860 改寫已定稿（RC-1510）。X-7 (c) 已達成（RC-1490、RC-1510；RC-1574 確認）；
  - 新增：補 5.10 落檔後看 diff（[F3單] 合併條件 7、X-7 (h)）；risk-gate 時知悉補 5.10 第 13 點各項；
  - 新增（RC-1578）：F-3 PR 實作出來的字面，經風控 PR 層級逐字審，確認和 RC-1490、RC-1510 逐字一致；這是 risk-gate 階段的事，不屬 X-7 (c)（RC-1574）；
  - W-12a 如果 creative 主張同字，在逐字審全表時一併裁定，前置條件見補 5.7 (b)（RC-1458）：已裁定核准同字（RC-1497），條件見補 5.7 (d) 第 6 點；
  - 已確認、移出待決（2026-12-09）：W-14c 列入補 5.7 (b)，附四項條件（RC-1455）；RC-1438 下一步第 4 點的「W-2」是筆誤，W-2 就是 RC-762 定稿，不起草（RC-1456）；W-3 補進 X-7 (c) 和 creative 起草清單，附不得和常駐頁尾矛盾的要求（RC-1457）；W-12a 預設改字（RC-1458）；RC-802 的回審條件在 `gap` 下不觸發（RC-1459，見補 5.4 第 3 點）。
- creative-lead：
  - 一次起草 RC-803 改寫、W-1、W-3，以及補 5.7 (b) 全表的 gap 版（16 項，含 W-14c），照補 5.4 第 2、3 點和補 5.7 (b) 的起草要求，送風控逐字審；不必等本補充的補修落檔：已完成（RC-1490 定稿）；另起草 RC-860 改寫：已完成（RC-1510 定稿）；
  - 起草時一併遵守：不寫門檻數字，變動幅度只用 `{x}` 呈現（RC-1453；W-1、W-3 比照）；W-14c gap 版四項條件（RC-1455）；W-3 不得和進場觀察常駐頁尾矛盾（RC-1457）；W-12a 主張同字時明示理由（RC-1458）；
  - W-22 不起草（RC-804 已定稿）；
  - 新增：起草 W-e，照 ADR-0047 D-3 的行為要求：已完成（RC-1540 主案照准）。
- frontend-engineer：
  - 補 5.2 第 6 點 ^TWII 查證：已完成（[FE-TWII]），移出待決；
  - 個股頁在 `gap` 狀態下面板一定會渲染（X-8）：已查證（[FE-TWII] 第 2 題），外層成立；F-3 要處理 `KeyLevelsPanel.tsx:497-506` 的 null 分支（X-8、F-T19），由 qa-reviewer 核對。
  - 新增（另案，不擋 F-3）：補 5.10 第 11 點 (c) 的 fixture 修正與盤點，F-3 合併後另開測試 PR；同點 (a) 的 US 極端波動案例可一併補（建議，非必要）。
- dev-lead（登記時，B-1）：
  - 補 5.2 第 9 點，後端 `Decimal` 解析和前端 V-1 的對齊方式，最晚在 F-4 之前（RC-1437 (b)）；範圍延伸到 F-3 G 規則的契約外路徑（補 5.10 第 2 點殘留 (b)：`"12abc"` 在 G 比較中也讀成 12，[TA-T2]）；後端價格正規化輸出（補 5.10 第 2 點第 9 項）可一併評估，非必要；
  - 後端原因列表的 V-3 歸屬和筆數，要和補 5.2 第 4 點一致（見補五 7）；
  - 新增：ADR-0047 後端 PR，照 ADR-0047 的 B-1～B-9 和 T-1～T-7，送 qa-reviewer 審查（含 Codex 第二意見）。
- product-manager（另案，不阻擋 F-2、F-3）：後端 live 路徑的同日重複，要不要在源頭去重或拒絕（[DL1209] 下一步第 2 點），驗收條件出來後由 CEO 或 tech-architect 決定。

### 補五 7. 未查證事項
- CEO 2026-09-19「收進詳細」裁定的原文：風控已讀（RC-1431 引 `work/stock-desk-一眼一句簡化-派工單.md:175-177`），TA 沒有讀。
- 目錄資料庫實際有沒有收錄 `^` 代號（依程式判斷不會；就算有，候選點進去也一樣被准入拒絕，不影響裁定）。
- （原列的「個股頁在 `gap` 狀態下，關鍵價位面板是否一定會渲染」已由 [FE-TWII] 第 2 題查證：外層一定掛載，面板內的 null 分支要由 F-3 處理。移到 X-8、F-T19，不再列在本節。）
- （原列的「RC-762 偽陰性句常數實際放在哪個檔」已查清：F-3（分支 `feat/f3-gap-detection`）照補 5.10 第 6 點放在 `app/position/[symbol]/KeyLevelsPanel.tsx`。）（原列的「RC-803 目前在程式裡的落地狀態」「W-3 是否已有起草紀錄」已查清：`app/lib/entryObservationWording.ts:110` 仍是 RC-700～RC-705 原句，RC-803 舊版從來沒有落地（RC-1491）；W-3 已起草並定稿（RC-1490）。）
- `/api/bars` 540 個日曆天實際對應幾個交易日（約 370 是推估）。
- 恢復交易頭幾天的漲跌幅制度（quant δ-3）。
- （原列的「渲染 `DecisionCard`、`KeyLevelsPanel` 時沒有傳判定的既有測試有幾處」已由 F-3 交件的 X-4 補傳清單回答（[FE-F3]），不再列在本節。）
- live provider 回傳同日重複 bar 的實際頻率，也就是 V-5 會讓多少批次判為 `unusable`。
- 後端 `quality._check_ohlc_consistency` 的逐欄歸屬和筆數，跟補 5.2 第 4 點的 V-3 產生規則是否一致。2.1 要求該函式判斷邏輯不變；歸屬或筆數不同時，登記時由後端判定模組包一層對齊，以 golden fixture 為準。TA 沒有讀該函式。
- （原列的「前端 `Bar` 的 OHLC 型別」已查證：`string`（`types.ts:482-491`，[DL-SER]；frontend-engineer F-3 開工時在分支 HEAD 重讀），移到補 5.10 第 2 點第 8 項，不再列在本節。）
- `Number.parseFloat` 和後端 `Decimal` 在其他輸入上的差異，例如前後空白、指數溢位（`"1e400"` 前端解析成 Infinity，判 V-1）。登記時一併盤點。
- 補 5.7 (b) 的常數行號是 TA 2026-12-09 讀到的現況，F-1 之後有沒有其他分支改動過，沒有核對 git 狀態。
- （原列的「`Bar.date` 的格式」已由 [DL1209] 查證，移到補 5.2 第 7 點，不再列在本節。）
