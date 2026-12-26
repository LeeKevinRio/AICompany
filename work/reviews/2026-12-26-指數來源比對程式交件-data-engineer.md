# 指數來源比對程式交件

- 審查者／交件者：data-engineer
- 日期：2026-12-26
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

比對程式已完成並 commit 為 `a697fdbf`（分支 `feat/return-range-ledger`，接在 `4cdb0cd5` 之後）。沒有 push、沒有合併，沒有連 Yahoo，沒有讀 `.env*`，沒有碰 `*.db`，沒有改既有檔，沒有新增依賴。計算定義已照 quant 判讀標準第 2 節改好。

## 接入摘要
- 資料源：Yahoo `^TWII`，只呼叫 `YFinanceAdapter().get_index_daily_bars`，範圍 2017-07-03～2026-12-15，只跑一次。
- 對照組：fixture 的證交所收盤。sha256 是 `3b6d8a83…0481`，與 quant 標準檔第 1 節記的一致。
- 不經快取、不開 DB、不落地 Yahoo 原始資料與逐日差距。
- 降級策略：沒有備援來源。取數失敗就寫 `status=fetch_failed` 並以 exit 1 結束。

## 檔案（`/home/user/AICompany/.claude/worktrees/agent-a3d9cfc9b34634ca8/apps/stock-desk/backend/`）
- `scripts/compare_index_source.py`
- `tests/test_compare_index_source.py`

`scripts/` 下沒有現成說明檔，用法、欄位、限制與「只跑一次」寫在腳本 docstring。

## coordinator 執行指令
前提：qa 審過；程式與 quant 標準檔都已 push；Yahoo 主機已放行；後端與 scheduler 沒在跑。
```bash
cd /home/user/AICompany/.claude/worktrees/agent-a3d9cfc9b34634ca8/apps/stock-desk/backend
unset UV_ENV_FILE
PYTHONDONTWRITEBYTECODE=1 UV_PROJECT_ENVIRONMENT=/tmp/claude-0/s/335715294643/scratchpad/venv-dev3 \
uv run --frozen --no-env-file python scripts/compare_index_source.py \
  --out "/home/user/AICompany/work/research/<執行日>-指數來源比對/summary.json"
```
- **選項**：`--official`（預設 fixture）、`--commit`（預設 `git rev-parse HEAD`）、`--attempts 1..3`（預設 1）。
- **exit code**：0 表示比對完成（D-6 或自我檢查不通過也是 0，要看 JSON）；1 取數失敗；2 前置條件不符（沒有取數）；3 程式內部錯誤。
- **`--out` 已存在就拒跑**：取數失敗也會留下該檔，重跑要換路徑，新舊都保留。

## quant 欄位 → JSON 鍵名
下表的 `<m>` 是 `rolling500-quantile-1.0`（A）、`ewma-fhs-1.0`（B）、`expanding-quantile-1.0`（C）。

| quant | JSON 鍵 |
|---|---|
| H-1 | `status`、`failure`、`dates.range_complete`、`dates.yahoo_first_date`、`dates.yahoo_last_date` |
| H-2 | `dates.whole_series_shifted_one_day` |
| H-3 筆數相差超過 23 | `quality_d6.checks.history_incomplete`、`quality_d6.session_count_diff` |
| H-3 收盤非正值或非有限值 | `quality_d6.checks.nonpositive_close` |
| H-3 相鄰間隔 | `quality_d6.checks.date_gap` |
| H-3 單日報酬 | `quality_d6.checks.large_return` |
| H-3 示範資料 | `quality_d6.checks.demo_data` |
| H-3 歷史不足或方法算不出 | `quality_d6.checks.insufficient_samples` |
| H-4 | `dates.yahoo_duplicate_date_rows` |
| H-5 | `self_check.passed`、`self_check.problems`、`dates.row_count_diff` |
| 缺日／多日 | `dates.official_only_count`、`dates.yahoo_only_count`（清單在 `official_only`、`yahoo_only`） |
| Q-1 | `dates.one_sided_total` |
| Q-2 | `dates.recent_window.one_sided_total`（另分列 `official_only`、`yahoo_only`） |
| Q-3 | `dates.yahoo_weekend_rows`（正常值 3） |
| Q-4、Q-5 | `close_gap_bp.all_common.max`、`.p99` |
| Q-6、Q-7 | `close_gap_bp.all_common.over_1`、`.over_10` |
| Q-8、Q-9 | `close_gap_bp.last_250_common.max`、`.p99` |
| 差距最大 10 天 | `close_gap_bp.top10[].date`、`.abs_bp` |
| Q-10 | `ranges.comparable_days` |
| Q-11、Q-12 | `ranges.methods.<m>.bound_gap_pp.max`、`.p99` |
| Q-13～Q-15 | `ranges.methods.<m>.bound_gap_pp.over_0_01`、`.over_0_05`、`.over_0_1` |
| Q-16 | `ranges.due_date_differs` |
| Q-17 | `ranges.methods.<m>.inside_verdict_differs` |

