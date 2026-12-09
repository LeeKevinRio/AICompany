# playbook 到期日期測試修正交件

- 審查者：dev-lead
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

時間炸彈修好了，在 worktree `/home/user/AICompany/.claude/worktrees/playbook-late-date`，分支 `fix/playbook-test-late-date`，從 `origin/product/stock-desk` 的 `e46f8a5b` 開出。已 commit 為 `b5255125`，標題是 `test: 修正 playbook 退出冪等測試寫死的恢復日到期`，結尾有指定的兩行 attribution。沒有 push、rebase、amend 或 reset。

修改前先重現了失敗：`1 failed, 42 passed`，錯誤正是 `assert '2027-01-06' == '2026-12-31'`。修改後該檔 43 支全過，backend 全套 `12079 passed, 2 xfailed`，全綠。

## 各部門回報（dev-lead）

### 實作摘要
- **為什麼會過期**：endpoint `POST /api/playbook/emergency-exit` 呼叫 `service.emergency_exit()` 時沒有傳 `today`。service 這時改用 `datetime.now(UTC).date()`，把它往後數 20 個交易日當恢復日（`app/playbook/service.py:2319` 起）。測試 fixture 只覆寫 `get_playbook_service`，沒有任何時鐘可以注入，所以只要真實日期往後走，算出的恢復日就會超過寫死的 2026-12-31。
- **修法**：這支 API 測試本來就註明跑真實時鐘（同檔 `test_two_posts...` 的 docstring 寫 "The endpoint runs on the real clock"），所以改成跟 service 用同一個時鐘來算儲存日。新增兩個測試內 helper：
  - `_real_today()`：跟 service 的 fallback 用一模一樣的寫法 `datetime.now(UTC).date()`。
  - `_late_for_the_real_clock()`：從今天往後數 `2 * FREEZE_DAYS`（40）個平日，沿用既有的 `weekdays_after` helper。用兩倍長度是為了在跨午夜或日曆有假日時也一定晚於算出的恢復日，保留原註解「A stored 恢復日 later than any submission here can compute（風控 F-c）」的意思。
- 原本的斷言 `freeze_until == late.isoformat()` 原樣保留，只把常數換成動態值。另外**多加**一條前置斷言 `_remaining(_real_today(), late) >= FREEZE_DAYS + 2`，寫法跟同檔其他 F-c 測試一致。它確保儲存日真的晚於當日能算出的日期，免得這支測試退化成什麼都沒驗。
- **模組層的 `LATE = date(2026, 12, 31)` 沒有動**：其他用到它的測試都是直接呼叫 service，並固定傳 `today=TUESDAY`（2026-08-11），結果跟真實時鐘無關，不會過期。只在它的註解補一句說明適用範圍。
- 沒改 `app/`，沒放寬或刪除斷言，沒加 skip/xfail，沒加新依賴，也沒新增 helper 檔。

### 變更檔案
- `/home/user/AICompany/.claude/worktrees/playbook-late-date/apps/stock-desk/backend/tests/test_playbook_exit_idempotency.py`：API 凍結測試的儲存恢復日改由真實時鐘推算，並加前置斷言。

numstat：
```
25	3	apps/stock-desk/backend/tests/test_playbook_exit_idempotency.py
```

diff：
```diff
@@ -15,7 +15,7 @@
-from datetime import date, timedelta
+from datetime import UTC, date, datetime, timedelta
@@ -57,9 +57,27 @@
 #: A stored 恢復日 later than any submission here can compute (風控 F-c).
+#: Only for the service calls, which all pass a fixed ``today``; the endpoint
+#: runs on the real clock and uses :func:`_late_for_the_real_clock` instead.
 LATE = date(2026, 12, 31)
 
 
+def _real_today() -> date:
+    """The day the endpoint stamps an exit with -- the service's own fallback."""
+    return datetime.now(UTC).date()
+
+
+def _late_for_the_real_clock() -> date:
+    """A stored 恢復日 later than the endpoint can compute on the real clock (風控 F-c).
+
+    The endpoint takes ``today`` from the wall clock, so any fixed date expires
+    once the clock passes it minus the freeze length. This is counted from the
+    same clock with twice the freeze length, so a run that crosses midnight, or
+    a calendar with holidays, still computes an earlier date than this one.
+    """
+    return weekdays_after(_real_today(), 2 * FREEZE_DAYS)
+
+
@@ -922,12 +940,16 @@ def test_an_exit_while_frozen_with_a_later_stored_date_is_still_200(
-    book.store.freeze_emergency(until=LATE)
+    late = _late_for_the_real_clock()
+    # The stored date must outlast what today's submission computes, or the
+    # endpoint would legitimately extend it and this would test nothing.
+    assert _remaining(_real_today(), late) >= FREEZE_DAYS + 2
+    book.store.freeze_emergency(until=late)
 
     for _ in range(2):
         response = client.post("/api/playbook/emergency-exit")
         assert response.status_code == 200
-        assert response.json()["freeze_until"] == LATE.isoformat()
+        assert response.json()["freeze_until"] == late.isoformat()
```

