# P-IDX 實作交件

- 審查者：dev-lead
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

P-IDX 已完成，分兩個 commit。現在個股日線路徑會拒絕「^」開頭的代號，TW 和 US 都擋，回新的原因碼和 W-e。最後一次全套測試是在最終 HEAD 上跑的：12139 passed、2 xfailed，總覆蓋率 97.81%；ruff、format、mypy、validate_agents 也都是綠的。變異驗證時，T-1～T-4 全部變紅；還原後恢復全綠。

**W-e 目前是佔位字串 `[PENDING W-e] ...`，這支 PR 在風控定稿前不得合併**；T-6 的 `toBe` 也是照佔位寫的。沒有 push、rebase、amend；frontend/ 和 backend/data/ 都是零差異。另外，`test_f9b_admission_gate.py` 是既有測試，我動了一行，請審查時留意（見下方第 4 個檔案）。

- 分支：`fix/p-idx-equity-path-rejects-index-symbol`，從 `product/stock-desk`（181e6b15）開出
- Worktree：`/home/user/AICompany/.claude/worktrees/agent-a86403b55f7b71218`

## 各部門回報

### dev-lead

**Commit 清單**
1. `d1f25292` fix: 個股日線路徑拒絕 ^ 開頭的指數代號（3 支 app 檔，加上既有測試的一行調整）
2. `05aac577` test: 補 P-IDX 指數代號拒絕的 T-1～T-6 測試

**改動摘要（路徑都在 `apps/stock-desk/backend/` 底下）**
- `app/data/admission.py`
  - :88 新增 `AdmissionReason.EQUITY_PATH_INDEX_SYMBOL`。
  - :156 新增 `INDEX_SERIES_PREFIX = "^"`，在本檔自己定義。
  - :194 `SymbolAdmission` 改成回傳 `AdmissionResult`。
  - :197-228 `admit_equity_daily_bars`：
    - :211 先判斷 `symbol.strip().startswith("^")`，位置在 US 正規化和市場規則之前；
    - US 無法正規化時，改回 `US_SHAPE_NOT_ADMITTED`，原因句照舊是 W-a；
    - 其餘情況直接回 `admit_symbol(...)` 的結果。
  - :231-238 `admit_any_shape` 改成回傳 `AdmissionResult(admitted=True, ...)`，邏輯照舊是一律放行。
  - module docstring 補上 ADR-0047 段落，並註明全形「＾」是殘留項目。檔案維持純 ASCII，既有測試有檢查這點。
- `app/data/gate_wording.py`
  - :47-58 新增 `EQUITY_PATH_INDEX_SYMBOL_REASON`。這是佔位字串，附英文註解寫明「PLACEHOLDER -- NOT APPROVED, MUST NOT BE MERGED」，以及定稿後要換上的核可註記格式。
  - :111 `GateWording` 新增 `equity_path_index_symbol` 欄位；:125 `EQUITY_GATE_WORDING` 接上這個欄位。
  - module docstring 註明這是暫時例外。
- `app/data/service.py`
  - :16 多 import `AdmissionReason`。
  - :501-511 `_refuse_unadmitted` 只看原因碼選句：
    - wording 是 None → 不給句子；
    - 新原因碼 → W-e；
    - 其他 → W-a 或 W-b。
  - `rejection` 照舊是 `"symbol_not_admitted"`；docstring 已同步更新。
- `tests/test_f9b_admission_gate.py`：:229 把 `("US","^GSPC")` 從 C-16 的拒絕清單移出，並加註說明。原因是 TA 已裁定 US 的 `^` 代號原因句從 W-a 改成 W-e，該列原本斷言 W-a。TW 的正反例完全沒動。
- `tests/test_p_idx_equity_path_index_symbol.py`：新檔，T-1～T-6 加上 B-1、B-3、D-3 的檢查。

