# RC-1812／RC-1813 查證與 REBALANCE 修正提案（RC-1811）

- 審查者：dev-lead
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

1. **RC-1812 成立。** 帳冊的「依據資料日」取自 `directive.data_date`，而 REBALANCE 列的 `data_date` 就是 `as_of`，也就是執行當天的 UTC 日期。被加總的收盤價日期可能比它早，差距從 0 天到 180 曆日不等（上限是 `LOOKBACK_DAYS`）。rebalance 對 fresh、backup 序列的 bar 日期完全沒有新鮮度檢查。
2. **RC-1813 的升級條件照字面看：不能。** 指數是 backup，或「快取但判定為最新」時，指數算可用，R 系列照常評估，不會產生 M1 順延列。M1 順延列只在指數不可用時出現，這時指數狀態的標籤會寫在 `rule_summary` 裡。不過有一個相鄰事實要請風控判斷：**M1 防守開關**可以由 backup、快取判定最新、fresh 加拼接的指數觸發。觸發後會影響 S1、P2 賣單列，這些列只帶個股狀態，看不到指數狀態（見第 2 節）。
3. **`load_bars` 只要有 bars 回來，`reason` 一律原樣轉送。** 沒有 bars 時，有 rejection 的也是原樣轉送；沒有 rejection 的，會在前面加一句說明，原句接在後面。快取不是 `load_bars` 裡的獨立分支。
4. **新發現，影響 AC5 與修正的性質。** 照程式碼看，REBALANCE 列目前**不會進入** `DirectiveLedger`：
   - `/today` 回傳的 `directives` 是 `commit.logged`，而 `_read_logged` 用 `rule_id NOT IN UNKEYED_RULE_IDS` 排除了 EMERGENCY 和 REBALANCE（`store.py:293`、`:683-694`）。
   - 前端 `app/playbook`、`app/lib` 沒有任何 rebalance 的使用端，`types.ts` 也沒有 `RebalanceResult`。
   - 實際對外露出 `"fresh"` 的地方是 `POST /api/playbook/rebalance` 的 JSON 和 DB 的 directive_log。
   - RC-1815 已預先裁定這種情況不改變結論。但顯示層的修正因此屬於防禦性質，修正前的實機紀錄也要依這點調整。
5. **提案。** 我推薦這個組合：
   - 後端採**方案 A**：沿用既有 4 值 DataStatus，取各持倉最差狀態；`data_reason` 具體列出 symbol。
   - 顯示層用 `rule_id === "REBALANCE"` 分流。
   - RC-1812 採 **R1**：`data_date` 取被加總序列中最早的 bar 日。

   方案 A 沒有新增狀態值，也不改 schema。但它把這一列的 `data_status` 從寫死的常數改成彙總值，屬於風控點名的「改變 data_status 對紀錄列的語意」。我判斷要請 tech-architect 做一次範圍很窄的評估，不主張豁免。方案 B（新增狀態值或列種類欄位）同時牴觸 ADR-0005 :324 和 ADR-0040 Decision 15，季末前不建議做。

## 各部門回報（dev-lead，唯讀查證與提案）

### 1. RC-1812：依據資料日
**日期從哪裡來：**
- `service.py:1837`：`as_of = today or datetime.now(UTC).date()`；`:1910` 設 `data_date=as_of`。
- `wording.py:1572-1596` 的 `directive_line` 組出 `｜依據資料日 {directive.data_date}` 這一段（`:1593`）。
- API 透過 `wording.directive_line(...)` 組 `line`，位置是 `app/api/playbook.py:392/458/468`。這幾行只是我 Grep 時看到的，檔案本身不在授權範圍，沒有讀。
- 前端 `splitDirectiveLine` 依 `｜` 切段，`parts[4]` 就是這一段，在 `DirectiveLedger.tsx:52` 常駐顯示。

**實際被加總的收盤價是哪一天：**
- `snapshot.close` 是每條序列最後一根 bar 的收盤價（`build_market_snapshot`，`service.py:159-167`）。這根 bar 的日期存在 `snapshot.data_date`，但 rebalance 完全沒有用到它。

**差距：**

