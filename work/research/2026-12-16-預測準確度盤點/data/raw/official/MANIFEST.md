# MANIFEST（RC-2128 (a) 書面紀錄）

| 檔名 | 完整 URL | 抓取時間 (UTC) | HTTP 狀態 | sha256 | 位元組數 |
|---|---|---|---|---|---|
| raw/req01_TWT49U_20160101-20261231.html | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20160101&endDate=20261231&response=json | 2026-12-19T01:27:05Z | 307 | 1f64405e4a8a529a0f17e04a743993a53e70f2124f6cc0f2c6ebdd51049d2ac9 | 947 |

說明：
- 回應內容是證交所「因為安全性考量，您所執行的頁面無法呈現」的 HTML 擋頁，不是 JSON 資料；不含任何除權息資料。
- 依規則第一個 307 即停止所有後續請求，總請求數 = 1。
- 同名前綴的 .headers 為回應標頭、.fetched_utc 為抓取時間戳，皆為原樣紀錄。

## 2026-12-22 追加（涵蓋標的欄為本次新增；上表為 2026-12-19 的舊列，未更動）

| 檔名 | 完整 URL | 抓取時間 (UTC) | HTTP 狀態 | sha256 | 位元組數 | 涵蓋標的 |
|---|---|---|---|---|---|---|
| raw/req02_TWT49U_20160101-20161231.json | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20160101&endDate=20161231&response=json | 2026-12-22T01:31:11Z | 200 | dfe901d7c04a0307af85926b9af299942303a0b94157e7ce9f6606e350e2fd49 | 144938 | 0050, 2330（含全市場除權息表） |
| raw/req03_TWT49U_20170101-20171231.json | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20170101&endDate=20171231&response=json | 2026-12-22T01:31:38Z | 200 | de70dc542b8060ee5ca233940a63c20f6be1a8cadd0708d306513d6da5fa295d | 154193 | 0050, 2330（含全市場除權息表） |
| raw/req04_TWT49U_20180101-20181231.json | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20180101&endDate=20181231&response=json | 2026-12-22T01:31:51Z | 200 | 545970ec1cbac87c38e05f1cd025e2682053c8de4bb8885ff09da4ada62a840a | 162105 | 0050, 2330（含全市場除權息表） |
| raw/req05_TWT49U_20190101-20191231.json | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20190101&endDate=20191231&response=json | 2026-12-22T01:32:08Z | 200 | a57a38ff0c543ac32d42358005328764e9a8b422f4277f36ccb4180832fb9451 | 172570 | 0050, 2330（含全市場除權息表） |
| raw/req06_TWT49U_20200101-20201231.html | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20200101&endDate=20201231&response=json | 2026-12-22T01:32:42Z | 307 | 11447fb275c9de17d84aa998b23ba613dd31705e4c269f10184541300101ad5c | 947 | 無（擋頁，不含資料） |

說明（2026-12-22）：
- 本日請求依序為 req02～req06（每次間隔至少 6 秒，不跟隨轉址，走預設 proxy）；req06（2020 年區間）回 HTTP 307 擋頁（內容與 req01 同型，947 位元組 HTML），依規則立即停止，未再發出任何請求。本日請求數 = 5（含該次被擋），累計（含 12-19 的 1 次）= 6。
- req06 的回應主體原以 .json 副檔名存檔，因內容是 HTML 擋頁，已改名為 .html（僅改副檔名，位元組不變，sha256 如上）；同名前綴的 .headers、.fetched_utc 為原樣紀錄。
- 2020～2026 年區間尚未取得。2330 在 2016～2019 年各檔的事件數與解析結果見 README.md。

## 2026-12-25 追加（req07～req13；以上舊列未更動）

| 檔名 | 完整 URL | 抓取時間 (UTC) | HTTP 狀態 | sha256 | 位元組數 | 涵蓋標的 |
|---|---|---|---|---|---|---|
| raw/req07_TWT49U_20200101-20201231.json | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20200101&endDate=20201231&response=json | 2026-12-25T01:38:10Z | 200 | 76b7223a22fb51170896f1e73bfee1ca1725f7d1bf5f5a84f6aad421febc76d3 | 174294 | 0050, 2330（含全市場除權息表） |
| raw/req08_TWT49U_20210101-20211231.json | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20210101&endDate=20211231&response=json | 2026-12-25T01:38:42Z | 200 | 48a41aa189a3e5d3cf32dfababa5ff3b0bcbe41b2de94768bd4fd7241d53409b | 191532 | 0050, 2330（含全市場除權息表） |
| raw/req09_TWT49U_20220101-20221231.json | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20220101&endDate=20221231&response=json | 2026-12-25T01:39:13Z | 200 | 86582fffdee1469f3168fcabbd1bfd629a4c423e1a64c80ac76a7aac14fdce05 | 202115 | 0050, 2330（含全市場除權息表） |
| raw/req10_TWT49U_20230101-20231231.json | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20230101&endDate=20231231&response=json | 2026-12-25T01:39:46Z | 200 | 06c38f82c0e56ab115dad8eb92fadfdbfbb4b5bdf6012555a4361c0ad68221ae | 214658 | 0050, 2330（含全市場除權息表） |
| raw/req11_TWT49U_20240101-20241231.json | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20240101&endDate=20241231&response=json | 2026-12-25T01:40:18Z | 200 | 4d0856328accdf031952ba9c4e6285491a531286f999c6c9e21ef44c7e11fec7 | 234970 | 0050, 2330（含全市場除權息表） |
| raw/req12_TWT49U_20250101-20251231.json | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20250101&endDate=20251231&response=json | 2026-12-25T01:40:49Z | 200 | 15d387dc94a6e85cc2edd835dc6987a830eb7a33a4fe924b8be141f0d5c72d79 | 267698 | 0050, 2330（含全市場除權息表） |
| raw/req13_TWT49U_20260101-20261231.json | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20260101&endDate=20261231&response=json | 2026-12-25T01:41:21Z | 200 | 52515985a3df2c5b0d2f7ef1b182a265376228c3c927ef643deddfd3aeef1146 | 296173 | 0050, 2330（含全市場除權息表） |

說明（2026-12-25）：
- 本日請求 = 7（req07～req13），間隔 31 秒以上，不跟隨轉址，走預設 proxy；全部 HTTP 200、`stat: "OK"`，url_effective 與請求 URL 相同，無重試。累計請求數（含 12-19、12-22）= 13。
- 各回應的 .headers、.fetched_utc 為原樣紀錄；fetched_utc 為發出請求前一刻的時間。
