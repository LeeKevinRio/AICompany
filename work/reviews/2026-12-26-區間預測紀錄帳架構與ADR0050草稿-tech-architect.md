# 區間預測紀錄帳：架構評估、ADR-0050 草稿、dev-lead 任務單

- 審查者／交件者：tech-architect
- 日期：2026-12-26
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# 區間預測紀錄帳：架構評估、ADR-0050 草稿、dev-lead 任務單（tech-architect，2026-12-26）

## 評估摘要
**採用**：模組 `app/return_range/`、資料表 `return_range_*`、路由 `/api/return-range/{symbol}`；放主 DB；由既有 scheduler 新增一個 job；另立 ADR-0050（現有最大號 0049；0036 是保留號，不使用）。

**否決**
- 併入 `forecast_*` 表或 `app/forecast/`：違反 ADR-0030 K-1、K-4、K-5、K-12。
- 另開一顆 DB。
- quant D.5 的「往前取 900 個日曆日」。
- 把歷史除權息寫進現有的 `dividend_events`。

**讀碼後，與 quant 規格不同的 5 處**

| # | 發現 | 處理 |
|---|---|---|
| 1 | 方法 C 是「從資料起點到 t 的全部歷史」。只取 900 天時，C 不再是研究裡的 C；B 的 EWMA 起始值也會不同 | 固定從 2017-07-03 取數，與研究同起點 |
| 2 | Yahoo 完整取數失敗時，系統會改回短的快取，看起來仍像正常資料 | 用研究的官方筆數（2017-07-03～2026-12-15 共 2,306 筆）檢查歷史是否完整 |
| 3 | 當晚取到的收盤可能不是最終值；快取抓下一個交易日時，會把當月整段重抓 | 到期日之後「再出現一根定案日線」才對答案，晚一個交易日 |
| 4 | 若有人在 13:30～15:00 之間載入過加權指數，該筆會一直留在快取、當天不再重抓，也永遠不算定案（`service.py` layer 0、`session_calendar.py`） | 當天記 `inputs_not_ready`，算缺日。這次不改快取規則；ADR-0030 的 recorder 日後會遇到同一問題 |
| 5 | 指數來源若漏一天，「第 5 個交易日」會數錯 | 用快取中其他台股的日線當佐證；有缺口就先不結算 |

## quant 三點的答覆
**1. 命名與隔離：足夠，另立 ADR。**
- K-1、K-4、K-5、K-12 與 S-11 以 `app/forecast`、`forecast_`／`plan_` 表名、`/api/forecast`／`/api/outlook` 為對象，都碰不到。
- K-2、K-3 靠互不 import 維持；`code_digest` 不涵蓋新模組。
- job id 用 `return_range_record`，不會觸發 `test_forecast_gate_closed.py`。
- **命名解決不了的一點**：ADR-0030 補充六第 6 點 (d) 與補充七附記三第 1 點綁定的是整個 `app/`。本批合併後，先前的管線驗收證據會失效，登記一鍵檔的 `app/` tree id 常數也要更新。這條線目前暫停，代價可接受，但不得在「預檢到登記完成」之間合併。

**2. DB、排程、備份**：見 ADR 的 D-3～D-6。

**3. 歷史除權息**：見 ADR 的 D-8，只給方向。

---

# A. ADR 草稿全文
建議檔名：`docs/adr/0050-stock-desk-區間預測紀錄帳-加權指數第一版.md`