| 情境 | as_of 和 bar 日期的差距 |
|---|---|
| 交易日、資料公布之後執行 | 0 |
| 交易日盤中，或 15:00 到公布之間執行（ADR-0040 P-1） | 1 個交易日（週一執行時是 3 曆日） |
| 非交易日執行（週末、元旦等，使用者自己選日子） | 回推到最後一個交易日。例：2026-12-31 是週四，若在 2027-01-01（元旦）到 01-03 之間執行，差 1 到 3 曆日 |
| 快取判定為最新（`is_within_ttl=True`） | 依 ADR-0009，bar 就是最新已公布的交易日，差距和上兩列相同。另外有 ADR-0040 殘留 R-2：降級路徑在 13:30–15:00 之間，T-1 的快取可能被判為 ttl True |
| fresh 或 backup，但序列本身落後（停牌、處置、來源延遲） | `is_usable` 只看 status、source、ttl，不看日期（`engine.py:64-75`）。只要 `[as_of-180, as_of]` 之間有任何一根 bar 就會被加總，所以理論上限是 180 曆日（`service.py:92`）。ADR-0040 殘留 R-1 也記錄了「live 回應但沒有最新 bar，仍判為 fresh 可用」 |
| 多檔持倉 | 各檔最後一根 bar 的日期可能不同，單一個 `data_date` 本來就表達不了 |

- 補充：`as_of` 用的是 UTC 日期。台北時間 00:00–07:59 執行時，`as_of` 是前一個曆日。台股當天的 bar 不可能在台北 08:00 前出現，所以這不會讓 `as_of` 早於 bar 日期，只會讓 `as_of` 跟使用者自己認知的日期不一樣。
- `REBALANCE_NO_ORDER_NOTE` 已經寫了「執行日與參考價欄位不適用」，但沒有提到依據資料日。

**結論：成立。**

### 2. RC-1813：指數非 fresh 時能不能觸發 M1
- **M1 順延列**（帳冊上唯一一種 `rule_id="M1"` 的列）只由 `_defer_for_index_gap` 產生（`engine.py:764-831`）。呼叫它的條件是 `index_gap_defer = mode=="normal" and is_schedule_day and not index_usable`（`:1205`、`:1305-1316`）。
- `index_usable` 用的是 `is_usable`（`:1162-1164`），而 fresh、backup、`cached_stale` 且 ttl True 都算可用（ADR-0040 Decision 1、Decision 4 也明文寫了這點）。所以 **backup 和快取判定最新都不會產生 M1 順延列。**
- 會觸發的狀態只有這幾種：沒有指數、unavailable、`cached_stale` 且 ttl 為 False 或 None、demo 來源、其他值。這些全都不是 fresh。
- M1 順延列上各欄位的內容：

  | 欄位 | 內容 | 位置 |
  |---|---|---|
  | `rule_summary` | `INDEX_GAP_DEFER_NOTE`，帶指數狀態標籤，例如「M1 今日未評估（加權指數資料「快取資料」）…」 | `wording.py:343`、`engine.py:790-792` |
  | `data_status`、`source`、`data_reason` | 取自**個股** snapshot | `engine.py:810` |
  | 指數的 source 和 reason | 都不會寫進這一列 | — |

- **我沒有查證的邊角：** 如果 demo 指數序列帶的 status 是 `"fresh"`，`rule_summary` 會出現「加權指數資料「主要源」」，同時又說 M1 今日未評估。`app/demo` 不在授權範圍，沒有確認。
- **相鄰事實（不是風控問的那一條，請風控判斷是否同類）：**
  - **M1 防守開關**（`_defense_transition`，`engine.py:275-328`）可以由 backup、`cached_stale` 且 ttl True，或 fresh 加拼接的指數觸發。
  - 它不產生 M1 指令列，只產生 `defense_on/off` 狀態效果和頁面層級的 `mode_reason`。
  - 但它會改變下游的 S1 門檻（`s1_defense_ratio`，`engine.py:457`），以及 P2 對獲利部位套移動停利（`:633-642`）。
  - 這些賣單列的狀態行只有個股的狀態。指數的 reason 只出現在當次 `/today` 的 warnings（`service.py:2257-2258`）。

**結論（照升級條件的字面）：不能。**

