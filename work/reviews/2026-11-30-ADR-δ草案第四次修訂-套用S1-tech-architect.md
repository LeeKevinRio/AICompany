# ADR-δ 草案第四次修訂（套用 CEO 決策 S1，整併稿）

- 審查者：tech-architect
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

1. ADR-δ 第四次修訂改完了，整份合併稿在下面。底稿是第三次修訂整併稿，套用了 CEO 的 S1 決策和 qa 的兩項邊界宣告。標頭狀態寫「proposed（第四次修訂，2026-11-30，套用 CEO 決策 S1）」。
2. 引擎閘門：**`bars_verdict` 必填參數保留，RC-911 那段彙總閘門 (i)～(vii) 拿掉**，改成「判定不是 `usable` 時，`build_advice` 拒絕評估」（新增 Options I 比較三個方案，採 I2）。
   - 拿掉閘門的理由：目前已知的呼叫端都碰不到它。`/api/advice` 在 S1 下會先短路；`alerts/snapshot.py` 我 grep 過，目前不呼叫 `build_advice`。
   - 留下參數的理由：拿掉參數，Options G2「新呼叫端可能忘了套用判定」的風險就沒人擋了。
   - 用例外、不回空殼物件：避免空的命中清單、上限清單被畫成「命中 0 條」「上限通過」。
   - 新增**豁免哨兵**：範圍外的呼叫端（排程台、回測、事件研究）用它明示豁免，行為維持現狀。第三次修訂稿裡，這些呼叫端「既不准寫死 `"usable"`、又沒有辦法合法呼叫」，這個矛盾由哨兵解決。
   - K-11、6.1 組合測試、變更紀錄都已跟著改。`rules_version` 照舊不升。
   - **這一項取代了風控核可過的 RC-911 條文，需要風控覆核。**
3. 原 2.4 第 2 點「最新一根涉入判定」**不再獨立成條**。S1 下它只是整卡處置的特例。它對原因代號和字面的要求（RC-916 第 1、2 點）已併進新的 2.4 第 2 點。保留成獨立條文，反而會讓人以為「最新一根沒涉入時，卡片照樣進引擎」。
4. S2 的第 1～5 點和前提 (a)～(d)：**從正文刪除，附錄 A 只留摘要和全文出處**，不逐字搬。ADR 正文是實作約束，逐字留著會被誤讀成要實作的規定。比較表和第 8 節已經記下決策經過。
5. 查證時發現兩件和 S1 有關的事，已寫進稿裡並列為要送風控的項目：
   - **`LimitNoticeBlock` 的違規句只從 advice 建構**（`DecisionCard.tsx:441-445`）。所以 S1 下 `advice=None` 的卡一定沒有違規句，這和 5.1 最後一列、K-13 的「任何狀態都要照常顯示」字面衝突。2.10 第 3 點把範圍界定為「卡片仍有 advice 物件時」，K-13 也同步改了。
   - **疑似跳空的影響時間變長**：S1 下只要可疑的那一對還在 `/api/advice` 載入的視窗裡，整張卡都只說資料不足，任何 k 都一樣。這比 S2 的逐欄位處理（k ≤ W_f − 2）寬很多。決策檔有寫 W-16b 涵蓋疑似跳空，但 CEO 題目沒有把這個持續時間單獨講出來。已寫進 Consequences，並列為 PM 未決事項。

## 發現

### 修訂對照表（第四次修訂，第 68 項起）

