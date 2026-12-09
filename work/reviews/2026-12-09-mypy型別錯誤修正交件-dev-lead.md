# mypy 型別錯誤修正交件與 workflow 步驟清單

- 審查者：dev-lead
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
mypy 錯誤已修好，並 commit 在本機分支 `fix/mypy-advice-budget-tests`（`63e97d29`，起點 `9daf70fd`），沒有 push。修後 `uv run mypy app tests` 是 0 errors；ruff、ruff format、全套 pytest 都通過。CI 的 Pytest 步驟還有一道 coverage 門檻（`--cov-fail-under=90`），這次沒有跑出結果，詳見「驗證」。

## 各部門回報

### dev-lead

**實作摘要**
- **錯誤來源和任務單寫的不同：** 出錯的是 `THIN_ADD_SIGNALS = {"ma": {...}}`，不是 `_FULL_INDICATORS`。mypy 把 `THIN_ADD_SIGNALS` 推斷成 `dict[str, dict[str, float]]`，用 `**` 展開傳給 `make_signals` 時，要逐一對上它所有關鍵字參數（`str`、`float | None` 等），所以每一行出 4 個錯，3 行共 12 個。`_FULL_INDICATORS` 本來就標成 `dict[str, Any]`，mypy 沒有報它，我沒動。
- **修法：** 改成依鍵名明確傳參。常數改名為 `THIN_ADD_MA: dict[str, float | None]`，型別對上 `make_signals(ma=...)` 的參數；三處 `make_signals(**THIN_ADD_SIGNALS)` 都換成 `make_signals(ma=THIN_ADD_MA)`。
- **傳進去的資料沒變：** 仍然只有 ma_5/ma_20/ma_60 這三條均線。沒有加 `# type: ignore`，沒改 `make_signals`、`app/` 或 mypy 設定。
- **斷言和測試數沒變：** 用 grep 和 HEAD 比對，`def test_` 都是 20 個，`assert` 都是 84 個；參數化 case 沒動。

**變更檔案**
- `/home/user/AICompany/.claude/worktrees/fix-mypy-budget-tests/apps/stock-desk/backend/tests/test_advice_budget_from_default.py`：把 `**` 展開改成 `ma=` 具名傳參，並補上型別標註。

numstat：
```
4	4	apps/stock-desk/backend/tests/test_advice_budget_from_default.py
```

diff：
```diff
@@ -243,12 +243,12 @@
 #: Moving averages only: rule set 1.1.0 aggregates to ``add`` on 4 of 12 rules.
-THIN_ADD_SIGNALS = {"ma": {"ma_5": 108.0, "ma_20": 105.0, "ma_60": 100.0}}
+THIN_ADD_MA: dict[str, float | None] = {"ma_5": 108.0, "ma_20": 105.0, "ma_60": 100.0}
 
 
 def test_path_d_thin_data_on_a_held_card_is_insufficient_data_with_no_buy_range() -> None:
-    clean = _card(make_signals(**THIN_ADD_SIGNALS), _portfolio(), from_default=False)
-    default = _card(make_signals(**THIN_ADD_SIGNALS), _portfolio(), from_default=True)
+    clean = _card(make_signals(ma=THIN_ADD_MA), _portfolio(), from_default=False)
+    default = _card(make_signals(ma=THIN_ADD_MA), _portfolio(), from_default=True)
@@ -268,7 +268,7 @@
-        lambda symbol, bars, **_: make_signals(**THIN_ADD_SIGNALS),
+        lambda symbol, bars, **_: make_signals(ma=THIN_ADD_MA),
```

**`.github/workflows/stock-desk.yml` 各 job 完整步驟**

觸發條件：push 或 PR 到 `product/stock-desk`，且改動路徑落在 `apps/stock-desk/**`、`.github/workflows/stock-desk.yml`、`.github/workflows/scripts/verify_stock_desk_compose.py` 之一。

