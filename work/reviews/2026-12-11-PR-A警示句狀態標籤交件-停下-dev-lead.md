# PR-A 警示句狀態標籤交件（停在 probe 衝突）

- 審查者：dev-lead
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

PR-A 後端已依 RC-1656′ 完成，共兩個 commit，沒有 push。

**有一項必須停下回報，未自行處理：`scripts/n177_n190_backtrack_probe.py` 和 T9 衝突，全套測試因此有 20 個失敗。** 衝突原因：
- 這支離線回溯工具把 `INDEX_GAP_MARKER = "M1 今日未評估（加權指數資料 "`（結尾含半形空格）當成 `INDEX_GAP_DEFER_NOTE.split("{status}")[0]` 的對齊副本（S11）。
- 它用這個字串在 SQL 的 `instr(rule_summary, ?)` 撈 R3 跳過列，再用 `_index_status` 從 `rule_summary` 切出狀態值。
- T9 拿掉了 `{status}` 和那個空格。結果有兩個：
  - 部署後寫入的 R3 指數缺漏跳過列，SQL 撈不到；
  - M1 順延列切不出狀態。
- RC-1667 第 3 項的前提是「`rule_summary` 不參與任何 key」。這對 store 去重成立，但這支工具確實會解析 `rule_summary`。

失敗的 20 個測試全部在 `tests/test_n177_n190_backtrack_probe.py`：
- S11 對齊測試失敗；
- 其餘是測試資料用 `INDEX_GAP_DEFER_NOTE.format(status=...)` 造舊格式的列，現在拋 KeyError。

這支工具的規格是 tech-architect 的 `work/reviews/2026-11-07-N177實作規格與偵測回溯工具-tech-architect.md` 第 6 節。要怎麼處理（例如工具同時認新舊兩種格式、測試資料改用凍結的舊句），需要 tech-architect 或 CEO 決定。**未決定前，這個分支不能合併。**

## 各部門回報

### dev-lead

**Commit 清單**（分支 `fix/rc1654-playbook-status-labels`，起點 `7e7f3177`）
- `9d452e1c` fix: playbook 警示句改用狀態標籤與來源子句（RC-1654）。內容是 app 3 檔，加上 11 個既有測試檔改用新佔位符。
- `459a0341` test: 新增 RC-1656′ 狀態標籤與來源子句守衛測試。

**變更檔案**（都在 `/home/user/AICompany/.claude/worktrees/pb-labels-be/apps/stock-desk/backend/` 底下）
- `app/playbook/wording.py`：9 個常數改字；新增 `_DATA_STATUS_LABELS`（L 加 L2）、`data_status_label(status)`、`data_source_clause(source: str | None)`。
- `app/playbook/engine.py`：`:278-293`、`:352-366`、`:790`、`:1234-1250` 改傳 `status_label=`／`source_clause=`。
- `app/playbook/service.py`：
  - `:424-431` EMERGENCY：機械替換。後果句和「是否產生指令」的邏輯都沒動（RC-1670）。
  - `:736-751` B-2：重組時用 `index.data_status`／`index.source`，和引擎在 index 存在時的輸入相同。
  - `:781-814` DATA_GAP 錨點、T4、T5：輸入是 `"unavailable" if snapshot is None else …`，以及 `None if snapshot is None else snapshot.source`，和引擎 `:1234-1236` 完全相同。
- `tests/test_playbook_rc1654_status_labels.py`（新檔）：
  - 以 `_after_bold` 重讀 T1～T9；
  - 另外解析 L、L2 兩張表；
  - 涵蓋第 1、2、3 點與第 7 點 a～f。
