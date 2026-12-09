# N-208 日期競態修正交件

- 審查者：qa-automation
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
N-208 snippet 比對的 UTC 日期競態已修好，只改了測試，沒動產品碼。
- 分支 `test/n208-utc-date-race`，worktree 在 `/home/user/AICompany/.claude/worktrees/n208-date-race`，已 commit，沒有 push、rebase、amend 或 reset。
- 沒有 skip 或 xfail，其他行的逐字比對也沒有放寬。
- 改動檔案：`apps/stock-desk/backend/tests/test_r2_first_run.py`。
- numstat：`62  2  apps/stock-desk/backend/tests/test_r2_first_run.py`（只有這一個檔案）。

## 各部門回報（qa-automation）
- **日期注入點**：沒有。`scripts/r2_first_run.py:151` 直接呼叫 `datetime.now(UTC)`，原始 snippet 也直接讀 `datetime.now(timezone.utc)`。所以走優先序 (2)。
- **改法**：
  - 新增 `_mask_date`。它用 regex 抓 `(d) rule_params_in_force_on (UTC date, same basis as backend): <date>` 那一行，把日期換成 `<UTC-DATE>` 佔位符，同時取出日期。
  - 新增 `_assert_same_except_utc_date`。遮罩後所有行必須逐字相等，兩邊 (d) 行的筆數也必須相同。
  - 新增 `_subprocess_utc_today`，用新的子行程讀一次真時鐘。
- **為什麼不是直接比兩邊日期差 ≤ 1 天**：我先照這個寫了，在假時鐘下 6 個參數全部失敗（差 113 天）。假時鐘（time-machine）只推動同行程的時鐘，snippet 的子行程仍讀真時鐘。
- **最後的斷言**：
  - 同行程那側的日期，要和 `datetime.now(UTC).date()`（同行程時鐘）相差不超過 1 天。
  - 子行程那側的日期，要和 `_subprocess_utc_today()`（子行程時鐘）相差不超過 1 天。
  - 格式不符 `\d{4}-\d{2}-\d{2}` 時，regex 不會匹配，那行不會被遮罩，遮罩後的逐字比對會失敗。
  - 缺點：假時鐘下兩邊日期本來就不同，所以我沒有直接比兩邊日期，也就不會抓到「兩邊差 2 天」這類只在真實時鐘下才有意義的情形。真實時鐘下兩個參考日期相同，所以效果等同兩邊相差不超過 1 天。
- **套用範圍**：`test_n208_output_is_identical_to_the_instructions_snippet`（6 個參數）和 `test_n208_missing_file_matches_the_snippet` 都套用了新斷言，後者原本是元組比對。missing 那個案例沒有 (d) 行，所以只確認 `len(dates_actual) == len(dates_expected)`（兩邊都是 0）。
- **未處理**：
  - 其他行是否會因日期邊界而不同，這次沒處理。例如 `playbook_rule_params` 的生效日期恰好落在跨日那一刻。種子資料用 2026-01-01 和 2999-01-01，實務上不會碰到。
  - 其他測試可能也有類似的子行程對同行程時鐘問題，這次沒盤查。

## 驗證
以下都在 `apps/stock-desk/backend` 下執行。
- `uv run pytest tests/test_r2_first_run.py -q`：58 passed。
- 假時鐘：`FAKE_NOW=2027-04-01T12:00:00+00:00`，用 `-p fakeclock_plugin` 跑同一檔，58 passed（修之前這 6 個參數會失敗）。
  - plugin 用法需要調整：專案 venv 沒有 time_machine，所以 `PYTHONPATH` 要同時放 scratchpad 目錄和 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/venv/lib/python3.13/site-packages`。plugin 檔本身沒改。
- `uv run ruff check .`：All checks passed。
- `uv run ruff format --check .`：548 files already formatted。
- `uv run mypy app tests`：Success, no issues found in 536 source files。
- 根目錄 `python3 scripts/validate_agents.py`：OK，15 個 agents 全數通過。
- commit 訊息為 `test: 修正 N-208 snippet 比對的 UTC 日期競態`，結尾已加你指定的兩行。
- 工作樹乾淨，只動了該測試檔。

## 下一步
- 建議交 qa-reviewer 審查這個 commit（含 Codex 第二意見），通過後再合併。
- 子行程不吃假時鐘，這點可能影響別的測試。若要把所有時間相依測試收乾淨，需要另開盤查。
