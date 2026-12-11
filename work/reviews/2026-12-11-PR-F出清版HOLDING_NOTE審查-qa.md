# PR-F 出清版 HOLDING_NOTE 審查

- 審查者：qa-reviewer
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

PR-F（RC-1712，分支 `fix/rc1712-holding-note-exit-covered`，`3dc67444..e8e50618`，1 個 commit）**審查通過**。

- 我逐行讀完 diff，沒有發現 blocking 項目。
- RC-1725 十條、RC-1746 J1～J4 與 t1～t11、RC-1763-T 都成立。
- 這次依 CEO #58 只做單一審查，未呼叫 codex。
- 我只能讀 diff，**沒有跑測試**。pytest 與 CI 綠燈請由 dev-lead 或 CI 確認。
- 流程上要說一件事：我多打了一條不在清單內的 `git diff --stat … -- engine.py frontend`，被權限系統擋下，沒有執行。engine.py 零差異改由 `--stat` 的檔案清單確認，該清單共 6 檔，沒有 engine.py，也沒有 frontend。

## 各部門回報

### qa-reviewer

**變更檔案：** `service.py`（+117）、`wording.py`（+12）、`n190_contract.py`、`n190_wording.py`、`pending_exit_block.py`，另有新增測試檔 `rc1712_exit_covered_holding_note.py`（814 行）。

**1. RC-1725 十條**

| 條 | 結果 | 依據 |
|---|---|---|
| 1 呼叫位置 | 符合 | `evaluate_today` 的呼叫在 `same_day_warnings(...)` 之後（service.py:2349）。函式為純函式，內部 `out = list(warnings)`，不改輸入。 |
| 2 條件來源 | 符合 | 用 `in_flight.exits.state`（2256 的那一次讀取）和 `settled_series_for(run.loaded)`。區塊那邊 `_pending_exit_lines` 也改走 `settled_series_for(loaded)`，兩處是同一個 helper。函式內只有一次 `classify_exit_batches`，沒有呼叫 `_pending_exit_lines`、沒有再讀 in-flight、也沒有再讀 series。 |
| 3 批次比對 | 符合 | 持有批次取自 `book`（引擎拿到的那份），判斷式為 `status == "open" and remaining_shares > 0`。分類結果缺任何一個持有批次、或只有 stale，就保留原句。`exits.covering` 為空時直接不換句。 |
| 4 錨點 | 符合 | 錨點與新句都經 `_gap_sentence`。`same_day_warnings` 的錨點呼叫（`_gap_sentence(gap, …)`）和新函式共用同一個渲染點。`app/` 下沒有第三份 `DATA_GAP_HOLDING_NOTE.format(`。 |
| 5 找不到錨點 | 符合 | `out.count(anchor) != 1` 就 `continue`，只做 `out[out.index(anchor)] = …`，沒有 append，沒有 `_replace`。未授權路徑 `_unauthored_evaluation` 沒有呼叫它，另有 AST 測試鎖住。 |
| 6 diff 限制 | 符合 | `wording.py` 只新增一個常數（+12 行含註解），`DATA_GAP_HOLDING_NOTE` 零差異。engine.py 不在 diff 檔案清單。 |
| 7 契約登記 | 符合 | `RULED` 登記 `RULING_1211F`。`B_FORBIDDEN` 檢查有套用。`contract:303` 的佔位符迴圈加入新常數。另有佔位符集合測試（與 `DATA_GAP_HOLDING_NOTE` 相同的三個佔位符）。 |
| 8 測試 | 符合 | t1～t9 皆有，走實際 `/today`。`test_f_a_failed_load_keeps_every_row_covering` 已補 warnings 斷言。 |
| 9 同一 commit | 符合 | 常數、呼叫點、測試在同一個 commit。qa-e2e 的畫面擷取不在本次範圍，仍待辦（見下一步）。 |
| 10 S/P 句 | 符合 | diff 沒有動出清模板的 S/P 句。 |

**2. 共用 helper 重構：輸出不變**
- `_gap_labels`、`_gap_sentence` 是把 `same_day_warnings` 內聯的兩段逐字搬出。前者是 `status_label`／`source_clause` 的計算，後者是 `gap.format(symbol=…, status_label=…, source_clause=…)`。輸入、輸出和判斷順序都一樣。
- `_pending_exit_lines` 原本是 `lambda symbol: series.get(symbol, NOTHING_LOADED).bars`，現在是 `settled_series_for(loaded)`，內容相同。
- 沒有動到既有行為。這是靜態比對的結論，執行層請以既有測試全綠佐證。

**3. RC-1763-T**
- diff 在 `plan_emergency_exit` 附近只有 service.py:365 前後的一個新增 hunk（插入 `settled_series_for`，位於該函式之前）。
- 該函式內部（迴圈、`if snapshot is None:`、`Directive(...)` 建構）沒有任何 hunk。
- 因此不觸發 RC-1763-T 重審。