```markdown
# ADR-0050：stock-desk 區間預測紀錄帳——加權指數第一版

- 狀態：proposed
- 日期：2026-12-26
- 決策者：tech-architect（草案）；待 CEO 核可
- 適用範圍：僅 product/stock-desk。只做加權指數；只記錄與對答案；不上畫面。
- 來源：`work/research/2026-12-26-區間預測規格-quant.md` A.2、A.3、D、F 節
- 與既有 ADR 的關係：
  - ADR-0030（accepted）：不修訂，不共用表、模組、路由、job。
  - ADR-0025（accepted）：不修訂。遵守只增不改、只用當時資料、並列基準，以及 AV-6、AV-19 的欄位禁令。
  - ADR-0005、ADR-0009（accepted）：不修訂。指數仍走 `app.services.index`。
  - ADR-0002（accepted）：只輸出區間，不輸出價格點位。
  - ADR-0012 C-15：不使用 forward return 類識別字。

## Context（背景）

1. 研究正式結論是未達門檻。事先選中的 C 在樣本外不及格；方法 B 的涵蓋率接近 80%，但不是事先選中的，只能當候選。能乾淨檢驗 B 的證據之一，是真正事前寫下的紀錄，而這種紀錄過期無法補做。
2. ADR-0030 的預測帳記錄的是方向標籤，表、模組、路由都已封閉（K-1、K-5、S-11），不能借用。
3. 加權指數日線來自 Yahoo（恆標 `backup`），經主 DB 的 `price_bars_cache`。該表會被之後的取數覆寫；Yahoo 某日欄位為 null 時，那一天會直接消失。
4. 只有一台電腦、一位使用者，電腦不一定整晚開著。

## Options（選項比較）

**一、放哪裡**

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| **主 DB，新的 `return_range_*` 表（採用）** | 備份與還原只有一套；不加環境變數 | 還原整顆 DB 會一併丟掉之後的紀錄 | 建表是資料格式變更，須先備份 |
| 另開一顆 DB | 可單獨還原 | 多一顆要備份的檔與一個路徑設定 | CEO 漏備份 |
| 寫進 `forecast_*` 表 | 沿用既有 trigger | 違反 ADR-0030 K-4、K-5、K-12 | 預測帳 schema 核對失敗，拒絕寫入 |

**二、歷史從哪一天取**

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| **固定 2017-07-03 起（採用）** | 三個方法與研究同起點、同定義 | 第一次要取九年多的日線 | Yahoo 歷史可能與官方不同；以筆數檢查 |
| 往前 900 個日曆日 | 取數少 | C 變成另一個方法；B 的起始值不同 | 前瞻紀錄與研究不能比 |
| 內建官方歷史再接 Yahoo | 歷史與研究完全相同 | 兩個來源要接合 | 接點產生假的報酬 |

**三、何時對答案**

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| **到期後再出現一根定案日線才結算（採用）** | 到期日收盤已在之後重抓過 | 晚一個交易日 | 長假時多等幾天 |
| 到期當晚 | 較快 | 可能用到未定案的收盤 | 結算只寫一次，錯了改不了 |

## Decision（決策）

### D-1 範圍
1. 標的只有 `TAIEX`；期間 5 個交易日；名目 80%；報酬為不含息（`price_return`）。
2. 每個預測日記三列：`expanding-quantile-1.0`（C）、`rolling500-quantile-1.0`（A）、`ewma-fhs-1.0`（B，候選）。三個都算得出來才寫，三列同時寫入或都不寫。
3. 公式與常數等同研究的 `range_lib.py`（sha256 `13020f98…5ee52`）。改任何常數都是新的 `method_version`，舊紀錄不動。
4. 確認狀態是程式常數 `unconfirmed`，型別只有這一個值。要改須修訂本 ADR，並有 quant 與風控的書面結論。
5. 不得輸出中點、期望值、價格點位、方向標籤，或區間偏上偏下的統計。

### D-2 模組與依賴
1. 新模組 `app/return_range/`：`methods.py`（純函式）、`schema.py`、`store.py`、`job.py`。
2. 它不得到達 `app.forecast`、`app.outlook`、`app.dirdef`、`app.services`、`app.api`、`app.advice`、`app.playbook`、`app.alerts`、`app.positions`、`app.portfolio`；`app.forecast`、`app.outlook`、`app.dirdef` 也不得到達它。
3. `app/` 中只有 `app/scheduler.py` 與 `app/api/return_range.py` 可以 import 它。取數函式由 scheduler 傳入。
4. 收盤是否定案，只用既有的 `app.data.session_calendar.is_final`；該檔不得修改。

### D-3 資料表與遷移
1. 三張表：`return_range_record`、`return_range_outcome`、`return_range_run`。三張都只增不改，有 UPDATE／DELETE 拒絕 trigger。
2. 只新增表，不改任何既有表。日後改欄位須修訂本 ADR。
3. 表只由 scheduler 的 job 建立。API 只讀；表不存在時回 `no_record`，不建表。
4. 建表前，程式先以 SQLite backup API 把主 DB 備份到 `<DB 所在資料夾>/backups/`，並通過 `integrity_check`。備份失敗就不建表、不記錄，其他功能不受影響。

### D-4 每日記錄
1. job `return_range_record`：平日 17:10、20:10、22:20（Asia/Taipei），另在 scheduler 啟動 3 分鐘後執行一次。三個時點是重試，不是三筆紀錄。
2. 預測日 t 是最新一根定案日線的日期。沒有指定日期或時鐘的參數，所以無法回填。
3. 冪等：`UNIQUE(symbol, as_of, horizon_sessions, method_version)`。同一個 t 已有紀錄就記 `no_new_session`。t 必須晚於帳內最後一個預測日。
4. 休市：沒有新日線，記 `no_new_session`。
5. 資料延遲或未定案：記 `inputs_not_ready`，由下一個時點重試。
6. 缺日不補。下一次成功記錄時，寫下中間漏掉幾個交易日。
7. `late`：在 t 之後第一個平日 09:00（台北）以後才寫入的為 1。國定假日不計，所以只會更嚴。`late = 1` 照存，不進任何統計。
8. 每次先結算到期紀錄，再寫新紀錄；結算與新紀錄各自成一個交易。

### D-5 對答案
1. 到期日是 t 之後第 5 根定案日線的日期，到期才知道，不預填。
2. 條件是到期日之後又出現一根定案日線。用當時的收盤計算實際報酬，只寫一次。
3. 期間內有已知缺口（該日沒有加權指數、但快取中有其他台股的真實日線）或壞值時，先不結算。預測日起滿 30 個日曆日仍無法結算，就寫作廢與原因。作廢數要一起列出。

### D-6 資料品質（不成立就不寫紀錄，不補值）
1. 2017-07-03～2026-12-15 的定案日線筆數與 2,306 相差超過 23 筆（1%）：不寫。相差在範圍內時，把差數存進紀錄。1% 是工程判斷，quant 可改。
2. 有收盤非正值、相鄰日線間隔超過 20 個日曆日、單日對數報酬絕對值大於 0.11，或任何示範資料：不寫。
3. 已實現樣本不足、任一方法算不出來：記 `insufficient_history`，不寫。

### D-7 讀取 API
1. `GET /api/return-range/{symbol}` 只讀帳內最近一筆 `late = 0` 的候選方法紀錄，不即時計算、不寫入。
2. 固定附 `validation_status = "unconfirmed"`、預測日、期間、名目比例、筆數、作廢數、缺日數與最近一次執行結果。
3. 第一版不計算「實際落在區間內的比例」，欄位固定為 null。計算方式由 quant 定案後另行加入。
4. 前端不呼叫。建議卡、排程台、警示不得使用。

### D-8 之後擴充 0050／2330（只定方向，須修訂本 ADR）
1. 不寫入 `dividend_events`。那是即將除息的預告表，寫入會覆蓋既有列，也會改變回測與其他使用者的結果；官方 CSV 也沒有該表必填的現金股利欄。
2. 另建只增不改的歷史調整事件表，每列記前收、參考價、事件種類、來源、來源檔 sha256、抓取時間、匯入時間，並標 `backfill_official`，與日後每日取得的事件分開。
3. 另記每檔的涵蓋起訖日。沒有涵蓋紀錄的期間視為「不明」，不得當成沒有事件。
4. 來源用證交所 TWT49U 的既有檔。它不含 0050 於 2025-06-18 的分割，須另取官方分割公告。
5. 匯入前，data-engineer 要查證各行情來源的收盤是否已調整，避免重複調整。

## Consequences（後果）

**好處**
- 事前紀錄從上線日開始累積，日後可檢驗 B，也可與 C、A 成對比較。
- 與方向預測帳完全分離，不影響 ADR-0030 已登記的內容。
- 建表前自動備份，不增加 CEO 的操作。

**代價與壞處**
- 電腦沒開或 Yahoo 失敗的日子就沒有紀錄，無法補。
- 若有人在 13:30～15:00 之間載入過加權指數，該日的快取可能整晚都不算定案，當日會缺。
- Yahoo 歷史與官方資料不完全相同，紀錄不會與研究逐位相同；只保證「同樣輸入得到同樣輸出」。
- 帳內只存輸入雜湊，不存九年的日線。來源日後修訂歷史時，舊紀錄無法重算，只能核對存下來的波動、分位數與上下緣。
- 還原主 DB 會丟掉還原點之後的紀錄。
- 5 日紀錄一年約 49 筆不重疊，多年內都不足以下結論。
- 改動 `app/` 會使 ADR-0030 先前的管線驗收證據失效，登記一鍵檔的常數也要更新。

**備份與還原**
- 退回舊版程式：不必還原 DB。舊版不讀這三張表，原樣留著即可。
- DB 損壞時：停掉三個程序，移走 `stock-desk.db` 與它的 `-wal`、`-shm`，把備份檔複製成 `stock-desk.db` 再啟動。備份之後新增的持股、設定與帳冊變動都會遺失，所以只在 DB 損壞時使用。
- 同一顆硬碟上的備份不能防硬碟故障。

## 失效條件（任一成立即重審）
- 連續 20 個平日中，應記而未記、或記為 `late` 的交易日超過 30%。
- 要上畫面、要加標的或期間、要改 `validation_status`，或要改既有欄位。
- 指數資料來源更換。
```