### 3. `app/services/market.py::load_bars`（`:147-218`，已全檔讀過）

| 分支 | `reason` 怎麼處理 | 位置 |
|---|---|---|
| 該市場沒有 adapter | 本層自己的句子 `NO_ADAPTER_REASON` | `:169-170` |
| 沒有 bars，且有 `rejection` | `result.reason` 原樣轉送 | `:173-187` |
| 沒有 bars，且沒有 `rejection` | `NO_BARS_REASON` ＋「來源回報：」＋ `result.reason`。原句保留在後綴，不是原樣轉送 | `:190-198`、`with_provider_reason` `:52-65` |
| 有 bars（不論 fresh、backup、cached_stale） | `result.reason` 原樣轉送 | `:201-218`，註解在 `:208-210` |

- 快取不是獨立分支：有 bars 的快取回應走「有 bars」這一列，沒有 bars 的走第 2 或第 3 列。
- playbook 沒有傳 `calendar_source`，所以 `trading_days_behind` 是 None。`staleness_minutes` 在轉成 `LoadedSeries` 時被丟掉了（`service.py:1485-1491`）。這兩點跟 reason 無關，列出來供參考。

### 4. RC-1811 提案

#### 4.0 前提：REBALANCE 列目前不在帳冊上
- `/today` 回傳 `"directives": commit.logged`（`service.py:2268`）。`_read_logged` 排除了 REBALANCE（`store.py:683-694`，`UNKEYED_RULE_IDS` 在 `:293`），測試裡的註解也這樣寫（`tests/test_playbook_same_day_anchors.py:365`）。
- 在 `f79b4ad0`（ADR-0035）之前，`/today` 回傳的是 engine 的輸出，本來就不含 rebalance。
- 前端 `app/playbook`、`app/lib` 沒有 rebalance 的使用端：
  - 用 Grep 和 `git log -S rebalance` 在這兩個目錄都找不到；
  - `types.ts` 沒有 `RebalanceResult`，只有 `RuleId` 聯集裡有 `"REBALANCE"`（`:1699`）。
- 所以顯示層修正是在守 AC1「任何 REBALANCE 列」，涵蓋未來或其他目錄可能出現的使用端。真正要先修的是後端寫入，以及 `/rebalance` 的回應。

#### 4.1 顯示層（兩個後端方案都適用，不需要 tech-architect）
- 在 `DirectiveLedger.tsx` 的 `DirectiveRow` 依 `directive.rule_id === "REBALANCE"` 分流：
  - 狀態行沿用同一個 `<p className="mt-1 … text-xs text-neutral-400">`，滿足 AC3；
  - 內容改成核可後的揭露句，加上 `data_reason`（有值時）；
  - **不呼叫** `dataStatusLabel`。
- 舊列一樣有效：`rule_id` 從一開始就寫入 DB（`store.py:824` 的 INSERT），不需要比對 `source`。
- `dataStatusLabel.ts` 不改。它是 RC-1655' 的唯一映射，有測試釘住。
- 揭露句常數的位置有兩種做法：
  - (a) 放在前端 `app/lib` 的新常數，用測試逐字釘住；
  - (b) 放在後端 `wording.py`，前端用讀原始碼比對的測試釘住（前例：`DirectiveLedgerStatusLabel.test.ts:92-101`）。
  - 舊列在後端沒有任何資料可以帶出揭露句，所以畫面上的文字一定來自前端常數，兩種做法都可行，交 frontend-engineer 決定。
- 要請 frontend-engineer 確認 `DataMetaStatusBadge`（在 `app/components`，我沒有讀）：
  - 方案 A 下，新列可能是 backup 或 `cached_stale`，徽章可能畫出供應商層級的字樣；
  - 我建議 REBALANCE 列不沿用這個徽章，`data_reason` 改用和現行 reason span 同樣式的純文字顯示。

#### 4.2 後端方案比較

