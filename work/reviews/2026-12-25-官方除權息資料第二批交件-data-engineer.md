# 官方除權息資料第二批交件

- 審查者：data-engineer
- 日期：2026-12-25
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 接入摘要
TWT49U 2020～2026 已全部取得。7 次請求全部 HTTP 200、`stat: OK`，沒有重試、轉址或其他請求，每次間隔 31 秒以上。加上先前的 2016～2019，官方除權息表現在涵蓋 2016～2026。parser 未修改。未 commit、未 push、未切分支，只寫了 official/ 與 scratchpad。

目錄：`/home/user/AICompany/work/research/2026-12-16-預測準確度盤點/data/raw/official/`

### 請求紀錄（2026-12-25 UTC）
URL 為 `https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=YYYY0101&endDate=YYYY1231&response=json`，url_effective 與請求 URL 相同。

| 檔 | 年 | 時間 | HTTP | bytes | 全市場筆數 | 首末筆日期（民國） |
|---|---|---|---|---|---|---|
| req07 | 2020 | 01:38:10Z | 200 | 174294 | 888 | 109/01/16～12/30 |
| req08 | 2021 | 01:38:42Z | 200 | 191532 | 973 | 110/01/05～12/30 |
| req09 | 2022 | 01:39:13Z | 200 | 202115 | 1027 | 111/01/12～12/28 |
| req10 | 2023 | 01:39:46Z | 200 | 214658 | 1086 | 112/01/04～12/26 |
| req11 | 2024 | 01:40:18Z | 200 | 234970 | 1184 | 113/01/04～12/31 |
| req12 | 2025 | 01:40:49Z | 200 | 267698 | 1358 | 114/01/02～12/30 |
| req13 | 2026 | 01:41:21Z | 200 | 296173 | 1524 | 115/01/02～12/23 |

## Schema / 介面
CSV 欄位不變：`symbol,ex_date,previous_close,reference_price`。`source` 與 `as_of` 記在 `official_provenance.yaml` 的 url、fetched_utc。

### 每檔事件數
| 年 | 2016 | 2017 | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 | 合計 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 0050 | 1 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 2 | 21 |
| 2330 | 1 | 1 | 1 | 3 | 4 | 4 | 4 | 4 | 4 | 4 | 4 | 34 |

「權/息」欄全是「息」。原有的 13 筆沒有變動，新增 42 筆。

## 品質檢查
- parser：**未修改**，sha256 `3bac2dd67e3197b1767e31fa8a25c2a2a7a07463e9198ccee98699f2a11de3a2`。
- CSV：重跑兩次相同，sha256 `18dedf8670e89999cbe315997fc28178a3c89f0947e5810faaf1fbad4bf17115`。舊的 `dbe4481f…` 版本已被取代。
- 抽查擴大為全數：55 筆（含 2020～2026 的 42 筆）除息日在 repo 月資料中都是交易日，`previous_close` 都等於前一交易日收盤價（以數值比較），0 筆不一致。含 2023-01-30 對 2023-01-17 這種跨長假的情形。
- provenance：11 個 raw_files 的 sha256、bytes、https、主機、200、帶時區的 fetched_utc 全部相符。events_csv 與 parser 的 sha256 與實檔一致。MANIFEST 各列的 sha256、bytes 也與實檔一致。這是我照 `provenance.py` 規則自行比對，沒有執行它。
- `MANIFEST.md`、`README.md` 只追加；`official_provenance.yaml` 改了檔頭一行涵蓋期間註解與 CSV sha256，新增 7 筆 raw_files；`review` 仍是佔位值。

## 降級策略
本次是離線封存，沒有 adapter。規則是遇第一個失敗即停，本次未觸發。

## 驗證結果與需注意事項
1. **0050 分割不在這份表裡。** repo 月資料中 0050 收盤價由 2025-06-10 的 188.65 變成下一個交易日 2025-06-18 的 47.57，我研判是受益權分割，但沒有查官方分割公告。TWT49U 只有除權息，任何還原價計算都要另外處理這件事，請交 quant-researcher 確認下游是否已處理。已寫進 README 的限制。
2. 2026 年資料的 as_of 是 2026-12-25T01:41:21Z，之後才公布的事件不在內。
3. 回應沒有 `total` 欄位，是否被截斷無法由回應本身證明；各年首末筆涵蓋全年，這只是推論。

## 未完成項
- `review` 區塊待 qa-reviewer 出具 (e) 審查紀錄後回填。在此之前 `official_provenance.yaml` 不能用於 `--official-provenance`。審查對象就是目前這版 parser 與 CSV。
- 手續費 0.1425% 出處未查，2882 未抓（皆依指示）。
- 沒有跑 replay_eval。
