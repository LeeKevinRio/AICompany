# PR-D 出清缺資料揭露句交件

- 審查者：dev-lead
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

PR-D（RC-1670，medium）已實作完成，共 1 個 commit，CI 項目全部綠燈。**中途沒有停下的項目**：定稿 RC-1710-B 的五個佔位符，在呼叫點都取得到值，沒有和現行程式衝突。

- 新常數名稱是 **`EMERGENCY_EXIT_NO_DATA_NOTE`**。我刻意避開了含 `DATA_GAP_NOTE` 子字串的名稱，這樣 5d／5e 用一般 grep 計數時不會誤判。
- 執行期的字串和轉存檔用 `_after_bold` 重讀的結果相等，已在 `RULED` 登記。
- 還沒 push，也還沒經 qa-reviewer 審查，所以**不算完成**。

**commit 清單**（分支 `fix/rc1670-emergency-exit-missing-data-note`，起點 `eb884dd1`）
- `141f803b fix: 緊急出清缺資料回執改用 RC-1710-B 揭露句（RC-1670）`
  - 常數、呼叫點、改寫後的 exit_race 測試和其他測試都在這一個 commit，符合第 7 點。
  - 只有這一個 commit，所以「每個 commit 都綠」就是指 HEAD 綠燈。

## 各部門回報

### dev-lead

#### 實作摘要
- **`wording.py`**：只新增常數加英文註解，+11／−0，刪除行數是 0。所以 `DATA_GAP_NOTE`、HOLDING、EMERGENCY_EXIT_RESULT／EMPTY／ALREADY_PENDING、PENDING_EXIT_*、三個 S/P 句和 `SETTLEMENT_*` 的 diff 全部是 0。
- **`service.py`**（+9／−6），改了三處：
  - 第 302 行（`ExitPlan.warnings` 的註解）和第 384 行（docstring）改成英文，並寫出新常數名稱。
  - `if snapshot is None:` 分支（第 424-435 行）改成只呼叫 `wording.EMERGENCY_EXIT_NO_DATA_NOTE.format(symbol=batch.symbol, batch_no=batch.batch_no, shares=batch.remaining_shares, status_label=wording.data_status_label(series.status), execution_date=execution_date.isoformat())`。
  - `data_source_clause` 的呼叫已移除。
- Directive 建構和 `emergency_exit` 的 message 組裝都沒有變動。

#### 變更檔案（都在 `/home/user/AICompany/.claude/worktrees/pr-d-exit/apps/stock-desk/backend/` 底下）
- `app/playbook/wording.py`：新增 `EMERGENCY_EXIT_NO_DATA_NOTE`。
- `app/playbook/service.py`：改呼叫點，以及第 302、384 行的註解和 docstring。
- `tests/test_playbook_exit_race.py`：測試 a，期望值以字面寫出整句。
- `tests/test_playbook_n190_wording.py`：
  - 新增 `RULING_1211B` 和 `RULED` 的一筆登記，標記用 bold heading，註明不得用 `_item`；
  - 新增 B_FORBIDDEN 加上第 3 點 8 個字串的檢查。
- `tests/test_playbook_rc1654_status_labels.py`：測試 j，改寫 7a 的 EMERGENCY 測試，並更新模組 docstring。
- `tests/test_playbook_rc1670_exit_no_data_note.py`（新檔）：第 2 點、5a～5f，以及測試 b～i、k。

#### RC-1713 逐條對照