---

# B. 給 dev-lead 的任務單全文

## 任務單：區間預測紀錄帳第一版（ADR-0050）
- 狀態：build。前置：ADR-0050 經 CEO 核可。
- 依據：ADR-0050；quant 規格 A.2、A.3、D 節。兩者不同時以 ADR-0050 為準。
- 審查：屬「資料格式調整與備份還原」，走完整驗收（RC-2256）。

### 1. 檔案清單
（路徑相對於 `apps/stock-desk/backend/`）

| 檔案 | 動作 |
|---|---|
| `app/return_range/__init__.py` | 新增，只有 docstring |
| `app/return_range/methods.py` | 新增，純函式，只用 numpy 與標準庫 |
| `app/return_range/schema.py` | 新增，DDL、trigger、建表前備份 |
| `app/return_range/store.py` | 新增 |
| `app/return_range/job.py` | 新增 |
| `app/api/return_range.py` | 新增；store 的提供函式放本檔，不放 `deps.py` |
| `app/main.py` | 掛 router |
| `app/scheduler.py` | 註冊 job，更新檔頭說明與註冊 log |
| `tests/test_scheduler.py` | job 集合加 `return_range_record` |
| `tests/test_return_range_{methods,golden,store,job,api,boundaries}.py` | 新增 |
| `tests/fixtures/return_range/` | 新增兩個 CSV 與來源說明 |
| `apps/stock-desk/README.md` | 主 DB 內容、`backups/` 位置與還原步驟 |