**B-1～B-8 逐條自檢**
- B-1 OK：`^` 檢查只在 `admit_equity_daily_bars`（:211），位置在 US 正規化和市場規則之前。service.py 只依原因碼選句，有 AST 測試鎖住：service 沒有以 `^` 開頭的字串常數、沒有 `startswith`、沒有引用 `INDEX_SERIES_PREFIX`。
- B-2 OK：`admit_symbol`、`TW_SYMBOL_RULE`、`US_SYMBOL_RULE` 零差異。`admit_any_shape` 只改了回傳型別，判斷邏輯照舊是一律放行（ADR-0047 D-2 規定介面要改）。C-16 的 TW 正反例全綠。
- B-3 OK：admission.py 不 import `app.positions`，`app/data` 內沒有 `INDEX_SYMBOL_PREFIX`。兩項都有測試。
- B-4 OK：`Rejection` Literal、`LoadedBars`、三個 Response 型別，以及 `bars.py`、`signals.py`、`advice.py`、`interface.py`、`services/market.py` 都零差異。
- B-5 部分：
  - 已做到：W-a、W-b 和其他閘門字面逐字不變；`deps.py` 零差異，`_default_index_resolver` 照舊傳 `admit_any_shape` 和 `wording=None`，既有的 C-6、C-17 測試全綠。
  - 未做到：W-e 的「風控核可文案，修改須重新送審」註記和出處，要等定稿才能補。目前放的是 PLACEHOLDER 註記。
- B-6 OK：沒有任何把 `^` 代號轉到指數路徑的程式。
- B-7 OK：沒動 `backend/data/`，`git diff` 為 0 行；沒做資料遷移；測試都用 `tmp_path`。
- B-8 OK：`apps/stock-desk/frontend/` 的 `git diff` 為 0 行。

**T-1～T-6 測試名稱（都在 `tests/test_p_idx_equity_path_index_symbol.py`）**
- T-1：
  - `test_t1_a_caret_symbol_is_refused_with_the_new_reason`：8 組，包含 ^TWII/TW、^GSPC/US、前導空白 ^TWII/TW、單獨 ^/TW，另外驗證跨市場也一樣擋。
  - `test_t1_equity_symbols_are_still_admitted`：00679B、00631L、00632R、00635U、0050、2330、AAPL、BRK.B。
  - `test_t1_digits_and_k_keep_their_own_reason`：00700K 等代號照舊回 TW_FOREIGN_CURRENCY_UNIT。
  - `test_t1_other_us_refusals_keep_a_w_a_reason`
  - `test_t1_the_full_width_caret_is_a_known_residual`
  - `test_t1_b2_the_shared_rules_and_the_index_admission_judge_as_before`
- B-1、B-3：`test_b1_the_service_holds_no_caret_check`、`test_b3_the_admission_defines_its_own_prefix_and_imports_no_positions`
- T-2：
  - `test_t2_a_caret_symbol_reads_no_cache_asks_no_source_writes_no_attempt`：get_daily_bars 和 get_cached_bars 各跑 TW、US。cache 先放入以指數路徑形態寫入的列；驗證 bars 為空、UNAVAILABLE、symbol_not_admitted、reason 等於 W-e、provider spy 0 次、所有 cache 讀取 0 次、attempt 列不變。
  - `test_t2_load_bars_passes_w_e_through_alone`
- T-3：`test_t3_an_equity_call_leaves_the_index_cooldown_alone`，分 `nothing_cached` 和 `stale_cache` 兩種情境，兩條路徑共用同一個 cache。
- T-4：`test_t4_each_endpoint_answers_insufficient_data_with_w_e`。跑 6 組：bars、signals、advice 各打 %5ETWII（TW）和 %5EGSPC（US），用的是真的 equity 服務。驗證：
  - 回 200 加 insufficient_data；
  - bars 為空，signals、benchmark、advice 為 null；
  - reason 等於 W-e，不含 W-a、W-b 和 NO_BARS_REASON 的全文。
- T-5：`test_t5_the_index_service_still_admits_caret_symbols`，^TWII/TW 和 ^GSPC/US 都跑，get_daily_bars 和 get_cached_bars 都驗。
- 補充 D-3：`test_d3_a_service_without_wording_states_no_w_e`。順帶補齊 service.py :507 的覆蓋。
- T-6：`test_t6_w_e_is_locked_verbatim`（照佔位全文鎖定）、`test_t6_w_e_names_the_same_prefix_d1_checks`（含半形 ^ 和「開頭」，不含全形）、`test_t6_w_a_and_w_b_stay_the_market_rule_sentences`