**4. RC-1746 J1～J4、t1～t11**
- **J1**：字面與 RC-1747 標題行一致。`RULED` 指向 RC-1747 轉存檔，註記「只從本檔標題讀」，沒有讀起草檔。
- **J2**：t10 斷言「新句 → A → B」的順序，並斷言 `"本次未評估這檔" in new`（同時斷言 A 句含「本次未重新評估這檔」），也斷言沒有 B-4。t11 斷言同回應的區塊沒有 A-12，stale 列只帶 `PENDING_EXIT_STALE_ALSO_COVERED_NOTE`。t6 另外對 `PENDING_EXIT_STALE_UNCOVERED_NOTE` 做了一致性檢查。
- **J3**：以「【停損今日無法評估】」開頭，含「停損/停利（S/P 系列）今日無法依規則評估」。禁用字守衛為 `B_FORBIDDEN` 加「不產生指令、未產生、沒有指令、保護、已賣出、將於、即時、最新、已更新」。額外鎖「今日」恰好 2 次，這符合 RC-1726 第 8 點。
- **J4**：`with_source` 與 `no_snapshot` 兩態都走 `/today`，檢查連續標點、空括號、括號配對與殘留 `{}`。
- **t1～t11**：逐一都有，且 t1／t2／t3／t4／t7 用「關閉替換的對照組」比對整份 warnings，驗證力夠。

**6. 既有測試修改：沒有放寬**
- `test_f_a_failed_load_keeps_every_row_covering`：只新增斷言（原有的 rows 與 sections 斷言保留）。
- `contract:303`：for 迴圈元組多加一個新常數，是擴大覆蓋。
- `n190_wording`：新增 `RULING_1211F`、RULED 一筆，以及 J3 守衛測試，沒有刪改既有項目。

**7. commit 格式**
- `fix: 全部持有批次皆有涵蓋出清指令時改用出清版 HOLDING_NOTE（RC-1712）`：type 正確，繁中描述，一個語意，body 說明清楚。
- 結尾有 `Co-Authored-By` 與 `Claude-Session`。署名的模型名稱是 Opus 5.5，這是作者自己的署名，不構成問題。

### 唯讀權限判準常數
未觸及。本次 diff 沒有 `scripts/validate_agents.py`，也沒有 `READONLY_AGENTS`／`READONLY_ALLOWED_BASH` 字樣。由於 `-- .` 的 diff 太大，我是以 `--stat` 的檔案清單與 diff 全文閱讀判定。

## 驗證

- 已執行的指令：`git diff --stat`、完整 `git diff`、`git log`，另加上述被擋下的那一條。
- 已讀的檔案：service.py 相關區段（`classify_exit_batches`、`evaluate_today` 的 2245～2375 行、imports）、RC-1747、RC-1725、RC-1746、RC-1763-T 的原文。
- 未驗證：測試實際執行結果、frontend 零差異（`--stat` 清單未列出 frontend，可作間接證據）。

## 下一步

**BLOCKING：無。**

**NON_BLOCKING**
1. **已知限制判斷（第 5 點）：我認為符合 RC-1725 第 3 點的原意。**
   - 第 3 點要的是「分類結果缺任何一個持有批次就判不成立」。批次的識別在 `classify_exit_batches` 內部本來就是 `(symbol, batch_no)`（`lines` 的 key 與 live／stale 判斷都用它），所以拿 `(symbol, batch_no)` 比對與分類邏輯同粒度。
   - 在 in-flight 讀取之後才新增或重開的批次，不在 `state.open_batches`，key 對不上，會保留原句。這是原意要擋的情境，`test_pure_a_held_batch_the_in_flight_read_did_not_see…` 有鎖。
   - 殘餘風險只有「同 key 的批次在讀取後 `remaining_shares` 改變」。句子不寫股數，且該批仍被同一批號的 live 列涵蓋，所以不影響句子的真實性。建議在 tech-writer 的已知限制清單補上這一條，不需要改 code。
2. 結構測試（AST 檢查 `format`、`out[...]` 賦值字串等）對重構較脆，日後有人改寫 `exit_covered_holding_notes` 時會連帶紅燈。這是刻意的守衛，只是維護成本提高；可在測試檔頭加一行說明。
3. 本次是 `fix:`；若 CEO 或 tech-writer 認為新增句子屬於 `feat`，commit type 可再議。我不認為需要退件。
4. 待辦（不屬 qa-reviewer）：
   - dev-lead 或 CI 跑全套 pytest 並回報綠燈。
   - qa-e2e 依 RC-1743 (iii) 擷取「新句與區塊同頁」的畫面，交風控書面複核（RC-1725 第 9 點、RC-1746 J5）。
   - tech-writer 登記 RC-1728 與上面第 1 點的已知限制。

BLOCKING_ISSUES: 無
