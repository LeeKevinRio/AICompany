# 官方除權息資料第一批交件

- 審查者：data-engineer
- 日期：2026-12-22
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 結論：部分完成（2016–2019 已取得；2020–2026 在第 5 次請求被擋，依規則停止）

目錄（以下檔案都在此）：/home/user/AICompany/work/research/2026-12-16-預測準確度盤點/data/raw/official/
未切分支、未 commit、未 push；只寫 official/ 與 scratchpad。

### 請求紀錄（今天共 5 次，累計含 12-19 為 6 次；間隔 ≥6 秒，無 -L，走預設 proxy）
全部用 `/rwd/zh/exRight/TWT49U?startDate=YYYY0101&endDate=YYYY1231&response=json`，第一個路徑就可用，沒有試備用路徑。
| 檔 | 區間 | HTTP | stat | bytes | 筆數 |
|---|---|---|---|---|---|
| req02 | 2016 | 200 | OK | 144938 | 734 |
| req03 | 2017 | 200 | OK | 154193 | 781 |
| req04 | 2018 | 200 | OK | 162105 | 825 |
| req05 | 2019 | 200 | OK | 172570 | 880 |
| req06 | 2020 | **307**（url_effective 同請求 URL，無轉址跟隨） | 非 JSON | 947 | HTML 擋頁，與 req01 同型 |

- req06 後立即停止，2020–2026 共 7 個年區間沒抓。
- 一年約 730–880 筆全市場資料，回應沒有 total 欄位，看不出筆數上限。2019 年的首尾日期為 1/2～12/30，涵蓋全年。
- 這次被擋是在連續約 5 次請求後。它可能是請求頻率或累計量造成的，不確定。要補抓的話，建議每次間隔拉長（例如 ≥30 秒），或隔一段時間再抓，並由你決定。
- req06 原以 .json 存檔，已改名 .html（僅改副檔名，位元組不變，MANIFEST 有註明）。
- 手續費 0.1425% 出處：**未查**（額度雖有剩，但已被擋，不再連網）。

### 產出
- `raw/`：req02–req06 的本體、`.headers`、`.fetched_utc`，另有 12-19 的 req01，全部保留。
- `MANIFEST.md`：已追加新表，含 req02–06 的 URL、UTC 時間、狀態、sha256、bytes、涵蓋標的，舊列未動。
- `parse_twt49u.py`：看過真實回應後才寫，只用標準庫。任何不合格列都會中止。同標的同日重複事件會中止、不合併。依 (symbol, ex_date) 排序輸出。
- `official_factors.csv`：0050 共 7 筆（2016-07-28～2019-07-19），2330 共 6 筆（2016-06-27～2019-12-19）。權/息欄全是「息」，沒有股票股利或權值事件，沒有同日多事件。
- `official_provenance.yaml`（草稿）：raw_files 只列 req02–05 四個 HTTP 200，symbols 為 ["0050","2330"]。review 為佔位值（conclusion "PENDING"，sha256 全 0），檔頭已註明待 qa 審查紀錄後回填。
- `README.md`：已追加一節，說明來源、期間、事件數、限制、不列 307 的原因、重跑方式。

### 自我檢查
- 重跑兩次，CSV sha256 皆為 `dbe4481f6b5b1c560927ede5cc015b2286f584a2831532ea711b87e8ea95736d`。
- `parse_twt49u.py` sha256：`3bac2dd67e3197b1767e31fa8a25c2a2a7a07463e9198ccee98699f2a11de3a2`
- `official_factors.csv` sha256：同上 `dbe4481f…5736d`
- 抽查：13 筆事件全數核對 repo 月檔，`previous_close` 全部等於除息日前一交易日收盤價，0 筆不一致（跨月、跨週末皆含）。
- 依 provenance.py 規則自行比對，沒有執行 provenance.py：req02–05 的 sha256/bytes 與實檔一致，URL 為 https 且主機在 twse.com.tw，狀態 200，fetched_utc 帶時區 Z。events_csv 與 parser 的 sha256 也與實檔一致。

### 未完成項
1. 2020–2026 年 TWT49U 尚未取得。因此現在的 CSV 不能代表 2016–2026 的完整官方資料，缺少的年份不可解讀為「沒有事件」。
2. `official_provenance.yaml` 的 review 區塊待 qa 出具 (e) 審查紀錄後回填。補抓資料後，provenance 與 MANIFEST 都要更新。parser 若有修改就要重審；目前 parser 未改，但審查對象應是補抓完成後的版本。
3. 補抓：需 7 次請求（2020–2026 各一年）。若 (a) 逐標的判定要求涵蓋整個期間，現況不足。
4. 2882 未抓（依指示）。
5. 0.1425% 手續費出處未查。