| # | 來源 | 修訂位置 | 改成什麼 |
|---|---|---|---|
| 68 | 指示第 3 點 | 標頭 | 狀態改成「proposed（第四次修訂，2026-11-30，套用 CEO 決策 S1）」；日期補上第四次修訂；決策者：tech-architect 改成第一～四次修訂；風控加註第四次修訂待覆核的項目；CEO 改成「第 8 節已決定 S1，轉 accepted 仍由 CEO 核可」；來源加 [CEO-S1]、[QA] |
| 69 | [CEO-S1] | Context 新增第 8 點 | 記錄 Options B 已由 CEO 決定採 S1 |
| 70 | 指示 1-1 | Options B | 標題加「已決定：採用 S1」；S1 列標「採用」，S2 列標「未採用」；S2 風險欄的引用改指附錄 A；表下說明改寫成 CEO 已決定，附 CEO 已知的代價 |
| 71 | 指示 1-4 | 新增 Options I | 比較 I1（照舊保留 RC-911 閘門）、I2（保留必填參數，改成拒絕評估加豁免哨兵，採用）、I3（全部拿掉）；附「用例外、不回空殼物件」的理由 |
| 72 | S1 連動 | 2.2 | `/api/advice` 判定不是 usable 時直接整卡處置，不經 `apply_bars_verdict`；`apply_bars_verdict` 用在 bars、signals 和警示 |
| 73 | S1 連動 | 2.3 `/api/advice` | 加「判定不是 usable 時照 2.4 整卡處置」；207 守門改指 2.4 第 2 點 |
| 74 | 指示 1-1 | 2.4 標題、第 1 點 | 標題改成「採 S1」。整卡處置：`unusable` 對應 `daily_bars_unusable`／W-16a；`gap`（任何 k）對應 `corporate_action_suspected`／W-16b；`empty` 沿用現行路徑，不用 W-16 |
| 75 | 指示 1-1；RC-905-4 S1 條件；RC-916 | 2.4 第 2 點 | 原因代號和字面的規定（取代 `advice.py:244` 的 None；W-16a 要說明歷史日線有誤；W-16b 在 k = 0 時要讓人知道是最新一天）。207 守門和判定同時成立時，以判定的代號為準。說明原第 2 點不再獨立的理由 |
| 76 | 指示 1-4 | 2.4 第 3 點 | 引擎前置條件：`bars_verdict` 必填參數保留；判定不是 usable 時拋出 `BarsVerdictNotUsable`（名稱暫定），不回傳 advice。刪除 RC-911 的 (i)～(vii)；(vii) 的原則以更嚴的形式保留 |
| 77 | 指示 1-4 | 2.4 第 3 點的呼叫端 | 呼叫端分四類：`/api/advice`（第二道防線）；`alerts/snapshot.py`（目前不呼叫；B-3 若要呼叫，要先自行檢查判定）；範圍外的呼叫端（豁免哨兵加允許清單）；其他（傳入真實判定）。原 (vi) 的 PR 說明要求保留 |
| 78 | 指示 1-5 | 2.4 第 4 點 | RC-912 的 S1 版：`advice=None`，卡上沒有 `quantity_range`；(iv) 不再需要另外規定；前端條件見 2.10 第 1 點 |
| 79 | S1 連動 | 2.4 第 5、6 點 | 第 5 點：上限清單、違規句、集中度提醒都不出現，這是 CEO 已知的代價。第 6 點：2.9 (a-2) 和第 3 點照舊 |
| 80 | 指示 1-3 | S2 第 1～5 點、前提 (a)～(d)、「如果 CEO 選 S1」段 | 從正文刪除；S2 移到附錄 A（只留摘要）；「如果 CEO 選 S1」段的內容已併入新的 2.4 |
| 81 | S1 連動 | 2.5 第 4 點 | 本節只適用 `/api/signals` 和經 `apply_bars_verdict` 的呼叫端；拿掉依附在舊閘門上的「0.5 對 add 無影響」論證 |
| 82 | 指示 1-8 | 2.8 | 原本的 S2 改寫要求作廢；F-4 只要確認 `advice=None` 時不顯示覆蓋度百分比和歸因於持倉的成因句 |
| 83 | 指示 1-6 | 2.9 標題、(a-1)、(a-2) 的適用句 | 標題改成「第 2 點 (a-2)、第 3 點在 S1 下照舊適用」；(a-1) 改成整卡處置、不限最新一根；(a-2) 改成「判定為 usable 時必做」 |
| 84 | 指示 1-5 | 2.10 第 1 點 | `advice=None` 的卡沿用 no_price／no_action 印「—」、不借用成因句的慣例（`DecisionCard.tsx:386-397`）；卡片仍有 advice 物件、但前端判定不是 usable 時，保留 RC-912 原條件 |
| 85 | 新增（RC-905-4 S1 條件的落地） | 2.10 第 2 點 | W-16 要顯示得到：`advice=None` 的卡要顯示 W-16 字面，不得只用通用句 |
| 86 | 新增；RC-914-4 | 2.10 第 3 點 | `LimitNoticeBlock` 的範圍界定（5.1 最後一列、K-13 只適用於卡片有 advice 物件時）；其他四個元素不得比現行 no_price 分支少，清單送風控；RC-914 第 4 點改成單獨送風控 |
| 87 | 指示 1-8 | 2.10 第 4、5 點 | W-9 未採用；`AdviceCardView.tsx:263` 的標題送審改掛 W-17；5.7 照舊保留 |
| 88 | S1 連動 | 第 3 節「規則」列和 (b) 的說明 | 登記後採 S1，`advice=None` 時一律 unavailable；(b) 留作讀取時的 fail-closed 防線，前面加一句說明 |
| 89 | 指示 4 | 5.6 W-9 | 標「未採用」，原說明保留 |
| 90 | 指示 4 | 5.6 W-16 | 改成 S1 適用：`unusable` 用 a、`gap` 用 b（任何 k），不用在 `empty` |
| 91 | 指示 4 | 5.6 W-18、表下說明 | W-18 標「未採用」；表下說明改成 W-16、W-17 屬 B 系列，W-9、W-18 未採用 |
| 92 | S1 連動 | 6.1 表第 4、9、10 項 | 改成 S1 的預期 |
| 93 | 指示 1-4 | 6.1 組合測試 | 換成「S1 處置與引擎前置條件測試」：3 種位置 × 2 種狀態 × 3 組 fixture；`build_advice` 的例外、usable 回歸、哨兵回歸 |
| 94 | S1 連動 | 6.1 的 2.9 測試第 1 項 | 改成 S1 下整卡資料不足，不出現集中度提醒和上限清單（鎖住 CEO 已知的代價） |
| 95 | 指示 1-4 | 6.1 其他後端測試 | K-11 的 AST 測試含哨兵允許清單 |
| 96 | 指示 1-4 | 第 7 節 | 排程台、回測改成傳入豁免哨兵並附書面依據 |
| 97 | 指示 1-9 | 第 8 節 | 改成「已決定」：選擇、日期、出處、決策檔路徑；RC-917 的送出條件不再適用；不再追問 |
| 98 | S1 連動 | Consequences「好處」第 3 條 | 改成 S1 下不輸出任何結論，引擎也拒絕評估 |
| 99 | S1 連動 | Consequences「代價」 | 新增：上限清單和提醒消失、疑似跳空影響時間變長、T2 防禦標籤登記後不出現、引擎前置條件；RC-916 那條擴及任何 k；刪除「S2 實際收益很小」 |
| 100 | qa 建議 2、3、4 | K-6 | 不修改 `banned_phrases.py`，理由是 `forecast/definitions.py:63` import 它；B 系列 PR 的 diff 不得含 `app/forecast/`、`app/outlook/`、`app/dirdef/` |
| 101 | S1 連動 | K-9 | 寫明 S1 下的適用對象 |
| 102 | 指示 1-4 | K-11 | 加上拒絕評估、不得自行構造 usable 判定、哨兵允許清單 |
| 103 | 新增 | K-13 | 加範圍界定，指向 2.10 第 3 點 |
| 104 | 新增 | K-17 | 鎖住 `/api/advice` 的 S1 處置 |
| 105 | 指示 2 | 與既有 ADR 的關係 | ADR-0030 那一段改成「已確認（qa-reviewer，2026-11-26）」；新增邊界宣告（不觸及 forecast、outlook、dirdef、h3、h5；兩個 `rules_version` 是獨立的命名空間；不改 `banned_phrases.py`） |
| 106 | 指示 1、2 | 未決事項 | CEO 只剩轉 accepted；移除 qa 那一項；風控加第四次修訂的覆核項目；dev-lead、frontend-engineer、PM 加新項目 |
| 107 | 指示 3 | 變更紀錄 | 新增第四次修訂一條 |
| 108 | 指示 1-3 | 新增附錄 A | S2 摘要、全文出處、刪除理由、日後要改採 S2 的程序 |

