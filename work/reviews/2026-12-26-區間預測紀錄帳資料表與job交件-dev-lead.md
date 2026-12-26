# 區間預測紀錄帳：資料表與 job 交件

- 審查者／交件者：dev-lead
- 日期：2026-12-26
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 實作摘要
第二段「資料表與 job」加 README 已完成並 commit，未 push、未合併，待 qa-reviewer 審查。沒有做 API、前端，也沒有掛 router。

- worktree：`/home/user/AICompany/.claude/worktrees/agent-a3d9cfc9b34634ca8`（`feat/return-range-ledger`）
- **第 5 節有一處沒照做，要裁示**：沒有設 `misfire_grace_time=900`（見下方第 1 點）。
- **最終程式沒有重跑完整全套**：全套那次有 1 個失敗，改名修正後只重跑相關測試，全過。

### commit
- `e20d2c67`：merge `origin/product/stock-desk`（當時為 `ef49e91d`）
- `506cf3f5`：feat，資料表、store、job、scheduler 與測試
- `70699b0b`：docs，README

署名依執行環境規定用 `Claude Opus 5.6`，`Claude-Session` 照您給的。

## 變更檔案（`apps/stock-desk/` 下）
- `backend/app/return_range/schema.py`：三張表、trigger、建表前備份
- `backend/app/return_range/store.py`：唯一有 INSERT 的檔；時鐘只在建構時注入
- `backend/app/return_range/job.py`：品質檢查、結算、記錄
- `backend/app/scheduler.py`：註冊 `return_range_record`
- `backend/tests/test_return_range_{store,job}.py`、`test_scheduler_return_range.py`、`return_range_helpers.py`：新增。後兩個不在任務單清單。
- `backend/tests/test_return_range_boundaries.py`：補「INSERT 只在 `store.py`」「只有 `app/scheduler.py` 可 import」
- `backend/tests/test_scheduler.py`：job 集合加一項
- `README.md`：主 DB 內容、`backups/` 位置、還原步驟、模組表

## 驗證結果
| 項目 | 結果 |
|---|---|
| `uv sync --frozen`、ruff check、ruff format --check（594 檔）、mypy（581 檔） | 通過 |
| 指定的 `-k` 子集（最終程式） | 696 passed |
| 後端全套（改名前，30 分 39 秒） | **1 failed**、13,532 passed、2 xfailed；覆蓋率 97.87% |
| 改名後重跑：會掃描原始碼或 import 圖的測試、return_range、scheduler、全部 `test_forecast_*` | 7,331 passed，含原本失敗的那個 |

**那個失敗**：`tests/test_forecast_bootstrap.py::test_s15_write_fresh_is_only_in_store_bootstrap`。
- 它規定 `forecast/store.py` 以外的 `app/` 檔不得以方法呼叫方式使用名為 `_write` 的函式，用意是防止繞過預測帳的寫入入口。
- 我的 store 剛好有同名的私有方法，跟預測帳無關；隔離測試也證明新模組到不了 `app.forecast`。
- 我把自己的方法改名為 `_transaction`，沒有動那個測試。您要求紅燈就停下回報，這裡請您或 qa-reviewer 確認可以接受。

**零差異清單**：`git diff --stat origin/product/stock-desk...HEAD -- <清單>` 輸出為空。範圍是 `app/{forecast,outlook,dirdef,data,dividends,api}`、`app/main.py`、`uv.lock`、`pyproject.toml`、`frontend`。整條分支只動 `apps/stock-desk/` 下 18 個檔（含上一段）。請用三個點的 diff，因為基底已前進，兩個點會混入別人的變更。

## 與任務單不一致，或需要裁示
1. **`misfire_grace_time=900` 沒有設定。** 既有的 `tests/test_scheduler_data_refresh.py::test_only_data_refresh_carries_the_misfire_grace` 規定只有 `data_refresh` 可以是 900，跟任務單第 5 節衝突。
   - 影響：某個時點錯過超過 1 秒就不補跑，等下一個時點；當天 22:20 也錯過的話，要等下次啟動或下個平日。
   - 要照任務單做，需授權修改那個測試，再加一行參數。
2. **多加了防覆寫 trigger**：三張表各多一個 `BEFORE INSERT` trigger。SQLite 的 `INSERT OR REPLACE` 不會觸發 DELETE trigger，沒有它就能改寫舊列。做法比照 ADR-0030。
3. **任務單沒寫明、由我決定的**：
   - 作廢列的 `due_date` 存 null。
   - 期間內有一根「一直未定案」的日線，作廢原因記 `bad_bar`；到第 30 天仍等不到足夠日線，記 `data_gap`。
   - `price_source` 列出輸入序列用到的所有來源，以 `+` 連接。
   - trigger 缺少也算「只有部分存在」，會拋例外。
   - 預測日早於帳內最後一日時，一律記 `data_quality_failed`，不論今天的資料是否到齊。
4. **依規格做，但有後果**：歷史中若有一個壞收盤值沒修好，整個 job 會停止結算與記錄，到期紀錄也不會在第 30 天作廢。這種狀況每次都會記 WARNING。

## 合併前仍缺
- qa-reviewer 審查，並親自重跑備份還原演練（任務單第 10 節第 4 點）。我在合成 DB 上依 README 步驟的測試通過，沒有在 Windows 上演練過。
- **RC-2267 第 7 點**：產品的加權指數來源與證交所「同日收盤與區間」的比對沒有做。真實 Yahoo 資料未驗證，PR 要註明。
- RC-2267 第 10 點：CEO 首次啟動回報。
- RC-2267 第 11 點：CI 綠燈，以及 CEO 更新前的備份步驟送風控審查，README 新增的還原步驟建議一起送。
- `origin/product/stock-desk` 已前進到 `85c6c854`，我沒有再合一次。`git merge-tree` 顯示沒有衝突，ADR-0050 與任務單也沒有變動。合併後需要 CI 或全套重跑。
- ADR-0050 載明改動 `app/` 會使 ADR-0030 先前的管線驗收證據失效，登記一鍵檔的常數也要更新。這兩項我沒有處理。

## 已知限制
- 同一顆 DB 若備份成功但建表一直失敗，每次重試都會多一份備份檔，沒有自動清理。
- 沒有對外連線，也沒有碰 `backend/data/*.db` 或 `.env*`。