其他欄位：`status`、`conditions.{symbol,start,end,attempts,max_attempts}`、`provenance.{commit,official_sha256,fetched_at_utc,source}`、`limitation`（固定限制句，逐字）、`dates.{official_rows,yahoo_rows,yahoo_distinct_dates,common_dates,yahoo_unusable_close_dates}`、`ranges.status`。

## 品質檢查
- D-6 直接用 `job` 的判斷函式與 `quality_problem`，沒有另寫一份。
- 數值不四捨五入。
- 自我檢查涵蓋欄位缺漏、筆數差恆等式、到期日不同 ≤ 5 × 單邊日期總數、各門檻筆數遞減且與最大值相符。
- 失敗訊息只留固定代碼或例外類別名稱，執行期間關閉 log。

## 合成資料樣例（節錄；刻意刪一天、改一天收盤）
日期來自合成序列，不是真實交易日。
```json
{"status":"compared",
 "conditions":{"symbol":"^TWII","start":"2017-07-03","end":"2026-12-15","attempts":1,"max_attempts":1},
 "dates":{"official_rows":2306,"yahoo_rows":2305,"row_count_diff":-1,"common_dates":2305,"range_complete":true,
  "official_only":["2025-03-03"],"official_only_count":1,"yahoo_only_count":0,"one_sided_total":1,
  "recent_window":{"start":"2025-05-20","end":"2026-05-04","official_only":0,"yahoo_only":0,"one_sided_total":0},
  "yahoo_duplicate_date_rows":0,"yahoo_weekend_rows":0,"whole_series_shifted_one_day":false},
 "close_gap_bp":{"all_common":{"days":2305,"max":19.980027757066143,"p99":0.0,"over_1":1,"over_10":1},
  "last_250_common":{"days":250,"max":19.980027757066143,"p99":0.0},
  "top10":[{"date":"2025-12-08","abs_bp":19.980027757066143}]},
 "quality_d6":{"passed":true,"session_count_diff":-1,"checks":{"demo_data":"pass","nonpositive_close":"pass","date_gap":"pass","large_return":"pass","history_incomplete":"pass","insufficient_samples":"pass"}},
 "ranges":{"status":"computed","comparable_days":1986,"due_date_differs":5,
  "methods":{"ewma-fhs-1.0":{"bound_gap_pp":{"max":0.136,"p99":0.056,"over_0_01":209,"over_0_05":33,"over_0_1":6},"inside_verdict_differs":3}}},
 "self_check":{"passed":true,"problems":[]}}
```
樣例中 `ranges.methods` 只列方法 B，數字經手動縮短。

## 驗證結果
- `uv sync --frozen`：完成。
- `ruff check .`：All checks passed。
- `ruff format --check .`：597 files already formatted。
- `mypy app tests scripts/replay_eval scripts/compare_index_source.py`：no issues found in 584 source files。
- `pytest -k "compare_index_source or import_graph or return_range or boundar"`：656 passed。
- 證交所收盤自己對自己：可比預測日 1,987、週末 3 筆、近期窗起日 2025-12-03、D-6 與自我檢查通過，符合 quant 的基準值。

沒有跑全套測試，也沒有對 Yahoo 實際驗證。

## 取數前請 qa 與 quant 確認（我的解讀，標準檔沒寫明）
1. **`range_complete`**：Yahoo 首末日必須正好是 2017-07-03 與 2026-12-15。只缺端點那一天也會是 false，可能被當成 H-1。
2. **`row_count_diff`**：用 Yahoo 不重複日期數減證交所筆數，讓 H-5 恆等式在有重複日期時仍成立。`session_count_diff` 是 D-6 的算法，含重複列，兩者可能不同。
3. **`insufficient_samples`**：只檢查最新一個預測日三個方法算不算得出來，對應紀錄帳實際的行為。
4. **整段位移一天**：兩邊同日期配對的日子，再分別對到證交所前一、後一交易日，比「≤ 1 bp 占比」，另加 > 10 bp 過半的備援判定。
5. **`comparable_days`**：上下緣差距、到期日、區間內外三項都只用這個母體（兩邊都有第 5 個交易日收盤）。

## 無法完全滿足的要求
- **嘗試次數**：`attempts` 數的是 adapter 呼叫次數。每次呼叫裡，共用 client 遇到連線錯誤或 5xx 仍可能自動重試一次，所以實際 HTTP 請求可能是 2 次。
- **標準檔的 commit／sha256**：程式沒有記錄，quant 填判讀表時要另外查。