- **backend**（ubuntu-latest，工作目錄 `apps/stock-desk/backend`）
  1. `actions/checkout@v4`
  2. `actions/setup-python@v5`，python-version `"3.12"`
  3. Install uv：`astral-sh/setup-uv@v5`
  4. Sync dependencies (frozen)：`uv sync --frozen`
  5. Ruff：`uv run ruff check .`
  6. Ruff format：`uv run ruff format --check .`
  7. Mypy (strict)：`uv run mypy app tests`
  8. Pytest：`uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=90`
- **frontend**（ubuntu-latest，工作目錄 `apps/stock-desk/frontend`）
  1. `actions/checkout@v4`
  2. `actions/setup-node@v4`，node-version `"22"`，cache `npm`，cache-dependency-path `apps/stock-desk/frontend/package-lock.json`
  3. Install dependencies：`npm ci`
  4. Type check：`npm run typecheck`
  5. Unit tests (vitest)：`npm test`
  6. Build：`npm run build`
- **compose-validate**（第三個 job，一併列給你做清單；工作目錄 `apps/stock-desk`）
  1. `actions/checkout@v4`
  2. Compose syntax and interpolation：`docker compose config > /dev/null`
  3. Shared database guard：`docker compose config --format json | python3 "$GITHUB_WORKSPACE/.github/workflows/scripts/verify_stock_desk_compose.py"`

本機檢查清單要注意兩點：
- CI 的 pytest 帶 coverage，門檻 90%，比 `-q -p no:cacheprovider` 嚴格。
- CI 用 Python 3.12，這次本機 `.venv` 是 3.13。

**已知限制**
- coverage 90% 門檻本機沒有跑出結論，原因見下段。

## 驗證
以下都在 worktree 的 `apps/stock-desk/backend` 下執行，數字取自實際輸出。
- **修前重現：** `uv run mypy app tests` → `Found 12 errors in 1 file (checked 536 source files)`，錯誤在第 250、251、271 行。
- **修後 mypy：** `Success: no issues found in 536 source files`
- **ruff：** `uv run ruff check .` → `All checks passed!`
- **ruff format：** `uv run ruff format --check .` → `548 files already formatted`
- **單檔測試：** `uv run --frozen pytest -q -p no:cacheprovider tests/test_advice_budget_from_default.py` → `41 passed, 1 warning in 1.70s`
- **全套測試：** `uv run --frozen pytest -q -p no:cacheprovider` → `12093 passed, 2 xfailed, 1 warning in 915.27s (0:15:15)`，EXIT=0。唯一的 warning 是 starlette testclient 的 DeprecationWarning。
- **coverage 版本沒跑完：** 我另外跑過帶 `--cov=app --cov-fail-under=90` 的全套，到 30 分鐘背景時限被系統終止，當時進度約 90%，沒有任何 F。所以 coverage 百分比和 90% 門檻這次沒有驗證到。
- **agent 定義檢查：** `python scripts/validate_agents.py` → `validate_agents: OK（15 個 agents 全數通過）`
- **Git：** commit `63e97d29 test: 修正預設預算退回測試的 mypy 型別錯誤`，結尾附指定的兩行 attribution。沒有 push、rebase、amend、reset；commit 後工作區乾淨。
- **其他限制都有遵守：** 沒讀 `.env*`、沒碰 `data/*.db`、沒對 `apps/` 根遞迴搜尋（grep 只限 backend 的 `tests`、`app`）、沒跑 `.bat`，也沒有被權限擋下。

## 下一步
1. 交 qa-reviewer 審查 `63e97d29`（含 Codex 第二意見）。
2. 審查通過後由 CEO 決定是否 push 和合併。CI 上的 Pytest 步驟會順便驗 coverage 90% 門檻，這是本機唯一沒驗到的項目；要先在本機確認的話，可以用較長時限重跑 `uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=90`。
3. 合併前的本機檢查清單建議照上面的 workflow 步驟更新：pytest 改成帶 coverage 的版本，並加上 frontend 和 compose-validate 兩個 job 的指令。
