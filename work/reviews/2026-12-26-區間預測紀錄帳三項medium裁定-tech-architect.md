# 區間預測紀錄帳 qa 三項 medium 裁定

- 審查者／交件者：tech-architect
- 日期：2026-12-26
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# 區間預測紀錄帳 qa 三項 medium 裁定（tech-architect，2026-12-26）

唯讀，沒有執行測試，也沒有改檔。路徑基準 `W` = `/home/user/AICompany/.claude/worktrees/agent-a3d9cfc9b34634ca8/apps/stock-desk/backend`。

## 評估摘要

| 項 | 裁定 |
|---|---|
| **M-a** | **qa 說的時段偏大。** 13:30 前取到的當日日線會被丟掉，不進快取，實際窗口是 13:30～15:00，ADR 原寫的時段正確。**合併前必修一小處**：本 job 在這個窗口不取數。其他頁面觸發的部分延後，寫明處理門檻 |
| **M-b** | 成立。**合併前修**：欄位只增不改，寫錯不能更正，修法只有幾行。不改表。統計時另行對帳 |
| **M-c** | 成立，違反 RC-2267 第 9 點。**合併前必修**，不改表 |
| **low** | `__init__.py` 與 scheduler 註解合併前改；README 提醒併入 M-10 送風控；其餘延後 |

三項都只動 `app/return_range/job.py` 與測試。`app/data/**`、`app/services/index.py`、`app/api/deps.py`、`schema.py` 零差異。

---

## 1. M-a：盤中取數

### 路徑核實
- `W/app/data/service.py:950` 對每次 live 結果呼叫 `_without_unfinished_session`（961～977 行），丟掉晚於 `latest_closed_session` 的日線。台股界線是 13:30（`freshness.py:133`）。
- 既有測試 `W/tests/test_service.py:991` 釘住「盤中日線丟掉且不進快取」，1011 行釘住「收盤後、15:00 前保留」。
- 指數走同一個 service（`deps.py:178`），所以同樣適用。

| 取數時間 | 結果 |
|---|---|
| 13:30 前 | 當日日線不進快取。17:10 判定缺今天，會重新取數，**不缺紀錄** |
| **13:30～15:00** | 當日日線以未定案時間戳進快取。之後 layer 0 認為已有最新交易日，三個時點都是 `session_not_final`，**當日缺紀錄** |
| 15:00 後 | 已定案，正常 |

### 窗口內何時才會真的取數
昨天的日線已在快取時，layer 0 直接用快取，不取數。因此只有三種情況會中：
1. 快取缺前一個交易日，例如前一晚沒開機，隔天在窗口內才第一次載入。
2. 已記錄的涵蓋起點不夠早。首次安裝時，本 job 要 2017 年起的資料，**在窗口內啟動必中**。
3. 其他台股序列已有當日日線（`service.py:826-837`），例如 14:30 新查一檔股票後再開訊號頁或排程台。

**常見程度**：「盤中一直開著產品」本身不會天天中，早上取數無害，下午通常用快取。實際頻率沒有資料，要靠 `return_range_run` 觀察。

### 方案比較

| 方案 | 優點 | 缺點 | 對前瞻紀錄可信度 |
|---|---|---|---|
| (i) 強制重抓尾段 | 也能救回其他頁面觸發的情況 | 目前沒有 force-refresh 參數。加參數要改 `app/data`；另組 `cache_first=False` 的服務則牴觸 ADR-0009 D-4 | 缺日最少，值仍是定案收盤 |
| **(ii) 本 job 在窗口內不取數（採用）** | 只改 `job.py`；不影響其他功能 | 救不了其他頁面觸發的情況；窗口內啟動時，結算延到下次執行 | **不損失有效紀錄**：平日 09:00 後才寫的前一日紀錄本來就是 `late`，不計入 |
| (iii) 維持現狀，只更正文件 | 不用改 | 首次安裝在窗口內啟動時，第一天必缺 | 自己造成可避免的缺日 |

- (ii) 也能救回首次安裝：即使其他頁面先抓了較短的範圍，17:10 時涵蓋起點仍不夠早，本 job 會整段重抓，當日日線就變成定案。
- **殘留風險**：情況 1、3 由其他頁面觸發時，仍會缺一天。大波動日可能較常查看產品，所以缺日未必隨機。統計時要把這類缺日分開列出。
- **延後項的處理門檻**：CEO 電腦上任 20 個平日內，有 2 日以上「當日最後一次執行為 `session_not_final`，且當日未留下紀錄」，就另案做 (i)，並先修訂 ADR-0009。

### 修正
在 `execute()` 取數之前（`ensure_schema` 之後，所以首次啟動照常備份與建表）：
```python
if today.weekday() < 5 and TW_POLICY.session_close <= local.time() < TW_POLICY.publish_cutoff:
    return self._finish("inputs_not_ready", "before_publish_cutoff")
```
時間常數引用 `TW_POLICY`，不複製。

---

## 2. M-b：`missed_sessions` 低估

