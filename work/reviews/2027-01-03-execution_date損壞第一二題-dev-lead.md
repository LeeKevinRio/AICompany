# execution_date 損壞使整個 /today 失敗——第 1、2 題（RC-2623；2027-01-03 D08）

- 審查者／交件者：dev-lead
- 日期：2027-01-03
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# D08 交件：RC-2623 第 1、2 題（唯讀調查）

## 結論
1. **第 1 題：沒有已知途徑。** 正常寫入、升級、還原三條路徑的程式，都不會把壞日期寫進 `execution_date`。還原是人工複製整個檔案，操作失誤造成的資料庫損毀無法由程式排除（見 1(c)）。
2. **風控對 PR-1 的判斷已重現。** 一筆已結算、判定成交的買單若日期損壞，產品線 `/today` 回 200，PR-1 回 500。當天的停損行沒有寫入紀錄，同一次請求的結算卻已寫進帳冊。
3. **產品線本來就有整頁失敗的讀取點。** 未結算列、批次、組合狀態、規則參數任一壞值，都會讓 `/today` 回 500。

版本：產品線 `783833ae`（調查中 HEAD 前進到 `ca5c7d95`，`apps/` 無差異）；PR-1 `f2bb3427`；PR-B `5b659456`。產品線行號以 `app/playbook/` 為準。

## 第 1 題

### (a) 正常寫入：沒有已知途徑
| 欄位 | 寫入點（`store.py`） | 值的來源與格式 |
|---|---|---|
| `execution_date`、`data_date` | `:815-854`，唯一的指令 INSERT | `Directive` 的 `date` 欄位（`models.py:356-357`），經 `.isoformat()`，固定為 `YYYY-MM-DD` |
| `settled_at`、`settled_open_price` | `:1753-1756` | `datetime.now(UTC).isoformat()`；`str(開盤價)` |
| `exit_stamped_on` | `:504-509` | `as_of.isoformat()` |
| 評估記號的兩個日期 | `:724-737` | `.isoformat()` |
| 批次日期 | `:1067-1097`、`:1864-1882`、`:1899-1914` | `_iso(date)`；可為 NULL，讀取端接受 |

- `execution_date` 的上游：
  - 評估：`engine.py:1156` 的 `calendar.next_trading_day(data_date)`。
  - 全部出清：`service.py:2534`。
  - 季末重算：`service.py:2097` 的 `as_of`。
- 日線的 `date` 由 `PriceBar` 驗證。實測帶時間的 datetime、NaN 和 Infinity 開盤價都被拒收。
- **約束**：`execution_date` 和 `data_date` 是 `TEXT NOT NULL`（`store.py:146-147`），寫 NULL 會得到 `IntegrityError`。**沒有 CHECK**，空字串和非日期字串在資料庫層寫得進去，只是沒有程式會這樣寫。`settled_at` 可為 NULL。
- `app/`、`scripts/` 內會碰這張表的其他程式是三支盤點／偵測腳本，都設 `query_only=ON`。排程程序不使用 playbook。

### (b) 升級：沒有已知途徑
- `_MIGRATIONS`（`store.py:196-212`）只做 `ADD COLUMN`，不改寫既有列。
- `execution_date`、`data_date` 從第一版（`c737e2fc`）就存在，同樣是 NOT NULL 加 `.isoformat()`。`store.py` 的歷史中沒有用過其他格式。
- 升級後的舊列：`settled` 為 0，`settled_at`、`settled_open_price`、`exit_stamped_on` 為 NULL。這三欄在兩版的 `/today` 都不會因 NULL 拋錯。
- `rule_id` 的允許值只增不減；`RuleParams` 的欄位名稱、型別與預設值，第一版和現在相同。
- **實測**：用第一版程式建庫並寫入一筆未結算買單，再用產品線與 PR-1 分別開啟，日期原樣保留，`/today` 都回 200。

### (c) 還原備份：程式沒有這個功能，所以沒有已知途徑
- `app/` 內沒有備份、還原或匯出資料庫的程式。檔名相關的只有 `positions/csv_io.py`（持倉 CSV），不寫 playbook 表。
- 備份還原是 `apps/stock-desk/README.md:90-121` 的人工步驟：停機後整套複製 `.db`、`-wal`、`-shm`。整檔複製不會轉換或截斷欄位。README 自己註明沒有在 CEO 的電腦上演練過。
- 【推】沒停機就複製，或 `-wal` 與 `.db` 不成套，可能讓整個資料庫損毀或回到舊狀態。較可能的表現是 SQLite 報錯，不是單一日期變壞字串。這一點沒有重現，也不能排除。

## 重現結果
用臨時資料庫，經 `TestClient` 呼叫真實 API 路由，行情為假資料。每個情境另放一檔跌破停損的持股，正常時 `/today` 必出一行停損賣單。

