# PR-A 回溯工具相容修正交件

- 審查者：dev-lead
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

TA 修訂九 (a′) 已實作完成，接在 `459a0341` 後面補了一個獨立 commit：`2ecca5cd fix: 回溯工具同時辨識 T9 新舊兩種順延句格式（RC-1667）`。

全套驗證全綠：**pytest 12241 passed、0 failed**，覆蓋率 97.81%。ruff、format、mypy 都乾淨，validate_agents 也 OK。

這個 commit 的 `app/` 零 diff。沒有 push、amend 或 rebase。

分支現況：`7e7f3177` → `9d452e1c` → `459a0341` → `2ecca5cd`。前兩個 commit 上 probe 測試仍是紅的，TA 裁示已註明這點可以接受。

## 各部門回報

### dev-lead

**`git diff 459a0341..HEAD --stat`**
```
 .../backend/scripts/n177_n190_backtrack_probe.py   |  55 +++--
 .../tests/test_n177_n190_backtrack_probe.py        | 236 ++++++++++++++++++---
 2 files changed, 248 insertions(+), 43 deletions(-)
```
只動了 C1 允許的兩個檔案。`tests/test_playbook_rc1654_status_labels.py` 沒有改：原本的模組層級常數 `L_TABLE` 就是用解析器從裁定檔重讀出來的，probe 測試直接 import 它。

**C1～C10 對照**
- **C1**：單一獨立 commit，只動 2 個檔案。`git diff 459a0341..HEAD -- apps/stock-desk/backend/app` 為 0 行。
- **C2**：
  - 已新增 `INDEX_GAP_MARKER_V1`、`INDEX_GAP_MARKER_V2`、`INDEX_GAP_MARKERS`、`INDEX_GAP_END_V1`、`INDEX_GAP_END_V2`、`INDEX_STATUS_BY_LABEL`（4 鍵）。
  - 舊名用 `grep -cE '\bINDEX_GAP_MARKER\b'` 查，兩個檔案都是 0。
  - 注意：如果照字面用「後面不接 `_`」來 grep，會命中 C2 自己規定的新名 `INDEX_GAP_MARKERS`（後面接 S）。所以我改用 `\b` 字邊界判斷。
- **C3**：probe 的 import 區零 diff（`^[-+](import|from)` grep 為空）。S3、S4 測試綠燈。
- **C4**：R3 條件改成 `(instr(rule_summary, ?) > 0 OR instr(rule_summary, ?) > 0)`，執行時傳入 `INDEX_GAP_MARKERS`。其他 SQL 常數零 diff。S2 測試綠燈。
- **C5**：`_index_status` 的規則：
  - 取最早出現的 marker；
  - V1 截到「）」後原值輸出；
  - V2 截到「」）」後用 `INDEX_STATUS_BY_LABEL` 反查，查不到就原值輸出；
  - 沒有終止符時回 None。
  - 不比對 `"none"`，不做 L2 反查。
- **C6**：原因判準改成 `any(any(m in r.rule_summary for m in INDEX_GAP_MARKERS) for r in r3)`。`m1_cached_stale` 的判定不變。
- **C7**：`sanitize`、`_TOKEN_RE`、`_FIXED_TEXT_KEYS`、`ENUM_VALUES` 零 diff。`SCHEMA_VERSION` 仍是 1。
- **C8**：
  - `SCRIPT_VERSION = "3"`；
  - `LIMITATIONS["L15"]` 和修訂九 6.6 逐字相同，已用規格檔核對；
  - docstring 的 Spec 行補上「修訂九」；
  - L1～L14 零 diff。
- **C9**：grep 結果見下方。
- **C10**：
  - probe 沒有 import app；
  - 沒有寫 DB；
  - `wording.py` 沒有改；
  - 報表的 `index_status` 不會出現中文標籤（T8 有斷言）。

**C9 的 grep 結果**
```
git diff 459a0341..HEAD -- apps/stock-desk/backend/scripts/n177_n190_backtrack_probe.py | grep -E '^[-+]N199_(FILL_NOT_BOOKED|SAME_BATCH_BLOCKED|MULTI_EXECUTED_BUY|BATCH_BUYS)_SQL\s*='
（輸出為空，grep exit=1）
```

**T1～T10 落點**（都在 `tests/test_n177_n190_backtrack_probe.py`）
- **T1**：`test_s11_v2_marker_is_the_text_before_the_label_in_the_engine_note`，取代原本的 S11 marker 測試。
- **T2**：
  - 頂層新增 `LEGACY_INDEX_GAP_DEFER_NOTE`，附上規定的註解；
  - 測試 `test_s11_v1_marker_is_the_text_before_the_status_in_the_frozen_old_note` 斷言 (i)～(iii)。
- **T3**：`test_s11_the_label_reverse_is_the_l_table_reversed`。
  - 用 `wording.data_status_label` 和 import 進來的 `L_TABLE` 各比對一次；
  - 斷言 4 個值互不相同，而且不含 `insufficient_data`。