| 條 | 做法 | 對應的測試或核對 |
|---|---|---|
| 1 | 執行期值等於 RC-1710-B；從轉存檔 `_after_bold` 重讀，登記在 `RULED`；不計入 9 個常數 | `test_every_n190_sentence_is_the_ruling_verbatim[EMERGENCY_EXIT_NO_DATA_NOTE]` |
| 2 | 用 `string.Formatter().parse` 取得的集合等於 5 個佔位符，不含 status、source、source_clause | `test_the_placeholders_are_the_five_ruled_ones` |
| 3 | B_FORBIDDEN 的 8 個字，加上「不產生指令／未產生／無來源／（來源／即時／最新／今日／已更新」 | `test_rc1710_b_carries_no_forbidden_word` |
| 4 | `wording.py` 只有新增 | `git diff --numstat` 顯示 11 0 |
| 5a | 判斷條件是 `snapshot is None` | `test_5a`（AST 檢查）；`test_e` 從行為面擋住 |
| 5b | 傳參恰好是那 5 個、標籤用 `data_status_label`、沒有 `data_source_clause`、沒有 `"none"` | `test_5b`（AST 逐一比對引數） |
| 5c | `app/` 內 `.format(` 恰好 1 次，位置在 `plan_emergency_exit` | `test_5c`；grep 結果只有 `service.py:428` |
| 5d | `ExitPlan`（292-318）和 `plan_emergency_exit`（368-470）中，兩條正則都是 0 次 | `test_5d`（兩個參數）；grep 也是 0 |
| 5e | `service.py` 只剩 `:789`，在 `same_day_warnings` 內 | `test_5e` |
| 5f | `engine.py` 和 `service.py` 的 `"none" if` 都是 0 次 | `test_5f` |
| 6 | Directive 建構 diff 為 0；message 組裝 diff 為 0（`emergency_exit` 沒動） | 見 git diff hunk |
| 7 | 同一個 commit | `141f803b` |
| 8 | 前端 diff 為 0（`eb884dd1..HEAD -- apps/stock-desk/frontend` 是空的） | — |
| a | exit_race 改寫：保留 directives 含 2330、2454 和 `reference_price is None` 的斷言，期望值用字面寫出整句，日期是 2026-08-12 | `test_a_batch_that_only_appears_under_the_lock_...` |
| b | 每則 warning 都不含 5 個字串，也不含整詞 none、unavailable、insufficient_data | `_assert_no_contradiction`，用在 c、d、f、h、k |
| c | 檢查四項：warning 數等於無參考價的指令數；每筆恰好一則開頭相符；message 含「已產生 N 批、共 M 股」；warning 和 message 的日期一致 | `_assert_one_receipt`，用在 c、d、f、h、k |
| d | NOTHING_LOADED 和 `LoadedSeries([], "unavailable", "none")` 兩條路徑都有，另外加了 service 路徑 | `test_d_*`，3 支 |
| e | `"foo"` 渲染出「「foo」」 | `test_e_*` |
| f | freeze_kept：message 仍含「已產生 2 批、共 500 股」，以 S7 結尾，warning 照 c 的規則 | `test_f_*` |
| g | 資料仍缺時重複出清：`warnings == []`，message 等於 ALREADY_PENDING | `test_g_*` |
| h | 混合：只對 2454 出現 warning，2330 沒有；message 以 S2 結尾 | `test_h_*` |
| i | 5 種非空 bars 都會產生 snapshot，而且 `sorted_closes` 長度不變；只有空輸入回 None | `test_i_*` |
| j | 改寫清單：`test_7a_t1_on_the_emergency_path` 改成 `test_7a_the_emergency_path_renders_rc1710_b_not_t1`，期望值是字面的新句，並加上不含「不產生指令」；模組 docstring 註明 7a 的 T1 從此只指引擎路徑。7a 其他 4 支（t1/t2、t3/t8/t9、t7、t4）沒有變動 | — |
| k | 實際打 `POST /api/playbook/emergency-exit`，日期以子類固定為 TUESDAY，做法比照 rc1670 的離線重現；兩支都涵蓋 a 和 b：一般缺資料一支，NOTHING_LOADED 一支 | `test_k_*`，2 支 |
| l | golden 差異清單，見下 | — |

#### golden 差異清單（l）
- **0 處差異。**
- `tests/golden/seam/pre_seam_responses.json` 裡所有出清回執的 `warnings` 都是 `[]`：`after_exit/exit`、`after_exit/exit_repeat`、`unauthored/exit`。
- `approved/n168.json` 和 `n171a.json` 沒有任何以出清回執 warnings 為路徑的 delta。
- 唯一含「當日不產生指令」的 golden 字串屬於 ENTRY 系列文案（N168-D3），和本案無關。
- `eb884dd1..HEAD -- tests/golden` 的 diff 是空的；seam 測試在全套中通過。

## 驗證

都在 `apps/stock-desk/backend/` 下跑。venv 位置是 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/venv-prd`，COVERAGE_FILE 放在 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/prd-cov/.coverage`。