零差異：`app/forecast/**`、`app/outlook/**`、`app/dirdef/**`、`app/data/**`、`app/dividends/**`、`uv.lock`、前端。

### 2. 計算（`methods.py`）

```python
LAMBDA = 0.94; WINDOW = 500; MIN_SAMPLES = 250; WARMUP = 60
HORIZON_SESSIONS = 5; NOMINAL_COVERAGE = 0.80; PROBS = (0.1, 0.9)
CANDIDATE: Final = "ewma-fhs-1.0"

@dataclass(frozen=True)
class Interval:
    method_version: str
    lower_logret: float
    upper_logret: float
    sigma_daily: float | None   # B only
    q_low: float                # B: quantiles of z; A and C: same as lower/upper
    q_high: float
    sample_size: int

def log_returns(closes: Sequence[float]) -> np.ndarray      # [nan, diff(log(close))]
def horizon_targets(logret: np.ndarray, h: int) -> np.ndarray
def ewma_sigma(logret: np.ndarray) -> np.ndarray
def intervals_at(logret: np.ndarray, t: int, h: int) -> tuple[Interval, ...] | None
def interval_score(lower: float, upper: float, y: float) -> float   # Winkler, alpha 0.2
```

- 運算順序照 `range_lib.py` 逐式搬：`cumsum` 相減、遞迴 EWMA、`numpy.quantile` 線性內插。不得改用 pandas 或向量化改寫。
- `intervals_at` 第一步就切成 `logret[: t + 1]`，之後只用切片。保留 `last + h <= t` 檢查，但用明確的例外，不用 `assert`。
- 任一方法不足就回 `None`。