## 驗證

都在 `apps/stock-desk/backend` 執行：
- `uv sync --frozen`：OK
- `uv run ruff check .`：All checks passed!
- `uv run ruff format --check .`：549 files already formatted
- `uv run mypy app tests`：Success: no issues found in 537 source files
- `uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=90`（在最終 HEAD 05aac577 上跑）：
  - 12139 passed、2 xfailed，耗時 34 分 47 秒；
  - Total coverage 97.81%；
  - admission.py 100%、gate_wording.py 100%、service.py 99%（只剩 :587 沒覆蓋，這行原本就未覆蓋，和本 PR 無關）。
- 根目錄 `python scripts/validate_agents.py`：OK（15 個 agents 全數通過）

**變異驗證**
- 做法：把 admission.py:211 改成 `if False:`，先備份到 scratchpad。
- 結果：新測試檔 22 failed、24 passed。T-1 的 8 組、T-2 的 6 組、T-3 的 2 組、T-4 的 6 組全部變紅。失敗原因都是實際行為不對：
  - T-4 的 bars-TWII 和 advice-TWII 回的是 `'ok'`；
  - T-3 的 `nothing_cached` 落入 COOLDOWN_NO_CACHE_REASON（「…約 0 分鐘前未成功…」），`stale_cache` 落入 RECENT_ATTEMPT_FAILED_REASON。這正是 [DL-TWII] 提到的 attempt 干擾。
- 還原：檔案還原後，grep 不到 `MUTATION`，:211 已恢復，相關測試 137 passed。

**和 base（product/stock-desk）比較的 `git diff --numstat`**
```
53	13	apps/stock-desk/backend/app/data/admission.py
19	1	apps/stock-desk/backend/app/data/gate_wording.py
17	5	apps/stock-desk/backend/app/data/service.py
2	1	apps/stock-desk/backend/tests/test_f9b_admission_gate.py
483	0	apps/stock-desk/backend/tests/test_p_idx_equity_path_index_symbol.py
```

**已知限制**
- W-e 是佔位字串，B-5 的核可註記還沒補。目前沒有任何測試會因為佔位字串而失敗，合併前的把關要靠 `[PENDING W-e]` 這個標記和審查。
- 全形「＾」照 ADR-0047 列為殘留，有測試把現狀鎖住。
- 有兩件事是我自己判斷的，請 qa-reviewer 確認：
  - US 無法正規化的代號（例如空白字串）回 `US_SHAPE_NOT_ADMITTED`，原因句維持原本的 W-a；
  - 新原因碼的 `rule_verified` 一律是 False。

**遵守的限制**：沒讀 `.env*`、沒碰 `backend/data/`、沒對整個 `apps/` 遞迴搜尋、沒打外部 API、沒跑 `.bat`、沒有啟動常駐程序。

## 下一步

1. **qa-reviewer**：審 `product/stock-desk..fix/p-idx-equity-path-rejects-index-symbol`，含 Codex 第二意見，請照 B-1～B-8 逐條核對。
2. **coordinator**：拿到 W-e 定稿後交給我。我會在一個新 commit 裡同步換掉三處：
   - `app/data/gate_wording.py:55-58` 的字面；
   - 同檔 :47-54 的 PLACEHOLDER 註記，換成核可註記加出處，並刪掉 module docstring 那兩行暫時例外；
   - `tests/test_p_idx_equity_path_index_symbol.py` 中 `test_t6_w_e_is_locked_verbatim` 的 `toBe` 字串。
   定稿必須含半形「^」和「開頭」，否則 T-6 的對應測試會變紅。
3. **合併前提**：W-e 經風控逐字審定稿、qa-reviewer 沒有 BLOCKING_ISSUES、CEO 核可 ADR-0047。這支 PR 合併之後，才滿足 F-3 的 X-7 (e)。