- 既有測試：
  - `test_playbook_n190_wording.py`：`RULED` 的 T5、T6 改指向本裁定檔，1105 檔沒動；`test_b2_and_b4_take_structured_values_only` 改成新的欄位集合；`B_FORBIDDEN` 保留，綠燈。
  - `test_playbook_same_day_anchors.py`、`test_playbook_same_day_flip.py`：原本 4 處「指數缺漏句 `in` warnings」改成 `_index_gap_at`，斷言該句只出現一次，而且緊接著 FM-1 句。原有的 gap→A→B 切片順序斷言保留。
  - `acceptance`、`exit_race`、`n190_contract`、`n190_marks`、`n190_reuse`、`n190_usable_cache`、`pending_entry_blocked`、`wording`：只改佔位符和前綴字串（例如 `資料狀態為 ` 改成 `資料狀態為「`）。
  - 原本兩個斷言英文列舉值出現的 acceptance 測試，改成斷言中文標籤出現，而且列舉值不出現。
  - `usable_cache:561` 原本是負向斷言，靠前綴 `unavailable（` 排除 B-4。新格式下這個前綴不會再出現，斷言會一律通過、失去作用，所以改成判斷句首加上「稍早已有一次評估用資料日」。

**RC-1656′ 八點逐點對照**
1. **執行期字串值 = T1～T9**：測試重讀裁定檔比對；另驗證「舊句只做一處替換就等於新句」。SP 句跨兩個 literal，比的是串接後的值。
2. **佔位符**：9 句都沒有 `{status}`／`{source}`，各有一次 `{status_label}`；只有 T1、T2、T3、T5、T6 有一次 `{source_clause}`。有測試鎖住。
3. **只有兩個函式，都不比對 `"none"`**：`data_status_label("none")` 回 `"none"`，`data_source_clause("none")` 回「（來源 none）」，都有測試。
4. **機械核對**：
   - `engine.py`、`service.py` 的 `"none" if` 出現 0 次；
   - 9 個常數的所有 `.format(` 呼叫都不傳 `status=`／`source=`（grep 結果為空）；
   - `engine.py` 的 `"insufficient_data"` 只出現在 `:291`，作為 `data_status_label` 的參數；
   - `NOTHING_LOADED` 沒動。
5. **錨點**：輸入相同，見上。指數缺漏句在同日錨點和 flip 測試裡改成斷言順序；M1 替換測試是綠的。
6. **範圍**：不改前端，不回寫 DB。`SETTLEMENT_NO_OPEN_PRICE` 和 R3「。，」都沒動。
7. **測試 a～g**：
   - a：T1（引擎、EMERGENCY）、T2、T3、T4（service）、T7、T8、T9（M1 順延列和 R3 跳過列都測）；
   - b：T1、T2、T3 含「「快取資料」（來源 twse）」；
   - c：「「資料不足」（來源 yfinance）」；
   - d：T5、T6 走真實 P-1 rig；另有 index 為 None 時不出現 T6、只出現無來源 T3 的守衛測試；
   - e：「「foo」（來源 twse）」；
   - f：狀態、來源段前後的字串都和舊句逐字相同；
   - g：見驗證段。
8. **送風控審**：材料見下方「9 句新舊對照」、golden 差異清單和 diff。creative 對 T7～T9 的書面確認已收到（`work/reviews/2026-12-11-RC1667-T7至T9確認與RC1672結算句-起草-creative.md`）。

**9 句新舊對照（執行期值都等於定稿：9 個參數化測試全綠）**

| 定稿 | 常數 | 替換 |
|---|---|---|
| T1 | `DATA_GAP_NOTE` | ` {status}（來源 {source}）` → `「{status_label}」{source_clause}` |
| T2 | `DATA_GAP_HOLDING_NOTE` | ` {status}（來源 {source}）` → `「{status_label}」{source_clause}` |
| T3 | `INDEX_DATA_GAP_NOTE` | ` {status}（來源 {source}）` → `「{status_label}」{source_clause}` |
| T4 | `SAME_DAY_EARLIER_LINES_DATA_GAP_NOTE` | ` {status}` → `「{status_label}」` |
| T5 | `SAME_DAY_EARLIER_SP_EVALUATED_NOTE` | ` {status}（來源 {source}）` → `「{status_label}」{source_clause}` |
| T6 | `SAME_DAY_EARLIER_M1_EVALUATED_NOTE` | ` {status}（來源 {source}）` → `「{status_label}」{source_clause}` |
| T7 | `FAST_MARKET_CARRIED_NOTE` | ` {status}` → `「{status_label}」` |
| T8 | `FAST_MARKET_NO_HISTORY_NOTE` | ` {status}` → `「{status_label}」` |
| T9 | `INDEX_GAP_DEFER_NOTE` | ` {status}` → `「{status_label}」` |

