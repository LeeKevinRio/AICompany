# ADR-0049：stock-desk 排程台鐵律①現金底線預留在途買單（RC-1907 修正；補充 ADR-0035、ADR-0041、ADR-0042，不取代；依 ADR-0034 J-6 承載 engine 改動）

- 狀態：proposed
- 日期：2026-12-15
- 決策者：
  - quant-researcher：算式與規則本意（[Q]）；
  - tech-architect：草案；
  - CEO：待核可，包含本檔「送 CEO 決定」一節的 Q-1～Q-6；
  - risk-compliance-officer：依 RC-1915 程序審查，有否決權；第一輪 VETO（[風控-1980]），本版是修正版，待複核；
  - qa-reviewer：實作審查。
- 依據：
  - CEO 2026-12-15 書面裁定（[企劃]「鐵律① 現金三成的計算」）：「現金三成不可破」應先預留已發出、尚未成交入帳的買單；修正方式連同修正一起送 CEO 核可。
  - 過渡操作依 CEO 同日裁定，採 RC-1941 選項 1。
- 來源簡稱（除另註明外，都在 `work/reviews/` 下）：
  - [Q]：`2026-12-15-RC1907預留算式設計-quant-researcher.md`（第 1～10 項）
  - [DL]：`2026-12-11-RC1907現金底線重現-dev-lead.md`
  - [風控-1910]：`2026-12-14-ADR0048補充第二版確認與RC1907定級-RC1910至RC1918-風控.md`（RC-1913～RC-1915）
  - [風控-1920]：`2026-12-14-RC1916第二題改寫-RC1920至RC1924-風控.md`（RC-1924）
  - [風控-1940]：`2026-12-14-RC1921字樣更正-RC1940至RC1944-風控.md`（RC-1942、RC-1944）
  - [風控-1980]：`2026-12-15-ADR0049審查與CEO問句-RC1980至RC1991-風控.md`（RC-1980～RC-1991）
  - [企劃]：`work/stock-desk-快市排程-企劃.md` 檔尾「CEO 補充裁決（2026-12-14、2026-12-15）」
  - [追蹤]：`work/dispatch/2026-10-17-後續追蹤清單.md`
- 適用範圍：只有 product/stock-desk。程式路徑相對於 `apps/stock-desk/backend/`。
- 行號：都是 2026-12-15 主 checkout 的快照，以內容定位。
- 標註約定：
  - 本檔的程式事實都是 TA 讀碼判定，沒有執行。
  - 數值例是 [Q] 手算、TA 手算複核，都沒有經測試重現。
- 字面規則：
  - 本檔不寫任何面向使用者的實際文字，只寫識別名。
  - 逐字由 creative-lead 起草、風控定稿，只放在 `wording.py`，store 不 import wording（N172-C7）。
  - 這些字面都屬於 CLAUDE.md 最高原則 5 的風險閘門範圍。

## Context（背景）

1. **RC-1907（風控列入否決紀錄，[風控-1910] RC-1913、RC-1914）**
   - `_apply_cash_floor`（engine.py:1035-1098）的預算是 `cash − f × (cash + open 批次市值)`，只取 `portfolio.cash`，沒有扣除已發出、尚未結算的買單。
   - 帳上的 cash 只在結算動帳時才扣（store.py:1886 `_add_cash`）。
   - 結果：兩次評估可以各自用同一筆現金開買單，最後兩筆都成交。
   - [DL] 實跑重現（6 passed），以 100 成交時：
     - 起始 cash 100,000 → 結算後 −33,200（−33.20%）；
     - 起始 cash 150,000 → 16,800（11.20%）；
     - 對照組（單次評估就看到兩個標的）剛好 30.00%。
   - 最常見的路徑：同一個排程日重新整理 `/today`。
2. **附帶缺口（[風控-1910] RC-1913，讀碼推論）**
   - ±2% 滑價帶：預算以參考價計，成交以開盤價計，最多高 2%。
   - 總資產漏算：open 批次當天沒有 snapshot 時不計入總資產（engine.py:1054-1056），底線因此被低估。
   - 同一批會被重發（[DL] 測試 3）。被 G1 拒絕的列會永久留在 `settled=0`。系統不知道使用者有沒有下單（R10），實際帳戶的重複買進沒有上限。
3. **讀碼事實（TA）**
   - `commit_evaluation`（store.py:1541-1595）在單一 `BEGIN IMMEDIATE` 內依序執行：K1／K2 去重（`_new_decisions`）→ 套用綁定的 effects → INSERT → schedule → 讀回 logged → marks。
   - engine 在鎖外執行。`evaluate_today` 以兩個連線分別讀批次與現金（service.py:2299-2300），這正是 ADR-0041 R-4′ 描述的情況。
   - claim 和動帳目前分屬兩個交易：
     - claim：`claim_directive`，store.py:1751-1758，service.py:1732；
     - 動帳：`settle` → `_settle_batch_line`，store.py:1862-1922，service.py:1756。
   - ADR-0042（accepted，CEO #111）已決定把兩者併入 `claim_and_settle`（N-198），但程式內沒有 `claim_and_settle`。依 [追蹤] :492、:496，N-198 和它的前置單 N-177b 在 CEO #144（2026-11-14）的排程台凍結名單內，11-15 時仍維持凍結；之後是否解凍，本草案沒有查到紀錄（見待決）。
   - `settle_directive`（engine.py:1383-1386）：
     - `limit_low ≤ 開盤 ≤ limit_high` 才成交，所以成交價 ≤ `limit_high`；
     - 但 `limit_low` 或 `limit_high` 任一為 NULL 時，一律判成交，沒有價格上界。
   - 買進列的價格帶由 `_make_directive` 依 `slippage_band_pct`（models.py:128，預設 2）產生（engine.py:97-117）。`slippage_band_pct` 是使用者可確認的參數。
   - `_apply_cash_floor` 遇到 `reference_price is None` 的買進列，直接放行、不受底線限制（engine.py:1064）。
   - `DirectiveStatus = Literal["pending", "executed", "missed"]`（models.py:47）；`BatchStatus = Literal["planned", "open", "closed", "skipped"]`（models.py:44）。
   - 「寫鎖內呼叫純函式決策」已有先例：`commit_emergency_exit(plan)`（store.py:1597-1655，ADR-0033 C-3）。
   - 規則參數 f 的寫入路徑（RC-1984 讀碼）：
     - `evaluate_today` 先經 `rule_set_authorship` 閘門（service.py:2346-2348）；未歸屬時走 `_unauthored_evaluation`，不呼叫 `commit_evaluation`。已歸屬時以 `active_params(data_date)` 取參數（service.py:2370），engine 把 `params.version` 記為 `rules_version`（engine.py:1366）。
     - `active_params` 取 `effective_date <= on_date` 中最新的一列（store.py:1298-1315）。所以某一天生效的 f，只會因為新寫入一列 `effective_date` 不晚於該日的參數而改變。
     - `app/` 內寫 `playbook_rule_params` 的只有兩處，都是 `INSERT OR REPLACE`：
       - `confirm_rule_set`（store.py:1379）：唯一呼叫者 `confirm_rules` 只在未歸屬時呼叫，只改 `version` 與 `effective_date`，門檻照抄（service.py:2215-2224）；
       - `submit_rule_change`（store.py:1411）：唯一呼叫者 `request_rule_change` 把生效日訂為 `submitted_at` 的下一個交易日（service.py:2633），而 `request_rule_change` 在 `app/` 內沒有呼叫者。
     - 推論：依現行程式，規則確認之後，評估讀到的 f 在 commit 前不會被改動。但這個推論依賴兩個沒有被結構保證的前提：「沒有其他寫入路徑」，以及「`submitted_at` 不早於評估的依據資料日」；`scripts/` 與 tests 未查；`INSERT OR REPLACE` 也可能讓同一 version 換成不同內容。所以本 ADR 不以這個推論為依據，改在鎖內比對（D4）。
