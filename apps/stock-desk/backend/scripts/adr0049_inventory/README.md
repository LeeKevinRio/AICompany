# adr0049_inventory：在途買單唯讀盤點（ADR-0049 D9，PR-0）

> **這份文件只給開發者看。** CEO 的操作步驟另行起草，並經風控逐字審查；不要把這裡的步驟轉給 CEO。
> CEO 只需要回報結果句和張數，不需要回報金額，也不需要傳帳戶截圖。

階段一上線後，排程台算買進額度時會先扣掉「已發出、尚未入帳的買單」。啟動新版之前先用這支工具，
在帳冊的**複本**上數一次目前有多少這種買單。

- 只用 Python 標準函式庫；不 import `app`、不連網、不讀 `.env*`。
- 只讀複本：以 `mode=ro` 開啟並設 `query_only`，寫入會失敗。
- 只印彙總數字：不印股票代號、批次號、帳上現金、路徑，也不印錯誤細節。
- `mode=ro` 讀取帶有 `-wal` 的複本時，SQLite 可能更新複本旁的 `-shm`；只影響複本資料夾。

| 檔案 | 內容 |
|---|---|
| `run_inventory.py` | 盤點本體與命令列 |
| `result_text.py` | 給 CEO 看的全部中文字面（含一鍵檔的句子）與結果組字（純函式）。字面是風控定稿，改任何一個字都要重新送審 |
| `../stock-desk-inventory.bat` | 一鍵檔入口（CEO 雙擊），放在 `scripts/` 這一層，檔名不帶內部代號。只用 ASCII、CRLF |
| `one_click_start.py` | `.bat` 呼叫的最小 Python 入口，負責印中文 |
| `one_click.py` | 一鍵流程本體 |

## 一鍵檔

位置：`apps/stock-desk/backend/scripts/stock-desk-inventory.bat`。**CEO 電腦上的 `.bat` 只能由 CEO 執行。**

它用 `dev-up.bat` 建好的 `backend/.venv` 直接執行 `one_click_start.py`，不經過 uv，不安裝或同步任何東西，
不執行 git、不要求系統管理員權限、不設任何自動執行，不更新也不打開產品。
只呼叫 `run_inventory.py` 的 `--result` 模式，開發者輸出與 traceback 不會出現在視窗。

順序寫死，任一步失敗就停（唯一例外是清除本次建立的複本）：

1. 確認產品沒有在執行：8000、3000 port 沒有人接聽，而且沒有 `app.main:app`／`app.scheduler` 行程
   （用 PowerShell 查，和 `dev-up.bat` 相同）。查到就停，不代為關閉任何程序。
2. 找到 `backend/data/stock-desk.db`。`STOCK_DESK_DB_PATH` 指到別處，或旁邊有 `-journal` 檔，就停下。
3. 備份（下述），核對一致後才顯示「備份完成」句。
4. 從備份把帳冊（與 `-wal`）複製到系統暫存資料夾並改名為 `inventory-copy.db`。
5. 執行 `run_inventory.py <複本> --result`。
6. 刪除暫存資料夾（成功或失敗都刪），備份保留。
7. 顯示結果。先刪除、後顯示，是為了刪除失敗時不會在數字之後又叫人停下。

**複製原帳冊的範圍**：整個 `backend/data/` 資料夾（含子資料夾、帳冊的 `-wal`／`-shm` 與其他資料庫），
檔名以 `.env` 開頭的不讀也不複製。原資料夾只讀取與複製，不寫入、不改名、不刪除，也不用 SQLite 開啟。
目的地是使用者資料夾的 `stock-desk-backups/<日期-時間>`（repo 以外，每次新建，不覆寫，本工具不刪除備份）。
每個檔案比對 SHA-256（來源複製前、備份、來源複製後三者一致）。

`one_click_start.py` 的結束碼：0 已顯示結果；10 已顯示「沒有正常完成」那一句；
其他代表 Python 沒有印出可用的內容，由 `.bat` 印英文 `[STOP]` 那一行。
視窗停著等按任一鍵（`pause >nul`，不顯示系統提示字）。

### 查詢碼對照

| 查詢碼 | 停在哪裡 |
|---|---|
| E01 | 產品仍在執行（port 或行程） |
| E02 | 查不出產品有沒有在執行 |
| E03 | 預設位置找不到帳冊 |
| E04 | 環境變數指定了別的帳冊位置 |
| E05 | 帳冊旁有 `-journal` 檔 |
| E06 | 備份目的地落在 repo 裡 |
| E07 | 備份過程出錯 |
| E08 | 備份內容和原資料夾不一致 |
| E09 | 建立盤點複本失敗 |
| E10 | 盤點工具沒有正常完成 |
| E11 | 盤點完成，但複本刪除失敗 |
| E99 | 其他（含中途按 Ctrl+C） |

Python 連一鍵流程都載入不了時，顯示不帶查詢碼的那一句。

限制：

- 尚未在 Windows 實測（`.bat`、PowerShell 行程查詢、中文顯示、視窗標題、檔案鎖定）。
- 只寫在 `.env` 裡的 `STOCK_DESK_DB_PATH` 看不到（不讀 `.env`），此時盤點到的是預設位置的舊帳冊。
- 中途直接關掉視窗，暫存資料夾 `stock-desk-inventory-*`（含完整帳冊）可能留在系統暫存資料夾。
- 中途失敗的備份資料夾可能不完整，不會自動刪除。

## 兩種模式

在 `apps/stock-desk/backend` 下執行。沒有第三方依賴，直接用 Python 3.12 以上的 `python` 也可以。

```
uv run --frozen --no-sync python scripts/adr0049_inventory/run_inventory.py <複本路徑>
uv run --frozen --no-sync python scripts/adr0049_inventory/run_inventory.py <複本路徑> --result
```