除上表的替換外，其他字零差異，測試 `test_each_sentence_is_the_old_one_with_only_the_status_part_replaced` 鎖住。

## 驗證

在 `apps/stock-desk/backend/` 執行：
- `uv sync --frozen`：成功。venv 放在 scratchpad 的 `venv-pb`，repo 內沒有 `.venv`。
- `uv run ruff check .`：All checks passed!
- `uv run ruff format --check .`：550 files already formatted。
- `uv run mypy app tests`：Success: no issues found in 538 source files。
- `uv run pytest --cov=app --cov-fail-under=90`：**20 failed, 12203 passed, 2 xfailed，耗時 21 分 47 秒**。
  - 覆蓋率 97.81%，達到門檻；
  - 失敗的 20 個全在 `tests/test_n177_n190_backtrack_probe.py`，原因見本次結論；
  - COVERAGE_FILE 放在 scratchpad。
- repo 根目錄 `python scripts/validate_agents.py`：OK（15 個 agents 全數通過）。

**golden 差異清單**：`tests/golden/seam/approved/n168.json`、`n171a.json`、`pre_seam_responses.json` 都沒有差異（`git diff 7e7f3177 HEAD` 為 0 行）。三個檔案原本就不含「資料狀態」「順延第」或任何受影響的句子。seam 測試全綠。

**變異驗證**（每項做完都用備份還原，最後 `cmp` 確認相同）：

| 變異 | 結果 |
|---|---|
| T1 去掉句尾「。」 | 7 個測試變紅 |
| T9「順延」改成「延」 | 4 個變紅 |
| T5 第二個 literal「這檔」改成「此檔」 | 4 個變紅，含 n190 的 RULED 測試 |
| 標籤函式比對 `"none"` | `test_an_unknown_status_is_printed_as_it_is[none]` 變紅 |
| None 時印「（來源 none）」 | 6 個變紅 |
| 來源子句函式比對 `"none"` | `test_a_real_source_named_none_is_printed` 變紅 |

**其他確認**：沒有碰 `data/*.db`（`git status` 無變動，也沒有讀取）；沒有讀 `.env*`；沒有遞迴搜尋 `apps/`；沒有改前端。

**行程清理**：
- 一開始的 baseline pytest 和我改檔同時進行，結果不能用，已用 PID 結束，所以沒有拿到乾淨的 baseline。
- 第一次全套執行撞到背景時限被系統停止，之後用較長時限重跑，拿到上面的結果。
- 另一個 worktree（`no-cache-reason`）有別人的 pytest 在跑，我沒有動它。

## 已知限制

- 上述 probe 衝突未處理。
- T9 在既有 DB 會新舊格式並存（照 ADR-0040 照實記，不回寫）。probe 工具要怎麼同時認兩種格式，交 tech-architect 決定。
- 新測試檔從 `tests.test_playbook_n190_wording` 匯入 `_after_bold` 和 `REPO`，沒有另外複製一份解析器。

## 下一步

1. **CEO → tech-architect**：裁示 probe 工具怎麼處理 T9 新格式：S11 對齊、`M1_ROWS_SQL` 的 marker、`_index_status`、測試資料。必要時同步告知風控：RC-1667 第 3 項「`rule_summary` 不被解析」的前提有例外。決定後我再補一個獨立 commit。
2. probe 問題收斂、全套轉綠後，交 qa-reviewer 審查（含 Codex 第二意見）。review 範圍是 `7e7f3177..HEAD`。
3. qa-reviewer 通過後，把定稿對照、diff 和 golden 差異清單（無差異）送風控審（RC-1656′ 第 8 點）。