**成立。** Yahoo 把某日改成 null 後，那天可能沒有日線，也可能留下舊的未定案日線。兩者都不在 `final` 裡，所以不會被數到。

**做法**：計算「上一個預測日與 t 之間（兩端不含）」下列日期的聯集：
```python
seen = {bar.date for bar in final[:-1]} | series.unfinished
# plus weekdays d in (last, as_of) where self._has_session(d)
```
第一次仍為 0。需把 `series` 傳進 `_record`。

- **不改表**：欄位型別與 CHECK 都不變，只修正算法。
- **統計時仍要對帳**：此欄只反映寫入當下的證據，也不含最後一筆之後的缺日，不得直接加總。規則見補充三第 3 點。
- **兩天報酬被當成一天**：不擋合併。2026-12-15 之後的缺漏，D-6 的筆數檢查看不到。帳內有 `input_count`，日後可對帳。是否排除由 quant 在統計規格中決定。

---

## 3. M-c：來源失敗記成正常

**成立。** 整晚斷網、又沒有當日其他台股日線時，會記 `no_new_session`，INFO，沒有原因。這就是 RC-2267 第 9 點禁止的「顯示成正常」，而且 run 表不能事後更正。

**如何區分**（欄位在 `LoadedBenchmark` 都已有）：

| 情況 | `status` | `is_within_ttl` | `reason` | 判定 |
|---|---|---|---|---|
| 剛取數成功 | `backup` | None | 無 | 正常 |
| 快取已有最新應有交易日 | `cached_stale` | True | 不論 | 正常 |
| 休市冷卻期（剛問過，沒有新的） | `cached_stale` | False | **None** | 正常 |
| 取數失敗，或失敗後的冷卻期 | `cached_stale` | False | **有值** | **失敗** |

```python
source_failed = (
    loaded.status is DataStatus.CACHED_STALE
    and not loaded.is_within_ttl
    and loaded.reason is not None
)
```
- 只看 `reason` 有沒有值，不比對中文字面。多來源拼接也會帶 `reason`，但指數只有 Yahoo 一個來源；真的發生時會誤判為失敗，屬保守方向。
- `source_failed` 優先於 `session_not_final`。結果一律是 `inputs_not_ready`、reason `source_failed`、WARNING。
- 若 t 尚未記錄，仍照寫三列，`late` 照判，但結果不得是 `ok`。這和既有 `waiting` 的處理相同，現有 CHECK 已允許。
- 結算照常。`no_bars`、`data_quality_failed` 的優先順序不變。
- **殘留限制**：取數成功但 Yahoo 還沒有今天的資料、又沒有其他佐證時，無法和休市區分，仍記 `no_new_session`。統計時再對帳。

---

## 4. low 項

| 項目 | 裁定 |
|---|---|
| `__init__.py` 寫 proposed、模組清單不全 | **合併前改**：改為 accepted，列出四個模組 |
| `scheduler.py:758-759` 註解不實 | **合併前改**：`A missed point is covered by the next one, except 22:20: see ADR-0050 supplement 2, point 9.`（依行寬折行） |
| README 還原提醒 | **合併前，併入 M-10 送風控定稿**。建議在「備份之後新增或修改的…都會遺失」前加：「若你有較新的手動整套備份，請優先用那一份。這份自動備份只在第一次建表前做一次，不會更新。」 |
| 建表持續失敗會累積備份檔 | 延後。發生時 log 有例外；自動刪備份的風險更高 |
| 缺口偵測依賴其他序列佐證 | 延後，已在補充三揭露 |
| 滿 30 日未結算的分原因列數 | 延後，由統計規格處理 |

---

## 5. ADR-0050 追加文字（接在檔尾）

```markdown
## 補充三（2026-12-26，tech-architect 裁定 qa 完整審查三項 medium；與上文不同處以本節為準；CEO 可推翻）

1. **未定案日線的影響範圍（Consequences「13:30～15:00」一點的補充）**：
   - 時段維持 13:30～15:00。13:30 前取得的當日日線會被資料層丟棄，不進快取，不會造成缺日。
   - 窗口內只有真的向來源取數才會受影響：快取缺前一交易日、已記錄的涵蓋起點不夠早，或其他台股序列已有當日日線。
   - 本 job 在平日 13:30（含）～15:00（不含）不取數、不結算、不寫紀錄，記 `inputs_not_ready`／`before_publish_cutoff`。此時能寫的只有前一交易日，且必為 `late`，所以不損失可計入的紀錄。建表前備份與建表照常。
   - 其他頁面在窗口內取數造成的缺日仍會發生，不補。CEO 電腦上任 20 個平日內，有 2 日以上「當日最後一次執行為 `session_not_final` 且當日未留下紀錄」時，另案評估強制重抓尾段，並先修訂 ADR-0009。
2. **`missed_sessions`（D-4 第 6 點）**：上一個預測日與 t 之間（兩端不含），有加權指數日線（不論是否定案）或有其他台股真實日線佐證的日數；第一次為 0。它只反映寫入當時的證據。
3. **統計的缺日數**：
   - 不得直接加總 `missed_sessions`。須在統計當下，從第一筆預測日到截止日逐日對帳，分列：準時紀錄、`late`、缺日、無法判定的平日（沒有任何開市佐證，可能是休市，也可能是資料缺漏）。
   - 缺日盡可能依 `return_range_run` 分列原因，並揭露缺日未必隨機發生。
   - 2026-12-15 之後的輸入缺漏不在 D-6 筆數檢查範圍內，須以 `input_count` 對帳。受影響紀錄如何處理，由 quant 在統計規格中先寫定。
4. **來源失敗（D-4 第 4、5 點）**：取數失敗而改用未達最新交易日的快取時，記 `inputs_not_ready`／`source_failed`，不得記 `no_new_session` 或 `ok`。此時若 t 尚未記錄，仍照寫並判定 `late`。來源剛確認過沒有新日線的冷卻期不算失敗。
5. **已知限制**：取數成功但來源尚無當日日線，又沒有其他台股佐證時，無法與休市區分，仍記 `no_new_session`；由第 3 點的對帳揭露。
6. 以上不改任何資料表欄位或 CHECK。
```

