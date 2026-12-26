# 區間預測紀錄帳（ADR-0050 第二段）七項裁定

- 審查者／交件者：tech-architect
- 日期：2026-12-26
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# 區間預測紀錄帳（ADR-0050 第二段）七項裁定

- 依據：讀 worktree `agent-a3d9cfc9b34634ca8` 的 `schema.py`、`store.py`、`job.py`、`scheduler.py`（節錄）與相關測試。
- 唯讀，沒有執行任何測試，也沒有改檔。

## 評估摘要

| # | 事項 | 裁定 |
|---|---|---|
| 1 | 不設 `misfire_grace_time=900` | **接受**。改任務單，不改既有測試 |
| 2 | `BEFORE INSERT` 防覆寫 trigger | **接受**，補進 ADR |
| 3 | 自行決定的五點 | **接受**；第二點的作廢條件依第 4 項修正 |
| 4 | 歷史有一個壞值，整個 job 停止結算 | **不接受停止結算**；**接受停止寫新紀錄** |
| 5 | `_write` 改名 `_transaction` | **接受** |
| 6 | RC-2267 第 7 點的比對 | 新增一支只讀比對程式。產品來源主機是 `query1.finance.yahoo.com`，雲端先前被擋，**需 CEO 二選一** |
| 7 | ADR-0030 證據失效 | 列成合併檢查項，見第 7 節 |

**合併前必修（dev-lead）只有第 4 項。** 其中含一個交件沒提到的問題：電腦關機超過 30 天，或 Yahoo 長期失敗時，本來還能結算的紀錄會被永久作廢。

---

## 1. `misfire_grace_time`：接受不設

**依據**
- 測試檔頭寫明 T-1「only this job carries the 15-minute misfire grace」，來源是 ADR-0010 D-4（2026-10-03 修訂）。
- 同檔用這 900 秒計算 `data_refresh` 的執行時間範圍，確認它不撞到產業批次。
- ADR-0010 D-4 那一行很長，我只讀到後半段，沒看到「其他 job 不得設」的明文，所以「獨占」的依據是測試。
- `dividend_sync` 與 `forecast_record`（ADR-0030 補充九第 7 點 (d)）也都不設。
- ADR-0050 沒有提到 misfire，衝突只來自任務單第 5 節。

**實際影響**（預設寬限 1 秒，見 `work/reviews/2026-11-21-D-10心跳責任確認-devops-sre.md`）

| 情境 | 不設 | 設 900 秒 |
|---|---|---|
| 關機後再執行 `dev-up.bat` | 啟動 3 分鐘後跑一次 | 相同 |
| 睡眠跨過一個時點，在下個時點前喚醒 | 下個時點補上 | 只有喚醒落在時點後 15 分鐘內才較早跑 |
| 睡眠跨過 22:20，前面時點也沒成功，隔天只喚醒、不重啟 | **那天缺紀錄，無法補** | 幾乎相同；只救 22:35 前喚醒 |
| 時點當下系統卡住超過 1 秒 | 該時點略過，等下一個 | 會跑 |

900 秒救不了真正的缺口（整晚睡眠），不值得為它放寬既有測試。喚醒後補跑若要處理，應與 `forecast_record` 的同類問題一起另案處理，不列入本批。

**任務單第 5 節**
- 原文：`` `max_instances=1`、`coalesce=True`、`misfire_grace_time=900`、`next_run_time=started + 3 分鐘` ``
- 改為：`` `max_instances=1`、`coalesce=True`、`next_run_time=started + 3 分鐘`；不設 `misfire_grace_time`（tech-architect 2026-12-26 裁定，沿用 APScheduler 預設） ``

## 2. 防覆寫 trigger：接受

- 只增不改是 D-3 的要求。`INSERT OR REPLACE` 刪除舊列時，預設不會觸發 DELETE trigger，少了它就有漏洞。
- 它只收緊，不影響正常寫入。
- 後續：qa 確認三張表各有一個反例測試，`return_range_record` 要同時測 `id` 衝突與 UNIQUE 鍵衝突。

## 3. 五點自行決定：全部接受

