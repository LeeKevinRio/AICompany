# ADR-δ 草案第三次修訂（依 RC-910～RC-918，整併稿）

- 審查者：tech-architect
- 日期：2026-11-26
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

1. ADR-δ 第三次修訂已完成，附上整份合併稿，可以直接交 tech-writer 落檔為 proposed。合併稿 = 第一次修訂稿，套用第二次補件的替換段落，再加上這次依 RC-910～RC-918 的修改。
   - 標頭狀態寫「proposed（第三次修訂，2026-11-26）」，來源清單有 [DL3] 和 [RC91x]。
   - 第 8 節照錄 RC-917 全文，一字未改。
2. RC-918 第 1 點列的各項都已併入：
   - **RC-911**：2.4 第 4 點 (i) 改成照現行規則彙總，彙總結果是防禦方向才輸出；6.1 的「防禦型加建構型」拆成兩則測試。
   - **W 編號**：RC-911 suggested 的說明句另編 **W-18**；W-16 依 RC-916 擴及 S1、S2，分「壞值」「疑似跳空」兩個變體。
   - **RC-910 第 7 項**：W-6 改成涵蓋三種分支。
   - **RC-910 第 13 項**：cap 4 的狀態欄不得顯示通過，要用固定 id 辨識，辨識不出來就 fail-closed。
   - **RC-910 第 27 項**：未決事項加上 qa-reviewer 確認 ADR-0030 的推定，確認之前保留「推定」字樣。
   - **RC-914 第 1、2 點**：補上比較時的表示方式和 fail-closed 規則，6.1 補兩則測試。
   - **K-16**：鎖住 5.7。
3. 風控回報裡另有幾條 required 條件，coordinator 這次沒點名，我也一併寫進稿裡，因為落檔後就是實作的約束。對照表第 61～66 項標了「額外併入」，請一起核對：
   - RC-912 的 F-4 條件；
   - RC-914 第 3、4 點；
   - RC-915 第 1～3 點；
   - RC-916 第 1、2 點；
   - RC-918 第 2 點的起草提示。
4. 我自己補的有兩處，不是風控要求的：
   - RC-911 的拆分邏輯同樣適用在「防禦型加中性」，所以這一組也拆成兩則測試（第 52 項）；
   - 依 RC-914 的精神，`as_of` 帶時區時轉成交易日，多加一則測試（第 57 項）。

## 發現

### 修訂對照表（第三次修訂，第 51 項起）

| # | 來源 | 修訂位置 | 改成什麼 |
|---|---|---|---|
| 51 | RC-911 | 2.4 第 4 點 (i)、(ii)、(iii)；新增 (vii)；Consequences「好處」第 3 條 | (i) 判定不是 usable 時，對可評估的結果照現行規則彙總：方向平手依 `DIRECTION_PRECEDENCE`，方向內的動作平手依 `ACTION_PRECEDENCE`。彙總出的方向是 defensive，就輸出彙總出的動作，`confidence` 上限 low。(ii) 彙總出的方向是 constructive 或 neutral，或什麼都沒命中，一律 `insufficient_data`。(iii) 被比下去的防禦型命中照樣列出。新增 (vii)：不可用時的輸出只能是乾淨資料下也會出現的結果，或 `insufficient_data` |
| 52 | RC-911 | 6.1 RC-905 組合測試 | 「防禦型加建構型」拆成防禦較重和建構較重兩則。「防禦型加中性」也照同一邏輯拆成兩則，這是我補的 |
| 53 | RC-911 suggested | 2.4 第 4 點 (iii)；5.6 新增 W-18 | 防禦型有命中、但彙總結果不是防禦方向時，卡片加一句 W-18 |
| 54 | RC-910 第 7 項；RC-918 第 2 點 | 5.1 持有卡和候選卡兩列；5.6 W-6 | W-6 改成「操作摘要在不可用狀態下的附加說明」，持有防禦型、持有非防禦型、候選卡三種分支都出現。要用不同句子的話，在 5.6 用 W-6a、W-6b、W-6c 編號 |
| 55 | RC-910 第 13 項；RC-918 第 2 點 | 5.1 cap 4 列；5.6 W-14；未決事項 | 狀態欄一律不得顯示通過，改成「無法評估」，W-14 是放在這個狀態旁邊的說明句。cap 4 要用上限清單資料裡固定的編號或 id 辨識，不得靠字面或排列位置；辨識不出來時，整份清單附 W-14。`LimitsCheckList.tsx` 能不能辨識，由 frontend-engineer 在 F-1 實作前確認 |
| 56 | RC-910 第 27 項 | 未決事項；與既有 ADR 的關係 | 未決事項加「qa-reviewer 讀 ADR-0030 第 143、151、212 行上下文，確認推定」；確認之前保留「推定」字樣 |
| 57 | RC-914 第 1、2 點 | 2.9 第 2 點 (a-2)；6.1 的 2.9 測試第 11～13 項 | 規定比較時的表示方式：日期只比交易日；close 轉成 `Decimal`，float 一律用 `Decimal(repr(x))` 轉；型別不合、None、轉換例外都判不一致。補「`"100"` 和 `"100.0"` 一致」「型別不合判不一致」兩則；另外補一則時區轉換測試，這是我加的 |
| 58 | RC-916 第 3 點 | 5.6 W-16；2.4 第 2 點；2.4「如果 CEO 選 S1」段 | W-16 改成「整卡因判定回 `insufficient_data` 時的 `reason`」，S1、S2 都適用，分兩個變體：W-16a 壞值、W-16b 疑似跳空 |
| 59 | RC-910 第 9 項 suggested | K-16 新增 | K-16 鎖住 5.7 |
| 60 | RC-917 | 第 8 節 | 換成 RC-917 題目全文，照錄；送出條件依 RC-917 |
| 61 | RC-912（額外併入） | 2.4 第 4 點 (iv)；新增 2.10 的 F-4 條件第 1 點 | (iv) 由「待確認」改成「已同意」。F-4 條件：判定不是 usable 時，`resolveQuantityAbsenceCause` 一律改用 W-5，不得顯示 C-0、Q-a、Q-b 這類成因句 |
| 62 | RC-914 第 3 點（額外併入） | 2.9 第 2 點 (a-2)；未決事項 | 不一致的頻率查證最晚要在 B-2 合併前完成，結果送風控；頻率偏高的話先修資料讀取，不得放寬比較條件 |
| 63 | RC-914 第 4 點（額外併入） | 2.10 第 2 點 | 依比重計算的上限改成不評估時，畫面那一列要顯示「無法評估」，不得直接消失；和 S2 前提 (c) 一起送風控 |
| 64 | RC-915 第 1～3 點（額外併入） | 2.9 第 3 點 | 每個消費端碰到 None 時，都要在畫面上顯示「無法評估」，清單送風控；有 accepted ADR 定義過 0.0 的話，改寫前先送風控；未持有時照舊是 0，不得變成 None |
| 65 | RC-916 第 1、2 點（額外併入） | 2.4 第 2 點；Consequences | 兩種「最新一根涉入判定」都必須帶原因代號，並對應到 W-16，取代現行 `advice.py:244` 的 `reason is None`。字面不得讓人讀成「沒有資料」。Consequences 補上 k = 0 的代價 |
| 66 | RC-918 第 2 點（額外併入） | 5.6 表下說明 | W-9、W-16、W-17、W-18 屬於登記後的 B 系列，現在不起草 |
| 67 | 補件指示；RC-918 第 1 點 | 標頭 | 狀態、決策者、來源清單依指示更新 |