| | 方案 A：沿用 4 值、取最差、`data_reason` 列出 symbol（推薦） | 方案 A0：只改 `data_reason`，`data_status` 維持 `"fresh"` | 方案 B：新增 DataStatus 值，或新增列種類欄位／輸入明細表 |
|---|---|---|---|
| 內容 | `data_status` 取各持倉中最差的狀態，順序是 fresh < backup < cached_stale（只有這三種會被加總，其他狀態整次拒算）。`data_reason` 由 `wording.py` 的新函式組句，逐檔列出非 fresh 或帶 reason 的 symbol、它的狀態標籤、原 reason 逐字。`source` 維持 `playbook_rebalance` | 風控提到可以免 tech-architect 的那條路 | 例如新增 `"derived"` 狀態值，或 `row_kind` 欄位、per-input 子表 |
| 新增 DataStatus 值 | 否 | 否 | 是（或新增欄位） |
| 改 schema 或 API 欄位 | 否 | 否 | 是（`_MIGRATIONS`、`Directive`、API、`types.ts`） |
| 改變欄位語意 | **是**：紀錄列的 `data_status` 從常數變成彙總值 | 否 | 是 |
| 需要 tech-architect 嗎 | **需要，範圍很窄**：(1) 最差狀態的排序；(2) ADR-0040 Decision 15「改寫 `data_status`」是否涵蓋推導列。我讀 Decision 15 指的是改寫 snapshot 自己的狀態，但這要由 tech-architect 判斷 | 不需要 | 需要新 ADR 加 CEO 核可。牴觸 ADR-0005 :324（已否決第五個 DataStatus）、ADR-0040 Decision 15 和 QB-6（「DataStatus 仍然只有 4 個值」、「Directive 或 store 指令表新增欄位」）。新增狀態值還會動到 `app/data`（Decision 15 禁止） |
| 能不能具體列出 symbol | 能（文字形式） | 能 | 能（結構化） |
| 和 ADR-0040「照實記」的關係 | 一致：新列照實記錄輸入，舊列不回寫，由顯示層涵蓋。取最差符合 ADR-0005 I-3「揭露只能往悲觀方向」 | — | 舊列的新欄位會是 NULL，前端最後還是要回到 `rule_id` 判斷 |
| 問題 | — | **不滿足** RC-1811 後端第 1 點「不得再寫死 fresh」，API JSON 還是 `"fresh"`。不推薦 | 季末前做不完 |

**推薦方案 A。** 方案 B 只在之後需要結構化、可查詢的輸入明細時，才當第二階段。

#### 4.3 RC-1812 修正（AC6）
- **R1（推薦）**：`data_date` 取被加總 snapshot 中最早的 `data_date`；各檔日期不一致時，在 `data_reason` 列出各檔日期。
  - 這是讓欄位回到它文件上寫的語意（`models.py:341`：`data_date` 就是依據資料日），也保留 CEO 裁決七「每一列都有依據資料日」。
  - 取最早而不是最晚：`evaluate_today` 的頁面 T 用最晚（`service.py:121`），但對一個彙總宣稱來說，最早的日期才不會替任何一檔多報。這一點和方案 A 一起請 tech-architect 確認。
  - 沒有副作用：REBALANCE 不參與 K1、K2；`store.py:1898` 只有 P3 會讀 `data_date`。
  - 限制：舊列還是 `as_of`，所以前端的泛稱揭露句要一併涵蓋日期的但書。
- **R2**：`data_date` 維持 `as_of`，只改 `directive_line` 對 REBALANCE 那一段的標籤。
  - 好處：`line` 是讀取時才組的，所以舊列也會跟著改。
  - 問題：這一列會不再有「依據資料日」，牴觸 CEO 裁決七（`wording.py:1575-1576`），而且欄位語意仍然不一致，需要送 CEO。不推薦。

#### 4.4 要請 creative 提案的字面位置（我不定字面）
1. 帳冊 REBALANCE 列常駐狀態行的替代揭露句（泛稱版）。要適用所有 REBALANCE 列，包含舊列；採 R1 的話，也要涵蓋舊列的日期但書。這句由前端常數承載。
2. 狀態行是否保留「・來源 playbook_rebalance」。
3. 方案 A 的 `data_reason` 句型，放在 `wording.py`：逐檔列 symbol、狀態標籤、原 reason，採 R1 時再加 bar 日期。拼接說明 `MIXED_SOURCES_REASON` 很長，多檔重複出現時怎麼排版，要一起決定。
4. 全部 fresh、而且都沒有 reason 時，`data_reason` 留 None，還是寫一句正面陳述。
5. 只有採 R2 時才需要：`line` 裡日期那一段的標籤。