- `uv sync --frozen`：OK。
- `ruff check`：All checks passed!
- `ruff format --check`：553 files already formatted。新測試檔原本有 1 處格式差異，我已用 ruff format 修正，再跑全套。
- `mypy app tests`：Success: no issues found in 541 source files。
- `pytest --cov=app --cov-fail-under=90`：**12301 passed、2 xfailed、0 failed**，覆蓋率 97.82%，耗時 25 分 44 秒。完整 log 在 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/prd-cov/full.log`。
- repo 根目錄跑 `python scripts/validate_agents.py`：OK（15 個 agents 全數通過）。

**變異表**
- 腳本：`/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/prd-mut/mutate.py`，跑 4 個相關測試檔。
- 每項跑完都已還原，並用 `filecmp.cmp(shallow=False)` 和 md5 確認與備份相同。

| 變異 | 結果 | 抓到的測試 | 還原 |
|---|---|---|---|
| M1：常數「維持待結算」改成「維持未結算」 | 13 failed | RULED 比對、exit_race a、7a j、新檔 c～h、k | 相同 |
| M2：呼叫處改回 PR-A 的 `DATA_GAP_NOTE.format(... source_clause=...)` | 17 failed | 5a～5e、a、j、c～h、k | 相同 |
| M3：條件改成 `series.status == "unavailable"` | 2 failed | `test_5a`（結構）、`test_e`（「foo」絆線） | 相同 |

- M3 只抓到 2 支，原因是：這條路徑上 status 一律是 unavailable，行為測試本來就分不出差別。目前靠 AST 結構檢查和 e 的絆線擋住。

**機械核對（HEAD）**
- `EMERGENCY_EXIT_NO_DATA_NOTE.format(`：`app/` 內 1 次，在 `service.py:428`。
- `\bDATA_GAP_NOTE\b`：`ExitPlan` 範圍內 0 次，`plan_emergency_exit` 範圍內 0 次。
- `service.py` 的 `wording.DATA_GAP_NOTE`：1 次，在 `:789`，屬於 `same_day_warnings`。
- `"none" if`：`engine.py` 0 次，`service.py` 0 次。

**守則**
- 沒有 push、force、rebase、amend。
- 沒有讀 `.env*`，沒有碰 `*.db`，沒有遞迴搜尋 `apps/`。
  - 例外說明：測試 5c 本身會對 `backend/app/` 做 rglob，這是第 5c 點的要求。
- repo 內沒有 `.venv`。
- `.mypy_cache`、`.ruff_cache`、`__pycache__` 都在 gitignore 內，沒有被追蹤。
- 我啟動的背景行程（全套 pytest 和兩個等待迴圈）都已結束。沒有碰 `merge-pr-a-1654`。

## 已知限制
- RC-1711 第 4 點提到的一般路徑（`engine.py` 寫死 unavailable／none），PR-D 沒有處理，維持既有行為。
- RC-1712（HOLDING_NOTE 並列）和 RC-1716（結算日期）屬另案，PR-D 沒有碰。
- `test_d` 對 `LoadedSeries([], "unavailable", "none")` 這條路徑，是直接呼叫純函式 `plan_emergency_exit` 傳入 loaded 驗證的。service 和 API 路徑則靠「FakePriceService 沒 seed 時回 `([], UNAVAILABLE, "none")`」這個行為，由 c、f、h、k 涵蓋。

## 下一步
1. **qa-reviewer**：審查 `eb884dd1..141f803b`。Codex 第二意見要不要豁免，比照 CEO #58 由 CEO 決定。
2. **送風控**：審查完成後送 risk-compliance-officer，附上本回報的定稿對照、diff、測試對照表、golden 差異清單（0 處），以及 RC-1711 題 1 的書面確認：`/home/user/AICompany/work/reviews/2026-12-11-RC1711-1712-1716唯讀查證-dev-lead.md`。
3. **CEO**：
   - PR 描述要寫明常數名稱是 `EMERGENCY_EXIT_NO_DATA_NOTE`；
   - 請決定什麼時候 push 和開 PR；
   - 依 RC-1714 建議，與 PR-A 同一批出貨。
4. **qa-e2e**：PR-D 前端 diff 為 0，橫幅原樣顯示 warnings。要不要另外排實機驗收，由 qa 和 CEO 判定。