| 點 | 理由 |
|---|---|
| 作廢列 `due_date` 為 null | D-5 寫明到期日「到期才知道，不預填」，且 DB CHECK 已強制 |
| `bad_bar`／`data_gap` 的歸類 | 語意清楚。`bad_bar` 要擴及壞收盤值，作廢時點依第 4 項修正 |
| `price_source` 以 `+` 連接 | 混用來源時全部列出，比只記一個誠實 |
| 缺 trigger 視為部分存在而拋例外 | 少了 trigger 就不再保證只增不改，停下來是對的 |
| 預測日早於帳內最後一日，一律 `data_quality_failed` | 這表示來源少了已記過的交易日，屬資料問題，不是「等待中」 |

## 4. 歷史壞值：停止結算不接受，停止寫新紀錄接受

**理由**
- **停止寫新紀錄**：D-6 明文規定，而且三個方法都用到全部歷史。維持不動。
- **停止結算**：與 D-5 第 3 點不一致。該點只看「期間內」的壞值，滿 30 天要作廢。結算只用到 6 根收盤，2018 年的一個壞值不該擋住今天的結算。問題出在我寫的任務單第 5 節第 4 步，不是 dev-lead 的錯。
- **另一個問題**：目前是否過期只看今天的日期。
  - 情境：電腦關 40 天後開機，Yahoo 當次又失敗，系統改用舊快取。
  - 結果：筆數檢查會通過，紀錄被寫成 `data_gap`；隔天資料回來也救不回。
  - `test_a_series_that_stopped_is_void_on_day_thirty` 正好把這個行為釘成預期。

**修正方向（只動 `job.py` 與 `tests/test_return_range_job.py`，不改表）**
1. `execute()` 的順序改為：算出 `problem` → 若為 `demo_data`，不結算、直接結束 → 結算 → 若仍有 `problem`，以 `data_quality_failed` 結束。`run` 表的 CHECK 已允許此時 `outcomes_written > 0`。
2. `settle()` 改用期間內檢查，而且要在取對數之前。範圍是 `[as_of, due_date]`，含預測日那根：
   - 收盤非有限值或 ≤ 0，或相鄰對數報酬絕對值 > 0.11：`bad_bar`；
   - 相鄰日線間隔 > 20 個日曆日：`data_gap`；
   - 既有的未定案與已知缺口檢查保留。
3. 作廢須四個條件都成立，否則繼續等：
   ```python
   deadline = record.as_of + VOID_AFTER
   expired = (
       bool(final)
       and today >= deadline
       and final[0].date <= record.as_of
       and final[-1].date >= deadline
   )
   ```
4. 測試：
   - `test_bad_input_neither_records_nor_settles`：只有 `demo_data` 維持 0 筆結算；其餘案例不寫新紀錄，但照常結算 3 筆。
   - `test_a_series_that_stopped_is_void_on_day_thirty`：改為第 30 天仍不作廢；資料恢復後正常結算。
   - 新增：期間內壞收盤先等待、滿 30 天記 `bad_bar`；快取起點晚於 `as_of` 時不作廢；期間外壞值仍可結算。

**代價**：來源若永久停止，紀錄會一直未結算。這屬於 ADR-0050 失效條件「指數資料來源更換」，屆時重審。

### ADR-0050 附加文字（接在檔尾，不改原文）

```markdown
## 補充二（2026-12-26，tech-architect 裁定第二段交件；與上文不同處以本節為準；CEO 可推翻）

1. **防覆寫（D-3 第 1 點）**：三張表另有 `BEFORE INSERT` trigger，鍵已存在時拒絕寫入，防止以 `INSERT OR REPLACE` 改寫舊列。任一資料表或 trigger 缺少，都視為部分存在：拋例外，不自動補建。
2. **品質檢查的作用範圍（D-6）**：D-6 不成立時不寫新紀錄，但仍結算到期紀錄。例外是輸入含示範資料，此時結算也不做。
3. **結算的品質條件（D-5 第 3 點）**：只看預測日到到期日（含兩端）的日線。
   - 收盤非正值或非有限值、相鄰對數報酬絕對值大於 0.11、日線一直未定案：`bad_bar`。
   - 已知缺口，或相鄰日線間隔超過 20 個日曆日：`data_gap`。
   - 有以上任一情形就先不結算。
4. **作廢時點（D-5 第 3 點）**：除了預測日起滿 30 個日曆日，當次取得的定案日線還須涵蓋預測日，且最新一根不早於第 30 日。不符合就繼續等，避免因關機或來源暫時失敗而永久作廢。找不到預測日的日線時記 `origin_missing`，同樣適用本點。
5. **作廢列**：`due_date` 與所有數值欄為 null。
6. **未結算數**：列出任何統計時，除作廢數外，也要列出滿 30 個日曆日仍未結算的筆數。
7. **`price_source`**：列出輸入序列用到的所有來源，以 `+` 連接。
8. **預測日倒退（D-4 第 3 點）**：最新定案日線早於帳內最後預測日時，記 `data_quality_failed`。
9. **排程**：不設 `misfire_grace_time`。睡眠跨過當天所有時點且之後沒有重新啟動時，該日缺紀錄，不補，計入缺日。
```