能不能具體列出 symbol：
- 方案 A、A0、B 都可以。
- 舊列只能用泛稱，因為 DB 裡沒有輸入資料。
- 所以「泛稱版」就是第 1 點；「具體版」是第 1 點加上第 3 點，只會出現在新列上。

#### 4.5 改動檔案與測試估計（方案 A ＋ R1 ＋ 顯示層）

**後端改動**
- `apps/stock-desk/backend/app/playbook/service.py`：`rebalance` 收集各檔 (status, reason, data_date)，算出最差狀態和最早日期，組出 `data_reason`。
- `apps/stock-desk/backend/app/playbook/wording.py`：`data_reason` 句型常數和組句函式（字面核可後才寫）。

**後端測試（AC4）**
- 新增 `tests/test_playbook_rebalance_data_status.py`，涵蓋下列情境：
  - 全部 fresh；
  - 一檔 backup；
  - 一檔 `cached_stale` 且 ttl True；
  - fresh 加 `MIXED_SOURCES_REASON`；
  - backup 和快取混合時取最差；
  - 各檔最後 bar 日期不同時，`data_date` 取最早並列出各檔日期；
  - directive_log 裡的 `data_status`、`data_reason`、`data_date` 和回應一致。
- 現有的 `FakePriceService`（`tests/api_helpers.py:85`）的 status 和 reason 是整個 service 共用一個，不能逐檔設定，所以要在測試裡加一個能逐檔設定的小 fake。
- `tests/test_api_playbook.py:416` 追加 JSON 斷言。
- `tests/test_playbook_wording.py` 加逐字釘住的測試。

**前端改動**
- `apps/stock-desk/frontend/app/playbook/DirectiveLedger.tsx`：依 `rule_id` 分流。
- `app/lib` 新增揭露句常數檔（若採 4.1 的 (a)）。

**前端測試**
- 新增 `app/playbook/__tests__/DirectiveLedgerRebalance.test.ts`，涵蓋：
  - 舊列形態（`fresh`、`null`、`playbook_rebalance`）：狀態段落不含「主要源」，含核可的揭露句；
  - 新列形態（backup 加 reason）：不含供應商層級標籤，含 reason；
  - AC3：class 包含 `text-xs text-neutral-400`，`limit_note` 照常顯示。
- `types.ts`、`dataStatusLabel.ts`、`store.py` 都不改。

**總量**：後端 2 個原始碼檔、約 2–3 個測試檔；前端 1–2 個原始碼檔、1 個測試檔。AC7 的絆線是文件事項，不屬於程式改動。

### 5. 其他位置有沒有用同類標籤
- `RebalanceResult`（`models.py:511-534`）沒有任何狀態欄位。`message`（`REBALANCE_RESULT`）和 `warnings`（`REBALANCE_OVERSHOOT_WARNING`、`REBALANCE_BLOCKED`，`wording.py:1119-1134`）都不含「主要源」或任何狀態標籤。
- 唯一的外露是 `directives[].directive.data_status="fresh"`，以及 `line` 裡的依據資料日。
- 後端 `wording.data_status_label`（`wording.py:258-269`，fresh 對應「主要源」）不在 rebalance 路徑上。
- 前端 `app/playbook`、`app/lib` 裡，`dataStatusLabel` 只被 `DirectiveLedger.tsx` 引用，而且沒有任何元件顯示 rebalance 結果。其他前端目錄不在授權範圍，沒有搜尋，所以 RC-1801 絆線 a 只查證了這兩個目錄。

