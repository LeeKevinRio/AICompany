# PR-F 出清版 HOLDING_NOTE 交件

- 審查者：dev-lead
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

PR-F（RC-1712）已在 `fix/rc1712-holding-note-exit-covered` 實作完成，共 1 個 commit。全套驗證通過：12362 passed、0 failed，coverage 97.83%。5 項變異都被測試抓到，每項還原後用 cmp 確認與原檔相同。全程沒有遇到須停下的項目。

- 引擎 diff 為 0；`DATA_GAP_HOLDING_NOTE` 字面 diff 為 0。
- `plan_emergency_exit`、`classify_exit_batches`、`_replace`、`_settle_pending`、`_unauthored_evaluation`、`emergency_exit` 都用 AST 比對過，與 HEAD 逐字相同。
- PR-E 範圍（`SETTLEMENT_SUMMARY`）沒有碰。

還不算完成：要經 qa-reviewer 審查（含 Codex），再由 qa-e2e 擷取同頁畫面，交風控複核。

## 各部門回報

### dev-lead

**Commit**
- `e8e50618 fix: 全部持有批次皆有涵蓋出清指令時改用出清版 HOLDING_NOTE（RC-1712）`
- 起點 `3dc67444`。沒有 push、rebase 或 amend。

**實作摘要**
- **新常數**：`wording.py:338` 的 `DATA_GAP_HOLDING_EXIT_COVERED_NOTE`，字面就是 RC-1747 定稿。
- **`exit_covered_holding_notes`**（`service.py:901`）：新增的純函式，呼叫點在 `evaluate_today` 的 `same_day_warnings(...)` 之後（`:2349`）。
  - 換句條件：用同一次 in-flight 讀取的 `in_flight.exits.state`，加上 `settled_series_for(run.loaded)`，呼叫一次 `classify_exit_batches`。
  - 持有批次取自 `book`，條件是 `open` 且 `remaining_shares>0`，以 `(symbol, batch_no)` 比對。該檔每一批都要有 `live` 列才換句。
  - `exits.covering` 為空就直接回傳，不換句。
  - 錨點必須恰好出現 1 次，才原位替換那一處；否則什麼都不做，不使用 `_replace`。
- **共用 helper**
  - `_gap_labels`（`:618`）和 `_gap_sentence`（`:631`）：`same_day_warnings` 的錨點、新函式找的錨點、新句本身，都由同一個 `template.format(` 渲染。整個 app 裡 `DATA_GAP_HOLDING_NOTE.format(` 和 `DATA_GAP_HOLDING_EXIT_COVERED_NOTE.format(` 都是 0 次。
  - `settled_series_for`（`:368`）：區塊（`_pending_exit_lines`）和新函式共用，保證兩邊是「同一個 series_for」。
  - `same_day_warnings` 裡 `wording.DATA_GAP_NOTE` 仍留在原處，所以 RC-1713 5e 的守衛照樣成立。

**變更檔案**（路徑前綴 `/home/user/AICompany/.claude/worktrees/pr-f-holding/apps/stock-desk/backend/`）
- `app/playbook/wording.py`：只新增常數與英文註解。
- `app/playbook/service.py`：新增 3 個 helper 與 1 個純函式、1 個呼叫點；錨點渲染和 `_pending_exit_lines` 的 series_for 改走共用 helper，輸出不變。
- `tests/test_playbook_n190_wording.py`：新增 `RULING_1211F` 和 `RULED` 登記，用 `_after_bold` 讀 RC-1747 標題；另加 `RC1747_FORBIDDEN` 和 J3 守衛。沒有重用 `RULING_1211B`、`RULING_1211C`、`RULING_1211D`。
- `tests/test_playbook_n190_contract.py`：`:303` 的佔位符契約迴圈加入新常數。
- `tests/test_playbook_pending_exit_block.py`：`test_f_a_failed_load_keeps_every_row_covering` 補上 warnings 斷言（2330、2454 都換成新句，原句消失）。
- `tests/test_playbook_rc1712_exit_covered_holding_note.py`：新檔，24 個測試函式，展開參數後共 28 個案例。

