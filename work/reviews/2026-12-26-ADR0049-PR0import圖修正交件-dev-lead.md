# ADR-0049 PR-0 import 圖測試修正交件

- 審查者／交件者：dev-lead
- 日期：2026-12-26
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 實作摘要
import 圖測試的失敗已修好，後端全套全綠。沒有修改任何既有檔案。

- **commit**：`78a94fa4`，接在 `cf124482` 之後，分支 `feat/adr0049-pr0-inventory`，未 push、未合併。
- **原因**：`tests/test_import_graph.py` 禁止 `app/` 匯入 `scripts/`。它把 `scripts/` 下有 `__init__.py` 的資料夾視為子套件，並寫死只允許 `replay_eval`。PR-0 的空 `__init__.py` 讓盤點工具成了第二個。
- **修法**：比照 `n207_preflight`，刪掉那個空的 `__init__.py`。
- **匯入方式**：匯入語句一行都不用改。`scripts` 本身仍是套件，Python 3 會把沒有 `__init__.py` 的子資料夾當成 namespace package，所以 `from scripts.adr0049_inventory...` 照常可用。`.bat`、一鍵檔入口和三個 PR-0 測試檔因此都不必動。
- **附帶效果**：四個模組名（`one_click`、`one_click_start`、`result_text`、`run_inventory`）現在會被該測試逐一納入「`app/` 不得引用」的檢查。已搜尋 `app/`，沒有引用。

## 變更檔案（相對 `cf124482`）
皆在 `/home/user/AICompany/.claude/worktrees/agent-ac6733fe67b66a851/apps/stock-desk/backend/scripts/adr0049_inventory/`：
- `__init__.py`：刪除（原為 0 byte，是 PR-0 自己新增的檔案）。
- `one_click.py`：只改 docstring。第 1 行舊檔名改為 `stock-desk-inventory.bat`，並加兩行說明為何刻意沒有 `__init__.py`，避免日後被加回去。

## 驗證結果
| 項目 | 結果 |
|---|---|
| `uv sync --frozen` | 通過 |
| ruff check | All checks passed |
| ruff format --check | 589 files already formatted |
| mypy（派工單指定範圍） | no issues found in 576 source files |
| 掃描型測試（派工單的 `-k` 條件，另加 `adr0049`） | 738 passed |
| **後端全套** | **13523 passed、2 xfailed、0 failed，覆蓋率 97.85%，rc=0，29 分 45 秒** |

全套是在 `78a94fa4` 的內容上跑的，跑完工作目錄乾淨；沒有其他掃描型測試因 PR-0 失敗。

**只新增檔案**：`git diff --name-status df1769a3 HEAD` 的 10 個檔案全部是 `A`，因此 `app/`、`dev-up.bat`、CI、依賴都是零 diff。`git diff --stat df1769a3 HEAD`：
```
adr0049_inventory/README.md            | 165 +
adr0049_inventory/one_click.py         | 329 +
adr0049_inventory/one_click_start.py   |  38 +
adr0049_inventory/result_text.py       | 159 +
adr0049_inventory/run_inventory.py     | 597 +
scripts/stock-desk-inventory.bat       |  27 +
tests/test_adr0049_inventory.py        | 795 +
tests/test_adr0049_inventory_result.py | 271 +
tests/test_adr0049_one_click.py        | 411 +
work/dispatch/2026-12-26-ADR0049盤點操作步驟草稿-dev-lead.md | 32 +
10 files changed, 2824 insertions(+)
```

**字面未變**：下列檔案在 `cf124482` 與 HEAD 的 git blob hash 完全相同。
- `result_text.py`：`1a04203c`
- `stock-desk-inventory.bat`：`62fce2aa`（仍為純 ASCII、CRLF）
- `one_click_start.py`：`139c6693`
- `run_inventory.py`：`7c35e9e8`
- `README.md`：`f6e9dc8e`

三個測試檔未改，其中逐字比對定稿句子的測試也通過。`one_click.py` 的執行碼未變，RC-2330 相關行為不受影響。

## 已知限制
- 沒有在 Windows 上執行 `.bat`（依禁止事項）。一鍵檔入口以 `python -I -B` 啟動的路徑，由既有測試在 Linux 上驗證，且測試用的複本同樣沒有 `__init__.py`。
- CI 的 mypy 指令只列 `app tests scripts/replay_eval`，盤點工具大致靠測試匯入時帶到，`one_click_start.py` 沒有被測試匯入。這是原本就有的情況；本次已手動把整個資料夾納入檢查並通過。

## 交接
請交 qa-reviewer 覆核 `git diff cf124482 78a94fa4`，通過後再由 coordinator 重建合併。