### 同類寫死未來日期清單（只列不修）
只在 `apps/stock-desk/backend/tests` 這個目錄掃，條件是 `date(...)`／`datetime(...)` 的字面值落在 2026-12-09 之後。下面是落在未來 90 天內（2026-12-09 到 2027-03-09）的。我逐一看過上下文，這些測試檔本身都沒有讀真實時鐘（沒有 `datetime.now`、`date.today`）。日期要嘛直接當參數傳入（`now=`、`computed_at=`、`approved_at=`），要嘛是純函式或格式化的輸入，判斷都不會到期：

- `test_advice_book.py:801`：`now=datetime(2027,1,1)` 明確注入。
- `test_forecast_store.py:1159`、`test_outlook_inputs.py:230`：純函式 `late_cutoff_at` 的輸入對輸出。
- `test_outlook_inputs.py:60`：`end=date(2027,1,1)` 搭配固定 fixture bars（`fixture_bars("FX-B")`）。
- `test_playbook_wording.py:544,546,562`：文案格式化，`freeze_until=date(2026,12,31)`。
- `test_playbook_exit_idempotency.py:62`：模組層 `LATE`，見上，只給固定 `today` 的 service 測試用。
- `test_sector_published_definitions.py:341,381,403,423,528`：`DAY` 是 2027-03-01，`now=`／`registered_at=` 都明確注入。
- `test_sectors_gate.py:94,114,349`：`computed_at`／`approved_at` 是 2027-03-01 起。
- `test_sectors_store.py:104,311,328,450`：`approved_at`／`computed_at` 是 2026-12-09 到 2027-01-02。

注意：這是靜態判讀。我只確認了測試檔本身不讀時鐘，沒有逐一追蹤被測的產品碼內部會不會拿牆鐘去比 `computed_at`／`approved_at`。其中 `test_sectors_gate.py` 和 `test_sectors_store.py` 最值得 qa-reviewer 順手確認。90 天外還有 2028 到 2032 年的字面值（例如 `test_api_sectors.py`、`test_sector_*`、`test_sector_source_scale.py`），不在這次的時間窗內。

### 已知限制
- 這支 API 測試現在依賴真實時鐘的程度跟改之前相同，只是不會再過期。如果之後要讓它完全可重現，需要在 endpoint 或 deps 加時鐘注入點，那會動到 `app/`，不在這次範圍。
- 全套結果裡的 `2 xfailed` 在這次改動之前就存在，與本次無關。

## 驗證

- **修改前重現**（該檔）：`1 failed, 42 passed`，`AssertionError: assert '2027-01-06' == '2026-12-31'`（line 930）。
- **修改後該檔**：`43 passed, 1 warning in 1.01s`。
- **用假時鐘模擬未來**（額外做的）：在 scratchpad 寫一個 pytest plugin，同時 monkeypatch service 和測試模組裡的 `datetime.now`。
  - 先確認假時鐘有作用：原始測試在 2026-11-01 是 `1 passed`，在 2026-12-09 是 `1 failed`。
  - 修改後的兩支 API 測試在 2026-12-09T23:59:59、2027-01-29、2027-12-31T23:59:59、2030-02-08 都是 `2 passed`。
- **backend 全套** `uv run --frozen pytest -q -p no:cacheprovider`（背景跑）：`12079 passed, 2 xfailed, 1 warning in 1020.39s (0:17:00)`，exit code 0。
- **`ruff check`**（改動檔）：`All checks passed!`。
- **`ruff format --check`**（改動檔）：`1 file already formatted`。
- **`python scripts/validate_agents.py`**：`validate_agents: OK（15 個 agents 全數通過）`。
- 沒有讀 `.env*`，沒有碰 `data/*.db`（測試都用 `tmp_path`），沒有對 `apps/` 根遞迴搜尋，沒有跑 `.bat`，也沒有被權限擋下的操作。

## 下一步

1. 請交 qa-reviewer 審查 commit `b5255125`（含 Codex 第二意見）。可以請他順手確認上面清單裡 sectors 相關測試的產品碼有沒有拿牆鐘做比對。
2. 審查通過後由 CEO 決定 push 和開 PR 到 `product/stock-desk`；這個修正會讓所有 PR 的 backend CI 恢復綠燈，建議優先合併。
3. 如果要讓 emergency-exit endpoint 可以注入時鐘（根治這類 API 測試對牆鐘的依賴），需要 tech-architect 評估後另開任務，因為會動到 `app/`。