- **開發者模式**（不加參數）：印出下面「輸出」一節的全部項目。
- **結果模式**（`--result`，給一鍵檔呼叫）：只印中文結果，編碼固定為 UTF-8。
  - 沒有正常完成時（結束碼不是 0），只印「請先停在這裡」那一句和原因，不印任何數字，也不印錯誤代碼。
    要查代碼，用開發者模式對同一份複本再跑一次。
  - 結束碼 0 只代表盤點完成，結果句仍可能是「請先停在這裡」。
  - 日期是電腦的本地日期；A／B 分類仍用 UTC 日期，和 app 評估時相同。因此這個模式不接受 `--as-of`。
  - 外層流程在呼叫本工具之前就失敗時，顯示 `result_text.NOT_COMPLETED_TEXT`，不要另寫句子。

## 準備複本（開發者手動執行時）

以下只適用以 `dev-up.bat` 啟動的產品。用 Docker 執行時，帳冊在 named volume 裡，不在 `backend/data/`，
照下面複製會拿到不存在或過期的檔案。

1. **停服務**：關掉 stock-desk 的全部視窗（後端、前端、排程）。
2. **複製**：在 `backend/data/` 以外建一個新的空資料夾，複製下列檔案。
   後兩個不一定存在，**有就要一起複製**，否則最近的資料會漏掉。
3. **改名**：工具會拒絕檔名仍是 `stock-desk.db` 的檔案，三個檔要一起改名：

   | 原檔（`backend/data/`） | 複本 |
   |---|---|
   | `stock-desk.db` | `inventory-copy.db` |
   | `stock-desk.db-wal`（若有） | `inventory-copy.db-wal` |
   | `stock-desk.db-shm`（若有） | `inventory-copy.db-shm` |

4. 執行後刪除複本資料夾（裡面是完整帳冊）。

`--as-of YYYY-MM-DD`（放在路徑之後）指定「今天」，預設為 UTC 日期，和 app 評估時用的相同。
它影響 A／B 分類、採用哪個收盤價，以及哪一版規則生效。

## 輸出（開發者模式）

每行是「名稱、Tab、值」。金額以元為單位，預留金額進位到整數，所以各類相加可能比合計多最多 3 元；
`consistency_ok` 用進位前的數值核對，不受影響。

| 名稱 | 意義 |
|---|---|
| `class_A_*` | A 類：未結算，預定執行日晚於今天 |
| `class_B_*` | B 類：未結算，已到期但還沒有開盤價可結算 |
| `class_C_*` | C 類：未結算，但同一批已經是 open／closed／skipped，不會再結算 |
| `class_D_*` | D 類：已判定成交，但批次不是 open／closed（帳冊沒有扣到錢） |
| `total_*` | 四類合計 |
| `*_count` | 筆數 |
| `*_reserve_bounded_lines` | 預留金額 R，**只含**限價帶完整的買單 |
| `*_unbounded_count` | 限價帶缺任一端、算不出最高成交價的筆數。`total` 這一項大於 0 時，R 合計不完整 |
| `consistency_ok` | 1 表示四類的筆數與金額加總等於合計；0 表示不等，結果不能用 |
| `band_only_limit_low_missing` | 只缺下限的筆數 |
| `band_only_limit_high_missing` | 只缺上限的筆數 |
| `band_both_missing` | 兩端都缺的筆數 |
| `band_complete_reference_missing` | 兩端都有、但沒有參考價的筆數（以上限計價，不會停買） |
| `batch_no_null_count` | 沒有批次號的買單筆數；大於 0 時結果句是「請先停在這裡」，並送風控 |
| `ESTIMATE_cash_floor_ratio` | 估算採用的現金底線比例 |
| `ESTIMATE_B0` | 上線後第一次評估的可買額度**估算**；`NA` 表示算不出來 |
| `ESTIMATE_buys_paused` | 1 表示依估算會暫停全部新買單 |
| `ESTIMATE_pause_reasons` | 暫停原因，可同時多個，見下表 |
| `ESTIMATE_holdings_by_*` | 持有中的批次，各用哪種價格計值的批數 |
| `ASSUMPTION` | 估算所用的假設，逐行列出 |

| 暫停原因 | 意義 |
|---|---|
| `cash_negative` | 帳上現金是負數 |
| `total_assets_not_positive` | 總資產不是正數 |
| `holding_unpriced` | 有持股完全沒有價格可用 |
| `reserve_unbounded` | 有在途買單缺限價帶 |
| `nothing_left_after_reserve` | 扣掉預留後沒有額度 |

「規則版本不一致」只會發生在評估進行當中，盤點看不到。

## 結束碼

兩種模式的結束碼相同；下表的輸出是開發者模式的。

| 結束碼 | 輸出 | 處理 |
|---|---|---|
| 0 | 完整盤點 | 無 |
| 1 | `INVENTORY ERROR <代碼>` | 沒有任何盤點數字可用。`copy_not_found`：路徑不對。`wal_not_renamed`：`-wal` 沒有一起改名。`database_unreadable`：不是資料庫，或缺少資料表／欄位。`unexpected_value`：有 app 也讀不懂的值 |
| 2 | 用法說明 | 參數不對 |
| 3 | `INVENTORY REFUSED <代碼>` | 指到正式帳冊（檔名、資料夾，或 `STOCK_DESK_DB_PATH` 指定的檔）；沒有開啟任何檔案。請改指向複本 |

限制：正式帳冊的位置只能從預設路徑和目前視窗的 `STOCK_DESK_DB_PATH` 判斷
（相對路徑會分別以目前資料夾和 `backend/` 解析）。如果正式帳冊用了別的檔名，
又只寫在 `.env` 裡，工具認不出來，請自行確認指到的是複本。