4. **限制**
   - **ADR-0041 R-4′** 的自失效條款：「若 budget 公式改變……本判定失效，須改用單一讀交易並回風控審」。本 ADR 改的正是 budget 公式，所以 R-4′ 失效。
   - **ADR-0034 補充四 J-5、J-6**（隨 ADR-0043 生效）：
     - 改動 R 系列股數計算，或在 engine 之外以後處理改變股數，都要有自己的 ADR，並經風控審查、CEO 核可；
     - I-4：engine 不得有任何 I/O。
   - **ADR-0035 補充六、ADR-0042「限制」中仍然有效的不變式**：
     - 不新增 `DirectiveStatus`；
     - 不做批次層級 claim；
     - G1 的 SQL（`BATCH_LEFT_PLANNED_SQL`）零 diff；
     - 帳冊只在 claim 成功之後才動。
   - **其他既有規定**：
     - N172-C2：持鎖期間零 I/O；
     - N172-C11：評估不得 DELETE 或 UPDATE 既有指令列；
     - ADR-0039 E-3／QB-10：「批次是否 planned」的 SQL 只在 `BATCH_LEFT_PLANNED_SQL`；
     - ADR-0041「被約束」：新的股數或 cash 寫入，只能放在 settle 的私有 helper 內。
   - **ADR-0035 Decision 8**：K3 不得早於在途單有終點（N-176）落地。ADR-0036 只是保留的號碼，沒有內容。
   - **風控 RC-1914**：RC-1907 關閉前，買進預算、現金底線、在途買單處理（含 K3）、G1 的改動，只有「RC-1907 的修正本身，並依 RC-1915 程序」可以放行。凡是宣稱或暗示三成底線一定守得住的字面，一律不放行。
   - **風控 RC-1915 的 required 1～9**：預留價格不得比參考價 × 1.02 寬鬆、並發、不會結算的單、實際帳戶層、附帶問題、舊單計入、現金為負時的頁面、回歸測試、期限。
   - **R10**：系統無從得知使用者是否已在券商下單。

## Options（選項比較）

### 一、鎖內計算的形式

| 方案 | 內容 | 優點 | 缺點 | 風險 | 判定 |
|---|---|---|---|---|---|
| E-α（[Q] C4-1） | engine 在鎖外套用含預留的底線；鎖內以同一純函式重算；最終股數取 min(鎖外, 鎖內) | diff 小；只會縮、不會放大 | 鎖外那一輪會讓被 K1／K2 去重的列也扣到預算（[DL]「2330 的 34 股」機制反過來）。去重列排序在新標的之前時，新列被少給，min 把這個錯誤帶進結果，違反 C4-2 | 低（方向保守，但結果不等於任何循序結果） | 否決 |
| **E-β** | engine 照常在鎖外套用含預留的底線，作為預覽，讓 `evaluate()` 單獨呼叫時也守底線；另外交出縮批前的買進列 `buy_candidates`（不回傳 API、不落檔）。鎖內以 `buy_candidates` 取代對應的買進列，先做 K1／K2 去重，再以同一純函式分配預算；最終股數以鎖內結果為準 | 精確滿足 C4-1、C4-2、C4-4；每次 commit 的結果，就等於依取得寫鎖先後的那個循序結果 | PlaybookEvaluation 多一個不序列化的欄位；鎖內多一次 CPU 計算 | 低 | **採用** |
| E-γ | engine 不再套底線，只在鎖內套 | 權威來源只有一個 | `evaluate()` 單獨呼叫時不守鐵律①；既有 engine 測試（T6）大量改寫 | 中 | 否決 |

### 二、claim 與動帳之間的時間窗（[Q] C4-3）

| 方案 | 內容 | 判定 |
|---|---|---|
| 甲：claim 與動帳併入同一交易 | 已是 ADR-0042（accepted）的決策，N-198 在 CEO #144 凍結中，前置單 N-177b 也在凍結中，N-199 狀態未查到（見待決）。本 ADR 不重新決定 | 不在本 ADR 範圍；要不要列為前提，見 Q-5 |
| 乙：P 納入「已 claim、未動帳」的述詞 (b) | 兩交易之間，列已是 `settled=1/executed`，但批次尚未 open → (b) 命中，列仍在預留中；動帳 commit 之後批次 open、現金扣款 → 預留釋放，扣款已反映在 C。依讀碼推論，動帳成功時每個時點都一致；動帳失敗、同一批改由另一列成交時的例外，見 Consequences「實際帳戶層的保證有前提」 | **採用，永久保留**。不依賴 N-198，也涵蓋 N-198 部署前已存在的殘留列 |

### 三、作廢預留的資料表示（Q-3 核可後才實作）

| 方案 | 優點 | 缺點 | 判定 |
|---|---|---|---|
| V-1：`settled=1, status='void'`（[Q] 原案） | 不必新增資料表 | 新增 `DirectiveStatus`，違反 ADR-0035 補充六與 ADR-0042「限制」；以 UPDATE 改既有指令列，違反 N172-C11；前端 union 與 label 都要改 | **否決** |
| **V-2：只增不改的表 `playbook_directive_voids`，加上 P 與 claim 的排除條件** | 不改指令列；稽核軌跡完整；比照 ADR-0035 的 `playbook_adjustments` | 要改 claim 的 SQL 文字（不含 G1 子句） | **採用（若 Q-3 核可）** |
| V-3：依時間自動到期 | 不需要人工 | 系統不知道實際帳戶，自動到期就是推定釋放，違反 RC-1915 第 3 點 | 否決 |

### 四、K3 的鍵值（Q-4 核可後才實作）

| 方案 | 內容 | 判定 |
|---|---|---|
| 標的層 K3（ADR-0035 D8 原定） | 同一標的有在途 R1 買單，R 系列就不再開單 | **否決**：被 G1 拒絕的 C 類列永遠不會結算，會永久擋住同一檔之後的所有批次 |
| **K3′：(symbol, batch_no)，對照整個 P（A～D 類）** | 同一批前一張買單在預留中，就不再開這一批 | **採用（若 Q-4 核可，且以 Q-3 核可為前提）** |
| 不採 K3，只在列上標示 | 照 RC-1915 第 4 點，列上標示 | Q-4 不核可時的做法 |

## Decision（決策）

**D1　預留集合 P**
- 候選列：`action='buy' AND (settled=0 OR status='executed')`。Q-3 核可後，再排除 `playbook_directive_voids` 裡的列。
- 分類在 Python 端，依同一次讀取到的批次狀態欄位決定，不新增任何比較批次狀態的 SQL（QB-10）：
  - **D 類（已 claim、未動帳）**：`settled=1`、executed，而且批次狀態不是 `open` 也不是 `closed`（包括 `planned`、`skipped`、批次列不存在）。
    - 這是 TA 自加的放寬：[Q] 原本只看 `planned`；放寬到 `skipped` 與批次列不存在，屬悲觀方向。
    - 依據：成功動帳的 buy，一定會把批次改為 open（store.py:1868-1886）。
  - **C 類（G1 拒絕）**：`settled=0`，而且批次狀態是 `open`、`closed` 或 `skipped`。
  - **A 類（未到期）**：`settled=0`，預定執行日晚於今天，而且不屬於 C 類。
  - **B 類（到期但缺開盤價）**：其餘 `settled=0` 的列。
  - 不納入：`settled=1` 的 missed；`settled=1`、executed 而且批次是 open 或 closed 的列（已入帳，已反映在 C）。