## 驗證
- **用到的工具**：Read、Grep、Glob，以及 Bash 的 `git log`。全程沒有改檔、沒有 commit，沒有讀 `.env*` 或 DB，也沒有任何動作被拒。
- **範圍偏離（主動揭露）**：有一次 Grep 的路徑設成 `apps/stock-desk/backend/app`，比授權範圍大，結果帶出 `app/api/playbook.py` 的 3 行（:84、:392、:458、:468 的類別和呼叫）。我沒有再讀那個檔案。「API 用 `directive_line` 組 `line`」這個結論只靠這幾行 Grep 結果。
- **讀過的檔案**：
  - 兩份審查紀錄全文；
  - `service.py`：100-210、1440-1550、1790-1960、2140-2310；
  - `engine.py`：240-475、620-680、740-830、1150-1350；
  - `wording.py`：相關常數和 `directive_line`；
  - `store.py`：660-700、1520-1600、1695-1715、1885-1902；
  - `models.py`：335-370、511-534；
  - `market.py` 全檔；
  - `DirectiveLedger.tsx`、`dataStatusLabel.ts`、兩個前端 ledger 測試，以及 `playbookView.ts` 175-193；
  - `tests/test_playbook_rebalance.py` 全檔、`test_api_playbook.py` 405-454；
  - ADR-0040 的 120-344 行。
- **git 查證**：`git log -S UNKEYED_RULE_IDS` 的最早一筆是 `f79b4ad0`。在 frontend 的 `app/playbook`、`app/lib` 跑 `git log -S rebalance`，沒有結果。
- **沒有跑測試**（唯讀任務）。
- **沒有驗證到的事項**：
  - `app/api/playbook.py` 的實際映射，以及有沒有 directive_log 的讀取端點；
  - `DataMetaStatusBadge` 對非 fresh 狀態畫出什麼；
  - demo 指數序列的 status 值；
  - 前端其他目錄有沒有 rebalance 使用端；
  - REBALANCE 列的實機畫面（RC-1815，已列入驗收）。

## 下一步
1. **risk-compliance-officer**：
   - 依第 2 節判斷 RC-1813：照字面不升級，但「M1 防守開關由非 fresh 指數觸發，影響 S1、P2 賣單列」是否視為同類，請裁示。
   - 知悉 4.0：帳冊目前不顯示 REBALANCE 列，AC5「修正前」的紀錄對象應改成 `/rebalance` 回應和 directive_log。
2. **tech-architect**：評估方案 A 和 R1。問題範圍很窄：
   - 取最差的排序；
   - ADR-0040 Decision 15「改寫 data_status」是否涵蓋推導列；
   - `data_date` 取最早還是最晚；
   - 評估結果是以 ADR-0040 補充的形式記錄，還是寫成短 ADR。
3. **creative-lead**：依 4.4 提出泛稱版（第 1、2 點）和具體版（第 3、4 點）的字面，送風控逐字審。
4. **CEO**：最近的季末是 2026-12-31（週四）。tech-architect 評估、字面審查、實作、qa-reviewer、qa-e2e 加起來，大約只剩 2.5 週。如果 tech-architect 趕不上，請決定過渡做法，並送風控審。注意：方案 A0 不符合 RC-1811 後端第 1 點。
5. **frontend-engineer**：確認 `DataMetaStatusBadge` 的行為，並在授權下搜尋其他前端目錄有沒有 rebalance 或 `dataStatusLabel` 的使用端（RC-1801 絆線 a）。
6. **dev-lead**：拿到 tech-architect 和字面核可後，依 4.5 實作，交 qa-reviewer。

相關檔案：
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/service.py
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/engine.py
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/wording.py
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/store.py
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/models.py
- /home/user/AICompany/apps/stock-desk/backend/app/services/market.py
- /home/user/AICompany/apps/stock-desk/backend/tests/test_playbook_rebalance.py
- /home/user/AICompany/apps/stock-desk/backend/tests/test_api_playbook.py
- /home/user/AICompany/apps/stock-desk/backend/tests/api_helpers.py
- /home/user/AICompany/apps/stock-desk/frontend/app/playbook/DirectiveLedger.tsx
- /home/user/AICompany/apps/stock-desk/frontend/app/playbook/__tests__/DirectiveLedgerStatusLabel.test.ts
- /home/user/AICompany/apps/stock-desk/frontend/app/lib/dataStatusLabel.ts
- /home/user/AICompany/apps/stock-desk/frontend/app/lib/__tests__/directiveLedger.test.ts
- /home/user/AICompany/docs/adr/0040-stock-desk-排程台以交易日判定為最新的快取日線視為可用.md