### 3. 資料表

**`return_range_record`**

| 欄位 | 限制 |
|---|---|
| `id` | INTEGER PK |
| `run_id` | FK |
| `symbol` | CHECK = 'TAIEX' |
| `as_of` | 日期 |
| `horizon_sessions` | CHECK IN (1, 5)；第一版只寫 5 |
| `method_version` | CHECK 為三個版本之一 |
| `nominal_coverage` | CHECK = 0.8 |
| `lower_logret`、`upper_logret` | REAL，CHECK 下緣 ≤ 上緣 |
| `sigma_daily` | REAL；CHECK 只有 B 非 null |
| `q_low`、`q_high`、`sample_size` | `sample_size` ≥ 250 |
| `return_basis` | CHECK = 'price_return' |
| `as_of_close` | TEXT |
| `price_source` | TEXT |
| `input_first_date`、`input_last_date` | CHECK `input_last_date = as_of` |
| `input_count`、`history_session_diff` | INTEGER |
| `input_sha256` | 逐行 `YYYY-MM-DD,close\n` 的 sha256 |
| `created_at`、`late` | store 時鐘決定，不是參數 |

`UNIQUE(symbol, as_of, horizon_sessions, method_version)`。第一版沒有除權息，不建 `adjustment_events_json`。

**`return_range_outcome`**：`record_id`（PK、FK）、`due_date`、`origin_close`、`due_close`、`realised_logret`、`inside`、`miss_side`（`below`／`above`／null）、`interval_score`、`void_reason`（`data_gap`／`origin_missing`／`bad_bar`／null）、`settled_at`、`settle_input_sha256`。CHECK：作廢時數值欄與 `inside` 全為 null；未作廢時全部非 null，但 `miss_side` 只在 `inside = 0` 時非 null。

**`return_range_run`**（執行結束時寫一列）：`run_id`、`started_at`、`finished_at`、`outcome`、`candidate_as_of`、`records_written`、`outcomes_written`、`missed_sessions`、`reason`（固定英文代號）。
`outcome` ∈ `ok`、`no_new_session`、`inputs_not_ready`、`data_quality_failed`、`insufficient_history`、`error`。

- 三張表各有 `BEFORE UPDATE`、`BEFORE DELETE` 的 `RAISE(ABORT, 'append-only')`。
- 程式不得出現 `OR REPLACE`、`ON CONFLICT`。
- WAL 只經 `enable_wal`；路徑只經 `resolve_db_path()`。

### 4. 建表與備份（`schema.py`）

```python
def ensure_schema(db_path: Path, *, now: datetime) -> Path | None   # backup path, or None when present
```

1. 三張表都在：回 `None`，不備份。只有部分存在：拋例外，不自動補建。
2. 都不在：`sqlite3.Connection.backup()` 寫到 `<db_path.parent>/backups/stock-desk-before-return-range-<UTC>.db.tmp`；`integrity_check` 為 `ok` 後改名為 `.db`；再於單一 `BEGIN IMMEDIATE` 建全部物件。
3. 備份任一步失敗：刪掉 `.tmp`、拋例外、不建表。log 不得含持股內容。

