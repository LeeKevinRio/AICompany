# N-208 夾擊斷言補強交件

- 審查者：qa-automation
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
已在分支 `test/n208-utc-date-race` 補上 commit `df947961`，上一個 commit 是 b2177eba。只改了 `apps/stock-desk/backend/tests/test_r2_first_run.py`，產品碼沒動，沒有 skip 或 xfail。

- **夾擊斷言（對應 c）**：新增 `_compare_with_original`。
  - 同行程側在 `n208_count` 前後各讀一次 UTC 日期，斷言 `got ∈ {before, after}`。
  - 子行程側在 `_run_original` 前後各呼叫一次 `_subprocess_utc_today()`，斷言 `want ∈ {before', after'}`。
  - 舊的 ±1 天斷言已移除。平常零容差，只有真的跨 UTC 午夜才容許差一天。
  - 假時鐘下兩側各自取自己的時鐘，相容性不變。
- **筆數斷言（對應 b）**：兩邊 (d) 行筆數都必須剛好等於 `date_lines`。`no_table` 與 missing 是 0 筆，其餘案例是 1 筆。我核對了 `r2_first_run.py` 約第 165 行：(d) 行只在表存在後才輸出，測試結果也吻合。
- 其他行的逐字比對（`masked_actual == masked_expected`）、`code == expected_code`、`N208_COUNT_RESULT` 斷言都沒改。

## 各部門回報（qa-automation）
- 新增 `_utc_today`、`_compare_with_original`，並擴充 `_assert_same_except_utc_date` 的參數。
- 兩個呼叫端（參數化案例與 missing 案例）都改走 `_compare_with_original`。

## 驗證
以下都是實測輸出：
- 該檔 pytest：58 passed。
- 假時鐘（`FAKE_NOW=2027-04-01T12:00:00+00:00`，`-p fakeclock_plugin`，PYTHONPATH 依指定）：58 passed。
- `ruff check .`：All checks passed。
- `ruff format --check .`：548 files already formatted。
- `mypy app tests`：no issues found in 536 source files。
- 根目錄 `python scripts/validate_agents.py`：OK（15 個 agents 通過）。
- 變異驗證：
  - 暫時把 `scripts/r2_first_run.py` 的 `today` 加一天，模擬同行程側偏差一天，這正是 ±1 天容許範圍吃掉的情形。
  - 結果 6 failed、52 passed。6 個失敗都在 `test_n208_output_is_identical_to_the_instructions_snippet`，案例是 populated、no_params、key_absent、unreadable、no_rows、gap_batches。`no_table` 沒有 (d) 行所以不受影響，missing 案例也一樣沒有 (d) 行。
  - 已用備份還原，`git status` 乾淨，產品檔無殘留改動。
  - 我沒有真的切換系統時區，用的是「加一天」的 monkeypatch 式變異，效果等同本地時區偏一天。
  - `len(dates)` 斷言沒有另做變異驗證。

## 下一步
- 請 qa-reviewer 複審這個 commit。
- 沒有 push、rebase、amend 或 reset。

## Diff（相對 b2177eba）
numstat：`36	15	apps/stock-desk/backend/tests/test_r2_first_run.py`

```diff
@@ -389,23 +389,48 @@ def _subprocess_utc_today() -> date:
-def _assert_same_except_utc_date(actual: list[str], expected: list[str]) -> None:
-    """... checked against its own clock. ... within one day of a reference ..."""
+def _utc_today() -> date:
+    return datetime.now(UTC).date()
+
+
+def _assert_same_except_utc_date(
+    actual: list[str],
+    expected: list[str],
+    in_process_window: tuple[date, date],
+    subprocess_window: tuple[date, date],
+    date_lines: int,
+) -> None:
+    """Every line identical, except the (d) date, which is bracketed by its own clock. ..."""
     masked_actual, dates_actual = _mask_date(actual)
     masked_expected, dates_expected = _mask_date(expected)
     assert masked_actual == masked_expected
-    assert len(dates_actual) == len(dates_expected)
-    in_process_today = datetime.now(UTC).date()
-    subprocess_today = _subprocess_utc_today()
+    assert len(dates_actual) == date_lines
+    assert len(dates_expected) == date_lines
     for got in dates_actual:
-        assert abs((got - in_process_today).days) <= 1
+        assert got in set(in_process_window)
     for want in dates_expected:
-        assert abs((want - subprocess_today).days) <= 1
+        assert want in set(subprocess_window)
+
+
+def _compare_with_original(db: Path, date_lines: int) -> tuple[list[str], int, int]:
+    sub_before = _subprocess_utc_today()
+    expected, expected_code = _run_original(db)
+    sub_after = _subprocess_utc_today()
+    before = _utc_today()
+    lines, code = r2.n208_count(db)
+    after = _utc_today()
+    _assert_same_except_utc_date(
+        lines, expected, (before, after), (sub_before, sub_after), date_lines
+    )
+    return lines, code, expected_code
@@ test_n208_output_is_identical_to_the_instructions_snippet
-    expected, expected_code = _run_original(db)
-    lines, code = r2.n208_count(db)
-    _assert_same_except_utc_date(lines, expected)
+    lines, code, expected_code = _compare_with_original(db, 0 if kind == "no_table" else 1)
@@ test_n208_missing_file_matches_the_snippet
-    expected, expected_code = _run_original(missing)
-    lines, code = r2.n208_count(missing)
-    _assert_same_except_utc_date(lines, expected)
+    _lines, code, expected_code = _compare_with_original(missing, 0)
```
（docstring 在此略寫，完整內容見 `git diff b2177eba HEAD`。）

檔案：`/home/user/AICompany/.claude/worktrees/n208-date-race/apps/stock-desk/backend/tests/test_r2_first_run.py`