### 第四次修訂合併稿全文

```markdown
# ADR-δ：stock-desk 日線壞值與跳空的判定與處置

- 狀態：proposed（第四次修訂，2026-11-30，套用 CEO 決策 S1）
- 日期：2026-11-26（初稿）；2026-11-30（第四次修訂）
- 決策者：
  - tech-architect：草案，第一～四次修訂
  - risk-compliance-officer：第 5 節「前端過渡期」、RC-882、RC-883 各點、2.4 的審查，有否決權。行為審查 RC-900～RC-908，修訂核對 RC-910～RC-918；第四次修訂的 2.4 第 3 點、2.10 第 1～4 點待覆核（見未決事項）
  - CEO：Options B／第 8 節已決定採 S1（2026-11-30，[CEO-S1]）；本 ADR 轉 accepted 仍由 CEO 核可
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
8. **CEO 決策**（[CEO-S1]，2026-11-30）：Options B 採 S1，也就是日線判定不是 `usable` 時，`/api/advice` 整張卡只說資料不足。只影響登記後的 B 系列；登記前的前端過渡處理（第 5 節）和 [CEO] 的排程都不變。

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
| **S1（採用，CEO 決策，2026-11-30）** 整張卡回 `insufficient_data`，`advice=None` | 最簡單；沿用既有的「沒有價格」路徑 | 卡片變成 `advice=None`，這張卡上的**風險上限檢查清單**（含持股比重是否超過上限）和**集中度提醒**都會消失。決策卡的 `no_price` 分支不畫上限區塊 | `reason` 字面如果籠統，使用者分不出這和平常的缺資料有何不同（要用 W-16） |
| S2（未採用）逐欄位拒算，並套用 RC-905／RC-911 的替代規則（摘要見附錄 A） | 保留 cap 1～3（依部位計算）和 `concentration_watch`；cap 4 無法評估。比重只讀各持倉最新一根的快取 close，**歷史日線有壞值不影響比重**（[DL3]） | 改動比較多；標題和 S1 一樣是「資料不足」；持有卡最多 1/12 可評估，候選卡 0/12 | 最新一根本身涉入時，兩案都整卡回資料不足（附錄 A）。比重和本卡日線是兩次獨立讀取，不保證一致，所以用 2.9 的一致性檢查，不一致就跳過比重規則 |
| S3 卡片維持 ok，只加註 | 改動最小 | 後端仍會輸出 `hold`／medium／100% | 只能當過渡期的現況，不能當終態 |

- 兩案在標題層面相同，差別只在上限清單和集中度提醒（RC-905 第 4 點）。S2 多保留的集中度提醒，只在「歷史日線有錯、最新一根正常、兩次讀取一致」時才出現。
- tech-architect 原本傾向 S2，理由是上限清單本身就是風控揭露；但實際多保留的東西很少，所以交 CEO 決定。**CEO 於 2026-11-30 選 S1**（[CEO-S1]，第 8 節）。CEO 已知的代價：資料有錯時，這張卡上的風險上限檢查清單和持股比重偏高的提醒也不會出現。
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
| **I2（採用）保留必填參數；判定不是 usable 時拒絕評估；範圍外的呼叫端用明示的豁免哨兵** | 每個呼叫端都必須取得判定，忘不掉；不可用時全產品只有一種處置，和 CEO 的 S1 一致；邏輯最簡單；範圍外呼叫端的行為不變，而且豁免可以 grep、可以用 AST 測試盤點 | 呼叫端要自己先檢查判定；豁免哨兵是新的介面 | 呼叫端沒先檢查就呼叫時，該次請求失敗（fail-closed），由逐呼叫端測試擋 |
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
- `gap` 時，關鍵價位和進場觀察只能出現 W-2、W-3 的 gap 版，**不得**出現 RC-860 的「沒有可用日線」句。由 F-T9 鎖住。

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

**2.4 建議卡狀態（採 S1，CEO 決策，2026-11-30，[CEO-S1]）**

1. **整卡處置**：判定不是 `usable` 時，`/api/advice` 整張卡回 `insufficient_data`、`advice=None`。不進引擎、不評估比重、不產生上限清單。
   - `unusable` → 原因代號 `daily_bars_unusable`，`reason` 字面 W-16a（壞值）。
   - `gap` → 原因代號 `corporate_action_suspected`，`reason` 字面 W-16b（疑似跳空）。**不論可疑的那一對落在視窗哪裡（任何 k）**，都整卡處置；2.5 的逐欄位時距不用在 `/api/advice`。
   - `empty` → 沿用現行沒有日線的路徑和它的 `reason`，本 ADR 不改。W-16 不用在 `empty`，因為「沒有資料」對 `empty` 是實話。
   - 判定為 `usable` 時照常進引擎，2.9 的兩項檢查照舊適用。
2. **原因代號與 `reason` 字面**：
   - `reason` 必須帶第 1 點的原因代號，取代現行 `advice.py:244` 的 `reason is None`（RC-916 第 2 點）。
   - W-16a 要說明是歷史日線有誤，不得沿用「資料不足，無法計算。」這類籠統句，否則使用者看不出這和平常的缺資料不同（RC-905 第 4 點的 S1 條件）。
   - W-16 兩個變體都不得讓人讀成「沒有資料」或「什麼事都沒發生」。W-16b 要說明某一天的漲跌幅超過門檻、被判定為疑似公司行動，所以這次不評估；`{d}` 依 1.1 取最近一筆。可疑那一天就是最新一根（k = 0）時，字面要讓人知道是最新一天，K 線圖照樣顯示當天的價格，由 W-1 指出這件事（RC-916 第 1 點）。
   - `advice.py:207` 的最新收盤價守門保留，當第二道防線。它和判定同時成立時（例如最新一根收盤價是 0），`reason` 以判定的原因代號為準。依 V-1、V-2，這道守門不應在判定為 `usable` 時單獨觸發；B-2 用測試釘住兩者一致。凡是因判定回 `insufficient_data`，`reason` 都不得是 None。
   - **第三次修訂的 2.4 第 2 點「最新一根涉入判定」不再保留為獨立條文。** S1 下只要判定不是 usable 就整卡處置；「最新一根違反 V 規則」和「`gap` 且 k = 0」都只是其中的特例，處置沒有不同。那一點對原因代號和字面的要求（RC-916 第 1、2 點）已併入本點。保留成獨立條文，反而會讓人以為「最新一根沒有涉入時，卡片仍會進引擎」。
3. **引擎前置條件**（採 Options I2；取代第三次修訂 2.4 第 4 點的 RC-911 引擎閘門 (i)～(vii)）：
   - `build_advice` 保留 keyword-only 而且必填的 `bars_verdict` 參數，沒有預設值。
   - 收到的判定不是 `usable` 時，`build_advice` **拒絕評估**：拋出專用例外（名稱暫定 `BarsVerdictNotUsable`），不評估規則，不回傳任何 advice 物件。
   - 第三次修訂「照現行規則彙總、彙總方向是防禦才輸出」的 (i)～(vii) 整段刪除。(vii) 的原則以更嚴的形式保留：判定不是 usable 時，**任何呼叫端都拿不到結論**。
   - **呼叫端分類**：
     - `/api/advice`：傳入真實判定。依第 1 點，判定不是 usable 時在呼叫引擎之前就已整卡處置，所以這道前置條件在這裡是第二道防線，正常不會觸發；觸發代表第 1 點的短路被繞過，B-2 用測試釘住。
     - `alerts/snapshot.py`：目前不呼叫 `build_advice`（tech-architect 2026-11-30 對該檔 grep 確認）。B-3 如果改成呼叫，必須先自己檢查判定，判定不是 usable 時呈現自己的「不評估」狀態；不得捕捉例外之後改用其他結論。
     - 排程台、回測、事件研究（第 7 節，不在本 ADR 範圍）：如果呼叫 `build_advice`，傳入**豁免哨兵** `BARS_VERDICT_EXEMPT`（名稱暫定，型別和 `DailyBarsVerdict` 不同），引擎對它維持現行行為。哨兵只能出現在 K-11 AST 測試允許清單列出的呼叫點，每一個呼叫點都要有第 7 節的書面豁免依據。
     - 除此以外的呼叫端，一律傳入真實判定。
   - B-2 的 PR 說明要列出 `build_advice(` 在 `backend/app` 底下的全部呼叫端，逐一標明屬於上面哪一類。不得寫死傳 `"usable"`，也不得在 `app/barverdict/` 和測試以外自行構造 `usable` 判定（K-11）。
4. **數量區間**（RC-912 的 S1 版）：S1 下 `advice=None`，卡上沒有 `quantity_range`；引擎依第 3 點在不可用判定下不產生任何輸出，所以第三次修訂的 (iv)「`quantity_range` 回 None」不必再另外規定。前端條件見 2.10 第 1 點。
5. **上限清單與集中度提醒**：S1 下判定不是 usable 時，這張卡的風險上限檢查清單（cap 1～4，含依比重計算的上限）、`LimitNoticeBlock` 的違規句和 `concentration_watch` 都不會出現。這是 CEO 已知的代價（[CEO-S1]）。它們不得以「通過」或「沒命中」的形式出現；前端處理見 2.10 第 3 點。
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
- `evaluation` 新增 `bars_verdict_status` 和 `bars_verdict_version`。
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
1. **數量區間**（RC-912 的 S1 版）：
   - 判定不是 usable 而 `advice=None` 時，數量格沿用現行 `no_price`／`no_action` 的慣例印「—」，不借用 C-0、Q-a、Q-b 或任何成因句（`DecisionCard.tsx:386-397`）。F-4 不得改變這個慣例；如果 F-4 讓這種卡出現數量區間的缺席說明，只能用 W-5。
   - 卡片仍有 advice 物件、但前端自己的判定不是 usable 時（前端比後端嚴，見 5.7），`resolveQuantityAbsenceCause` 一律改用 W-5，不得推出 C-0、Q-a、Q-b（RC-912 原條件）。
2. **W-16 要顯示得到**：`advice=None` 的卡（預期走 `no_price` 分支，由 frontend-engineer 在 F-4 確認）必須顯示後端 `reason` 對應的 W-16a 或 W-16b，不得只顯示通用的資料不足句。測試釘住兩個原因代號都會顯示對應字面。
3. **上限清單與違規句**：
   - S1 下 `advice=None` 的卡沒有上限清單，也沒有 `LimitNoticeBlock` 的違規句：`DecisionCard.tsx:441-445` 只在卡片有 advice 物件、而且是 held／candidate 時，才從 advice 建構 `limitNotices`。這是 CEO 已知的代價。
   - 因此，5.1 最後一列「`LimitNoticeBlock` 的違規句照常顯示」和 K-13，適用於卡片仍有 advice 物件的情形。後端依 S1 回 `advice=None` 時這一項不存在，不算違反 5.1。這個範圍界定送風控確認（K-16）。
   - 5.1 最後一列的其他四個元素（`UnvalidatedNotice`、`OPERATION_REFERENCE_DISCLAIMER`、`StaleDataAlert`、`SettingsFallbackNoticeLine`），在 `advice=None` 的卡上不得比現行 `no_price` 分支更少。現行 `no_price` 分支顯示了其中哪些，由 frontend-engineer 在 F-4 開工前列出，送風控。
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
| W-9 | **未採用（S1，第四次修訂）**。原為：後端跳過原因，連同 `AdviceCardView.tsx:263` 的標題。標題送審改由 2.10 第 4 點掛在 W-17 | 第三次修訂 2.4 第 5 點（已刪） | — |
| W-10 | 候選卡組成句的替代句（T3） | 5.1 | F-1 |
| W-11 | 標題被換掉時，決策卡第二行的版本 | 5.1 | F-1 |
| W-12 | 「命中規則（N 條）」和「目前沒有規則命中。」的替代句（W-7 系列） | 5.1 | F-1 |
| W-13 | 建議卡本體最上方的說明行 | 5.1 | F-1 |
| W-14 | cap 4 在「無法評估」狀態旁邊的說明句，不是掛在「通過」旁邊的附註；辨識不出 cap 4 時，掛在整份清單上 | 5.1 | F-1 |
| W-15 | 候選卡頁尾覆蓋度句的替代句 | 5.1 | F-1 |
| W-16 | 整卡因判定回 `insufficient_data`、`advice=None` 時的 `reason`（S1，2.4 第 1、2 點）。分兩個變體：W-16a 壞值，用在 `unusable`，要說明歷史日線有誤；W-16b 疑似跳空，用在 `gap`（任何 k），k = 0 時要讓人知道是最新一天。不用在 `empty`。不得讓人讀成「沒有資料」，不得沿用「資料不足，無法計算。」 | 2.4 | B 系列 |
| W-17 | 跳過原因 `valuation_bar_mismatch` | 2.9 第 2 點 | B 系列 |
| W-18 | **未採用（S1，第四次修訂）**。原為：防禦型有命中、但彙總結果不是防禦方向而輸出 `insufficient_data` 時的說明 | 第三次修訂 2.4 第 4 點 (iii)（已刪） | — |

- F-1 要用的 W-4～W-8、W-10～W-15 優先起草；W-1～W-3 隨 F-3；W-16、W-17 屬於登記後的 B 系列，現在不起草（RC-918 第 2 點）；W-9、W-18 未採用，保留編號不重用。

**5.7 登記後前端保留**：後端修好之後，前端的 T2、T3 和 5.1 各格處置照樣保留（RC-865 第 1 點、RC-900 第 9 點）；要拿掉，必須另外送風控（K-16）。

### 6. 測試

**6.1 後端（全部放在登記後的後端 PR）**

dev-lead 列的 13 項：

| # | 內容 | PR | 備註 |
|---|---|---|---|
| 1～3、5、6 | ok ⇔ 有日線、FRESH 加空陣列、無來源／被拒絕／區間外、PriceBar 的 finite 和 volume 驗證、快取 NaN 列 | B-1（先寫特性測試） | 只釘住現況 |
| 4 | 最新收盤價為 0 時的不對稱 | B-1 先釘住現況，B-2 改成新的預期 | 新預期：`/api/bars` 是 ok 加 `unusable`；`/api/advice` 是 `insufficient_data`、`advice=None`，**而且 `reason` 帶原因代號 `daily_bars_unusable`**（2.4 第 1、2 點） |
| 7、11、13 | 完整度的定義、候選卡最高 11/12、「沒命中就是續抱」的來源 | B-1 釘住；B-2 改寫第 13 項在判定不是 usable 時的預期 | — |
| 8 | context 出現 NaN／Inf | B-2 | — |
| 9、10 | 持有卡由 reduce 翻成 hold；壞值位置 × 欄位的參數化，含 RC-883 第 3 點的兩項 | B-2 | S1：判定不是 usable 時，一律整卡 `insufficient_data`、`advice=None`、`reason` 帶原因代號（2.4 第 1 點），不再出現 `hold` |
| 12 | `/api/bars` 和 `/api/advice` 的判定一致 | B-2 的目標測試（現在會紅） | — |

**S1 處置與引擎前置條件測試（B-2，required；取代第三次修訂的 RC-905／RC-911 組合測試）**：
- `/api/advice`：
  - 判定狀態：`unusable`（壞值分別在最新一根、視窗中段、最舊一根）；`gap`（可疑的那一對分別在 k = 0、視窗中段、視窗最舊處）。
  - 命中 fixture：三組資料，在乾淨資料下分別會得到 `reduce`（防禦型命中）、0 條命中的 `hold`、`add`。
  - 斷言：每一種組合都是 `insufficient_data`、`advice=None`；`reason` 的原因代號是 `daily_bars_unusable`（`unusable`）或 `corporate_action_suspected`（`gap`），不是 None；回應不含規則命中、上限清單、`quantity_range`。
  - 最新收盤價是 0（判定和 `advice.py:207` 守門同時成立）：`reason` 的代號是 `daily_bars_unusable`。
  - `empty`：照現行沒有日線的路徑（特性測試釘住）。
- `build_advice`：
  - 傳入 `unusable` 或 `gap` 判定：拋出 `BarsVerdictNotUsable`，沒有回傳值。
  - 傳入 `usable` 判定：和現況逐欄相同（回歸鎖）。
  - 傳入豁免哨兵：和現況逐欄相同。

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
- `evaluation` 帶 `bars_verdict_version`；
- K-11 的 AST 測試，含豁免哨兵的允許清單。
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

- **排程台**：要套用本判準，必須另立 ADR 申請 ADR-0040、N172-C3、C-B11 的豁免。排程台如果呼叫 `build_advice`，依 2.4 第 3 點傳入豁免哨兵，並在本節書面列出豁免依據；這個呼叫點要列進 K-11 的允許清單。
- **回測、事件研究**：處置方式照 [Q] δ-5 的方向，另以補充定案；如果它們呼叫 `build_advice`，處理方式同上。
- **含息路徑**：交給 ADR-ε。
- **全書估值的品質**：分母的錯價問題（2.9 第 4 點），交 ADR-0016 或 portfolio 另案。

### 8. CEO 決定（已決定）

- **決定**：Options B 採用 S1「整張卡只說資料不足」。
- **日期**：2026-11-30（題目於 2026-11-26 擬定）。
- **題目出處**：[RC91x] 的 RC-917，coordinator 照原文以 AskUserQuestion 送出（一題、三選項，含「先不決定」）。題目全文不在本 ADR 重複。
- **決策紀錄**：`work/dispatch/2026-11-30-CEO決策-日線錯價處理採整張卡只說資料不足.md`（[CEO-S1]）。效力範圍和 CEO 已知的代價，以該檔為準。
- **本 ADR 落實的位置**：Options B、2.4、2.8、2.10、附錄 A，以及變更紀錄的第四次修訂。
- RC-917 的送出條件（2.9 (a-2) 或 2.4 第 2 點被拿掉時，選項二要退回風控重寫）只管送題前的選項二。題目已作答、選項二未採用，這個條件不再適用。附帶說明：2.9 (a-2) 照舊保留；第三次修訂的 2.4 第 2 點已併入新的 2.4 第 2 點。
- 本決策不再追問（比照 RC-726）。

## Consequences（後果）

**好處**
- 前後端對「日線可不可用」只有一套規範。
- 「壞資料卻顯示續抱參考、命中 0 條、完整度 100%」這條路徑，前端在登記前就能關掉，包括命中規則標題、cap 4、候選卡組成句和頁尾覆蓋度句這些換了位置的同類內容；後端在登記後根除。
- 判定不是 usable 時，`/api/advice` 不輸出任何結論（`advice=None`，帶原因代號和 W-16），引擎也拒絕在不可用判定下評估。不可能輸出續抱或加碼，也不可能輸出任何從可疑日線推出的結論。
- 入場閘門不再依賴另一支函式的實作細節。

**代價與壞處**
- **過渡期偽陽性（交 PM）**：遇到分割或大額除息，關鍵價位、停損參考和指標可能連續約 540 天被收起。W-1、W-2 要讓使用者知道原因。
- **S1：上限清單、違規句和集中度提醒一起消失**（CEO 已知的代價）：判定不是 usable 時，這張卡上不會出現風險上限檢查清單、`LimitNoticeBlock` 的違規句和持股比重偏高的提醒，即使持股比重真的超過上限也一樣。
- **S1：疑似跳空的影響時間變長**：S2 只在可疑的那一對落在某欄位的讀取範圍內（k ≤ W_f − 2）時拒算該欄位；S1 下只要可疑的那一對還在 `/api/advice` 載入的視窗裡，整張卡都只說資料不足，持續時間等於視窗長度。B-4 的 G-4 改用已知除權息事件的參考價，可以減少這種情形；B-4 之前，以及事件來源沒有收錄的公司行動，影響最大。可否接受由 PM 評估（未決事項）。
- **`gap` 時整卡回資料不足**（RC-916，S1 下擴及任何 k）：對新上市前幾天和沒有漲跌幅限制的商品來說，那一天可能是真的大跌，卡片偏偏在這時只說資料不足。不過只要判定是 `gap`，兩條回撤規則本來就會被跳過，這個代價不是 S1 才新增的。W-16b 和 W-1 要說明原因。
- **登記後 T2 的防禦標籤不會出現**：F-4 之後，後端判定不可用時回 `advice=None`，前端沒有可保留的防禦標籤。登記前過渡期會保留並加註的減碼、停損類標籤，登記後在這種情形下不會出現。T2 只剩前端判定比後端嚴時才會觸發。
- **引擎前置條件**：呼叫端沒先檢查判定就呼叫 `build_advice`，該次請求會失敗，而不是降級輸出。這是刻意的 fail-closed，由逐呼叫端的測試擋。
- **O3 和 V-4、V-5 會讓更多批次被判為不可用**。頻率查證暫緩，由 PM 追蹤；要放寬只能走 `bars-verdict-v2`，送風控。
- **T2**：留下的防禦標籤也可能來自壞值，靠 W-6 加註緩解；數量區間一律不顯示。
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
  - **不修改 `app/advice/banned_phrases.py`**：`app/forecast/definitions.py:63` import 它的 `BANNED_PHRASES`，改了會同時改變 forecast 的登記掃描和渲染前掃描，不只影響 advice（[QA]）。真要改，另走 ADR-0030 的流程。
  - 本 ADR 所有後端 PR 的 diff，不得含 `app/forecast/`、`app/outlook/`（含 `app/outlook/rules/h3.yaml`、`h5.yaml`）、`app/dirdef/` 底下的任何檔案。qa-reviewer 用 staged diff 逐檔核對。
- K-7：G-1 的常數交叉釘住；比較是十進位精確運算，用嚴格大於。
- K-8：`/api/bars` 維持 ok ⇔ 至少一根；`bars_verdict` 只是附加欄位。
- K-9：跳過原因用原因代號，不併入「缺少輸入欄位」，不得記為 quiet。S1 下適用於 `/api/signals` 的各指標、經 `apply_bars_verdict` 的呼叫端，以及建議卡的 `valuation_bar_mismatch`。
- K-10：5.5 列的檔案零差異；快照沒有風控核可不得 `-u`。
- K-11：`build_advice` 的 `bars_verdict` 是 keyword-only 必填參數，沒有預設值；收到不是 `usable` 的判定時拋出 `BarsVerdictNotUsable`，不回傳 advice。AST 測試斷言 `backend/app` 裡：
  - 沒有呼叫端傳字面值 `"usable"`；
  - `app/barverdict/` 以外沒有自行構造 `usable` 判定；
  - 豁免哨兵只出現在允許清單列出的呼叫點，允許清單的每一項都對應第 7 節的書面豁免依據。
- K-12：前端讀 `DailyBarsUsability.status` 的地方都是窮舉 switch，有 `never` 檢查，default 分支比照 `unusable`。
- K-13：判定不是 usable 時，5.1 最後一列的五個元素都存在（F-T7 斷言）。範圍：卡片有 advice 物件時。後端依 S1 回 `advice=None` 時，`LimitNoticeBlock` 的違規句不存在，其他四個元素不得比現行 `no_price` 分支更少（2.10 第 3 點）。
- K-14：本 ADR 的所有 PR 中，`portfolio/valuation.py`、`portfolio/summary.py` 零差異；(a-2) 照 2.9 第 2 點的表示方式比較，型別不合、None、例外都判不一致。
- K-15：已持有、而且至少一筆持倉沒估到值時，`position_market_value_twd` 是 None，不得是 0.0；未持有時照舊是 0。
- K-16：登記後，凡是 PR 會移除或放寬 5.1 的前端處置（T2、T3 和各格），或刪除、弱化 F-T7、F-T9、K-13 對應的測試，PR 說明都要附風控核可紀錄；沒附就退件（qa 審查清單逐項核對，鎖住 5.7）。
- K-17：`/api/advice` 判定為 `unusable` 或 `gap`（任何 k）時，回應是 `insufficient_data`、`advice=None`，`reason` 的原因代號是 `daily_bars_unusable` 或 `corporate_action_suspected`，不是 None（6.1 的 S1 處置測試）。

## 與既有 ADR 的關係

- **ADR-0030 補充六附記四**：不衝突。前端過渡 PR 屬於類 A；後端的 B 系列在登記之後才做。新模組和本 ADR 會改的後端模組都不在 digest 的兩層內（Context 7(c)）。
- **ADR-0030 的 `rules_version`（已確認，qa-reviewer，2026-11-26，[QA]）**：ADR-0030 第 143、151、212 行，以及 forecast 程式碼裡的每一處 `rules_version`，指的都是 outlook 規則檔（`app/outlook/rules/h3.yaml`、`h5.yaml`）的版本，和 advice 的 `default.yaml` 無關。**預測紀錄帳的 `rules_version` 和 advice 的 `rules_version` 是兩個獨立的命名空間，互不引用。**所以本 ADR 不需要在預測紀錄帳另外記錄判定版本，不升 advice 的 `rules_version` 也不會讓紀錄帳失去可比性。
- **邊界宣告**（[QA]）：本 ADR 不觸及 `app/forecast`、`app/outlook`、`app/dirdef`、`app/outlook/rules/h3.yaml`、`h5.yaml`，所以不改 `rules_sha256`、`code_digest`，也不觸發 ADR-0030 D-5 的 `gate_closed`。不修改 `app/advice/banned_phrases.py`，理由見 K-6。
- **ADR-0004（accepted）**：不升 `rules_version`，理由見 2.6。
- **ADR-0010 D-1（accepted）**：cache-only valuator 不改（K-14）；2.9 的檢查只作用在建議卡組裝那一步。
- **ADR-0016 F7（accepted）**：不衝突，F7 不改。
- **ADR-0021、ADR-0023**：沿用 skipped 不得當成 quiet、not_evaluable 路徑。
- **ADR-0040（accepted）**：兩者是不同軸。不改 `is_usable`，也不沿用這個名字。
- **ADR-ε**：共用因子定義，各自決定。
- 2.9 第 3 點如果和某則 accepted ADR 定義的 0.0 語意衝突，以該 ADR 為準；B-5 開工前要查證，改寫前先送風控。
- 以上若和 accepted ADR 有衝突，一律以 accepted ADR 為準。目前沒有發現衝突。

## 未決事項

- **CEO**：本 ADR 轉 accepted。第 8 節已於 2026-11-30 決定採 S1（[CEO-S1]），不再追問。
- **risk-compliance-officer**：
  - W 編號的逐字審：W-1～W-8、W-10～W-17，F-1 用的優先（W-9、W-18 未採用）；
  - 第四次修訂的覆核：2.4 第 3 點（引擎前置條件取代 RC-911 的閘門，以及豁免哨兵）；2.10 第 1～4 點（RC-912 的 S1 版、W-16 顯示得到、上限清單和 K-13 的範圍界定、標題送審改掛 W-17）；
  - F-4 的條件（2.10），以及 frontend-engineer 列出的 `no_price` 分支元素清單；
  - B-5 的消費端清單和 0.0 語意查證結果；
  - 兩次讀取不一致的頻率結果。
- **dev-lead**：
  - H_f 凍結的數值，以及各欄位實際的 W_f（2.5，S1 下用在 `/api/signals` 和警示）；
  - B-2 開工前列出 `build_advice` 的全部呼叫端並分類（2.4 第 3 點）；
  - B-5 開工前列出讀 `position_market_value_twd` 或 `position_weight()` 的消費端清單；
  - 查證有沒有 accepted ADR 定義過 0.0 的語意。
- **frontend-engineer**：
  - F-1 實作前，確認 `LimitsCheckList.tsx` 裡 cap 4 能不能用編號或 id 辨識；
  - F-4 開工前，確認 `advice=None` 的卡走哪個分支、W-16 能不能顯示到畫面上，以及現行 `no_price` 分支顯示 5.1 最後一列的哪些元素（2.10 第 2、3 點）。
- **qa-e2e 或 data-engineer**：兩次讀取（`load_bars` 和 cache-only 估值）實際不一致的頻率，最晚在 B-2 合併前完成；`_cache_refuses` 在 cache_only 層拒收的條件。
- **data-engineer**：
  - 各資料源 OHLC（含 open）不一致的頻率（暫緩，PM 追蹤）；
  - [Q] ε-5 第 1、2、5、6 點。
- **product-manager**：
  - 過渡期偽陽性可否接受；F-1 的絕對期限；追蹤 OHLC 頻率查證；
  - S1 下疑似跳空讓整卡只說資料不足、持續整個視窗長度，這個代價可否接受；B-4 的 G-4 是否要提前到和 B-2 一起進來。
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
- 引擎行為的變動記在本節，`rules_version` 不升。第四次修訂的引擎前置條件只在判定不是 usable 時改變行為；判定為 usable 時和現況逐欄相同（6.1 回歸鎖）。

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
```

## 驗證

- **讀過的文件**：
  - 第三次修訂整併稿全文（1-690 行）；
  - CEO 決策檔全文；
  - qa 確認檔全文；
  - [RC91x] 第 90-164 行（RC-912～RC-917），以及對 `RC-905|RC-912|RC-916|S1` 的 grep。
- **一處超出指定範圍的讀取**：[RC91x] 裡沒有 RC-905 第 4 點的原文，只在第 71 行的表格引用。所以我另外讀了 `/home/user/AICompany/work/reviews/2026-11-26-ADR-δ草案行為審查-RC900至RC908-風控.md` 第 163-210 行，取得 S1 條件原文（第 199 行）。這份是 `work/` 下的檔，不在限制範圍內，但超出了任務點名的檔案，特此揭露。
- **程式碼只對兩支文件點名的檔做定點查詢**，沒有遞迴，也沒有用 `**`：
  - `apps/stock-desk/backend/app/alerts/snapshot.py`：grep `build_advice|bars_verdict`，沒有命中。依據是目前工作樹的 HEAD。
  - `apps/stock-desk/frontend/app/position/[symbol]/DecisionCard.tsx`：grep 之後讀了第 380-449 行。確認 `limitNotices` 只在 `card !== null` 而且是 held／candidate 時，由 advice 建構（441-445 行）；也確認 no_price／no_action 的數量格印「—」、不借用成因句（386-397 行）。
- **沒有查證的事項**（都已寫進未決事項，或寫成實作前要先確認的事）：
  - `backend/app` 裡 `build_advice` 的全部呼叫端（不得遞迴搜尋，交 dev-lead 在 B-2 列出）；
  - `advice=None` 實際走 `no_price` 還是 `no_action` 分支；
  - 該分支是否顯示 `reason`，以及 5.1 最後一列的另外四個元素；
  - `/api/advice` 載入視窗的實際長度；
  - `empty` 時現行的 `reason`。
- **合併稿自查**：
  - W-1～W-18 編號連續，W-9、W-18 標「未採用」，沒有刪號；
  - 正文引用的 2.4 點號已全部改成新的編號；
  - 正文已沒有「推定」字樣，只在變更紀錄的歷史條目和附錄 A 裡出現「S2」；
  - 第 5 節只動了 5.6 的 W-9、W-16、W-18 三列和表下說明，5.1～5.5、5.7 和 5.3 的 B 系列描述逐字未改。
- 沒有寫檔，沒有執行指令，沒有讀 `.env*`，沒有碰 `backend/data/`。

## 下一步

1. **coordinator**：依第 68～108 項逐項核對合併稿，核對通過後交 tech-writer 落檔為 proposed。標頭和未決事項已註明第四次修訂有幾項待風控覆核，不影響 proposed 狀態。
2. **risk-compliance-officer（需要重看的改動）**：
   - **2.4 第 3 點**：引擎閘門由 RC-911 核可過的彙總規則 (i)～(vii)，改成「判定不是 usable 就拒絕評估」，並新增豁免哨兵。新的輸出集合是原本的子集，方向更保守；但它取代的是風控核可過的條文，涉及 RC-905 第 1、2 點和 RC-911，需要覆核。
   - **2.10 第 3 點和 K-13**：S1 下 `advice=None` 的卡一定沒有 `LimitNoticeBlock` 違規句，我把 5.1 最後一列和 K-13 的範圍界定為「卡片有 advice 物件時」。這等於放寬了 5.1 字面上的「任何狀態都要照常顯示」，屬 K-16 管的範圍，要風控確認。
   - **2.10 第 1、2、4 點**：RC-912 條件的 S1 版、W-16 要顯示到畫面上、`AdviceCardView.tsx:263` 標題送審改掛 W-17。
   - **疑似跳空的持續時間**（Consequences）：S1 下 `gap` 讓整卡只說資料不足、持續整個視窗長度，請判斷 W-16b 的字面要求是否足夠。
3. **product-manager**：評估 S1 下疑似跳空的持續時間代價，以及 B-4 的 G-4 是否提前和 B-2 一起進來。另外，CEO 題目沒有把這個持續時間單獨講出來；決策檔寫明不再追問，要不要以「告知」而非「追問」的方式讓 CEO 知道，請 coordinator 判斷。
4. **tech-writer**：取號落檔到 `docs/adr/`，文中的「ADR-δ」換成正式編號；狀態維持 proposed。
5. **dev-lead、frontend-engineer**：處理未決事項裡各自新增的項目（`build_advice` 呼叫端分類；`no_price` 分支的元素清單和 W-16 能否顯示）。

**相關路徑**
- /home/user/AICompany/work/reviews/2026-11-26-ADR-δ草案第三次修訂-tech-architect.md
- /home/user/AICompany/work/dispatch/2026-11-30-CEO決策-日線錯價處理採整張卡只說資料不足.md
- /home/user/AICompany/work/reviews/2026-11-26-ADR-0030-rules_version推定確認-qa-reviewer.md
- /home/user/AICompany/work/reviews/2026-11-26-ADR-δ修訂核對與CEO題目重寫-RC910至RC918-風控.md
- /home/user/AICompany/work/reviews/2026-11-26-ADR-δ草案行為審查-RC900至RC908-風控.md
- /home/user/AICompany/apps/stock-desk/frontend/app/position/[symbol]/DecisionCard.tsx
- /home/user/AICompany/apps/stock-desk/backend/app/alerts/snapshot.py