- **T4**：
  - 新增 `_index_gap(status, count, fmt)`。legacy 用凍結舊句；current 用 `wording.INDEX_GAP_DEFER_NOTE.format(status_label=wording.data_status_label(s), ...)`。
  - `_m1_summary` 和 `_stage_m1` 都加上 `fmt` 參數，原第 951 行的 R3 跳過列也兩種格式都做。
  - `wording.INDEX_GAP_DEFER_NOTE.format(status=` 出現 0 次。唯一的 `.format(status=` 在 `LEGACY_INDEX_GAP_DEFER_NOTE` 上，這正是 T4 規定的寫法。
- **T5**：N190-B、N190-C、N190-D 三個測試都以 `fmt ∈ {legacy, current}` 參數化，期望值沒有改。
- **T6**：新增 `test_a_current_and_a_legacy_line_of_one_batch_on_one_day`，斷言下列全部成立：
  - SQL 撈到 3 列；
  - `deferred_batches == 1`；
  - `index_status == ["cached_stale"]`；
  - `line_ids` 含 3 筆（M1 新舊各一，加上 R3）；
  - 原因類別是「指數缺漏順延累計」；
  - `m1_cached_stale == 1`。
- **T7**：`test_the_marker_cuts_the_status_exactly_as_the_engine_wrote_it` 改成 12 列參數化表格，涵蓋：
  - V1 的 cached_stale；
  - V2 的 4 個 L 值，以及「資料不足」→ unavailable；
  - V2 的 missing、foo；
  - V2、V1 各缺終止符；
  - 沒有 marker。
- **T8**：
  - 原第 1815、1824 行改用 V1；
  - 新增兩筆 V2 列：「對應需建議」對到 `UNEXPECTED_TOKEN`，「快取資料」對到 cached_stale；
  - S8 掃描乾淨、報表不含「本批順延」，並斷言 `index_status` 不含 L 表的任何中文標籤。
- **T9**：
  - `test_s11_the_marker_selects_exactly_the_index_gap_lines` 以兩種格式參數化；
  - 新增反例：含 T8 字面「加權指數資料狀態為「資料不足」，…」的 R3 列不會被撈到；
  - 沒有 marker 的 R3 列不會被撈到（`_stage_m1` 原本就有這筆）。
- **T10**：
  - 原第 1120、1126 行改成 `range(1, 16)`；
  - 新增 `test_l15_is_the_revision_nine_wording_and_is_in_the_markdown`，逐字比對 L15，斷言 markdown 含 `- L15：` 加全文，並通過 S8 禁字掃描。
- 另外，版本斷言同步改成 `version=3`，`script_version == "3"`。

**T11 變異驗證表**

每項變異前先把檔案備份到 scratchpad 的 `probe.mut.bak`，做完就還原。最後 `cmp` 確認還原後的 `scripts/n177_n190_backtrack_probe.py` 和備份完全相同，輸出 `restored-identical`。

| 變異 | 結果 |
|---|---|
| V2 改一個字（「→『） | 13 failed：`n190_b[current]`、T7 的 v2 各列等 |
| 從 `INDEX_GAP_MARKERS` 拿掉 V2 | 106 failed：SQL 參數數量對不上，凡是執行 probe 的測試都紅；T7 的 v2 列也紅 |
| 拿掉反查（V2 一律原值輸出） | 9 failed：`n190_b[current]`、T7 的 v2-fresh／backup／cached_stale／unavailable／資料不足 等 |
| `INDEX_STATUS_BY_LABEL` 加上 `insufficient_data`（另一個鍵） | 1 failed：`test_s11_the_label_reverse_is_the_l_table_reversed` |
| 加做：以 `**{"資料不足": "insufficient_data"}` 覆蓋原本的鍵 | 3 failed：T7 的 v2-unavailable、v2-資料不足，以及 T3 |

## 驗證

在 `apps/stock-desk/backend/` 執行。venv 放在 scratchpad 的 `venv-pb`，COVERAGE_FILE 也放在 scratchpad。

| 項目 | 結果 |
|---|---|
| `uv sync --frozen` | Checked 46 packages |
| `uv run ruff check .` | All checks passed! |
| `uv run ruff format --check .` | 550 files already formatted |
| `uv run mypy app tests` | Success: no issues found in 538 source files |
| `uv run pytest --cov=app --cov-fail-under=90` | **12241 passed, 2 xfailed, 0 failed**，耗時 22 分 24 秒；覆蓋率 97.81%，達到門檻 |

repo 根目錄的 `python scripts/validate_agents.py`：`validate_agents: OK（15 個 agents 全數通過）`。

其他確認：
- 沒有碰 `.db`、`.env*`，沒有遞迴搜尋 `apps/`；
- 只結束了我自己啟動的行程；
- scratchpad 的 `merge-1640` 和其他 worktree 的 pytest 都沒有動。

## 下一步

1. **qa-reviewer**（含 Codex 第二意見）：審查範圍 `7e7f3177..HEAD`。probe commit `2ecca5cd` 逐條核對 C1～C10、T1～T10。
   - C2 的舊名核對請用 `\bINDEX_GAP_MARKER\b`，理由見上方 C2。
2. **coordinator**：把 TA 的「知會風控」草稿轉給 risk-compliance-officer（記錄用，不送審）。
3. qa 通過後，依 RC-1656′ 第 8 點送風控。probe commit 單獨列為「工具相容、非產品文案」，附上 TA 裁示檔 `work/reviews/2026-12-11-PR-A回溯工具T9相容裁示-技術架構.md` 作為依據。
