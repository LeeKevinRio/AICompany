# MANIFEST（RC-2128 (a) 書面紀錄）

| 檔名 | 完整 URL | 抓取時間 (UTC) | HTTP 狀態 | sha256 | 位元組數 |
|---|---|---|---|---|---|
| raw/req01_TWT49U_20160101-20261231.html | https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20160101&endDate=20261231&response=json | 2026-12-19T01:27:05Z | 307 | 1f64405e4a8a529a0f17e04a743993a53e70f2124f6cc0f2c6ebdd51049d2ac9 | 947 |

說明：
- 回應內容是證交所「因為安全性考量，您所執行的頁面無法呈現」的 HTML 擋頁，不是 JSON 資料；不含任何除權息資料。
- 依規則第一個 307 即停止所有後續請求，總請求數 = 1。
- 同名前綴的 .headers 為回應標頭、.fetched_utc 為抓取時間戳，皆為原樣紀錄。