- 失敗時 API 回 `500 Internal Server Error`，例外是 `ValueError: Invalid isoformat string`。
- **每一個 500 的情境，停損行都沒有寫入指令紀錄。**
- **A 類值**：空字串、`09:00:00`、`2026-12-28T09:00:00`、`2026/12/28`。
- **B 類值**：`bad-date`，字串排序晚於今天。
- NULL 全部寫不進去。`20261228` 可正常解析，不算壞值。

### `/today`（已確認規則）
| 列的種類 | 壞值 | 產品線 | PR-1 |
|---|---|---|---|
| 未結算買單，批次為 planned | A | 500，`pending_directives:1732` | 500，`pending_directives:1913` |
| 同上 | B | **200，停損行正常** | **500，`_read_cash_floor_inputs:1068`** |
| 未結算買單，批次已開 | A | 500，同上 | 500，同上 |
| 同上 | B | 500，`_read_entry_before_exit:465` | 500，`:470` |
| 未結算停損賣單 | A | 500，同上 | 500，同上 |
| 同上 | B | 200，但見下方「靜默情況」 | 同左 |
| 未結算全部出清賣單 | A | 500，同上 | 500，同上 |
| 同上 | B | 500，`_read_exit_state:1673` | 500，`:1854` |
| **已結算成交買單** | A、B | **200** | **500，`_read_cash_floor_inputs:1068`** |
| 已結算成交賣單 | A、B | 200 | 200 |
| 已結算 MISSED（買、賣） | A、B | 200 | 200 |

### 其他端點（兩版結果相同）
| 端點 | 會失敗的情況 |
|---|---|
| `POST /settle` | 任何未結算列遇 A 類為 500；B 類為 200 |
| 全部出清 | 未結算買單或未結算出清賣單遇 A、B 都是 500，整筆不寫入；未結算停損賣單與已結算列不影響 |
| `/today`（未確認規則） | 批次已開的未結算買單、未結算出清賣單為 500；其餘 200 |
| `rebalance`、`GET /rule-set` | 不讀指令列，不受 `execution_date` 影響 |

### 兩個要留意的現象
1. **PR-1 是結算後才失敗。** 情境是一筆壞的已結算買單，加一筆正常的待結算停損賣單。PR-1 回 500，但那筆賣單已判定成交並從帳冊扣股，畫面看不到結果。產品線同情境回 200。
2. **靜默情況，兩版都有。** 未結算停損賣單遇 B 類值時頁面正常，但 SQL 條件 `execution_date <= 今天`（`store.py:1728`，PR-1 `:1909`）用字串比較把它排除。它不會結算，也不列入「未結算」，畫面沒有提示。

【推】PR-1 的查詢沒有時間下限（`store.py:1036-1039`），所以一筆壞的已成交買單會讓 `/today` 每次都失敗，不會隨時間消失。

## 第 2 題：讀取點
「整頁」指 `/today` 回 500。標「實測」者已寫入壞值驗證，其餘依程式碼判讀。

### 產品線
| 讀取點（`store.py`；呼叫處 `service.py`） | 會拋錯的欄位 | 含已結算列 | 影響 |
|---|---|---|---|
| `pending_directives` `:1732`（`:1780`、`:1964`） | 兩個日期、股數、參考價、限價、`rule_id` 等 | 否 | 整頁、`/settle`（實測日期、參考價） |
| `read_in_flight`：`_read_entry_before_exit` `:465-466`（`:2269`、`:2353`） | 同上 | 否，只讀批次已開或已打戳記的未結算買單 | 整頁，含未確認規則（實測日期） |
| `read_in_flight`：`_read_exit_state` `:1672-1674` | 同上，加 open 批次與 `emergency_until` | 否 | 整頁、全部出清（實測） |
| `_read_and_stamp_exit_entries` `:511-512` | 同第一列 | 否，所有未結算買單 | 全部出清（實測） |
| `_read_logged` `:693`（在 `commit_evaluation` 內） | `data_date`、數值、`rule_id`；`execution_date` 用等值比對，壞值不會被選到 | **是**，只限當次預定執行日 | 整頁（實測 `data_date`） |
| `_read_marks` `:708-709` | 記號的 `data_date` | 不適用 | 整頁 |
| `list_batches`、`roll_peak_closes`、`read_rebalance_inputs`、`get_batch` → `_row_to_batch` `:1048-1065` | 四個日期、`cost`、`peak_close`、股數、`status` | 所有批次，含已出清 | 整頁、全部出清、`rebalance`（實測）；`/settle` 只在結算到該批次時 |
| `_read_exit_stamp` `:788` | `exit_stamped_on` | 否，正在結算的那筆 | 整頁、`/settle`；此時該列已標為已結算，帳冊還沒動 |
| `_portfolio_from_state` `:950-963` | 現金、TOTAL_DEPLOY 與時間、凍結日、出清恢復日、防禦起日 | 不適用 | 整頁、`rebalance`、`GET /rule-set`（實測）；全部出清只受 `emergency_until` 影響 |
| `_add_cash` `:801` | 現金 | 不適用 | 整頁、`/settle`；此時該列已標為已結算 |
| `symbol_states` `:1143`、`:1148` | 暫停起日、黑名單到期日 | 不適用 | 整頁（實測） |
| `fast_market_state` `:1250-1255` | 波動率、次數、量測日 | 不適用 | 整頁，只在快市狀態曾寫入時 |
| `active_params` `:1315` | 參數 JSON | 不適用 | 整頁、全部出清、`rebalance`、`GET /rule-set`（實測） |
| 行情快取 `app/data/cache.py:604` | `fetched_at`，在 try 之外 | 不適用 | 【推】所有載入行情的路徑 |