- 在途賣單不抵減預留，也不計入現金。
- 述詞不帶任何建立時間、id 水位、`rules_version`、rule_id 或執行日範圍的條件：上線之前已存在的列，在上線後第一次評估就一律計入（RC-1915 第 6 點）。

**D2　最壞價格 u**
- `u(x)` 依下列順序判定：
  - `x.limit_low` 或 `x.limit_high` 任一端是 NULL：u 沒有上界（回傳 None）。依據：`settle_directive` 只要任一端是 NULL 就一律判成交（engine.py:1383-1384），成交價不受任何上限約束。
  - 兩端都有值、`x.reference_price` 也有值：`u(x) = max(x.limit_high, x.reference_price × 1.02)`。
  - 兩端都有值、`x.reference_price` 是 NULL：`u(x) = x.limit_high`。這是有效的上界，因為兩端都有值時，成交價 ≤ `limit_high`（engine.py:1385-1386）。
- 1.02 是模組常數 `RESERVE_PRICE_FLOOR_RATIO = Decimal("1.02")`，**不是** `RuleParams` 欄位：使用者調低 `slippage_band_pct`，也不會讓 u 變寬鬆（RC-1915 第 1 點）。
- 任何更寬鬆的價格，都需要 CEO 書面同意。
- P 中任何一列的 `limit_low` 或 `limit_high` 任一端是 NULL，u 就沒有上界：當次 B = 0，並以原因句揭露（見「先後、分階段與期限」階段一的字面）。
  - 這是 TA 自加：[Q] 原本只在兩者都是 NULL 時才這樣處理；草案第一版只處理 `limit_high` 是 NULL，[風控-1980] RC-1982 指出只有 `limit_low` 是 NULL 的列同樣沒有上界，改為任一端。
  - 依據：`settle_directive` 只要任一端是 NULL 就一律判成交（engine.py:1383-1384）。

**D3　預算式（[Q] 第 1 項）**
- `C` 是帳冊現金。
- `H = Σ open 批次 remaining_shares × 計值價`，計值價依 Q-2。
- `T = C + H`；`R = Σ_P shares × u`；`B0 = C − f × T − R`。
- 新買單依代號順序處理：`x_i = min(planned_i, floor(B / u_i))`；B > 0 才可以買；之後 `B −= x_i × u_i`。新單的 u_i 依 Q-1。
- 以下五種情況，B = 0：T ≤ 0、C < 0、P 中有 u 沒有上界的列（D2，任一端是 NULL）、Q-2 判定無法計值、鎖內規則版本與評估不一致（D4，RC-1984）。每一種都在 `cash_floor` 上有可區分的原因列舉值，對應階段一的原因句。
- 新買單如果算不出 u_i（例如參考價缺值），給 0 股，不再像 engine.py:1064 那樣放行。這是 TA 自加。參考價缺值時，回應附揭露句 `BUY_REFERENCE_PRICE_MISSING_NOTE`（RC-1987）；其他算不出 u_i 的情況同樣給 0 股，原因句由 creative 一併起草。
- f = `evaluation.params.cash_floor_ratio`，與 engine 同一個值；鎖內依 D4 步驟 4 比對，確認 commit 當下生效的參數列仍是評估時的版本與 f（RC-1984）。

**D4　鎖內權威計算（E-β；C4-1、C4-2、C4-4、C4-5）**
- store 新增 `_read_cash_floor_inputs(conn, as_of)`。它是 C、P（已分類）、open 批次的**唯一**讀取 helper。
  - 鎖外：由 `read_cash_floor_inputs(as_of)` 呼叫，一個連線、一個 DEFERRED `BEGIN`，比照 `read_rebalance_inputs`，滿足 R-4′ 失效後要求的「單一讀交易」。
  - 鎖內：由 `commit_evaluation` 在同一個 `BEGIN IMMEDIATE` 內呼叫。
- engine 新增純函式 `allocate_cash_floor(...)`，engine 內唯一的底線分配實作：
  - `_apply_cash_floor` 改為呼叫它，作為預覽；
  - 鎖內也呼叫同一個函式。
- `commit_evaluation(evaluation, *, marks, plan)` 在鎖內的順序：
  1. `BEGIN IMMEDIATE`；
  2. K1／K2 去重，輸入是「evaluation.directives 去掉 R1 買進列，加上 `buy_candidates`」；
  3. `_read_cash_floor_inputs`；同一連線上以 `_params_in_force(conn, evaluation.data_date)` 讀 commit 當下對依據資料日生效的參數列（RC-1984）；
  4. 規則版本比對：鎖內讀到的 `version` 與 `evaluation.rules_version` 不同，或 `cash_floor_ratio` 與 `evaluation.params.cash_floor_ratio` 不同，本次 B = 0：R1 買進列一律不寫入，原因記為「規則版本不一致」，其他列照常處理；不在鎖內改用新的 f 重算，也不重試；
  5. K3′（若 Q-4 核可）：步驟 2 留下的 R1 買進候選列，(symbol, batch_no) 與 P 中任何一列相同者，標記為不寫入；
  6. `plan(inputs, buys)`：純函式，由 service 傳入，不得有 I/O、不得呼叫 store，比照 `commit_emergency_exit`。`buys` 只含通過步驟 2、4、5 的 R1 買進候選列：被 K1／K2 去重、被 K3′ 擋下的列都不進入預算分配，不扣預算（RC-1983）；
  7. 只對實際要 INSERT 的列套用綁定的 effects；
  8. INSERT、schedule、讀回 logged、marks；
  9. `COMMIT`。
- `_params_in_force(conn, on_date)` 是 store 的私有 helper，`active_params` 改為呼叫它；兩者共用同一段 SQL 文字與同一個系統預設 fallback，不另寫一份（C49-1）。
- 被 K3′ 擋下的列，回應只附 `SAME_BATCH_HELD_NOTE`，不得出現縮批句或「現金不足」類原因（RC-1983）。
- 0 股的買單不 INSERT。這和現行 engine 縮成 0 股時的行為相同：之後的評估仍可重新決策。
- 被 K1／K2 去重的列不扣預算（C4-2），因為它已經在 R 裡面；被 K3′ 擋下的列也不扣預算，因為它不寫入，P 中同一批的那一列已經在 R 裡面（RC-1983）。
- 回應中的 SHRINK／SHRINK_TO_ZERO 句、`rule_summary`、`rules_fully_evaluated`、`same_day_warnings` 都以鎖內結果為準；engine 預覽產生的買進縮批句不得出現在回應中（C4-4）。
- 外部寫入與循序等價（C4-5）：
  - `set_capital`、`set_cash`，以及 `confirm_rules` 寫入的現金，由 SQLite 寫鎖排序在 commit 之前或之後；C 在鎖內讀取，所以 commit 的結果等於某一個循序結果，不另外處理。
  - 規則參數 f 依步驟 4 比對：評估與 commit 之間 f 或規則版本被改動時，不寫入買進列，也不改用新 f 重算。原因：R 系列的其他判斷是用評估時的參數算的，混用不等於任何循序結果；新 f 如果比舊 f 低，方向也不保守。依現行程式這條分支預期不會發生（Context 第 3 點「規則參數 f 的寫入路徑」），但不以此為依據（RC-1984）。
  - 這裡講的是 commit 當下的循序等價；commit 之後外部寫入現金造成的落差，不在保證範圍內，見 Consequences「保證的範圍有限」。