### 任務單第 5 節對應修改
- 第 4 步改為：「依 ADR D-6 檢查品質。含示範資料：記 `data_quality_failed`，結算與寫新紀錄都不做。其他不成立：先做第 5 步，再記 `data_quality_failed`，不寫新紀錄。」
- 結算末條改為：「作廢條件依 ADR-0050 補充二第 3、4 點。找不到 `as_of` 日線用 `origin_missing`。」
- 第 8 節「已知缺口先不結算，第 30 天作廢」後加：「（須符合補充二第 4 點）」。

## 5. `_write` 改名：接受

- 該測試以方法名稱 `_write` 找出繞過預測帳寫入入口的呼叫。新 store 與預測帳無關，原先是同名誤中。
- 改名不影響保護力：`app.return_range` 到不了 `app.forecast`，另有邊界測試守著。
- 不改測試是對的，沒有後續動作。

## 6. RC-2267 第 7 點：同日收盤與區間比對

**已確認的事實**
- 產品來源：`load_market_benchmark` → `^TWII` → `_default_index_resolver` → `YFinanceProvider.get_index_daily_bars`。主機是 **`query1.finance.yahoo.com`**，路徑 `/v8/finance/chart/`（`yfinance.py:138`）。
- 雲端在 11-19 有兩次紀錄都是代理回 403。今天的狀態未查。
- 官方資料不必再抓：分支內已有 2,306 筆收盤與 1,987 個預測日的 golden。

**比對程式**：`apps/stock-desk/backend/scripts/compare_index_source.py`（data-engineer 寫，qa 審）
- 直接呼叫 `YFinanceProvider().get_index_daily_bars("^TWII", 2017-07-03, 2026-12-15)`。不經快取，不開任何 DB，不讀 `.env`。
- 輸出（只有計數與差距，**不印指數數值、不印區間上下緣**）：
  1. 兩邊筆數，以及只有一邊有的日期。
  2. 同日收盤差距（bp）：最大值、第 99 百分位、大於 1 與大於 10 的筆數、差距最大 10 天的日期與絕對差。
  3. D-6 是否通過、筆數差。
  4. 三個方法的上下緣差距（百分點）：可比預測日數、最大值、第 99 百分位、大於 0.01／0.05／0.1 的筆數。
  5. 到期日不同的筆數、落在區間內外判定不同的筆數（不輸出比例）。
  6. 程式 commit、fixture sha256、取數時間。
- 取數失敗就印失敗並以非 0 結束，不改用其他來源。
- 判讀：quant 在執行前先寫好標準。我只定一條硬條件：**D-6 不通過就不得合併**，因為帳會永遠寫不出紀錄。
- 兩個來源本來就不同，所以**不論結果多接近，都不得宣稱與研究等同**。
- 存放：摘要存 `work/research/<執行日>-指數來源比對/summary.json`，判讀存 `work/reviews/`。Yahoo 原始資料不 commit。

**在哪裡做（需 CEO 二選一）**

| 方案 | CEO 要做的事 | 評估 |
|---|---|---|
| **A. 雲端環境放行 `query1.finance.yahoo.com`（建議）** | 改一次網路設定 | 之後由 coordinator 執行，不碰 CEO 的電腦；也能用於 N-83。等同既有決策包 #49 的 (b) |
| B. 在 CEO 電腦上執行 | 下次照常執行 `dev-up.bat`，把結尾幾行截圖回傳 | 他的電腦連得到 Yahoo，雲端連不到。沒有新增指令，但要多傳一張圖，也要改啟動檔 |