## 任務單第 5 節對應修改
- 第 1 步後加：「1a. 平日 13:30（含）～15:00（不含）：記 `inputs_not_ready`／`before_publish_cutoff` 並結束，不呼叫 `load_index`（補充三第 1 點）。」
- 第 6 步第一項前加：「來源失敗（補充三第 4 點）：本輪結果為 `inputs_not_ready`／`source_failed`，優先於 `session_not_final`；t 尚未記錄時仍照第 7 步補記。」
- `missed_sessions` 一條改為：「依補充三第 2 點；第一次為 0。」

---

## 6. 合併前必修（dev-lead 派工範圍）

**可動的檔案**：`app/return_range/job.py`、`app/return_range/__init__.py`、`app/scheduler.py`（只改註解）、`tests/return_range_helpers.py`、`tests/test_return_range_job.py`；必要時 `tests/test_scheduler_return_range.py`。

1. 窗口內不取數（第 1 節）。
2. `missed_sessions` 新算法（第 2 節）。
3. `source_failed`（第 3 節）。`IndexBars` Protocol 加 `status`、`is_within_ttl`、`reason`；測試的 `Loaded` 預設為 `BACKUP`、None、None。
4. 兩處文字修正（第 4 節）。

**測試**
- **窗口**：13:29:59 照常執行；13:30 與 14:59 為 `before_publish_cutoff`，且 `world.calls` 沒有增加；15:00 照常；週六 14:00 不受限。`test_before_the_publish_cutoff_today_is_not_expected` 現在釘住 14:59 為 `no_new_session`，須改。
- **M-b**：中間一天完全沒有日線但有佐證，計入；中間一天只有未定案日線，計入；平日休市不計。
- **M-c**：第 3 節表格四種情況各一；失敗時若 t 未記錄，寫三列且結果不是 `ok`；失敗時 log 為 WARNING。
- **整合測試（補 qa 指出的缺口）**：真的 `PriceBarCache`、`MarketDataService`（`cache_first=True`）、`IndexSeriesService` 與 job，只換掉 provider 和時鐘：
  - 10:00 取數，17:10 正常寫入當日；
  - 14:00 由其他呼叫取數（涵蓋起點已足），17:10 為 `session_not_final`，釘住已知限制；
  - 首次安裝 14:00 啟動，17:10 正常寫入；
  - provider 整晚失敗，為 `source_failed`。
- 檢查 `test_scheduler_return_range.py` 的接線測試是否用真實時間。若是，須固定時鐘，否則在台北 13:30～15:00 跑 CI 會失敗。

## 對實作的約束（qa 逐條檢查）
1. `app/data/**`、`app/services/index.py`、`app/api/deps.py`、`app/return_range/schema.py` 對 `4cdb0cd5` 零差異。
2. 窗口內 `load_index` 呼叫次數為 0，但 run 表有一列。
3. 時間界線只引用 `TW_POLICY`，沒有新的時間常數。
4. 來源失敗的判斷不比對 `reason` 的文字內容，log 也不輸出該文字。
5. `source_failed` 時結果不得為 `ok` 或 `no_new_session`。
6. 沒有新增日期或時鐘參數。

## 下一步
1. **coordinator**：補充三與任務單修改落檔；派 dev-lead。
2. **qa-reviewer**：覆核修正，並確認 M-a 時段更正（依據 `service.py:961-977` 與 `test_service.py:991`）。
3. **risk-compliance-officer**：知悉 M-c 的處理與第 5 點殘留限制（RC-2267 第 9 點）、缺日對帳規則（第 8 點）；README 提醒隨 M-10 定稿。
4. **CEO**：不必避開特定時段啟動，沒有新增操作。

合併仍須完成 M-1～M-13。修正後要重跑全套，先前的 13563 passed 不能沿用。

## 未查證
- 沒有實測 Yahoo 在 13:30～15:00 是否回傳當日日線，也不知道 17:10 前是否一定有定案值。
- 窗口內取數的實際頻率沒有資料。
- 上述行為都由讀碼推得。