- `EvaluationCommit` 以加法欄位新增 `cash_floor`：鎖內讀到的 C、R、H、T、B0、`ratio_after_reserve`（T ≤ 0 時為 None）、`buys_paused`、B = 0 的原因集合（可同時成立；列舉值至少區分 B0 ≤ 0、C < 0、T ≤ 0、在途單沒有成交價上界、持股無法計值、規則版本不一致）、計值揭露旗標、鎖內比對用的規則版本，以及已分類的 P 列（含各列 u；沒有上界時為 None）。

**D5　claim 時間窗**
- 述詞 (b)，也就是 D1 的 D 類，永久保留。
- 本 ADR 不依賴 N-198。ADR-0042 原文不改，維持 accepted；實作時程依 CEO #144 與 Q-5。

**D6　同批重發**
- 每一張各自預留，不依 (symbol, batch_no) 去重（[Q] 第 3 項）。
- 不論 Q-4 結果如何，只要有 R1 買進列和 P 中另一列的 (symbol, batch_no) 相同，該列就**必須**在列上標示（識別名 `SAME_BATCH_PENDING_NOTE`）。適用範圍包括 logged 列與 D8 區塊中的列。
- 標示的方向依 RC-1915 第 4 點。

**D7　每日頁面的現金狀態行（RC-1915 第 7 點；[Q] 第 7 項）**
- 已確認規則集的路徑，一律顯示一行狀態，固定可見、不可收合。
- 內容：
  - 帳上現金（含負號）；
  - 在途預留 R；
  - 預留後現金 C − R；
  - 預留後比例 (C − R) / T。T ≤ 0 時顯示「無法計算」的識別名，不得顯示成看起來正常的比例。
- C < 0 或 C − R < f × T 時：
  - 以一句 `BUYS_PAUSED_NOTE` 取代逐檔堆疊的 SHRINK_TO_ZERO 句；
  - 同一處寫明賣出建議照常（`SELLS_UNAFFECTED_NOTE`）；
  - 不得出現「底線照常把關」這類句子（RC-1914 第 2 點）。
- C < 0 本身表示過去已經跌破底線，屬於異常，由 coordinator 告知 CEO。RC-1906 的 REBALANCE 拒算不變。
- 版面規範由 art-lead 訂；字面由 creative 起草、風控逐字定稿。
- 資料只取自 `EvaluationCommit.cash_floor`。

**D8　已發出、未入帳買單區塊（RC-1924）與上報（[Q] 第 2 項）**
- 固定可見的區塊，逐列列出 P 的全部列，包括前幾天的、預定執行日未到的。
- 每列內容：代號、第幾批、預定執行日、股數、佔用金額（shares × u）、A／B／C／D 類別；同一批的前一張與後一張在列上對照。
- 區塊各列金額加總必須等於狀態行的 R。
- 帳冊徽章的三種狀態，以色彩或圖示區分，不只靠文字。
- **上報**：B、C、D 類的列，從預定執行日之後經過的**排程日**數 > 3，仍在預留中時：
  - 在區塊內以上報樣式列出佔用金額（`RESERVATION_ESCALATED_NOTE`）；
  - coordinator 告知 CEO；
  - 不釋放預留。
- **RC-1944**：`wording.settlement_no_open_price` 新增 `batch_no` 參數，原因句補上「第 N 批」；S2 的 `batch_no` 是 NULL，不顯示批次。這句是定稿句（RC-1700-S1），改句要送風控逐字審。

**D9　上線前唯讀盤點（[Q] 第 6 項）**
- dev-lead 比照 ADR-0035 D9 的方式執行：停服務、備份、對複本執行、唯讀、不 import app、不連網。
- 列出：
  - A、B、C、D 類各自的筆數與 R 合計；
  - `limit_low` 或 `limit_high` 任一端是 NULL 的買單列數，分列「只有 `limit_low` 是 NULL」「只有 `limit_high` 是 NULL」「兩端都是 NULL」；以及兩端有值但 `reference_price` 是 NULL 的列數（RC-1982）；
  - 依快取收盤估算的第一次評估 B0（標明是估算）。
- coordinator 在部署之前告知 CEO：上線之後買進可能立刻縮減或停止，這是預期中的變化。告知全文由風控定稿，內容依 [風控-1980] RC-1990；不得出現「保證」「一定」「不會低於三成」「照常把關」這類字樣（RC-1985）。

**D10　只告知、不發問的事項**（隨 Q 題一起送）
- 盤點結果；
- 適用範圍、前提與例外（見 Consequences「保證的範圍有限」「實際帳戶層的保證有前提」，含 R-6′ 殘留列的例外）；
- C < 0 時的異常通報；
- 過渡操作規則持續到 RC-1907 關閉。
- 告知文字由風控定稿，不得出現「保證」「一定」「不會低於三成」「照常把關」這類字樣（RC-1985、RC-1990）。

**D11　作廢預留（只有 Q-3 核可後才實作；核可前只由結算結果釋放）**
- 資料表示依 V-2：
  - `playbook_directive_voids`，欄位：`directive_id UNIQUE`、`voided_at`、`source`、`reason`、`basis_ref`（CEO 書面依據的位置）、`tool_version`；
  - 只能 INSERT。
- 執行方式依 Q-3。
- 前提：
  - 該列在 P 中，而且是 B、C 或 D 類；
  - 預定執行日 ≤ 今天；
  - CEO 逐筆確認是「未下單」或「券商未成交、委託已失效」；
  - 券商其實已成交的，**不得作廢**，改走帳冊更正（另案）。
- 作廢是終局狀態。claim 的 UPDATE 和 G1 原因 SELECT 都加上 `NOT EXISTS (SELECT 1 FROM playbook_directive_voids …)`；`BATCH_LEFT_PLANNED_SQL` 零 diff。作廢之後，補到日線也不結算；`pending_directives` 也排除作廢列。
- 作廢紀錄在頁面上以唯讀方式列出。
- 作廢 D 類列（已 claim、未動帳）之後，該列在 `playbook_directives` 上仍是 `settled=1`、executed。N-199 的偵測工具，以及 N-198 重新開工時由 TA 出的補充，都必須以 `playbook_directive_voids` 辨識作廢列，不得把它當成待補動帳的殘留；任何補動帳路徑都不得對作廢列動帳（RC-1991 第 1 點）。

**D12　K3′（只有 Q-4 核可後才實作，以 Q-3 核可為前提，不得早於 D11 上線）**
- 鎖內的新 R1 買單，若 (symbol, batch_no) 和 P 中任何一列相同，就不寫入，改附揭露句 `SAME_BATCH_HELD_NOTE`。判定時點在預算分配之前（D4 步驟 5），被擋下的列不扣預算（RC-1983）。
- 若 Q-4 核可，本 ADR 承載 N-172b（K3）；ADR-0036 保留號碼的其餘範圍（N-176 對賣出列、EMERGENCY 的處置）不受影響。
- 在 ADR-0035 D8 的意義上，作廢就是本 ADR 為買進列提供的「終點」。

**D13　不做的事**
- 不改 TOTAL_DEPLOY 推導（`planned_batch_shares`）、G1、REBALANCE、`_add_cash`、結算的成交判定。
- 不設依時間自動到期。
- 不在結算端加底線或非負守門。

