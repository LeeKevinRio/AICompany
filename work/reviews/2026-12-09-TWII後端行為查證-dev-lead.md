# ^TWII 後端行為查證

- 審查者：dev-lead
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

`/api/bars/^TWII?market=TW` 不會回 404，也不會因為代號而報錯。後端沒有任何地方擋 `^` 開頭的代號，而且 TW 個股路徑和指數路徑共用同一個 bar cache，鍵是 `(symbol, market)`。所以只要指數路徑曾經抓過 ^TWII，這支 endpoint 大概率回 `status="ok"` 並帶 bars，bars 實際來自 yfinance 的指數資料，`data.status` 是 `cached_stale`。cache 裡沒有的話，回 200 加 `insufficient_data`。
`/api/advice/^TWII` 在 bars 正常時**會**產生一張完整的建議卡（候選、未持有），等於對一個買不到的指數給出建議。這要 risk-compliance-officer 判斷。
目錄 resolve 照程式邏輯會回 200 加 `found:false`。

| 題 | 結論 |
|---|---|
| 1. bars | 多半回 ok 加 bars（cache 裡有 ^TWII 時）；否則回 insufficient_data；**不會** 404 或 500 |
| 2. directory resolve | **不會**命中，回 200 加 `found:false`；匯入程式**不會**收錄指數代號（依程式判斷，資料內容沒看） |
| 3. 後端當基準用 | **會**：個股 beta、排程台、市場展望、槓桿 ETF 對照、族群看板的加權報酬參考都用 ^TWII |
| 4. advice / signals | bars 正常時**會**產生建議卡；signals 也會回 ok，beta 是 ^TWII 拿自己當基準算的 |

## 各部門回報

### dev-lead（唯讀程式查證，分支 `product/stock-desk`）

**1. `GET /api/bars/^TWII?market=TW`：多半回 ok 加 bars；不會 404 或錯誤**
- 這條 route 只有兩種結果，`status = "ok" if ordered else "insufficient_data"`，沒有 404 分支：`apps/stock-desk/backend/app/api/bars.py:82-106`（:101）。
- 它走的是**個股** TW 路徑，不是指數路徑。`get_market_resolver` 接到 `_default_resolver`，主來源是 TWSE，備援是 TPEx 和 FinMind：`app/api/deps.py:362-364`、`:92-145`。
- 資格檢查會放行：TW 規則只擋「數字加 K」（`[0-9]+[Kk]`），`^TWII` 不符合就被放行，`app/data/admission.py` 的 `TW_SYMBOL_RULE` 與 `admit_equity_daily_bars`。同一檔的 `admit_symbol` docstring 寫明「index series ... callers must not route them here」，所以這是違反設計前提的漏口。
- **共用 cache 是關鍵**：TW 個股路徑和指數路徑都用 `_default_cache()`（`app/api/deps.py:128` 一帶、`:178-181`）。cache 主鍵是 `(symbol, market, trade_date)`，fetch_log 和 attempt_log 的主鍵都是 `(symbol, market)`：`app/data/cache.py:52,82,94`，讀取在 `:558`。yfinance 的指數資料寫入時，symbol 是 `^TWII`、market 是 `TW`、currency 是 `TWD`：`app/data/providers/yfinance.py:149-153,494-497`。兩條路徑的鍵完全一樣。
- 平常就會有東西寫進這組 cache：每次呼叫 TW 個股的 `/api/signals` 都會用相同的 start/end 載入 ^TWII 當基準，`app/api/signals.py:108`。`/api/bars` 的預設區間和 signals 是同一個常數（`bars.py:29,87`）。
- 所以流程是：`get_daily_bars`（`app/data/service.py:294`）先做資格檢查，再進 layer 0，讀到 ^TWII 的 cache 後通過幣別檢查（TWD 對 TW）。接著依 `_layer_zero_answer`（`service.py:715-854`）回 `CACHED_STALE` 帶 bars，`bars.py` 就判成 `status="ok"`。
- cache 不能用時：TWSE 收到的參數是 `stockNo="^TWII"`（`app/data/providers/twse.py:100`），`stat != "OK"` 會被當成沒有 bars（`twse.py:154`）。TPEx 是 `code="^TWII"`（`tpex.py:221`），FinMind 是 `data_id="^TWII"`（`finmind.py:113`）。三個都沒 bars 時改讀 cache（`service.py:959-1045`），cache 也沒有就回 `NO_BARS_REASON` 加 insufficient_data（`app/services/market.py:46,196`）。三個上游收到 `^TWII` 實際會回什麼，我沒打 API，這部分**不確定**；不過程式對「回空」的處理是確定的。
- **附帶發現：attempt_log 會互相干擾（風險，有條件才發生）**。當 cache 不夠新、TW 個股路徑真的去問了三個來源而全部失敗時，會在 `service.py:423` 對 `(^TWII, TW)` 寫一筆 attempt。指數路徑的 layer 0 讀的是同一筆 attempt，`attempted > last_success` 而且還在 TW 冷卻期（1 小時，`app/data/freshness.py:132`）內，就不再去問 yfinance，直接回舊 cache 加 `RECENT_ATTEMPT_FAILED_REASON`（`service.py:794,835`）；cache 是空的話回 `COOLDOWN_NO_CACHE_REASON`（`:762`）。換句話說，從個股頁打開 ^TWII，可能讓 beta、排程台、展望用的 ^TWII 最長延後 1 小時才更新。
- 另外 `bars.py` 沒有傳 `calendar_source`，所以 `trading_days_behind` 一律是 `None`。