**壞值不會造成失敗的欄位**：規則生效日用 `_day_or_none`（`:901-911`）；`settled_at` 與 `settled_open_price` 在產品線和 PR-1 都沒有被這些路徑解析（實測 200）；單一標的上限讀取失敗只影響那段揭露（`deps.py:387-409`）。

### PR-1
上表各點都還在，影響相同，行號平移（例如 `_row_to_pending` `:937-938`、`_row_to_batch` `:1160` 起、`_portfolio_from_state` `:1016` 起、`_params_in_force` `:1094`）。新增或改變的有：

| 讀取點 | 會拋錯的欄位 | 含已結算列 | 影響 |
|---|---|---|---|
| `read_cash_floor_inputs` → `_read_cash_floor_inputs` `:1068`（`service.py:2439`） | 兩個日期、股數、參考價、限價、`rule_id` | **是**：所有未結算買單，加**歷來所有已成交買單** | **整頁**，不是只影響買單；在結算寫入之後才失敗（實測） |
| 同一函式，在 `commit_evaluation` 的寫入鎖內再讀一次（`service.py:2466`） | 同上，加批次與組合狀態 | **是** | 整頁；此次評估的指令全部回滾，包含停損行 |
| `_params_in_force`，在同一把鎖內再讀一次 | 參數 JSON | 不適用 | 整頁；前面的讀取會先失敗 |

`/settle`、全部出清、`rebalance` 沒有因 PR-1 多出新的失敗點。

### PR-B 附註（`5b659456`，基底含 PR-1）
| 讀取點 | 含已結算列 | 影響 |
|---|---|---|
| `read_judged_directives`（`store.py:1964`）→ `parse_judged`（`recent_settlements.py:129`） | 是，已判定的買單，以及全部出清以外的賣單 | `settled_at`、開盤價壞值只降級該列；`execution_date` 等必填欄壞值使該區塊 `unavailable`，不影響其他部分 |

- 符合 ADR-0051 Decision 3。未確認規則路徑實測：`execution_date` 壞掉時，區塊為 `unavailable`，頁面 200。
- **已確認規則時**，壞的是已成交買單，PR-1 帶進來的讀取（此版 `store.py:1117`）會先失敗，**整頁 500**，看不到 `unavailable`（實測）。

## 沒有驗證到的事
- CEO 電腦上資料庫的實際內容（依限制未讀）。
- 不成套複製 `-wal`／`.db` 的後果；README 還原步驟在 Windows 或 Docker 的實際結果。
- 未標「實測」的讀取點，包括 `_read_marks`、`_read_exit_stamp`、`_add_cash`、`fast_market_state`（已有快市狀態時）、`cache.py:604`、`peak_close`、`p3_last_date`。
- 前端實際畫面。只確認 `frontend/app/playbook/page.tsx:146` 有「無法載入排程台資料」。
- 有人用外部工具直接改資料庫的情況。

## 腳本與工作區狀態
目錄 `/tmp/claude-0/s/335715294643/scratchpad/exec-date/`：
- `/tmp/claude-0/s/335715294643/scratchpad/exec-date/repro.py`：主重現。
- `/tmp/claude-0/s/335715294643/scratchpad/exec-date/run.sh`：三個版本一次跑完，輸出為同目錄的 `prod*.txt`、`pr1*.txt`、`prb*.txt`。
- `/tmp/claude-0/s/335715294643/scratchpad/exec-date/settle_then_fail.py`：結算後才失敗。
- `/tmp/claude-0/s/335715294643/scratchpad/exec-date/mk_old.py`、`/tmp/claude-0/s/335715294643/scratchpad/exec-date/up.py`：舊版升級。

- 虛擬環境也放在 scratch；與派工單跑法的差異是多加 `--no-sync` 並以 `PYTHONPATH` 指向受測版本。
- 我沒有改動任何受版控的檔，也沒有碰 `data/*.db` 或 `.env*`。PR-1 與 PR-B worktree 的 `git status --short` 為空。
- 主目錄結束時多出一個未追蹤檔 `work/reviews/2027-01-03-PRB審查-qa.md`，不是我建立的，我沒有動它。