### 5. 每日 job（`job.py`）

```python
def record_return_ranges[R](
    store: ReturnRangeStore, *,
    load_index: IndexLoader[R], resolver: R,
    has_session: Callable[[date], bool],
) -> RunResult
```

- 沒有日期、`as_of` 或時鐘參數；時鐘只在 store 建構時注入（測試用）。
- 參數名用 `load_index`，不用 `load_benchmark`，避免與 ADR-0030 的接線測試相混。

順序：
1. `ensure_schema`。
2. `load_index(resolver, market="TW", start=date(2017, 7, 3), end=台北今天)`。無日線：`inputs_not_ready`。
3. 用 `is_final("TW", bar.date, bar.as_of)` 篩出定案日線。
4. 依 ADR D-6 檢查品質；不成立就記 `data_quality_failed`，**結算與寫新紀錄都不做**。
5. 結算到期紀錄。
6. t ＝ 最新定案日線日期，依序判斷：
   - 台北今天已過 15:00，t 不是今天，而且今天的日線未定案或 `has_session(今天)` 為真：本輪結果為 `inputs_not_ready`。若 t 尚未記錄，仍照第 7 步補記，並由 `late` 判定是否計入。
   - 今天沒有任何開市佐證：照第 7 步；t 已記錄就是 `no_new_session`。
   - t 早於帳內最後預測日：`data_quality_failed`。
7. 計算三個方法，在同一交易寫三列與 run 列。

其他規則：
- `late` 界線：`next_weekday(t)` 的 09:00 Asia/Taipei；`created_at >= 界線` 為 1。
- `missed_sessions`：上一個預測日與 t 之間的定案日線數（兩端不含）；第一次為 0。
- 發生例外：表已存在時記 `error` 一列，再往外拋給 `_guarded`。
- log 只含結果代號、日期與筆數，不含上下緣。

結算（逐筆未結算紀錄）：
- 找 `as_of` 的位置 p。p＋5 存在，而且 p＋6 也存在（即再多一根定案日線），才進入結算。
- `(as_of, due_date]` 內沒有日線的平日，若 `has_session(d)` 為真就是已知缺口；期間內有壞值也不結算。
- `realised_logret` ＝ `log(close[p+5] / close[p])`；`inside` ＝ 下緣 ≤ 報酬 ≤ 上緣。
- `as_of` 起滿 30 個日曆日仍不能結算，寫作廢。找不到 `as_of` 日線用 `origin_missing`。

scheduler 接線：
- 模組層級 import；`load_index` 傳 `load_market_benchmark` 本身，`resolver` 傳 `get_index_resolver()`，`has_session` 傳 `get_price_bar_cache().market_has_session("TW", d)`（它預設排除示範資料）。
- `OrTrigger` 三個平日時點、`max_instances=1`、`coalesce=True`、`misfire_grace_time=900`、`next_run_time=started + 3 分鐘`，包在 `_guarded` 內。

### 6. API

```json
{
  "symbol": "TAIEX", "status": "ok", "as_of": "YYYY-MM-DD",
  "horizon_sessions": 5, "nominal_coverage": 0.8,
  "lower_return": 0.0, "upper_return": 0.0,
  "return_basis": "price_return", "method_version": "ewma-fhs-1.0",
  "validation_status": "unconfirmed", "sample_size": 500,
  "track_record": {
    "source": "forward", "n_daily": 0, "n_void": 0, "n_late": 0, "missed_sessions": 0,
    "inside_ratio": null, "ci95": null, "first_as_of": null, "last_as_of": null
  },
  "last_run": {"finished_at": "...", "outcome": "ok", "reason": null}
}
```

- `status` ∈ `ok`、`no_record`、`stale_data`、`unsupported_symbol`。非 `ok` 時上下緣為 null。
- 只接受 `TAIEX`，其他代號回 200 與 `unsupported_symbol`。
- `stale_data`：`as_of` 早於 `TW_POLICY.latest_completed_session(now)`。國定假日也會顯示過期，屬保守結果。
- `lower_return` ＝ `expm1(lower_logret)`。
- `n_daily` 只算候選方法、`late = 0`、已結算且未作廢的紀錄。