- **不得**改用其他代理、鏡像或 CI 繞過雲端的網路限制。
- **方案 B 的做法**：
  1. 等 CEO 首次啟動回報之後，先合併一個小 PR，只含 `methods.py`、golden 與 fixture、比對程式，以及 `dev-up.bat` 結尾一段。不含資料表、job 與 scheduler。
  2. 那一段要有逾時，失敗不影響啟動；取得結果後移除。由 devops-sre 負責。
  3. 拿到比對結果後，才合併紀錄帳本體。
- **首次啟動當天不能順便做**：RC-2253 規定送出步驟後到 CEO 回報前，不得推送動到 `apps/stock-desk/` 的 commit。
- **先送風控確認三點**：
  1. #49 原有「等 CEO 回覆 #52 第 2 項」的限制，是否適用這次比對；
  2. 方案 B 先合併純計算的小 PR，是否符合 RC-2267 第 7、10 點；
  3. 輸出欄位是否符合「不輸出重放期內數值」。

## 7. ADR-0030 證據失效：合併檢查項

範圍是整個 `app/`（ADR-0030 補充六第 6 點 (d)、補充七附記三第 1 點），所以本批一合併就觸發。

| # | 檢查項 | 負責 | 時點 |
|---|---|---|---|
| M-1 | 書面確認不在「登記預檢到登記完成」之間（#156）。在期間內就不合併 | coordinator | 合併當下 |
| M-2 | 查 CEO 是否已回貼真實資料管線驗收。有：在該紀錄加註「自本次合併 commit 起失效，須在新 head 重跑」。沒有：記「無既有證據，不適用」。我看到的較早紀錄是尚未回貼，今天的狀態要重查 | coordinator | 合併當下 |
| M-3 | 追蹤清單登記一列：登記恢復時，先在新 head 重跑管線驗收，再更新登記檔的 `app/` tree id 常數 | coordinator | 合併同日 |
| M-4 | 更新 `scripts/cg2_register.py` 的常數，值取登記前最終 head 的 `git rev-parse HEAD:apps/stock-desk/backend/app` | devops-sre 改，qa 核對 | **登記恢復時才做**。`product/stock-desk` 的 `backend/scripts/` 目前沒有這個檔；ADR 記載它在 `feat/nm5-cg2-registration` |
| M-5 | 附 `app/{forecast,outlook,dirdef}` 與 `uv.lock` 零差異證明（三個點的 diff） | dev-lead 附，qa 核對 | PR |
| M-6 | 不得改 ADR-0030 的規則檔、定義物件與已登記雜湊 | qa | PR |

**其餘合併前置**
- 第 4 項修正完成；合入最新 `origin/product/stock-desk` 後，**完整全套重跑**並通過 CI。目前最終程式沒有全套通過的紀錄。
- qa 完整審查，並親自重跑備份還原演練。
- 第 6 項比對完成並判讀。
- CEO 首次啟動回報。
- README 還原步驟與更新前備份步驟送風控。

---

## 對實作的約束（qa 可逐條檢查）
1. `return_range_record` 沒有設 `misfire_grace_time`，且 `test_scheduler_data_refresh.py`、`test_forecast_bootstrap.py` 零差異。
2. 三張表各有 UPDATE、DELETE、INSERT 三個防護 trigger 與反例測試。
3. 除示範資料外，期間外的壞值不影響結算；D-6 不成立時新紀錄恆為 0。
4. 最新定案日線早於 `as_of + 30 天`，或最早一根晚於 `as_of` 時，不得寫作廢。
5. `schema.py` 的三張表定義不因本次修正而改變。
6. 比對程式不開 DB、不寫快取，輸出不含指數數值與區間上下緣。

## 下一步
1. **coordinator**：把「補充二」與任務單修改落檔；向 CEO 提第 6 項的二選一（題目先送風控）。
2. **dev-lead**：依第 4 項修正 `job.py` 與測試。
3. **data-engineer**：寫比對程式；**quant** 先寫判讀標準。
4. **risk-compliance-officer**：確認第 6 項三點，並知悉第 4 項改了作廢條件（牽涉 RC-2267 第 8 點的作廢數）。
5. **qa-reviewer**：修正後做完整審查。

## 未查證
- 沒有實測睡眠喚醒的行為，1 秒預設值引用既有文件。
- Yahoo 的加權指數歷史是否齊全、是否等於官方收盤，仍然未知，正是第 6 項要回答的。
- 沒有讀 `feat/nm5-cg2-registration` 分支的內容。