## 送 CEO 決定的選項（供風控起草問句；風控定稿前不得原樣發問）

| 題號 | 主題 | 選項 | TA 建議與理由 |
|---|---|---|---|
| Q-1 | 新單的滑價帶（[Q] 5 甲／乙） | 甲：新單也以 u 扣預算。乙：新單以參考價扣，照實揭露「可能低於三成，幅度約 0.47 個百分點以內」 | **甲**。在 Consequences 所列前提下，單次評估也以三成為界；在途單與新單只有一條價格函式（D2），也不必設「可能小幅跌破」的揭露句。代價：底線卡住時，股數約少 2%；既有測試期望值會變（見測試節）。 |
| Q-2 | open 批次當天沒有 snapshot（[Q] 5） | 甲：以 `peak_close` 計值，沒有就用 `cost`，兩者都沒有就當次 B = 0，並揭露（`TOTAL_ASSETS_ESTIMATED_NOTE`）。乙：任一 open 批次缺 snapshot，當天就不開新買單。丙：只揭露 | **甲**。高估總資產屬於保守方向，而且不會因為資料缺漏就停很多天。限制：當天實際收盤若創新高，仍會低估，要照實揭露。snapshot 存在但資料過期時，沿用該收盤，列為已知限制。 |
| Q-3 | 作廢預留 | (a) 核可，由技術人員以離線工具代執行（比照 CEO #85 的 R-3：dry-run → CEO 確認 token → apply），頁面只顯示。(b) 核可，由 CEO 在頁面操作（新的寫入端點與字面，另送風控）。(c) 不核可：只由結算結果釋放 | **(a)**。不新增頁面寫入路徑，沿用已核可的模式。若選 (c)：C 類會隨重發累積，一直壓低預算，最壞情況是完全停止加碼；而且依 ADR-0035 D8，Q-4 不得採用。 |
| Q-4 | K3′（同一批有在途買單就不再開） | (a) 採 K3′，與 Q-3 同一批上線。(b) 不採，只在列上標示（D6） | **(a)，但以 Q-3 核可為前提**。從源頭阻止實際帳戶重複買進，與過渡規則「同批已下過不再買」一致。代價：缺日線的批次會停住，直到結算或作廢（以 D8 的上報控制）。此外，K3 原定由 ADR-0036 承載，是 coordinator 的定案，選 (a) 等於 CEO 推翻這項定案。 |
| Q-5 | 開發排程與 N-198 | (a) 本修正列為 CEO #144 排程台凍結的例外，N-198 維持凍結，不列為 RC-1907 的前提。(b) 一併解凍 N-198 和它的前置單 N-177b、N-199，作為 RC-1907 的前提 | **(a)**。述詞 (b) 讓卡在 claim 與動帳之間的列繼續佔住預留（D5）；R-6′ 的帳冊落差，以及 Consequences「實際帳戶層的保證有前提」所列的例外仍在。採 K3′ 時，D 類也會擋住之後的同批重發，上線前已存在的同批列不在此限。代價：R-6′ 的帳冊落差（帳冊少記一批）仍在，以 N-199 事後檢查。 |
| Q-6 | 期限與分階段 | (a) 全案 2027-01-22；可分兩階段（見「先後、分階段與期限」）；到期退回 CEO，不自動續延。(b) 不分階段，2027-01-22 一次上線 | **(a)**。階段一上線後，整體來看買進會比現在少或延後；個別標的在少數情況下會比現在多，原因是現行算法會把不會寫入的單也算進額度（T-21）。三成底線本身沒有放寬。階段一可以提早降低帳冊層的風險；實際帳戶層的風險在 RC-1907 關閉前，由過渡規則控制。 |

## 對實作的約束（qa-reviewer 逐條檢查，全部 BLOCKING）

- **C49-1 單一定義**：
  - P 的候選 SQL、分類函式、`_read_cash_floor_inputs` 在 store.py 各只有一份；鎖外與鎖內共用。
  - `app/` 內沒有其他地方計算預留，以 AST 或 Grep 判定。
  - `_params_in_force` 在 store.py 只有一份，`active_params` 與 D4 步驟 4 共用（RC-1984）。
- **C49-2 述詞**：
  - 依 D1。
  - 不得含 `created_at`、id 水位、`rules_version`、`rule_id` 或執行日範圍條件。
  - 不新增任何比較批次狀態的 SQL 文字。
  - `BATCH_LEFT_PLANNED_SQL` 零 diff。
- **C49-3 價格**：
  - `worst_fill_price` 在 engine 只有一份，常數 1.02 不讀 `slippage_band_pct`。
  - `limit_low` 或 `limit_high` 任一端是 NULL 時回傳 None，代表沒有上界（RC-1982）。
  - 兩端都有值、`reference_price` 是 NULL 時回傳 `limit_high`。
- **C49-4 鎖內順序**：
  - 依 D4，以 SQL trace 驗證：從 `BEGIN IMMEDIATE` 到 `COMMIT` 之間，只有本連線的語句；持鎖期間不另開連線、沒有網路。
  - `plan` 不呼叫任何 `self._store` 方法。
  - 規則版本比對與 K3′ 的判定都在 `plan` 之前；`plan` 收到的買進列，不含被 K1／K2 去重、被 K3′ 擋下的列（RC-1983）。
- **C49-5 去重列與 K3′ 擋下的列**：被 K1／K2 去重的列、被 K3′ 擋下的列都不扣預算（C4-2、RC-1983）。
- **C49-6 B = 0 的條件**：依 D3 的五種情況；每一種在 `cash_floor` 上有可區分的原因列舉值，回應附對應的原因句，不以逐檔 SHRINK_TO_ZERO 堆疊（RC-1987）。
- **C49-7 不放行**：新買單算不出 u 時給 0 股；engine.py:1064 對買進列的放行要移除。參考價缺值時，回應附 `BUY_REFERENCE_PRICE_MISSING_NOTE`（RC-1987）。
- **C49-8 回應一致**：
  - 回應的買進縮批句、`rules_fully_evaluated`、`same_day_warnings` 的輸入，只來自鎖內結果。
  - `directives` 仍等於 logged（ADR-0035 Decision 4）。
- **C49-9 engine 純度**：
  - I-4 照舊。
  - engine 不 import store。
  - `allocate_cash_floor` 是純函式。
- **C49-10 `buy_candidates`**：不出現在 API JSON，也不落檔。
- **C49-11 不新增寫入**：
  - 不新增 `DirectiveStatus`。
  - 本 ADR 的程式路徑不 UPDATE、不 DELETE 指令列；既有的 claim 除外。
  - 不新增股數或 cash 的寫入路徑；`_add_cash` 零 diff。
- **C49-12 結算段**：
  - `_settle_pending` 取開盤價的程式段，只允許 RC-1944 新增 `batch_no=` 參數這一個 hunk（ADR-0040 D14 第 3 點的實質要求不變）。
  - 只有在 Q-3 核可後，才允許 claim 與 G1 原因 SQL 加上作廢排除子句。
- **C49-13 字面**：
  - 階段一的字面（改寫後的 IRON1 規則說明句、`SHRINK_NOTE`、`SHRINK_TO_ZERO_NOTE`、B = 0 原因句、參考價缺值揭露句、規則版本不一致句），以及 D7、D8、D11、D12 與 Q-2 的識別名，都只放在 `wording.py`，逐字等於風控定稿。
  - 新字面與改寫後的字面都不得含 RC-1914 第 2 點列出的禁用句型；以測試掃描定稿字面中「照常把關」「不會低於三成」「保證」「一定」等字串。掃描範圍包括階段一（RC-1987）。