**RC-1725 十條對照**
1. 呼叫位置在 `same_day_warnings` 之後，是純函式。AST 測試確認行號在其後。
2. 條件來自同一次 in-flight 讀取和 `settled_series_for(run.loaded)`。不讀 `_pending_exit_lines`；`read_in_flight` 在函式內只呼叫 1 次。由 AST 測試和 t5 驗證。
3. 持有批次以 `book` 為準；缺任何一批不換句；`covering` 為空不換句。各有一個純函式測試。
4. 錨點和 `same_day_warnings` 用同一個 `_gap_sentence`，沒有第三份 `.format(`。既有輸出 diff 為 0：實作後、新測試加入前跑過全套，12332 passed。
5. 找不到錨點不做事，也不附加；只替換一處。`DATA_GAP_NOTE`、B-4、`UNAUTHORED_HOLDING_NOTE` 都不碰，未授權路徑不受影響。由 t4、t7、純函式測試和未授權路徑測試驗證。
6. `wording.py` 沒有任何刪除行；`engine.py` 的 diff 為 0。
7. 已列入 `RULED`、`B_FORBIDDEN` 和 contract:303。佔位符集合由 Formatter 斷言與 `DATA_GAP_HOLDING_NOTE` 相同，標籤和子句都走 PR-A 的函式。
8. t1～t9 都走實際 `/today`，test_f 已補斷言。對照見下一節。
9. 常數、呼叫點和測試在同一個 commit。審查還沒做。
10. 三個出清模板的 S/P 句沒有改（`wording.py` 只新增）。

**RC-1746 J1～J5 對照**
- J1：字面只從 RC-1747 轉存檔的粗體標題下一行重讀，不讀起草檔，也不讀 RC-1730～1746 那份。
- J2：t10、t11 已補。t10 斷言新句逐字含「本次未評估這檔」。
- J3：開頭是「【停損今日無法評估】」，含 S/P 句；六個禁用詞，加上「即時／最新／已更新」，都不出現；「今日」只出現 2 次。
- J4：`with_source`（「快取資料」加「（來源 twse）」）和 `no_snapshot`（「資料不足」、子句為空）兩種情況都走 `/today` 驗證，沒有連續標點、空括號，也沒有殘留的佔位符。
- J5：畫面屬 qa-e2e 的工作，我這邊沒有做。

**t1～t11 對照**（都在新測試檔，test_f 除外）
- t1 `test_t1_every_batch_covered_replaces_the_sentence_where_it_stands`：和關掉替換的對照組比較，只有那一處被原位換掉；新句 → A → B 的順序不變；原句消失。
- t2 `test_t2_a_stale_line_alone_keeps_the_original`：只有 stale 時保留原句，warnings 和對照組相同。
- t3 `test_t3_one_of_two_batches_covered_keeps_the_original`：第二批沒有出清列、或只有 stale，兩種情況都保留原句。
- t4 `test_t4_after_jia_nothing_is_replaced_or_added`：
  - 實際跑兩次：第一次資料可用、寫入 mark，第二次是 `cached_stale`；
  - B-4 那一檔 B-4 不變；刪句那一檔不追加任何句子；warnings 長度和對照組相同。
