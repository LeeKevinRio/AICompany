# D71 除權息、分割、減資影響重現交件

> **coordinator 註記（2026-12-28）**：依 qa-reviewer 審查與風控 RC-2508、2509，本交件「與 dev-lead 推論的比對」兩處說法須加限定（原文不改）：第 1 點「影響擴及整個組合的買單」目前沒有測試直接支撐，屬讀碼推論（測試只斷言凍結狀態）；第 4 點「減資跳升時先觸發 P3」只在該合成幅度成立，不是通則。引用本批結果時一律遵守 RC-2508 的「可以寫／不得寫」。

- 審查者／交件者：qa-automation
- 日期：2026-12-28
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## D71 交件（qa-automation）

- worktree：`/home/user/AICompany/.claude/worktrees/agent-ace9f8557d99803b5`
- 分支：`test/playbook-corporate-actions-repro`，起點 `33dd4d00645cb49e80c6d3035d4fdc99277b01cb`（origin/product/stock-desk）
- commit：`6b203611 test: 排程台除權息、分割、減資對停損停利與 MISSED 影響的現況重現（RC-2490）`。未 push。
- `git diff 33dd4d00 HEAD --stat`（3 檔，772 行新增，全在 `apps/stock-desk/backend/tests/`）：
  - `fixtures/playbook_corporate_actions/twse_extract.json`（213 行）
  - `playbook_corporate_actions_helpers.py`（138 行）
  - `test_playbook_corporate_actions_repro.py`（421 行）
- 沒有改產品碼或既有測試。

## 測試摘要
共 19 個測試，全部走真實服務（`evaluate_today` / `settle_pending`），DB 在 `tmp_path`。`test_current_behaviour_*` 描述待處理的既有行為，不是期望行為（檔頭 docstring 已寫明）。`test_control_*` 是沒有該事件的合成價格路徑。持股成本與股數一律為合成。

### 1. 持有期間除息（2330 真實，2018-06-25，前收 227.50，參考價 219.50，息 8.00）
- `..._s1_fires_on_the_ex_dividend_step`：成本 245，S1 線 220.50。06-22 收 227.50 不觸發；06-25 收 218.00 觸發，該檔暫停。
- `test_control_no_s1_...`：218 + 8 = 226 ≥ 220.50，不觸發。
- `..._s2_fires_and_blacklists_...`：成本 260，S2 線 221.00。218 觸發並進黑名單。這個情境下前幾日 S1（234.00）早已成立；約 3.5% 的息無法單獨讓價格從 S1 線上方直接落到 S2 線下方。
- `test_control_no_s2_...`：226 只有 S1，沒有 S2。
- `..._s3_freeze_counts_the_dividend_step_as_a_loss`：成本 245，除息路徑 −11.02%，組合凍結；加回息後 −7.76%，不凍結。

### 2. 分割（0050 真實，06-10 收 188.65，06-18 收 47.57）
- `..._split_triggers_s2_blacklist_and_freeze`：成本 180，S2 線 153。S2 整檔賣出 300 股；黑名單到 2025-09-10（12 週 × 5 個平日，已載入日線之後的假日行事曆不知道）；未實現 −73.57%，S3 同時凍結整個組合。
- `test_control_split_path_times_four_has_no_stop`：47.57 × 4 = 190.28，無賣單。
- `..._trailing_exit_fires_on_the_split_step`：成本 50、P1/P2 已完成、波段高點 188.65。停損未觸發，但因跌破 25MA，P2 移動停利出清 300 股；`peak_close` 仍是 188.65。

### 3. 停利與移動停利
- `..._p1_does_not_fire_on_the_ex_dividend_day`（2330 真實，2019-06-24，息 8.00）：成本 207.50，P1 門檻 249.00；收 241 不觸發。
- `test_control_p1_fires_...`：241 + 8 = 249，觸發，賣 100 股。
- `..._trailing_25ma_exit_fires_on_the_ex_dividend_day`（0050 真實，2019-01-22，息 2.30）：成本 60。收 74.05 < 25MA 約 74.78，P2 出清；對照 76.35 > 約 74.88，不觸發。