- **C49-14 一致性**：
  - 狀態行與 D8 區塊只取自 `EvaluationCommit.cash_floor`。
  - 區塊金額加總等於 R。
- **C49-15 上報計數**：以既有的排程日曆計算排程日，不得用自然日。
- **C49-16 作廢**（只在 Q-3 核可後適用）：
  - 依 D11。
  - 表只能 INSERT；同一 `directive_id` 第二次作廢要被拒絕。
  - 作廢 A 類或已入帳的列也要被拒絕。
- **C49-17 K3′**（只在 Q-4 核可後適用）：
  - 鍵值是 (symbol, batch_no)，在鎖內判定，涵蓋 P 的全部類別。
  - 合入時，D11 必須已經合入，或與 D11 同一次合入。
- **C49-18 計值**：H 的計值函式只有一份，狀態行與預算共用；內容依 Q-2。
- **C49-19 diff 範圍**：
  - 允許改動：engine.py、store.py、service.py、models.py、wording.py、`app/api/playbook.py`（加法欄位）、前端（只限階段二）、tests、`scripts/`（盤點工具；Q-3 (a) 的作廢工具）。
  - 必須零 diff：`planned_batch_shares`、G1、REBALANCE 路徑、`settle_directive`。
- **C49-20 既有測試的修改**：只限以下四類，逐條列在交件紀錄（格式見「既有測試期望值的變動」）：
  - (i) 因 u、預留 R（含 fixture 中既有的在途買單）或 Q-1 的選擇而改變的股數或金額期望值；
  - (ii) `commit_evaluation` 的 SQL trace 多了鎖內的 SELECT；
  - (iii) 回應的加法欄位；
  - (iv) 因階段一字面改寫（RC-1987）而改變的字面斷言，新值逐字等於風控定稿。
  - 其他任何修改都判 BLOCKING。
- **C49-21 買進列的唯一寫入路徑**（RC-1988 第 6 點）：
  - `app/` 內寫入 `action='buy'` 指令列的路徑，只有經過鎖內 `plan` 的 `commit_evaluation` 一條。
  - 以 AST 或 Grep 判定，以下全部成立：
    - `INSERT INTO playbook_directives` 的 SQL 文字在 `app/` 只出現在 `_insert_directives`；
    - `_insert_directives` 在 `app/` 的呼叫者只有 `commit_evaluation`、`record_directives`、`commit_emergency_exit` 三處；
    - `commit_evaluation` 傳給 `_insert_directives` 的 R1 買進列，只來自 `plan` 的輸出；
    - `record_directives` 在 `app/` 的呼叫者只有 REBALANCE 路徑，傳入的 `Directive` 的 `action` 字面只有 `"none"`；
    - `commit_emergency_exit` 的 plan 在 `app/` 內建構的 `Directive`，`action` 字面只有 `"sell"`。
  - 日後新增任何呼叫者或寫入路徑，要先改寫本約束，回 TA 與風控。

## 回歸測試（全部 BLOCKING；用真實 `PlaybookStore`、檔案型 DB；f = 0.30，TD 1,000,000，每批 666 股，參考價 100）

**quant 的測試（[Q] 第 8 項）**
- **T-1～T-4**：照 [Q] 第 8 項的表格，分甲、乙兩欄，以 CEO 對 Q-1 的選擇為準。
  - 這組測試取代 [DL] 的三個重現情境，原斷言 `cash < floor` 要反轉。
  - 數值：
    - T-1 甲：2330 = 20；乙：34。
    - T-2（150,000）甲：363；乙：370。
    - T-4 週五 B0 = 565,468。
- **T-5 並發**：
  - 兩個評估從同一個鎖外狀態算出，依序 commit，後到者在鎖內縮成 20；
  - 另以 threading 加 barrier 做真實的寫鎖競爭；
  - 斷言 Σ n·u ≤ C − f·T（69,972 ≤ 70,000），而且結果等於兩種循序之一。
  - 斷言後到者回應中的縮批句與 `directives` 反映鎖內的 20 股；回應中沒有任何由鎖外預覽產生的縮批句或股數（C49-8，RC-1988 第 2 點）。
- **T-6 claim 時間窗**：
  - 在現行兩交易之間注入一次 commit，斷言該列在 P 中，而且是 D 類。
  - 若 N-198 先上線，改為斷言時間窗不存在。
- **T-7 舊列**：直接寫入上線前形式的 pending 列和 G1 拒絕列，斷言兩者都計入 P。
- **T-8 不自動釋放**：
  - 連續多個排程日沒有日線，預留不變。
  - 若 Q-3 核可：作廢之後才釋放；作廢之後補到日線也不結算。
- **T-9a 現金為負，計算面（階段一）**：
  - 所有新買單都是 0 股，沒有寫入任何買進列；
  - `cash_floor` 的 B = 0 原因含 C < 0；
  - 回應附對應的 B = 0 原因句，沒有逐檔堆疊的 SHRINK_TO_ZERO；
  - 沒有禁用句型。
- **T-9b 現金為負，頁面（階段二）**：
  - 狀態行與 `BUYS_PAUSED_NOTE` 存在；
  - 沒有逐檔堆疊的 SHRINK_TO_ZERO；
  - 沒有禁用句型。
- **T-10**：被 K2 去重的列不扣預算。
- **T-11 等價性**：沒有在途單、而且採 Q-1 乙時，結果和現行逐字相同（採 Q-1 甲時，改為只斷言縮批差異來自 u）。
- **T-12 性質測試（逐次 commit 斷言，RC-1988 第 1 點）**：
  - 至少 300 組固定 seed，隨機產生評估（含同一排程日重整與並發順序）、結算、補線、資料缺漏的序列。
  - 產生器必須涵蓋：成交上下限任一端是 NULL 的列（含只有 `limit_low` 是 NULL）、G1 拒絕列、`skipped` 批次、參考價缺值的新買單；以計數斷言每一類在全部 seed 中至少出現一次。
  - 對每一次 commit k，取該次 `EvaluationCommit.cash_floor` 記錄的 C_k、T_k、P_k（含各列 u_x），以及該次新寫入的 R1 買進列 N_k。r_x 表示參考價。
    - 斷言一：N_k 非空時，Q-1 選甲斷言 `C_k − Σ_{x∈P_k} n_x·u_x − Σ_{x∈N_k} n_x·u_x ≥ f·T_k`；選乙則把 N_k 的 u_x 換成 r_x。
    - 斷言二：P_k 中有 u 為 None 的列，或 C_k < 0、T_k ≤ 0、Q-2 判定無法計值時，N_k 為空，而且 `cash_floor` 記錄對應的 B = 0 原因。
    - 斷言三（模擬成交，以算式計算，不經真實結算路徑，因為 C 類列會被 G1 拒絕）：N_k 非空時，對 P_k ∪ N_k 每一列各取兩種開盤價，一是 u_x，二是在 [0.5, 1.5] × 參考價（參考價缺值時以 `limit_high` 代）內隨機取價。
      - 帳冊層以 `settle_directive` 判定成交與否；
      - 實際帳戶層以「取價 ≤ `limit_high` 即成交」判定，C 類列也包括在內；
      - 兩層各自斷言 `C_k − Σ_{成交列} n_x·取價 ≥ f·T_k`。Q-1 選乙時，右邊改為 `f·T_k − Σ_{x∈N_k} n_x·(u_x − r_x)`。
  - 不得含任何未定義的鬆弛項；決策之後的行情變動不在本測試範圍，依 Consequences「保證的範圍有限」。

