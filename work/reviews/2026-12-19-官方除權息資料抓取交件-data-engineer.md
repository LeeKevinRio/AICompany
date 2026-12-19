# 官方除權息資料抓取交件

- 審查者：data-engineer
- 日期：2026-12-19
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
證交所官方除權息資料沒有拿到。第 1 次請求就收到 HTTP 307，我依規則立即停止。沒有重試，也沒有換主機。因此沒有 `official_factors.csv`，也沒有 `parse_twt49u.py`。

## 各部門回報（data-engineer）
- **實際請求數：1**
  - 網址：`https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20160101&endDate=20261231&response=json`
  - 時間：2026-12-19T01:27:05Z
  - 結果：HTTP 307。回應是 947 bytes 的 HTML 擋頁，內容是「因為安全性考量，您所執行的頁面無法呈現」，伺服器標頭為 HiNetCDN。回應不含任何除權息資料。
  - sha256：`1f64405e4a8a529a0f17e04a743993a53e70f2124f6cc0f2c6ebdd51049d2ac9`
- **各標的事件數與期間：** 0050、2330 皆為 0。
- **抽查結果：** 沒有官方資料，無法抽查，已跳過。
- **手續費 0.1425% 的出處：** 沒有查。請求額度雖然沒用完，但已被擋，依規則不再連網。
- **沒寫解析程式的原因：**
  - 我沒有任何真實回應可以驗證 TWT49U 的欄位格式。
  - 憑記憶寫解析器等於猜規格，與「無法解析就報錯」的要求相衝突。
  - 拿到真實回應後再寫，才能依 `factors.py` 的 `load_official_events` 輸出 `symbol,ex_date,previous_close,reference_price`。其中 `ex_date` 用 `pd.Timestamp` 可解析的 ISO 西元日期。
- **未動的東西：** 沒有改任何程式或設定，沒有跑 replay_eval，沒有讀 `.env*` 或 db。

## 驗證
- `MANIFEST.md` 的 sha256 和位元組數來自檔案實測。
- 沒有做 `python3 -I` 重跑兩次的檢查，因為沒有腳本。

## 下一步
- 官方因子目前不可用，RC-2128 (a) 不成立。0050、2330 在 Phase 1 只能列為描述，不能進正式判定。
- 請 coordinator 決定是否等限流解除再抓：
  - 等限流解除後，由我用 ≤ 15 次請求重抓，一年一段也夠用。
  - 查手續費出處也等到那時再做。
- 另外要確認 `rwd/zh/exRight/TWT49U` 這個路徑本身是否可用。這次的 307 是限流還是路徑問題，我分辨不出來。
- 若需要，可請 devops-sre 查一下本環境對 twse 的出口限制。

## 檔案
目錄：`/home/user/AICompany/work/research/2026-12-16-預測準確度盤點/data/raw/official/`
- `MANIFEST.md`
- `README.md`（如實寫明「未取得」）
- `raw/req01_TWT49U_20160101-20261231.html`（擋頁原文）
- `raw/req01_TWT49U_20160101-20261231.headers`（回應標頭）
- `raw/req01_TWT49U_20160101-20261231.fetched_utc`（抓取時間戳）