### 7. 等價鎖定（golden test）
1. `taiex_close_20170703_20261215.csv`：用 `scripts.replay_eval.twse_raw` 的 `load_taiex`、`longest_contiguous`、`restrict`，照 `run_range_eval.py` 的 `load()` 從官方月檔產生。欄位 `date,close`，恰好 2,306 列。
2. `golden_h5_80_taiex.csv`：從 `out/daily_h5_80.csv` 原樣抽出 `symbol == TAIEX` 的列，恰好 1,987 列。
3. 兩檔的 sha256 以常數釘在測試中；來源說明寫明原始檔路徑、`range_lib.py` 的 sha256 與產生指令。
4. 對 1,987 個預測日全部重算，不抽樣：
   - 三個方法的上下緣（乘 100）與 CSV 相差 ≤ 0.000501。CSV 只有三位小數，多出的 0.000001 只容納浮點誤差。
   - 實際報酬 `y` 同樣容差；到期日完全相同；`hit_C`、`hit_A`、`hit_B` 完全相同。
5. 差異超過容差時停下回報，不得放寬容差或改 CSV。

### 8. 測試清單

| 類別 | 必測 |
|---|---|
| 不偷看未來 | 至少 60 個 t：序列截到 t 的結果，與全序列相差 ≤ 1e-12 |
| | 同一批 t：t 之後換成亂數，結果不變 |
| | 偵測有效性：在測試內把波動改用 t＋5，上述檢查必須失敗 |
| | job 層：加入一根未定案日線，紀錄內容不變；`input_last_date = as_of` 由 DB 強制 |
| 冪等 | 同日跑兩次、重啟後再跑，都只有三列；第二次為 `no_new_session` |
| | 寫到第二列時注入失敗，三列全部回滾 |
| 休市與延遲 | 平日休市、週末、連假：不寫新紀錄 |
| | 當天未定案：`inputs_not_ready`；下一時點定案後可寫 |
| | 漏跑三天：只寫最新一天，`missed_sessions` 正確，不回填 |
| `late` | 下一個平日 08:59:59.999999 為 0，09:00:00 為 1；星期五對應星期一 |
| 降級 | D-6 每一項各一個；樣本 249 筆與 250 筆；只剩短快取時判為歷史不完整 |
| 對答案 | 恰好第 5 根時不結算，第 6 根出現才結算；連假時以交易日計 |
| | 等於下緣或上緣算在內；`miss_side` 兩側各一 |
| | 已知缺口先不結算，第 30 天作廢；結算只寫一次 |
| 資料表 | UPDATE／DELETE 被拒；每個 CHECK 至少一個反例 |
| 備份還原 | 備份失敗時沒有建表；備份檔 `integrity_check` 為 ok，且含尚未寫回的 WAL 資料 |
| | 合成 DB 完整演練：建表、寫資料、依 README 還原，持股與設定等於備份當時 |
| | 舊表的結構與列在建表前後不變 |
| API | 四種 `status`；表不存在時不建表；schema 沒有機率、勝率、目標價類欄位 |
| 邊界 | ADR D-2 雙向可達性；只有兩個允許的 importer；INSERT 只在 `store.py` |
| | 既有的 forecast、C-15、sqlite 邊界測試不改就全過 |
| scheduler | job id、三個時點、時區、啟動執行；job 失敗不影響其他 job |

全部用注入時鐘、`tmp_path` 與假的取數函式，不連網。

### 9. 不在範圍
畫面、文案；0050、2330；1 日、20 日、50% 區間；歷史回填；涵蓋率比例、區間與「近期失準」提示；歷史除權息匯入；修改快取或定案規則；接入建議卡、排程台、警示。