### 4. 預定執行日是除息日（0050 真實，T=2022-01-20 收 149.10，T+1=01-21 開 143.90，息 3.20，官方參考價 145.90）
- `..._buy_is_missed_...`：R1 買 447 股，限價帶 146.118～152.082。開盤 −3.49%，判 MISSED，帳冊不動，`missed_count`=1。
- `test_control_buy_fills_...`：開盤 147.10，判成交。
- `..._p1_sell_is_missed_...`：成本 120，賣 100 股。除息路徑 MISSED（仍 300 股、`p1_done`=False）；對照路徑成交，剩 200 股。
- `..._s1_sell_has_no_band_and_is_judged_filled_...`：成本 170，無限價帶，判成交，現金 +43,170。

### 5. 減資（全部合成）
- `..._capital_reduction_step_triggers_p3_early`：100 跳到 125，25MA = 101，BIAS25 = 23.76%，P3 先於 P1 觸發，賣 100 股。
- `..._capital_reduction_delays_s1`：帳冊成本 100，價格 110 不觸發；以減資後成本 125 建的對照帳冊（S1 線 112.50）觸發 S1。

### 6. 帳冊股數不變
- `..._stock_dividend_leaves_book_shares_and_cost`（合成，每 10 股配 1.25 股，112.50→100）：帳冊仍 800 股、成本 112.50（實際應為 900 股）。S1 只賣 800，結算後批次 closed。
- `..._split_sells_and_books_the_pre_split_share_count`（0050 真實價格）：帳冊 300 股（假設 1 拆 4 應為 1,200）。S2 指令 300 股，06-19 開 47.50，現金 +14,250，批次 closed。

## 資料來源
- **真實**：`work/research/2026-12-16-預測準確度盤點/data/raw/` 的 STOCK_DAY 月資料與 `official/official_factors.csv`（TWT49U）。摘錄進 fixture，檔內附各來源 sha256。
- **合成**：持股成本與股數、加權指數（平盤）、所有對照路徑、減資與配股情境。
- **分割**：價格是真實的，證交所回應的 `**` 註記說明是分割或反分割類作業。「1 拆 4」是由價格比 3.97 推得，repo 內我沒找到官方比例紀錄。
- repo 內兩檔的官方除權息紀錄全是「息」，沒有配股或減資的真實案例。

## 覆蓋率
沒有量測覆蓋率；本任務是現況重現，不設門檻。

## 執行結果
在 `apps/stock-desk/backend`，`PYTHONDONTWRITEBYTECODE=1`，`uv sync --frozen`，venv 在 scratchpad：
- `ruff check .`：`All checks passed!`
- `ruff format --check .`：`592 files already formatted`
- `mypy app tests scripts/replay_eval`：`Success: no issues found in 575 source files`
- 新測試：`19 passed, 1 warning`，exit 0
- 全套（commit 後）：`13556 passed, 2 xfailed, 51 warnings in 1216.25s (0:20:16)`，`exit=0`

第一次跑新測試有 2 個失敗，原因是我自己合成案例的數字選錯（跌幅太大，落到 S2 而非 S1）。已改價格與成本讓案例落在 S1 區間，斷言的規則沒有放寬。

## 缺口（未涵蓋）
- P2 固定比例（×1.35）與 P3 在除息後延後；波段高點 ×0.88 那一支單獨受除息影響。
- 現金 30% 下限與再平衡用「原始收盤 × 帳冊股數」計算，分割後的影響沒測。
- 同檔多批跨除息日時的均成本。
- 加權指數除息點數對 M1 與快市判定的影響；EMERGENCY。
- R2 不追價在減資跳升日的行為；連續 MISSED 到 3 次跳過。
- 配股與減資的真實資料。

## 與 dev-lead 推論的比對
我測到的部分沒有與第 3 節相反的結果。以下是該節沒有寫到、測試實際看到的：
1. 除息或分割的價格落差也會計入 S3 組合熔斷，影響擴及整個組合的買單，不只該檔。
2. S2 黑名單、S1 暫停、S3 凍結在開單評估時就生效，不等結算或使用者是否下單（暫停與黑名單、凍結的狀態在 `evaluate_today` 後立即可讀）。
3. 25MA 移動停利會在除息日或分割日觸發出清，不只是 P1/P2 延後。
4. 減資跳升時先觸發的是 P3（BIAS25），不是 P1。
5. 分割後的 S2 指令股數是分割前的帳冊股數，結算後批次直接 closed。

下一步依派工單：交 qa-reviewer 審，之後由 tech-architect 出處理方案。