**TA 加的測試**
- **T-13**（RC-1982、RC-1987）：
  - P 中某列只有 `limit_high` 是 NULL、只有 `limit_low` 是 NULL、兩端都是 NULL，三個案例各自斷言：當次 B = 0，`cash_floor` 的原因為「在途單沒有成交價上界」，回應附對應原因句；
  - P 中某列兩端有值、`reference_price` 是 NULL：u 等於 `limit_high`，不觸發 B = 0；
  - 新買單參考價缺值：給 0 股、不寫入，回應附 `BUY_REFERENCE_PRICE_MISSING_NOTE`。
- **T-14**：已 executed 的 buy，批次是 `skipped` 或批次列不存在時，屬 D 類並計入；批次已 open 時不計入。
- **T-15**：SQL trace 依 C49-4；以 connection factory 計數，確認持鎖期間沒有開第二個連線。
- **T-16**：狀態行各值等於鎖內讀值；區塊加總等於 R；T ≤ 0 時比例為 None。
- **T-17**：RC-1944 的原因句含批次號；S2 不含。
- **T-18**（只在 Q-3 核可後適用）：作廢表只 INSERT；重複作廢被拒；作廢列不被 claim；`pending_directives` 不含作廢列。
- **T-19**（只在 Q-4 核可後適用）：同一批有 A、B、D 類列時不開新 R1；C 類列不擋同一檔的下一批；被 K3′ 擋下的列不扣預算：被擋列的代號排在另一個新標的之前時，後者的股數等於把被擋列從輸入移除後的股數，回應中後者沒有縮批句（RC-1983）。
- **T-20**：B、C、D 類列在第 4 個排程日進入上報樣式；第 3 個排程日不進入；A 類不上報。
- **T-21**：去重的標的代號排序在新標的之前時，新列拿到鎖內的完整分配（E-β 對 E-α 的差異）。
- **T-22**：`buy_candidates` 不出現在 API 回應中。
- **T-23**：`slippage_band_pct` 調為 1 時，u 仍是參考價 × 1.02。
- **T-24**（RC-1988 第 6 點）：以 AST 或 Grep 驗證 C49-21 各款。
- **T-25**（RC-1984）：在評估與 commit 之間，直接寫入一列 `effective_date` 不晚於依據資料日、`cash_floor_ratio` 不同的參數列；斷言該次 R1 買進列都不寫入，`cash_floor` 的原因為「規則版本不一致」，回應附對應原因句，非買進列照常寫入。另以同一 `version` 被 REPLACE 為不同 f 的參數列重跑，斷言同樣不寫入買進列。
- **T-26**（RC-1987）：階段一字面逐字等於風控定稿；回應中不再出現改寫前的 IRON1／SHRINK／SHRINK_TO_ZERO 原文；禁用句掃描依 C49-13。

**既有測試期望值的變動**
- 以下四處是 [Q] 在 Q-1 選甲時的讀碼預估，只作為線索，不能當成證明；行號是快照，以 dev-lead 實跑為準：
  - `tests/test_playbook_same_day_flip.py:503-511`（350 → 343）；
  - `tests/test_playbook_same_day_anchors.py:168-235`；
  - `tests/test_playbook_acceptance.py:338`；
  - `tests/test_playbook_page_summary.py:267`。
- 斷言 `commit_evaluation` 語句序列的測試，可能因鎖內新增的 SELECT 而改變，只限 C49-20 (ii)。
- dev-lead 實跑要求（RC-1988 第 7 點）：
  - 實跑之後，逐條列出「測試名稱：原值 → 新值」，並附由 u 或 R 推出新值的算式；
  - fixture 中有在途買單的既有測試，不論 Q-1 選哪個都可能改變，要一併列出；
  - 任何一條「買進股數變多」的期望值變動，都要附理由，回 TA 與風控；
  - 斷言面向使用者字面的既有測試，有任何改動都要送風控（C49-20 (iv)）。
- 證明保證式的主體是 T-1～T-12（含本次修正）與 T-13、T-25；既有測試的變動只能證明沒有其他行為被改到。
- 其他變動回 TA；涉及底線、預算或面向使用者字面的，同時送風控（RC-1991 第 2 點）。

## Consequences（後果）

**好處**
- 帳冊層（設計目標，待回歸測試實跑證實；以 Q-1 選甲為前提）：所有在途單和新單都以 u 成交後，帳冊現金 ≥ f × 決策當時的總資產。同一排程日重整、跨排程日、並發 `/today`，都涵蓋在內（依取得寫鎖的循序等價，以 D4 的規則版本比對為前提）。Q-1 選乙時，新單以 u 成交，現金可能低於這個值，[Q] 推估最多約 0.47 個百分點。[DL] 的三個情境，依手算改為 31.40%（以 100 成交）和 30.03%（以 102 成交）。
- 實際帳戶層（設計目標，前提與例外見代價段「實際帳戶層的保證有前提」）：重發單本身也預留，使用者照單全買時，現金仍 ≥ f × T，重發次數 N 由底線封頂。採 K3′ 時，系統不再開出與預留中某一列同一批的新買單；上線前已存在的同批列不在此限。
- 現金為負、預留卡住時，頁面照實顯示，不再只有逐檔的「取消」堆疊。
- R-4′ 的殘留消除（以 D4 的規則版本比對〔RC-1984〕一併落實為前提）：權威計算在單一寫鎖交易內完成。

**代價與壞處**
- 買進會比現在少，或延到之後的排程日。上線後第一次評估，可能因為舊列一次計入而立刻停止加碼（D9 事先告知）。
- 不會結算的單（B、C、D 類）沒有時間到期：
  - Q-3 不核可時，C 類會隨重發累積，壓低預算，最壞情況是完全停止加碼；
  - Q-3 核可時，也要靠 CEO 逐筆處理。
- 採 K3′ 時，缺日線的批次會停住，直到結算或作廢。
- 部署 N-198 之前已存在的 D 類殘留列（如果有）會一直預留，直到作廢或批次由另一列成交。
- 保證的範圍有限：
  - 只以決策當時的價格與成本計值；
  - 不涵蓋決策之後的行情變動；
  - 不涵蓋 commit 之後的外部寫入現金（`set_capital`、`set_cash`、`confirm_rules` 寫入的現金）；commit 當下的循序等價見 D4「外部寫入與循序等價」；
  - 不涵蓋 Q-2 估值本身的誤差。
- 實際帳戶層的保證有前提：使用者只買系統開出的單、成交價 ≤ `limit_high`、起始時實際現金等於帳上現金。另有一個例外（R-6′ 殘留，RC-1985）：
  - claim 成功、動帳失敗的列是 D 類，會留在預留中；
  - 同一批重開的另一張單一旦成交並動帳，批次變成 open，前一列就被判為「已入帳」而離開 P，但帳上從來沒有扣過它的錢；
  - 如果兩張都在券商成交，實際現金會比帳上少一批，底線可能被突破；
  - 採 K3′ 時，前一列還在 P 中，同一批就不會重開，這個例外只剩上線前已存在的同批列；不採 K3′ 時，只能靠 D6 的列上標示與 N-199 的事後檢查；
  - D10 的告知要納入這個例外。