### 第三次修訂合併稿全文

```markdown
# ADR-δ：stock-desk 日線壞值與跳空的判定與處置

- 狀態：proposed（第三次修訂，2026-11-26）
- 日期：2026-11-26
- 決策者：
  - tech-architect：草案，第一、二、三次修訂
  - risk-compliance-officer：第 5 節「前端過渡期」、RC-882、RC-883 各點、2.4 第 4 點的審查，有否決權。行為審查 RC-900～RC-908，修訂核對 RC-910～RC-918
  - CEO：第 8 節，以及本 ADR 轉 accepted
- 編號：暫用「ADR-δ」，由 tech-writer 落檔時取號，不佔用既有編號。建議檔名 slug：`stock-desk-日線壞值與跳空的判定與處置`
- 適用範圍：只限 product/stock-desk。後端路徑相對於 `apps/stock-desk/backend/`，前端路徑相對於 `apps/stock-desk/frontend/`
- 題名變更：quant 前置定義原題為「公司行動偵測與排除」。本 ADR 把「壞值」和「跳空（疑似公司行動）」合成一套判準。公司行動在回測、事件研究、排程台的處置，不在本 ADR 範圍（見 Decision 7）
- 來源（皆在 `work/` 下）：
  - [Q] `reviews/2026-11-25-ADR-δ-ε前置定義-quant.md`
  - [DL] `reviews/2026-11-26-後端日線壞值行為調查-RC872-RC883-dev-lead.md`
  - [DL2] `reviews/2026-11-26-ADR-δ前提查證-code_digest-import圖-dev-lead.md`
  - [DL3] `reviews/2026-11-26-position.weight估值價來源查證-dev-lead.md`
  - [RC87x] `reviews/2026-11-26-PR-α-risk-gate-RC870至RC876-風控.md`
  - [RC88x] `reviews/2026-11-26-PR-β-risk-gate-RC880至RC885-風控.md`
  - [RC90x] `reviews/2026-11-26-ADR-δ草案行為審查-RC900至RC908-風控.md`
  - [RC91x] `reviews/2026-11-26-ADR-δ修訂核對與CEO題目重寫-RC910至RC918-風控.md`
  - [CEO] `dispatch/2026-11-26-CEO決策-高優先問題排程維持原本順序.md`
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
6. **風控要求本 ADR 明定的事**：RC-882 第 4～6 點、RC-883 第 1、3 點、RC-900～RC-907、RC-910～RC-918。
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

## Options（選項比較）

### A. 判準的唯一來源放哪一層

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| A1 只有後端判定，前端只讀 | 只有一份實作 | 要等登記後才做得了；`/api/bars` 和 `/api/advice` 是不同請求，各自要帶判定 | 過渡期前端沒有東西可用 |
| A2 規格寫在 ADR，前後端各自實作，以 golden fixture 加雙邊契約測試對齊 | 前端現在就能做；後端修好之後前端仍保留一層防線（RC-865 第 1 點） | 兩份實作 | 漂移，靠契約測試擋 |
| A3 只做前端 | 改動最少 | 後端 API 照樣輸出放心型結論 | 根因不除 |
| **A4（採用）：壞值用 A2；跳空在過渡期用 A2，登記後改成 A1** | 壞值有雙層防線；跳空需要的除權息事件和交易日曆只有後端有 | 過渡期前端的跳空判斷比較粗 | 過渡期偽陽性比較多，方向是 fail-closed |

### B. 日線不可用時，後端建議卡回什麼（登記後）

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| S1 整張卡回 `insufficient_data`，`advice=None` | 最簡單；沿用既有的「沒有價格」路徑 | 卡片變成 `advice=None`，這張卡上的**風險上限檢查清單**（含持股比重是否超過上限）和**集中度提醒**都會消失。決策卡的 `no_price` 分支不畫上限區塊 | `reason` 字面如果籠統，使用者分不出這和平常的缺資料有何不同（要用 W-16） |
| S2 逐欄位拒算，並套用 2.4 第 4 點的替代規則 | 保留 cap 1～3（依部位計算）和 `concentration_watch`；cap 4 無法評估。比重只讀各持倉最新一根的快取 close，**歷史日線有壞值不影響比重**（[DL3]） | 改動比較多；標題和 S1 一樣是「資料不足」；持有卡最多 1/12 可評估，候選卡 0/12 | 最新一根本身涉入時，兩案都整卡回資料不足（2.4 第 2 點）。比重和本卡日線是兩次獨立讀取，不保證一致，所以用 2.9 的一致性檢查，不一致就跳過比重規則 |
| S3 卡片維持 ok，只加註 | 改動最小 | 後端仍會輸出 `hold`／medium／100% | 只能當過渡期的現況，不能當終態 |

- 兩案在標題層面相同，差別只在上限清單和集中度提醒（RC-905 第 4 點）。S2 多保留的集中度提醒，只在「歷史日線有錯、最新一根正常、兩次讀取一致」時才出現。
- tech-architect 傾向 S2，理由是上限清單本身就是風控揭露；但實際多保留的東西很少，所以交 CEO 決定（第 8 節）。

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
- `gap` 時，關鍵價位和進場觀察只能出現 W-2、W-3 的 gap 版，**不得**出現 RC-860 的「沒有可用日線」句。由 F-T9 鎖住。

### 2. 後端處置（登記後才實作，依 [CEO]）

**2.1 判定模組**：
- 新套件，名稱暫定 `app/barverdict/`，提供 `evaluate_daily_bars(bars, *, market, events, calendar) -> DailyBarsVerdict`，並匯出 `BARS_VERDICT_VERSION`。
- 不得寫在 `PriceBar`、`freshness.py`（見 Context 7(c)），不得 import `app.dirdef`、`app.sectors`、`app.data.session_calendar`，也不得被 Context 7(c) 那兩層的模組 import。
- V-3 呼叫 `quality.py` 公開化之後的 OHLC 一致性函式。這個函式就是現有的 `_check_ohlc_consistency`，改名公開，判斷邏輯不變。`quality.py` 已查證不在 digest 範圍內，可以修改。
- `quality.py` 維持「只偵測、只回報」，要不要拒算由判定模組決定。

**2.2 套用位置（採 Options G2）**：
- 在 api 層呼叫端套用：`api/bars.py`、`api/signals.py`、`api/advice.py`，以及另一支 PR 的 `alerts/snapshot.py`。
- 由同一個函式 `apply_bars_verdict(signals, verdict)` 把受影響的欄位改成 None 並附原因代號。
- `compute_signals` 不改。`app/signals/*` 已查證不在 digest 範圍內，所以這純粹是設計取捨，理由見 Options G。

**2.3 各 endpoint**：
- `/api/bars`：維持 ok ⇔ 至少一根；新增 `bars_verdict` 欄位，只是附加，壞值時照樣回傳原始 bars。
- `/api/signals`：帶同一個 `bars_verdict`。`unusable` 時各指標回 `insufficient_data` 並附原因代號；`gap` 時依 2.5 逐欄位處理。
- `/api/advice`：在同一批 `loaded.bars` 上算判定，回應帶 `bars_verdict`。F-1 的最新收盤價守門（`advice.py:207`）保留。

**2.4 建議卡狀態（S1 或 S2，由 CEO 決定，見第 8 節）**

S2 的內容：
1. `unusable`：整批算出來的欄位（`FIELD_LABELS` 裡除了 `position.*` 以外的全部欄位）一律改成 None，原因代號 `daily_bars_unusable`。
2. **最新一根涉入判定**（以下任一情形）時，`close` 改成 None，走既有的 `insufficient_data` 路徑（`advice.py:234-258`）：
   - 最新一根違反任一條 V 規則；
   - 判定為 `gap`，而且有任何一對可疑的相鄰 bar 滿足 j = n（k = 0，可疑那一天就是最新一根）。
   - **兩種情形都必須帶原因代號**：`daily_bars_unusable` 或 `corporate_action_suspected`。`reason` 的字面用 W-16（a 是壞值變體，b 是疑似跳空變體），取代現行 `advice.py:244` 的 `reason is None`。
   - W-16 不得讓人讀成「沒有資料」或「什麼事都沒發生」。疑似跳空的變體要說明：最新一天的漲跌幅超過門檻，被判定為疑似公司行動，所以這次不評估。K 線圖照樣顯示當天的價格，由 W-1 指出這件事（RC-916）。
   - 這種情形下卡片不會進引擎，比重也不會被評估。只有最新一根沒有涉入時才保留 close，目的是讓上限能計算。
3. cap 4 的 ATR 跟著改成 None，走 ADR-0023 的 not_evaluable 路徑。
4. **引擎閘門**：`build_advice` 新增 keyword-only 而且必填的 `bars_verdict` 參數。判定不是 `usable` 時：
   - (i) **照現行規則彙總**（依 RC-911）：對可評估的結果，先比方向，再比方向內的動作（`_direction_weights`、`_aggregate_action`）。方向平手依 `DIRECTION_PRECEDENCE`，方向內的動作平手依 `ACTION_PRECEDENCE`（`engine.py:222,242-244`）。彙總出的方向是 defensive，就輸出彙總出的動作，`confidence` 上限為 `low`。
   - (ii) 彙總出的方向是 constructive 或 neutral，或什麼都沒命中，一律輸出 `insufficient_data`。這包括：只有中性命中、只有建構型命中、建構型加中性、防禦型加建構型但建構較重、防禦型加中性但中性較重。
   - (iii) `matched_rules`、`skipped_rules`、`limits_check`、`action_weights`、`direction_weights` 照常列在卡上，被比下去的防禦型命中也完整列出。防禦型有命中、但依 (ii) 輸出 `insufficient_data` 時，卡片加一句 W-18（有防禦型規則命中，但因日線可疑而沒有輸出結論）。
   - (iv) `quantity_range` 回 None（RC-912 已同意，F-4 條件見 2.10）。
   - (v) 後面各道閘門（防禦降級、上限阻擋、預算預設）只作用在 `add`，而 (i)、(ii) 之後不會再有 `add`，所以照舊不需另外處理。
   - (vi) **呼叫端**：B-2 的 PR 說明要列出 `build_advice(` 在 `backend/app` 底下的全部呼叫端，包括 api、alerts snapshot，以及排程台、回測、事件研究裡如果有的話。每個呼叫端要嘛傳入真實判定，要嘛依第 7 節書面列出豁免依據。**不得寫死傳 `"usable"`**（K-11）。
   - (vii) **原則**：判定不是 `usable` 時，輸出只能是同一組命中在乾淨資料下也會出現的結果，或 `insufficient_data`，不得比乾淨資料更強。
5. 被跳過的規則，原因代號用 `daily_bars_unusable` 或 `corporate_action_suspected`，不得併入「缺少輸入欄位」（K-9）。原因字面是 W-9；`AdviceCardView.tsx:263` 的「因資料不足被跳過的規則」標題要一起送風控。

**S2 轉 accepted 之前要成立的前提（RC-905 第 4 點）**：
- (a) 上面第 4 點已寫入。（本版已寫入）
- (b) **已查證**（[DL3]）：
  - `position.weight` 不依賴 `/api/advice` 這批日線。它來自 portfolio summary 另外做的一次純快取讀取（回看 10 天，只取各持倉最新一根的 close）。
  - 歷史日線有壞值、或最新一根只有 low 有問題時，比重都不受影響；最新一根的 close 是正數但數值錯誤時，比重會直接被汙染。
  - 守門只有 `usable_price`。已持有但沒估到值時，比重會被寫成 0.0。
  - 處置見 2.9。
- (c) 卡片因判定而變成 `insufficient_data` 時，前端走 `no_action` 分支，決策卡目前不畫上限區塊（`DecisionCard.tsx:442-445`）。F-4 要決定上限違規句是否仍留在主視圖，送風控（2.10）。
- (d) 第 5 點的跳過原因，連同 W-9 和 `AdviceCardView.tsx:263` 的標題，送風控審。

**如果 CEO 選 S1**：判定不是 `usable` 時，整張卡回 `insufficient_data`、`advice=None`，`reason` 帶判定的原因代號，字面用 W-16。W-16 在 S1 涵蓋所有不可用的情形，包括歷史日線有誤，不限最新一根；不得沿用「資料不足，無法計算。」這類籠統句。第 1、3～5 點和 S2 的前提都不適用；第 2 點的原因代號和字面規定照樣適用。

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
4. 依第 2 點的邊界，「完整度剛好 0.5」那種情形對 `add` 已經沒有影響，因為 2.4 第 4 點判定不是 usable 時一律不輸出 `add`。邊界仍會影響防禦規則可不可以評估，所以 B-2 的測試照第 2 點的精確定義放置可疑的那一對。
5. `unusable` 不做逐欄位處理，一律整批拒算。

**2.6 `data_completeness` 與版本**：
- 採 D1，定義不改。
- `evaluation` 新增 `bars_verdict_status` 和 `bars_verdict_version`。
- **不升 `rules_version`**：ADR-0004 的 `rules_version` 是規則 YAML 的 semver，本 ADR 不改規則檔；沒改規則檔卻升版，畫面上的「固定規則集（版本 X）」會誤導使用者。
- 判定為 `usable`、2.9 第 2 點 (a-2) 的一致性檢查通過、而且本標的沒有 2.9 第 3 點所說的未估值持倉時，輸出由回歸鎖保證和現況逐欄相同（6.1）。這三個條件之外的差異，就是本 ADR 有意造成的行為改變，記在「變更紀錄」。

**2.7 `_as_float` 與 `last_defined`**：
- `_as_float` 遇到非有限值回 None（`context.py:97-101`）。
- `signals/frame.py:97-102` 的 `last_defined` 不改，這是設計取捨：判定拒算加上 `_as_float` 過濾，就足以擋住 advice 這條路徑；`/api/signals` 在 `unusable` 時已整體回 `insufficient_data`；改 `last_defined` 會影響範圍外的消費端。

**2.8 候選卡覆蓋度句（F-4）**：採 S2 的話，「因依賴持倉資料而被跳過」這個成因會變成假話。F-4 要改寫並送風控。

**2.9 `position.weight` 的估值價格**（採 Options H3；本節第 3 點不論 S1 或 S2 都適用）
1. **範圍**：`portfolio/valuation.py`、`portfolio/summary.py` 零差異；判定不套用到估值路徑本身。
2. **建議卡層的兩項檢查**（只作用在本標的這張卡）：
   - (a-1) 最新一根涉入判定時，照 2.4 第 2 點整卡走 `insufficient_data`，比重不進引擎。
   - (a-2) **一致性檢查**：本標的每一筆已估值的持倉，估值價格的交易日和 close，都必須等於本卡日線最新一根的交易日和 close。
     - **日期**：只比交易日。`valuation.price.as_of` 如果帶時間或時區，先依該市場交易所的時區轉成交易日再比較，轉換規則和資料層判定交易日的規則相同。
     - **close**：兩邊都轉成 `Decimal` 後，用數值相等比較，所以 `"100"` 和 `"100.0"` 相等。原始值本來就是 `Decimal` 或十進位字串的，直接轉換；某一邊是 float 的，一律用 `Decimal(repr(x))` 轉換，**不得**用 `Decimal(float)` 的二進位展開。
     - **fail-closed**：型別不合、任一邊是 None、轉換時拋出例外，一律判為**不一致**，不得當成相等（RC-914 第 1 點）。
     - 只要有一筆不一致，本卡的 `position_market_value_twd`，以及由它算出的 `position.weight`，都當成 None。結果：`concentration_watch` 記為 skipped，原因代號 `valuation_bar_mismatch`（字面 W-17）；讀這個值的上限走 ADR-0023 的 not_evaluable 路徑，畫面依 2.10 第 2 點顯示。
     - 不論判定是不是 usable，本檢查都適用。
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
1. 判定不是 `usable` 時，`resolveQuantityAbsenceCause` 一律改用 W-5，不得推出 C-0、Q-a、Q-b 這類成因句（RC-912）。
2. 依比重計算的上限因為 2.9 而改成不評估時，畫面那一列要顯示「無法評估」，不得直接消失。這一點和 2.4 的 S2 前提 (c)（上限違規句是否留在主視圖）一起送風控（RC-914 第 4 點）。
3. 2.8 的覆蓋度句改寫，以及 2.4 第 5 點的跳過原因和標題，送風控。
4. 前端的過渡處置照 5.7 保留。

### 3. 動能、量能、規則三類的跳空處理（RC-882）

| 類別 | 過渡期（前端，判定 = `gap`） | 登記後（後端判定加 H_f） |
|---|---|---|
| 動能（RSI） | 一律 unavailable，由 `gap` 直接關閉閘門 | 依 2.5 判斷受影響時拒算，指標狀態帶 `corporate_action_suspected` |
| 量能（volume z） | 一律 unavailable，做法同上 | 依 2.5 判斷受影響時拒算；已知的配股或分割日也拒算 |
| 規則（防禦型沒有命中） | 一律 unavailable，做法同上 | **採 (b)**：`evaluation.skipped_rules` 裡只要有任何一條規則的原因是 `daily_bars_unusable` 或 `corporate_action_suspected`，就判 unavailable，不論那條規則是什麼方向 |

**為什麼選 (b)、不選 (a)「跳過項目補上 `action` 欄位」**（RC-907 第 2 點；RC-910 第 31 項已核可）：
1. `direction_weights` 只彙總命中的規則，跳過項目也沒有 `action`。(a) 要改 API，只能放在 F-4；(b) 不改 API，B-2 就能落地。
2. (b) 不必在前端推斷被跳過規則的方向。
3. 以現行規則來看，兩條回撤規則在 `gap` 時一定被跳過；在 `unusable` 下，所有歷史欄位都被跳過。所以 (a) 能多分辨出來的情形，在這兩種狀態下都不存在。
4. 兩者都是 fail-closed。代價是：日後如果出現只跳過中性規則的情形，(b) 會多判 unavailable。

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
  - `DecisionCard.tsx:410-415` 的 `bars.length > 0`；要拿掉，必須在 F-2 裡單獨列出並送風控。
  - `computeKeyLevels` 自己的 `bars.length === 0` 檢查保留。
- 共用函式的簽名改成 `evaluateDailyBarsUsability(bars, market)`。

### 5. 前端過渡期（登記前可做，只動 `apps/stock-desk/frontend/`，符合附記四類 A）

**5.1 呈現矩陣**。表中「不變」表示和現在的 head 逐字、逐結構相同。`gap` 一律用各 W 的 gap 版。

| 呈現面 | `usable` | `unusable` | `gap` | `empty`／null |
|---|---|---|---|---|
| 技術分析區（`page.tsx`） | 不變 | 不變（RC-695） | K 線保留；指標數值、疊加線、指標卡、一句結論都不顯示；附 W-1 | null：不變；`empty`：收起，沿用 `TECHNICAL_SECTION_NO_DATA_STATEMENT` |
| 關鍵價位（`KeyLevelsPanel`） | 不變 | 不變 | 不計算，只附 W-2，不得出現 RC-860 的句子 | 不變 |
| 進場觀察六條 | 不變 | 不變（PR-β） | 六條都是 unavailable；面板只用 W-3，不得出現 RC-860 的句子 | 不變 |
| **持有卡**：決策卡標題、操作摘要標題（T2） | 不變 | 動作屬 defensive（從 `direction_weights` 讀），標籤保留，附現行第二行；其他情形（含方向未知），標題換成 W-4，決策卡第二行改用 W-11。**兩種分支的操作摘要都附 W-6** | 同左，gap 版 | 不變 |
| **候選卡**（`kind === "candidate"`）的組成句（T3） | 不變 | `compositionText` 加 `supportiveDisclaimer`，以及 `notSupportiveText`，一律換成 W-10。「進場評估」、未持有徽章、`UnvalidatedNotice` 保留。決策卡 `MainSlot` 和操作摘要 `SummaryBody` 兩處都改；**操作摘要附 W-6** | 同左，gap 版 | 不變 |
| 「依據：{規則名}」行連同回撤附註（`OperationSummaryPanel.tsx:298-308`）、決策卡失效條件行連同揭露句（`DecisionCard.tsx:571-590`）、`RULE_SOURCE_CHIP` | 不變 | 標題被換掉時（持有非防禦型、候選卡）**都不顯示**；防禦型標籤保留時**照常顯示** | 同左 | 不變 |
| 操作摘要 `<details>` 內的反面論點和失效條件清單 | 不變 | 保留，三種分支都由 W-6 加註涵蓋 | 同左 | 不變 |
| **數量區間**（任何顯示 `quantity_range` 的地方），以及 `restoresComplianceWarning` | 不變 | **一律不顯示**，不論方向；改顯示 W-5。違規本身仍由 `LimitNoticeBlock` 顯示 | 同左 | 不變 |
| 建議卡 summary 的「命中 N 條」（`page.tsx:580`） | 不變 | 不顯示數字，改顯示 W-7 | 同左 | 不變 |
| 建議卡 details 的評估那一行（`AdviceCardView.tsx:254-259`） | 不變 | 整行不顯示，改顯示 W-8；候選卡同樣處理 | 同左 | 不變 |
| 建議卡「命中規則（N 條）」標題，以及 0 條時的「目前沒有規則命中。」（`AdviceCardView.tsx:172-175`） | 不變 | 不顯示數字，也不顯示「目前沒有規則命中。」，改用 W-12（W-7 系列） | 同左 | 不變 |
| 建議卡本體最上方的說明行 | 不存在 | 加一行 W-13，放在卡片本體，不得包在 `<details>` 裡。命中規則清單、方向權重、跳過清單保留 | 同左 | 不存在 |
| 上限清單（`LimitsCheckList`）的 cap 4（依 ATR）那一列 | 不變 | **狀態欄一律不得顯示通過**，改成「無法評估」的狀態，旁邊附 W-14 說明句。cap 4 要用上限清單資料裡固定的編號或 id 辨識，不得靠字面或排列位置；辨識不出來時，整份清單附 W-14（fail-closed）。其他各列不變 | 同左 | 不變 |
| 候選卡頁尾的覆蓋度句（`adviceWording.ts:181-187`，經 `operationSummary.ts:396-399,448` 進到 `PageFooterDisclosures`） | 不變 | 不顯示百分比，改用 W-15 | 同左 | 不變 |
| **任何狀態、任何方向都必須照常顯示**：`UnvalidatedNotice`、`OPERATION_REFERENCE_DISCLAIMER`、`StaleDataAlert`、`LimitNoticeBlock` 的違規句、`SettingsFallbackNoticeLine` | 不變 | 照常顯示，不得移除或弱化 | 同左 | 不變 |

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
  - B-2：`/api/advice`、`/api/signals` 的套用和引擎閘門，含 2.9 第 2 點；
  - B-3：警示；
  - B-4：H_f 和 G-4；
  - **B-5**：已持有但沒估到值時回 None（2.9 第 3 點），不受 CEO 第 8 節的選擇影響；
  - F-4：前端改讀後端判定，條件見 2.10。

**5.4 預期會改的檔**（實作前由 frontend-engineer 用 grep 確認）：
- `app/lib/` 底下：`dailyBarsUsability.ts`、`keyLevels.ts`、`entryObservation.ts`、`entryObservationWording.ts`、`oneLinerWording.ts`、`decisionCardWording.ts`、`operationSummary.ts`、`adviceWording.ts`
- `app/position/[symbol]/` 底下：`page.tsx`、`DecisionCard.tsx`、`OperationSummaryPanel.tsx`、`AdviceCardView.tsx`、`KeyLevelsPanel.tsx`、`LimitsCheckList.tsx`、`PageFooterDisclosures.tsx`
- 以及對應的測試
- `adviceWording.ts` 只能新增 W 常數，以及提供給呼叫端的選擇函式；`HELD_ACTION_LABELS` 和既有的已核可字面不改。

**5.5 必須零差異**：
- `app/lib/api.ts`、`queries.ts`、`types.ts`、`ruleDirection.ts`、`indicatorBands.ts`
- `apps/stock-desk/shared/`、`apps/stock-desk/backend/`、任何 `.py`
- `__snapshots__/`：沒有風控核可，不得 `-u`

**5.6 W 編號表**（連號；gap 版和 a、b 變體都是同一個編號的變體）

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
| W-9 | 後端跳過原因，連同 `AdviceCardView.tsx:263` 的標題 | 2.4 第 5 點 | B 系列 |
| W-10 | 候選卡組成句的替代句（T3） | 5.1 | F-1 |
| W-11 | 標題被換掉時，決策卡第二行的版本 | 5.1 | F-1 |
| W-12 | 「命中規則（N 條）」和「目前沒有規則命中。」的替代句（W-7 系列） | 5.1 | F-1 |
| W-13 | 建議卡本體最上方的說明行 | 5.1 | F-1 |
| W-14 | cap 4 在「無法評估」狀態旁邊的說明句，不是掛在「通過」旁邊的附註；辨識不出 cap 4 時，掛在整份清單上 | 5.1 | F-1 |
| W-15 | 候選卡頁尾覆蓋度句的替代句 | 5.1 | F-1 |
| W-16 | 整卡因判定回 `insufficient_data` 時的 `reason`，S1、S2 都適用。分兩個變體：W-16a 壞值、W-16b 疑似跳空。S2 只用在最新一根涉入判定（2.4 第 2 點）；S1 用在所有不可用的情形。不得讓人讀成「沒有資料」 | 2.4 | B 系列 |
| W-17 | 跳過原因 `valuation_bar_mismatch` | 2.9 第 2 點 | B 系列 |
| W-18 | 防禦型有命中、但彙總結果不是防禦方向而輸出 `insufficient_data` 時的說明（有防禦型規則命中，但因日線可疑而沒有輸出結論） | 2.4 第 4 點 (iii) | B 系列 |

- F-1 要用的 W-4～W-8、W-10～W-15 優先起草；W-1～W-3 隨 F-3；W-9、W-16、W-17、W-18 屬於登記後的 B 系列，現在不起草（RC-918 第 2 點）。

**5.7 登記後前端保留**：後端修好之後，前端的 T2、T3 和 5.1 各格處置照樣保留（RC-865 第 1 點、RC-900 第 9 點）；要拿掉，必須另外送風控（K-16）。

### 6. 測試

**6.1 後端（全部放在登記後的後端 PR）**

dev-lead 列的 13 項：

| # | 內容 | PR | 備註 |
|---|---|---|---|
| 1～3、5、6 | ok ⇔ 有日線、FRESH 加空陣列、無來源／被拒絕／區間外、PriceBar 的 finite 和 volume 驗證、快取 NaN 列 | B-1（先寫特性測試） | 只釘住現況 |
| 4 | 最新收盤價為 0 時的不對稱 | B-1 先釘住現況，B-2 改成新的預期 | 新預期：`/api/bars` 是 ok 加 `unusable`；`/api/advice` 是 `insufficient_data`，**而且 `reason` 帶原因代號**（2.4 第 2 點） |
| 7、11、13 | 完整度的定義、候選卡最高 11/12、「沒命中就是續抱」的來源 | B-1 釘住；B-2 改寫第 13 項在判定不是 usable 時的預期 | — |
| 8 | context 出現 NaN／Inf | B-2 | — |
| 9、10 | 持有卡由 reduce 翻成 hold；壞值位置 × 欄位的參數化，含 RC-883 第 3 點的兩項 | B-2 | 依 CEO 選 S1 或 S2 定預期 |
| 12 | `/api/bars` 和 `/api/advice` 的判定一致 | B-2 的目標測試（現在會紅） | — |

**RC-905 和 RC-911 的組合測試（B-2，required）**：
- 命中組合：
  - 0 條命中；
  - 只有中性命中；
  - 只有建構型命中；
  - 建構型加中性；
  - 只有防禦型命中；
  - **防禦型加建構型，防禦較重**；
  - **防禦型加建構型，建構較重**；
  - 防禦型加中性，防禦較重；
  - 防禦型加中性，中性較重。
- 判定狀態：`unusable` 和 `gap`。`gap` 依 2.5 第 2 點的精確邊界，放在讓完整度分別為 1/12、3/12、6/12 的三個位置，並各加一則邊界差一根的案例（k = W_f − 2 和 k = W_f − 1）。`unusable` 時只有中性規則可能命中，含防禦型的組合只在 `gap` 下構造。
- 斷言：
  - 只有彙總方向是 defensive 的組合，才輸出防禦型動作，而且信心 ≤ low，輸出的動作和同一組命中在乾淨資料下的彙總動作相同；
  - 其他組合都是 `insufficient_data`；
  - 有防禦型命中、但輸出 `insufficient_data` 的組合，卡上有 W-18 的識別碼；
  - 命中、跳過、上限清單照列；`quantity_range` 是 None。

**2.9 的測試（B-2、B-5）**：
1. 歷史日線有壞值、最新一根正常、兩次讀取一致，採 S2：比重照常評估，`concentration_watch` 可以命中。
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
- `evaluation` 帶 `bars_verdict_version`；
- K-11 的 AST 測試。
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
- **F-T9（RC-903 第 4 點）**：`gap` 時關鍵價位和進場觀察只出現 W-2、W-3，不出現 RC-860 的句子。
- **F-T10（RC-908 第 2 點）**：`ruleDirection` 和 `operationSummary.ts:189` 的 `DEFENSIVE_ACTIONS` 在五種動作上的結果相同。
- **e2e**：qa-e2e 在 375 和 1280 兩種寬度，涵蓋 5.1 每一欄。

### 7. 不在本 ADR 範圍

- **排程台**：要套用本判準，必須另立 ADR 申請 ADR-0040、N172-C3、C-B11 的豁免。排程台如果呼叫 `build_advice`，要依 2.4 第 4 點 (vi) 書面列出豁免依據。
- **回測、事件研究**：處置方式照 [Q] δ-5 的方向，另以補充定案；如果它們呼叫 `build_advice`，處理方式同上。
- **含息路徑**：交給 ADR-ε。
- **全書估值的品質**：分母的錯價問題（2.9 第 4 點），交 ADR-0016 或 portfolio 另案。

### 8. 需要 CEO 決定（照錄 RC-917；AskUserQuestion，一題）

- **送出條件**（RC-917）：
  - 2.4 第 4 點 (ii)「不輸出續抱或加碼」已寫入本稿，選項一、二的相關句子成立。
  - RC-911 改寫的是 (i)，不會讓題目任何一句變成不實。
  - 如果之後 2.9 (a-2) 或 2.4 第 2 點被拿掉，選項二要退回風控重寫。
- header：`日線錯價處理`
- question：`正式登記之後修後端時，如果某支股票過去的日線混進一筆明顯錯誤的價格（例如某天收盤價是 0），個股頁的建議卡要怎麼處理？`
- options：
  1. label：`整張卡只說資料不足`
     description：`只要歷史價格裡有錯，整張建議卡就不給任何結論，只說資料不足，連帶這張卡上的風險上限檢查清單（例如持股比重有沒有超過你設的上限）和持股比重偏高的提醒也都不會出現。做法最單純、要改的地方最少；代價就是這兩樣會從這張卡上消失。如果錯的是最新一天的價格，兩案一樣都是整張卡只說資料不足。兩案都不會再在資料有錯時給出「續抱」或「加碼」結論，也不會再顯示「資料完整度 100%」；正式登記前，個股頁兩案的處理相同。`
  2. label：`只停掉要用歷史價格的判斷`
     description：`要用到歷史價格的判斷全部不出，卡片註明是因為資料有誤而沒有評估；標題一樣顯示資料不足，不會給續抱或加碼。多保留下來的只有兩樣：這張卡上的風險上限檢查清單（其中依近期波動計算的那一條同樣無法評估），以及持股比重偏高的提醒。12 條規則裡只有這條比重提醒不靠歷史價格；比重是另外用每檔持股最新一天的收盤價算的，所以只是過去的價格有錯時，它照常評估。但如果系統兩次讀到的最新價格對不上，這條提醒和跟比重有關的上限檢查會改成不評估；如果錯的是最新一天的價格，兩案一樣都是整張卡只說資料不足。所以實際多保留的東西不多；代價是要改的地方比較多、比較容易出錯。正式登記前，個股頁兩案的處理相同。`
  3. label：`先不決定`
     description：`後端裡和這題有關的建議卡修正，會等你決定後才開工；其他不受這題左右的修正照原排程進行。正式登記前，個股頁照樣先用前端的過渡處理：歷史價格有錯時，不把「續抱」「加碼」和「命中 0 條」「資料完整度 100%」當成正常結果顯示，減碼、停損類的提醒保留並加註可能受影響。但後端算出來的結論本身維持原樣，個股頁以外會用到這份結論的地方沒有這層處理，而且這個狀態會一直延續到你做決定為止。`

## Consequences（後果）

**好處**
- 前後端對「日線可不可用」只有一套規範。
- 「壞資料卻顯示續抱參考、命中 0 條、完整度 100%」這條路徑，前端在登記前就能關掉，包括命中規則標題、cap 4、候選卡組成句和頁尾覆蓋度句這些換了位置的同類內容；後端在登記後根除。
- 判定不是 usable 時，後端只可能輸出兩種結果：同一組命中在乾淨資料下也會出現的防禦型結論，或 `insufficient_data`。不可能輸出續抱或加碼，也不會造出比乾淨資料更強的結論。
- 入場閘門不再依賴另一支函式的實作細節。

**代價與壞處**
- **過渡期偽陽性（交 PM）**：遇到分割或大額除息，關鍵價位、停損參考和指標可能連續約 540 天被收起。W-1、W-2 要讓使用者知道原因。
- **`gap` 且 k = 0 時整卡回資料不足**（RC-916）：對新上市前幾天和沒有漲跌幅限制的商品來說，那一天可能是真的大跌，卡片偏偏在這天只說資料不足。不過只要判定是 `gap`，兩條回撤規則本來就會被跳過，這個代價不是 k = 0 才新增的。W-16b 和 W-1 要說明原因。
- **O3 和 V-4、V-5 會讓更多批次被判為不可用**。頻率查證暫緩，由 PM 追蹤；要放寬只能走 `bars-verdict-v2`，送風控。
- **T2**：留下的防禦標籤也可能來自壞值，靠 W-6 加註緩解；數量區間一律不顯示。
- **S2 的實際收益很小**：持有卡最多 1/12，候選卡 0/12。集中度提醒只在「歷史日線有錯、最新一根正常、兩次讀取一致」時才保留。
- **2.9 (a-2)**：就算判定是 usable，兩次讀取不一致時也會跳過比重規則和依比重計算的上限。頻率要在 B-2 合併前查證。
- **2.9 第 3 點**：已持有、只要有一筆持倉沒估到值，本標的的集中度提醒和依比重計算的上限就不評估。比起顯示假的 0%，這樣比較保守；代價是少一項檢查。
- **規則條件採 (b)**：日後如果只跳過中性規則，也會多判 unavailable。
- **殘留風險**：
  - 其他持倉的 close 是正數但錯誤時，仍會經由分母汙染比重；
  - 快取跳過 NaN 列造成 g = 2、門檻放寬，殘留的漏判照 [Q] δ-4 揭露。

**約束（逐條可檢查，交給 qa-reviewer）**
- K-1：前端只有 `dailyBarsUsability.ts` 一份 V 和 G 的判定。
- K-2：登記前任何 PR 的 diff 都不得含 `apps/stock-desk/backend/`、`apps/stock-desk/shared/` 或 `.py`。
- K-3：`isBarsGateOpen` 只收判定一個參數，而且是允許清單寫法。
- K-4：`computeKeyLevels` 的 null 條件 = {`empty`、`unusable`、`gap`}，由 F-T2 鎖住。
- K-5：import 圖測試沿用 `tests/import_graph.py` 的 `reachable_app_modules`／`offenders`，明列 `app.data.quality`、`app.signals`、`app.advice.context`、`app.advice.engine`、`app.barverdict` 都不得被 digest 範圍連到；`app.barverdict` 也不得 import `app.dirdef`、`app.sectors`、`app.data.session_calendar`。
- K-6：`compute_signals` 零差異；`interface.py`、`freshness.py`、`banned_phrases.py` 零差異。
- K-7：G-1 的常數交叉釘住；比較是十進位精確運算，用嚴格大於。
- K-8：`/api/bars` 維持 ok ⇔ 至少一根；`bars_verdict` 只是附加欄位。
- K-9：跳過原因用原因代號，不併入「缺少輸入欄位」，不得記為 quiet。
- K-10：5.5 列的檔案零差異；快照沒有風控核可不得 `-u`。
- K-11：`build_advice` 的 `bars_verdict` 是 keyword-only 必填參數，沒有預設值；AST 測試斷言 `backend/app` 裡沒有任何呼叫端傳字面值 `"usable"`；豁免的呼叫端列在第 7 節。
- K-12：前端讀 `DailyBarsUsability.status` 的地方都是窮舉 switch，有 `never` 檢查，default 分支比照 `unusable`。
- K-13：判定不是 usable 時，5.1 最後一列的五個元素都存在（F-T7 斷言）。
- K-14：本 ADR 的所有 PR 中，`portfolio/valuation.py`、`portfolio/summary.py` 零差異；(a-2) 照 2.9 第 2 點的表示方式比較，型別不合、None、例外都判不一致。
- K-15：已持有、而且至少一筆持倉沒估到值時，`position_market_value_twd` 是 None，不得是 0.0；未持有時照舊是 0。
- K-16：登記後，凡是 PR 會移除或放寬 5.1 的前端處置（T2、T3 和各格），或刪除、弱化 F-T7、F-T9、K-13 對應的測試，PR 說明都要附風控核可紀錄；沒附就退件（qa 審查清單逐項核對，鎖住 5.7）。

## 與既有 ADR 的關係

- **ADR-0030 補充六附記四**：不衝突。前端過渡 PR 屬於類 A；後端的 B 系列在登記之後才做。新模組和本 ADR 會改的後端模組都不在 digest 的兩層內（Context 7(c)）。
- **ADR-0030 的 `rules_version`（推定，待 qa-reviewer 確認）**：依 grep，第 143、151、212 行指的是預測紀錄帳 claim 的規則版本，也就是 outlook 規則檔（補充六第 6 點 (d) 的 `h3.yaml`、`h5.yaml`），和 advice 的 `default.yaml` 無關；advice 引擎也不在 digest 內。所以本 ADR **推定**不需要在預測紀錄帳另外記錄判定版本。在 qa-reviewer 讀過這三行的上下文、確認之前，本段保留「推定」字樣；確認不成立的話，另以補充處理。
- **ADR-0004（accepted）**：不升 `rules_version`，理由見 2.6。
- **ADR-0010 D-1（accepted）**：cache-only valuator 不改（K-14）；2.9 的檢查只作用在建議卡組裝那一步。
- **ADR-0016 F7（accepted）**：不衝突，F7 不改。
- **ADR-0021、ADR-0023**：沿用 skipped 不得當成 quiet、not_evaluable 路徑。
- **ADR-0040（accepted）**：兩者是不同軸。不改 `is_usable`，也不沿用這個名字。
- **ADR-ε**：共用因子定義，各自決定。
- 2.9 第 3 點如果和某則 accepted ADR 定義的 0.0 語意衝突，以該 ADR 為準；B-5 開工前要查證，改寫前先送風控。
- 以上若和 accepted ADR 有衝突，一律以 accepted ADR 為準。目前沒有發現衝突。

## 未決事項

- **CEO**：第 8 節，照 RC-917 原文送出。
- **risk-compliance-officer**：
  - W-1～W-18 的逐字審，F-1 用的優先；
  - F-4 的四個條件（2.10）；
  - B-5 的消費端清單和 0.0 語意查證結果；
  - 兩次讀取不一致的頻率結果。
- **qa-reviewer**：讀 ADR-0030 第 143、151、212 行上下文，確認 `rules_version` 的推定（RC-910 第 27 項）。確認之前，「與既有 ADR 的關係」保留「推定」字樣。
- **dev-lead**：
  - H_f 凍結的數值，以及各欄位實際的 W_f（2.5）；
  - B-5 開工前列出讀 `position_market_value_twd` 或 `position_weight()` 的消費端清單；
  - 查證有沒有 accepted ADR 定義過 0.0 的語意。
- **frontend-engineer**：F-1 實作前，確認 `LimitsCheckList.tsx` 裡 cap 4 能不能用編號或 id 辨識。
- **qa-e2e 或 data-engineer**：兩次讀取（`load_bars` 和 cache-only 估值）實際不一致的頻率，最晚在 B-2 合併前完成；`_cache_refuses` 在 cache_only 層拒收的條件。
- **data-engineer**：
  - 各資料源 OHLC（含 open）不一致的頻率（暫緩，PM 追蹤）；
  - [Q] ε-5 第 1、2、5、6 點。
- **product-manager**：過渡期偽陽性可否接受；F-1 的絕對期限；追蹤 OHLC 頻率查證。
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
- 引擎行為的變動記在本節，`rules_version` 不升。
```

## 驗證

- 讀了 `/home/user/AICompany/work/reviews/2026-11-26-ADR-δ修訂核對與CEO題目重寫-RC910至RC918-風控.md` 第 1-247 行全文。
- **合併的依據**：
  - 第一次修訂稿，就是我上上次交件的全文；
  - 第二次補件的替換段落，就是我上次交件的內容；
  - 本次 RC-910～RC-918 的修改。
  - 三者都在本次 session 的上下文中，我沒有重讀 `work/` 裡轉存的那兩份檔。如果 coordinator 轉存時有改字，以轉存檔為準，請 coordinator 對照時留意。
- **對照檢查**：
  - 2.4 第 4 點 (i) 的方向平手規則，是依我第一輪親自讀過的 `engine.py:222,229-260` 寫的，就是 `_action_weights` 的排序，以及 `_direction_weights` 的 `DIRECTION_PRECEDENCE`；
  - 第 8 節是從 RC-917 第 162-170 行逐字照錄；
  - W-1～W-18 連號，各 W 號在本文的引用和 5.6 一致。
- **沒有查證的事項**：
  - `LimitsCheckList.tsx` 裡 cap 4 能不能辨識；
  - `valuation.price.as_of` 的型別；
  - 資料層判定交易日用的是哪個時區規則；
  - ADR-0030 第 143、151、212 行的上下文；
  - 兩次讀取不一致的頻率。
  - 這些都已列進未決事項，或寫成實作前要先確認的事。
- 沒有寫檔、沒有執行指令；沒有讀 `.env*`、沒有碰 `backend/data/`、沒有對 `apps/` 搜尋。

## 下一步

1. **coordinator**：
   - 依第 51～67 項逐項核對，其中第 61～66 項是額外併入的 required 條件；
   - 核對通過後，把合併稿交 tech-writer 落檔為 proposed；
   - 第 8 節照 RC-917 原文送 CEO。
2. **tech-writer**：取號落檔到 `docs/adr/`，文中的「ADR-δ」換成正式編號；狀態維持 proposed。
3. **creative-lead**：起草 W-4～W-8、W-10～W-15，照 5.6 的起草提示（W-6 三種分支、W-14 是無法評估狀態的說明句）。
4. **frontend-engineer**：F-1 實作前，確認 `LimitsCheckList.tsx` 裡 cap 4 能不能辨識。
5. **qa-reviewer**：確認 ADR-0030 `rules_version` 的推定。
6. **dev-lead、qa-e2e 或 data-engineer**：處理未決事項裡各自的項目。

**相關路徑**
- /home/user/AICompany/work/reviews/2026-11-26-ADR-δ修訂核對與CEO題目重寫-RC910至RC918-風控.md
- /home/user/AICompany/work/reviews/2026-11-26-ADR-δ草案-日線壞值與跳空的判定與處置-tech-architect.md
- /home/user/AICompany/work/reviews/2026-11-26-position.weight估值價來源查證-dev-lead.md
- /home/user/AICompany/apps/stock-desk/backend/app/advice/engine.py