- t5 `test_t5_warnings_are_the_same_with_the_block_stubbed_out`：把區塊 stub 掉，warnings 不變，新句仍然出現；新句和區塊任何一句都不逐字相同。
- t6 `test_t6_replaced_exactly_when_every_held_batch_is_a_covering_row`：5 檔混合情境，逐檔驗證「換句」當且僅當「持有批次都在 covering 列裡」。
- t7 `test_t7_data_gap_note_of_a_symbol_that_holds_nothing_is_untouched`：不持有部位的那一檔，`DATA_GAP_NOTE` 不變。
- t8 `test_t8_a_past_due_covering_row_still_gets_the_sentence`：列上有 A-6 時仍然換句，並核對同頁的事實。
- t9 `test_t9_the_completeness_flag_stays_false`：spy 引擎，`rules_fully_evaluated` 為 False，引擎輸出裡仍是原句。
- t10 `test_t10_next_to_a_the_order_is_new_sentence_then_a_then_b`：順序是新句 → A → B。
- t11 `test_t11_a_covered_batch_with_a_stale_line_too_has_no_a12`：同一批有 covering 也有 stale 列時，只出現 A-11，沒有 A-12。t6 也對每個換句的檔驗證沒有 A-12。

**Golden 差異**
- `tests/golden/seam/pre_seam_responses.json` 和 `approved/*.json` 都不含「停損今日無法評估」，差異為 0。
- 全套 golden 測試都是綠燈。

**變異表**（每項都已還原，並用 cmp 確認與原檔相同）

| 變異 | 被抓到的測試 |
|---|---|
| 常數改一個字（未→沒） | RULED verbatim、J3 守衛、t10（3 failed） |
| 條件納入 stale | t2、t3[stale_line]、t6、純函式 series_for（4 failed） |
| 部分批次被涵蓋也換句（all→any） | t3 兩種情況、t6、純函式 in-flight 缺批（4 failed） |
| 找不到錨點時改成附加（`_replace`） | t4 兩種情況、純函式 no_anchor／anchor_twice、AST（5 failed） |
| 改讀 `_pending_exit_lines` | t5、AST 呼叫點、既有 T14、T15（4 failed） |

**停下的項目**：無。

**已知限制**
- 批次比對用 `(symbol, batch_no)`，不比對整個 `BatchState`。原因是 in-flight 讀取和 `book` 之間，`roll_peak_closes` 可能改到 `peak_close`；如果比對整個物件，會誤判成「批次已變動」。同一批的股數被減少（A-15）時仍視為同一批。請 qa-reviewer 確認這樣解讀 RC-1725 第 3 點是否可以接受。
- 錨點出現 2 次以上（實務上不會發生）時採「不做事」，以符合「只能恰好替換一處」。

## 驗證

- **靜態檢查**：`ruff check .` All checks passed；`ruff format --check .` 556 files already formatted；`mypy app tests` 檢查 544 個檔案，no issues。
- **測試**：`pytest --cov=app --cov-fail-under=90` 結果 12362 passed、2 xfailed、0 failed，總 coverage 97.83%。`service.py` 99%，未覆蓋的 4 行都不是新程式；`wording.py` 100%。
- **validate_agents**：`python3 scripts/validate_agents.py` 結果 OK，15 個 agents 全數通過。
- **環境**：venv 在 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/venv-prf`，COVERAGE_FILE 也在 scratchpad。只用 `tmp_path` 和假資料，沒有碰 `*.db` 或 `.env*`。
- **紀錄檔**
  - `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/prf-final-tests.log`
  - `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/prf-final-static.log`
  - 變異腳本：`/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/prf-mut/mutate.py`
  - 變異結果：同目錄下的 `m1_constant.log`～`m5_block.log`
- 我啟動的背景行程都已結束。

## 下一步

1. **qa-reviewer（含 Codex）**：依 RC-1725 第 9 點審查 `e8e50618`，重點看已知限制裡的 `(symbol, batch_no)` 比對解讀，以及 `settled_series_for` 是否就是「同一個 series_for」。
2. **qa-e2e**：依 RC-1725 第 9 點和 RC-1743 (iii) 擷取「新句和區塊同頁」的畫面；若 `/today` 會顯示回執，畫面要包含回執，交風控書面複核。
3. **coordinator**：登記 commit，並安排和 PR-E 的合併順序。依 RC-1727，後合併的一方要 rebase 到最新 main 後全套重跑；兩者應該沒有重疊。