**2. `GET /api/directory/resolve/^TWII`：不會命中**
- 程式邏輯是精確比對 `WHERE symbol = ?`（`app/directory/store.py:171-185`）。查不到就回 200 加 `ResolveMiss(found=False, directory_synced=...)`（`app/api/directory.py:130-140`），不會回 404。
- 目錄只有兩個匯入來源：TWSE `STOCK_DAY_ALL` 和 TPEx `tpex_mainboard_daily_close_quotes`（`app/directory/providers.py:104-108`、`app/directory/sync.py:120-139`），都是個別證券清單。`_parse_row` 不篩代號格式（`providers.py:175-184`），可是交易所代號不會用 Yahoo 的 `^` 寫法，也沒有其他程式往 `security_directory` 寫資料（`DirectoryEntry(` 只出現在 `providers.py:257,347`）。所以依程式判斷**不會收錄**。實際資料內容依指示沒看。
- 後果：前端拿不到「這是指數」的訊號。resolve 只會說「目錄裡沒有」，沒辦法分辨「這是指數」和「這是不明代號」。

**3. 後端把 ^TWII 當基準的地方：會**（Grep 範圍只在 `app/`）
- 市場基準表 `MARKET_BENCHMARK["TW"] = ^TWII`：`app/services/index.py:310`。用它的地方有：
  - 個股 beta：`app/api/signals.py:108`。
  - 排程台的大盤基準：`app/playbook/service.py:94-99,1503-1514`，組裝在 `app/api/deps.py:324-330`。
  - 族群看板的加權報酬參考（只當參考，不參與排名）：`app/scheduler.py:445-456`。
- 市場展望的唯一序列：`app/outlook/inputs.py:60`、`app/outlook/engine.py:514`。
- 槓桿 ETF 對照：00675L、00676R 對到 ^TWII，`app/leverage/index_mapping.py:251,259`。
- 族群動能本身的基準是 `equal_weight_market`，不是 ^TWII：`app/sectors/definition.py:175`。
- 上面這些全部走指數路徑（`get_index_resolver`）。只有 `/api/bars`、`/api/signals`、`/api/advice` 這三支會把 ^TWII 當個股處理。

**4. advice 和 signals：bars 正常時會產生**
- `/api/advice/{symbol}` 用同一個個股路徑載入 bars（`app/api/advice.py:183-192`），沒有任何 `^` 檢查。最新收盤可用時會跑 `compute_signals` 和 `build_advice`，回 `status="ok"` 帶建議卡、數量區間與上限檢查（`advice.py:204-208,259-295`），`held=false`，以候選身分出卡（`advice.py:12-15`）。
- 擋指數的規則只在持倉建檔那一關：`app/positions/models.py:42-49,186-187`、`app/positions/csv_io.py:161-167`。建議端點沒有擋。
- `/api/signals/^TWII` 會回 ok（`app/api/signals.py:96-127`），beta 是 ^TWII 拿自己當基準算的。數值我沒實際算，預期接近 1，沒有意義。

### 對 ADR-0045 G-5 的含意
後端會把 yfinance 的 ^TWII 指數 bars 交給前端，個股頁也會照常拿去判定。前端 `evaluateDailyBarsUsability(bars, market)` 收不到代號，G-5「^TWII 不判 gap」在目前的資料流裡沒辦法生效。每根 bar 只帶 `source`（yfinance），沒有「指數」標記（`bars.py:39-57`），前端也沒辦法從回應判斷這是指數。

## 驗證
- 全部是靜態閱讀程式加 Grep。Grep 範圍只在 `apps/stock-desk/backend/app/`。
- 沒改檔、沒 commit、沒啟動 server、沒打 API。沒讀 `.env*`，也沒碰 `apps/stock-desk/backend/data/` 裡任何檔。
- 沒驗證的部分：TWSE、TPEx、FinMind 收到 `^TWII` 時上游實際回什麼；目前 cache 和目錄資料庫裡實際有什麼；beta 的實際數值。所以第 1 題「回 ok」是有條件的推論：要 cache 裡已經有 ^TWII（任何 TW signals 頁、排程台、展望、槓桿頁載入過）才成立。

## 下一步
1. **風控閘門（要 risk-compliance-officer 判斷）**：`/api/advice/^TWII` 會對一個買不到的指數出建議卡，請判斷要不要擋。
2. **要 tech-architect 裁定的設計點**，建議和 ADR-0045 補充五 5.2 第 6 點一起處理：
   - (a) `/api/bars`、`/api/signals`、`/api/advice` 收到 `^` 代號時，要拒絕、改走指數路徑，還是在回應裡加上指數標記讓前端知道；
   - (b) `evaluateDailyBarsUsability` 要不要改簽名，加上代號或「是否為指數」；
   - (c) 個股路徑和指數路徑共用 attempt_log 造成的冷卻干擾要不要隔離（例如 `admit_equity_daily_bars` 在 TW 也擋 `^`，就不會寫 attempt）。
3. 等 tech-architect 裁定後，dev-lead 再實作，交 qa-reviewer 審查。這次沒有任何程式變更，不必送審。
