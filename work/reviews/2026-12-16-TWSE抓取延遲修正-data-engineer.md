# TWSE 抓取延遲修正（B-2／B-3）

- 審查者：data-engineer
- 日期：2026-12-16
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
已修一半，已推送 `fix/twse-fetch-latency`（commit 8f5acd56，從 origin/product/stock-desk 111bc4f8 長出，未推 product/stock-desk 或 main，無 force／rebase／amend）。

- **B-3（查無代號慢）：已修。** 同一情境實測，TWSE 單段 9.1 秒降為 1.2 秒。
- **B-2（第一檔持股慢）：沒有縮短。** 2330 實測前後都是約 9.4 秒。慢是因為 540 天回看要抓約 19 個月，每月一次請求，序列化且有 0.5 秒節流。要縮短需要改視窗或快取結構，屬較大改動，我沒做。
- **307 沒能重現。** 在本容器用 curl 與 httpx 打 2330 的 2025-06、2025-05、2025-07，以及 2025 年 1 到 8 月、2024 年 1 到 10 月（含無間隔連打），全部回 200，沒拿到 Location。所以 307 的成因（限流或 URL 變更）沒有查證，下面只是依盤點報告的推測處理。

查證結果（讀 `providers/twse.py`、`providers/tpex.py`、`data/http.py`、`data/service.py`）：
1. **307 被當失敗：** 原本非 200 一律略過該月並標 partial。`httpx` 預設不 follow redirect，我維持這點，因為 Location 沒查證，跟著走可能落在任何頁面。
2. **不完整月份每次重抓：** 是。`service.py` 只在 `result.complete` 時才 `record_fetch`，partial 就不記 coverage，下次整段重問。這是 ADR-0009 的設計，我沒動。
3. **逐月序列化：** 是。每月一次請求加 0.5 秒節流，沒有平行。節流是 rate limit 要求，不該拿掉。
4. **代號不存在的早期判斷：** 原本沒有。`admission.py` 只檢查代號形狀，不看證券目錄。以目錄判斷屬較大設計，只列為建議。
5. **TPEx 逾時：** 設定已是 connect 2 秒、重試 1 次、退避 1 秒，最壞約 5 秒。盤點看到的約 11 秒，推測來自本容器 proxy 的 TLS 握手，不是 adapter 設定。

## 各部門回報
**data-engineer：** 修改 `apps/stock-desk/backend/app/data/providers/twse.py`：
- **由新到舊走訪月份。** 尚無任何資料時，連續 3 個月 TWSE 回「查無資料」就停止（`EMPTY_MONTH_PROBE_LIMIT = 3`）。只在還沒抓到任何 bar 時生效，已找到資料就照常走完。
- **限流狀態碼處理。** HTTP 301／302／303／307／308／429 視為限流。暫停 2 秒後重試該月一次；仍被拒就停止走訪，標 partial（`complete=False`），不繼續打。
- **其他非 200 不變。** 仍是略過該月並標 partial。
- **新增 `sleep_fn` 參數。** `TwseAdapter` 的 `sleep_fn` 預設 `time.sleep`，供測試注入。

新增 6 個離線契約測試（`tests/test_providers_twse.py`，用 MockTransport 與既有 fixture，不打外網）：
- 查無代號只問 3 個月。
- 近月有資料時不被截斷。
- 近月空但更早有資料時照走。
- 307 重試一次後恢復並完整。
- 307 持續時停止走訪並標 partial。
- 404 仍略過該月並繼續。

**資料狀態／新鮮度判定的前後差異：**
- **查無代號：** 前後都是 `UNAVAILABLE`、無 bars，只是更快。
- **罕見案例：** 最近連續 3 個月以上完全無成交（長期停牌或已下市）的個股，原本會回較舊的 bars，現在 TWSE 這層回 `UNAVAILABLE`，由後面 TPEx／FinMind 接手。這是往保守方向，偏向「不顯示可能過舊的資料」，但確實是行為變化，請 qa-reviewer 留意。
- **307 情境：** 之前一律略過並繼續抓，現在先重試一次，成功就變成完整、不再重抓。持續被拒時最多多花 2 秒並提早收手，partial 的標記與之前相同。
- **其他情況：** `complete` 判定在這幾種情況之外沒有變化，沒有補值或內插，沒有改任何面向使用者的字面。

**未改 TPEx：** 本容器連不上，無法用真實回應驗證「查無資料」的回應形狀，所以沒套同一套提早結束。該處理的前提是 TPEx 可連。

## 驗證
- **實測耗時（本容器，真實 TWSE，540 天回看，同一支腳本）：**

| 情境 | 修前 | 修後 |
|---|---|---|
| 代號 9998 | 9.1 秒 | 1.2 秒 |
| 代號 2330 | 9.5 秒（362 bars，complete） | 9.4 秒（362 bars，complete） |

  盤點環境的 28 秒（9998）與 11 秒（2330）較慢，是因為連線延遲較高；請求數的減少比例相同（查無代號約 19 個月降為 3 個月）。
- **後端檢查**（`PYTHONDONTWRITEBYTECODE=1`，`COVERAGE_FILE` 與 `UV_PROJECT_ENVIRONMENT` 指到暫存路徑）：
  - `uv sync --frozen`：成功。
  - `ruff check`：通過。
  - `ruff format --check`：558 個檔案已格式化。
  - `mypy app tests`：546 個檔案無問題。
  - `pytest --cov=app --cov-fail-under=90`：12667 passed、2 xfailed，覆蓋率 97.85%，耗時 27 分 11 秒。
- **流程說明：**
  - 第一次全套件跑到約 30 分鐘時，被我自己手動停掉（只停我自己啟動的程序），之後重跑完整一輪才通過。
  - 起初 `git checkout -b` 因工作樹有既存 staged 變更失敗，我改用獨立 worktree（暫存目錄）完成，沒有動到原工作樹。
  - 本地同名舊分支原本落後，已重設到 origin tip。
  - 請求量：本容器約 60 次 TWSE 請求，皆在 1 分鐘內分批，無 TPEx 請求。

## 下一步
1. **qa-reviewer** 審查（含 Codex 第二意見），重點是「連續 3 個月無資料即停」對長期停牌個股的取捨。
2. **CEO／dev-lead 決定 B-2 是否要更大改動：**
   - 縮短首次回看窗口。
   - 讓 partial 結果按月記 coverage，只補缺月，不整段重抓。
   - 開 scheduler 預熱。
3. **較根本的 B-3 解法：** 用證券目錄（directory）做存在性判斷，目錄命中前就不打 TWSE／TPEx。這需要 tech-architect 的 ADR，因為會動 admission 的設計。
4. **TPEx：** 等可連線環境後，驗證其「查無資料」回應再套同一套提早結束，同時確認 11 秒是否來自 proxy。
5. **307 成因：** 下次在盤點環境重現時，記錄 Location 與請求間隔，再決定要不要調整節流或 URL。
6. **PR：** 本次未開 PR，待你指示。

修改檔案（絕對路徑，位於我的 worktree，內容已推送）：
- `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/wt/apps/stock-desk/backend/app/data/providers/twse.py`
- `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/wt/apps/stock-desk/backend/tests/test_providers_twse.py`