- 預留只限制現金，不擋同一檔過度集中；沒有 K3′ 時，只能靠列上標示。
- 持鎖時間多一次 CPU 分配計算（沒有 I/O）；`commit_evaluation` 的複雜度上升；PlaybookEvaluation 多一個不序列化的欄位。
- R-6′ 的帳冊落差（帳冊少記一批）不在本 ADR 範圍，仍歸 ADR-0042／N-198。
- 現行 IRON1／SHRINK／SHRINK_TO_ZERO 字面不得沿用，階段一要同步改寫並經風控逐字定稿（RC-1987）；階段一的字面工作會佔用 creative 與風控的時間。

**被約束**
- 日後改動 P、u、預算式、鎖內順序，都要另立 ADR，並經風控審查、CEO 核可（J-6）。
- 預留價格放寬，要 CEO 書面同意。
- 新增依時間自動釋放預留的路徑，要另題發問並經風控審查。

## 與其他 ADR 的關係

- **ADR-0041**（proposed，原文不改）：
  - R-4′ 依它自己的條款失效，由本 ADR D4 取代（單一讀交易，權威計算在寫鎖內）。
  - 本 ADR 生效之後，tech-writer 在 ADR-0041 檔頭加一行指向本 ADR D4 的註記；生效前不加。
- **ADR-0042**（accepted，原文不改）：
  - 不重新決定，也不依賴。
  - N-198 若在本 ADR D11 上線之後才重新開工：N198-C2 所說「N-198 之前的 SQL 文字」，讀為包含作廢排除子句的版本，由 TA 在重新開工時出補充。
- **ADR-0035**（accepted，原文不改）：
  - 補充六與 Decision 6′ 的不變式全部遵守（V-2、C49-11、C49-2）。
  - Q-4 核可時，本 ADR 承載 K3（以 K3′ 的形式），D8 的前提由 D11 滿足；不核可時，D8 不變。
  - `work/repro/test_n176_repro.py` 的 expected 斷言不得為本 ADR 而弱化。
- **ADR-0034**：
  - 本 ADR 是 J-6 要求的「自己的 ADR」。
  - I-1～I-5 照舊遵守；C-B6 不涉及。
- **ADR-0043**：`planned_batch_shares` 零 diff。
- **ADR-0048**：REBALANCE 與 RC-1906 拒算不變；RC-1911、RC-1862 的閘門不受影響。
- **ADR-0040**：Decision 14 第 3 點的實質要求維持（C49-12）。
- 本 ADR 不取代任何 ADR。

## 先後、分階段與期限（Q-6）

1. **階段一（計算面）**
   - 內容：D1～D6、D9、D13；Q-1、Q-2 的計算部分與 Q-2 的揭露句（風控定稿後才可合入）；D4 的規則版本比對（RC-1984）；C49-21。
   - 字面（RC-1987；與計算同步，不得沿用現行字面）：
     - 改寫 IRON1 規則說明句、`SHRINK_NOTE`、`SHRINK_TO_ZERO_NOTE`：寫明已含在途買單的預留，不得有保證式字樣；比例取自 f，不寫死（現行 `SHRINK_NOTE`、`SHRINK_TO_ZERO_NOTE` 寫死 30%，wording.py:390-391）。
     - 新增 B = 0 時的原因句，至少能區分：預留後不足三成（含 C < 0、T ≤ 0）、在途單沒有成交價上界、持股無法計值；另加規則版本不一致（RC-1984，TA 自加）。B = 0 時以一句原因句取代逐檔堆疊的 SHRINK_TO_ZERO。
     - 新增「參考價缺值，這一檔不開買單」的揭露句（`BUY_REFERENCE_PRICE_MISSING_NOTE`）。
     - 以上都經現有的句子管道輸出，不需要新的前端；D7 的狀態行和 D8 的區塊留在階段二。D7 `BUYS_PAUSED_NOTE` 與階段一 B = 0 原因句的關係，由 creative 一併起草，不得兩句重複堆疊或互相矛盾。
     - 本 ADR 不寫字面。creative-lead 起草並附上現行原文，送風控逐字定稿；定稿之前，階段一不得合入。
   - 測試：T-1～T-8、T-9a、T-10～T-15、T-21～T-26。
   - 目標日期 2027-01-08（TA 建議）。
2. **階段二（頁面與生命週期）**
   - 內容：D7、D8（含 RC-1924、RC-1944、上報）、D6 的列上標示、D11（若 Q-3 核可）、D12（若 Q-4 核可）。
   - 測試：T-9b、T-16～T-20。
3. **時程**
   - ADR 草案：2026-12-15 已交（[Q] 提的期限是 12-22）。
   - CEO 核可與風控審查：目標 2026-12-22。
   - 全案上線（CEO 核可、風控複核、qa 通過、兩階段都部署）：**2027-01-22**。
   - 到期未完成，退回 CEO，不得自動續延；階段一延誤，也不構成全案延期的理由。
4. **與其他工作的競合**
   - 2026-12-31 的季末重算，以及 RC-1911 的硬上限 2027-01-15，會和本案爭用 dev-lead 的時間。排序由 coordinator 報 CEO。
5. **過渡規則**
   - 12-15 的過渡操作規則（RC-1941 選項 1）持續到 RC-1907 關閉，不因階段一上線而解除。

## RC-1914 範圍與 RC-1907 關閉條件

- 本 ADR 是 RC-1907 的修正本身，依 RC-1915 程序進行：quant → TA → CEO → 風控 → qa。
- K3′、作廢、結算 SQL 的作廢排除子句，都屬於 RC-1914 第 1 點的例外範圍，只限本 ADR 所寫的內容。超出部分仍不放行。
- **RC-1907 的關閉條件**：以下全部成立，由風控判定。
  1. CEO 已書面回答 Q-1～Q-6；
  2. 風控複核本 ADR，以及階段一字面（RC-1987）、D7、D8、D11、D12、Q-2 與 RC-1944 的全部字面；
  3. qa-reviewer 判定兩階段都沒有 `BLOCKING_ISSUES`，並由 qa-e2e 驗收 UI；
  4. 兩階段都已部署；
  5. D9 的盤點已完成，並已告知 CEO；
  6. Q-3 不核可時：D6 的列上標示已上線，K3′ 沒有實作。
  7. [風控-1980] 的全部 required（RC-1982～RC-1985、RC-1987、RC-1988）都已落實。
- 關閉之後，由 coordinator 告知 CEO，過渡規則才解除。

## 待決

1. **coordinator**：確認 N-198、N-177b、N-199 在 CEO #144 之後的凍結狀態（[追蹤] :492、:496 之後是否有解凍紀錄）。若已解凍，Q-5 的題目要改寫。
2. **CEO**：Q-1～Q-6。
3. **風控**：
   - 階段一字面：已判定不得沿用，必須同步改寫（RC-1987）；待 creative 起草後逐字定稿；
   - D10 告知事項的全文（依 RC-1990，盤點後定稿）；
   - Q 題問句：已起草（RC-1989）。
4. **dev-lead**：
   - D9 的盤點；
   - 實跑後列出既有測試的實際變動；
   - 確認 `evaluate()` 在 `service.py` 之外沒有其他呼叫者（TA 只查過 `service.py`，只有 :2301 一處）。
5. **creative-lead**：階段一字面（RC-1987），附現行原文，送風控逐字定稿。**art-lead／creative-lead**：D7、D8 的版面與字面，送風控逐字審。
6. 落檔之後由 coordinator 處理：commit、ADR 索引同步。
7. **coordinator**：在 [追蹤] 開單「帳冊更正（券商已成交、系統判定未成交）」，並記下目標期限（RC-1991 第 3 點）。落地之前，這類單只能以持續佔住預留處理。