### 10. 驗收條件
1. golden test 全部通過：2,306 列輸入、1,987 個預測日。
2. 第 8 節全部通過，CI 綠燈，`test_scheduler.py` 以外的既有測試沒有修改。
3. 第 1 節的零差異清單以 `git diff` 證明。
4. qa-reviewer 通過，並親自重跑備份還原演練。
5. PR 附兩個 fixture 的 sha256 與產生指令，並註明「真實 Yahoo 資料未驗證」（若環境無法連線）。
6. 合併時點符合 C 節第 1、2 點。

### 11. 估計工作量
- 規模：中。產品程式約 600～750 行，測試約 700～900 行；建議一個 PR、三個 commit：計算與 golden → 資料表與 job → API 與 README。
- 由 agent 執行，不以人日計。依我的輸出速度，寫出這個量約 3～4 分鐘；測試、除錯、審查與 CI 的時間沒有依據，不估。

---

# C. 風險與待決事項

**擋合併，不擋開工**
1. **coordinator**：RC-2253 第 3 點規定，送出啟動步驟後到 CEO 回報前，不得推送動到 `apps/stock-desk/` 的 commit。合併須在 CEO 回報之後，且不在 ADR-0030 的「預檢到登記完成」期間。若 CEO 已跑過管線驗收，結果要註記失效。
2. **風控**：確認 quant F 節第 1 點，即記錄區間與實際報酬不觸及 RC-130 與 ADR-0030 的凍結。架構上兩者已隔離；這是語意判斷，不由我認定。

**待決，附建議**

3. **CEO**：核可 ADR-0050。
4. **quant**：是否同意 1% 的歷史筆數容差、晚一個交易日結算，以及取數起點改為 2017-07-03。建議同意；不同意請在開工前提出。
5. **coordinator**：quant 建議同時記錄 1 日區間，你的定案只寫 5 日，草稿照你的定案。過去的日子補不回來，1 日的不重疊樣本累積也快得多（quant 估每年約 244 筆對 49 筆），所以**建議一起記**。資料表已允許，但要補一份 1 日的 golden 對照。

**已知風險**

6. Yahoo 的加權指數歷史是否齊全、是否等於官方收盤，沒有實測。若差超過 1%，帳會一直是 `data_quality_failed`、不寫任何紀錄。上線後第一次執行要看 `last_run`。
7. 13:30～15:00 載入造成的缺日，頻率未知。若達到 ADR 的失效條件，由 data-engineer 評估修改快取規則（屬 ADR-0009）。
8. 自動備份只在建表前做一次，不能取代定期備份。還原只在合成資料上演練，沒有在 CEO 的電腦演練過。

## 驗證範圍
- **全文讀過**：
  - 研究：quant 規格與交件摘要、`range_lib.py`、`run_range_eval.py`、官方除權息 README。
  - 決策：ADR-0001、ADR-0030、RC-2250～2258、個人使用版 PRD。
  - 程式：`scheduler.py`、`main.py`、`services/index.py`、`data/` 的 `service`、`cache`、`freshness`、`session_calendar`、`sqlite_util`，`forecast/` 的 `__init__`、`recorder`、`schema`，`outlook/` 的 `__init__`、`inputs`，`dividends/store.py`、`api/deps.py`。
- **只讀片段**：ADR-0025 D-6、ADR-0002、README 備份段、`yfinance.py`、`results.json` 開頭、相關邊界測試、追蹤清單的搜尋結果。
- **搜尋範圍**：對 `backend/tests` 做過幾次關鍵字搜尋，沒有對整個 `apps/` 遞迴搜尋內容。
- **沒有做**：沒有執行任何指令或測試；沒有讀 `.env*`、`*.db`；沒有連網；沒有改檔；沒有查 CI 與遠端狀態。
- **從既有輸出核對**：2,306 筆來自 `results.json`；1,987 筆由 `daily_h5_80.csv` 計數。

## 交接
- **tech-writer**：A 節落檔為 `docs/adr/0050-…md`，狀態 `proposed`。
- **dev-lead**：B 節，ADR 核可後開工。
- **coordinator**：C 節第 1、2、5 點。
