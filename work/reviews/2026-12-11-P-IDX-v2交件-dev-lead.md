# P-IDX v2 交件

- 審查者：dev-lead
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

P-IDX v2 已經重建完成，可以送審。W-e 換成風控定稿全文，所有 PLACEHOLDER 字樣都拿掉了。在最終 HEAD `92662c9f` 上跑全套測試：12172 passed、2 xfailed，總覆蓋率 97.81%；ruff、format、mypy、validate_agents 也都是綠的。變異驗證時，相關測試確實變紅，還原後恢復全綠。沒有 push、rebase、amend，舊分支沒動。

- 新分支：`fix/p-idx-v2-equity-path-rejects-index-symbol`，從 `origin/product/stock-desk`（`29e92203`）開出
- Worktree：`/home/user/AICompany/.claude/worktrees/p-idx-v2`
- 舊分支 `fix/p-idx-equity-path-rejects-index-symbol` 仍停在 `05aac577`，沒有刪也沒有改

## 各部門回報

### dev-lead

**Commit 清單**
1. `eb8478e4` fix: 個股日線路徑拒絕 ^ 開頭的指數代號並以 W-e 說明
   - 檔案：admission.py、gate_wording.py、service.py，加上 test_f9b_admission_gate.py 的一行調整。
2. `92662c9f` test: 補 P-IDX 的 T-1～T-6 與風控 RC-1546 測試
   - 新檔：`tests/test_p_idx_equity_path_index_symbol.py`。

**請審查注意：fix commit 裡多了一行既有測試的調整。** 我把 `test_f9b_admission_gate.py` 的 `("US","^GSPC")` 從 C-16 的拒絕清單移出，因為這一列原本斷言 W-a，和 RC-1547 衝突。和舊分支一樣，這一行放在 fix commit，讓這個 commit 單獨也是綠的。我單獨驗過 fix commit：相關的 10 個既有測試檔共 323 passed。

**和舊分支的差別**
- `gate_wording.py`：
  - W-e 換成定稿全文，分成兩段字串字面。用程式核對過：和定稿逐字相等，ASCII 字元只有 U+005E。
  - 註記照 RC-1545 第 3 點逐字寫成三行（`:49-51`）：`#: 風控核可文案,修改須重新送審(2026-12-09)`、`#: ``work/reviews/2026-12-09-W-e原因句逐字審-RC1540至RC1550-風控.md```、`#: (RC-1540, RC-1545, RC-1546)`。
  - 刪掉 PLACEHOLDER 註解，以及 module docstring 裡那兩行暫時例外。
- 測試檔：從 483 行增加到 685 行，新增內容見下方 RC-1546 自檢。

**RC-1545 逐條自檢**
1. 五項在同一個 commit：OK，都在 `eb8478e4`。
   - D-1 的 `^` 檢查：`admission.py:211`。
   - 新原因碼：`AdmissionReason.EQUITY_PATH_INDEX_SYMBOL`。
   - W-e 常數：`EQUITY_PATH_INDEX_SYMBOL_REASON`。
   - GateWording 新欄位：`equity_path_index_symbol`。
   - `_refuse_unadmitted` 依原因碼選句。
2. 新欄位是單一 `str`：OK。欄位宣告為 `equity_path_index_symbol: str`。測試 `test_t6_w_e_is_one_str_for_every_market` 鎖 `type(...) is str`。
3. 註記格式：OK，半形逗號和括號，路徑與 RC 編號照指定寫法。這一點由 qa-reviewer 人工核對。
4. gate_wording.py 的 diff 只有新增：OK。diff 裡唯一被刪的一行是 GateWording 欄位註解，從 `the admission refused the symbol.` 改成 `...by a market rule.`，只動註解。W-a、W-b、W-c、W-c′、T-15 逐字不變，W-a、W-b 另有字串字面全文鎖。
5. 前端零差異、指數路徑 `wording=None`：OK。
   - `apps/stock-desk/frontend/` 的 diff 為 0；`deps.py` 的 diff 為 0。
   - 測試：`test_d3_a_service_without_wording_states_no_w_e`。

**RC-1546 逐條自檢**（測試都在 `tests/test_p_idx_equity_path_index_symbol.py`）
1. 全文鎖：`test_t6_w_e_is_locked_verbatim`。
   - `EQUITY_GATE_WORDING.equity_path_index_symbol` 和 `EQUITY_PATH_INDEX_SYMBOL_REASON` 都用 `==` 比對，右邊是寫出來的字串字面。
2. 對應鎖：`test_t6_w_e_names_the_same_prefix_d1_checks`。
   - `INDEX_SERIES_PREFIX == "^"`；
   - W-e 含 `f"以「{INDEX_SERIES_PREFIX}」開頭"`；
   - W-e 不含 `＾`。
3. 市場中立：`test_t6_w_e_names_no_market`，檢查台股、美股、新台幣、美元。
4. 不照抄持倉句：`test_t6_w_e_does_not_copy_the_positions_sentence`，檢查市場基準、持倉、請改、股票或 ETF、例如。
   - 測試同時 import `app.positions.models`，並確認這五個詞確實出自 `INDEX_SYMBOL_REJECTED_MESSAGE`。
5. 禁用詞：
   - `test_t6_w_e_passes_the_forbidden_term_scans`：
     - 公司禁用詞 8 個：沒有風險、不影響、已解決、安全、推薦、最佳、不用擔心、很快。這份清單取自 creative 自查清單，請審查確認來源是否正確；
     - `shared/forbidden-terms.json`：讀取全部類別，跳過 `_` 開頭的鍵；
     - 另外加掃 `FRONTEND_FORBIDDEN_TERMS`。
   - `test_t6_w_e_carries_no_number`：只擋 `[0-9０-９]`、`%`、`％`，沒有把中文數字列為負面字元。
6. W-a、W-b：
   - 字串字面全文鎖：`test_t6_w_a_and_w_b_are_locked_verbatim`。查過既有測試，原本沒有這類全文鎖，這次新增。
   - 服務層回歸：`test_rc1546_6_market_rule_refusals_keep_w_a_and_w_b`。TSCO.LON 和 7203.T（US）等於 W-a，00700K（TW）等於 W-b；get_daily_bars、get_cached_bars 都驗。
   - API 層回歸：`test_rc1546_6_endpoints_keep_w_a_and_w_b`，bars、signals、advice 三支都驗。
   - 既有的 `test_t6_w_a_and_w_b_stay_the_market_rule_sentences` 保留。
7. T-2 加斷言：`test_t2_a_caret_symbol_reads_no_cache_asks_no_source_writes_no_attempt` 加了 `source == "none"` 和 `staleness_minutes is None`。
8. T-4：
   - `test_t4_tw_and_us_caret_symbols_get_the_same_reason`：三支 endpoint 各驗一次，`tw == us == W-e`。
   - `test_t4_each_endpoint_answers_insufficient_data_with_w_e`：6 組；reason 不含 W-a、W-b 全文，也不含 NO_BARS_REASON（固定尾段和兩個市場 format 後的全文都查）。
9. T-5：`test_t5_the_index_service_never_states_w_e_for_twii`。
   - 情境：來源有回應或失敗 × 沒有 cache 或 cache 過舊。
   - 每個情境都驗 get_daily_bars、get_cached_bars、load_bars，reason 都不等於 W-e，也不含 W-e。
   - `test_t5_the_index_service_still_admits_caret_symbols` 另加 reason 不等於 W-e。
10. 註記存在：照 RC 屬 suggested，交 qa-reviewer 人工核對，沒有加原始碼掃描測試。

**B-1～B-8 自檢**
- B-1 OK：`^` 檢查只在 `admit_equity_daily_bars`，位置在 US 正規化之前。測試 `test_b1_the_service_holds_no_caret_check`（AST 檢查）。
- B-2 OK：`admit_symbol`、兩條市場規則的判斷邏輯零差異。`admit_any_shape` 只改回傳型別（ADR-0047 D-2），照舊一律放行。C-16 全綠。測試 `test_t1_b2_the_shared_rules_and_the_index_admission_judge_as_before`。
- B-3 OK：admission.py 自己定義 `INDEX_SERIES_PREFIX`，不 import `app.positions`。測試 `test_b3_the_admission_defines_its_own_prefix_and_imports_no_positions`。
- B-4 OK：api/、services/、interface.py 的 diff 都是 0，`rejection` 的值不變。
- B-5 OK：核可註記加出處都已補上，W-a、W-b 和其他閘門字面逐字不變；`_default_index_resolver` 沒改。
- B-6 OK：沒有任何把 `^` 代號轉到指數路徑的程式。
- B-7 OK：`backend/data/` 零差異，測試都用 `tmp_path`。
- B-8 OK：frontend 零差異。

**TA 的 T-1～T-6 對應測試**
- T-1：`test_t1_a_caret_symbol_is_refused_with_the_new_reason`（8 組）、`test_t1_equity_symbols_are_still_admitted`、`test_t1_digits_and_k_keep_their_own_reason`、`test_t1_other_us_refusals_keep_a_w_a_reason`、`test_t1_the_full_width_caret_is_a_known_residual`
- T-2：上面那支，加上 `test_t2_load_bars_passes_w_e_through_alone`
- T-3：`test_t3_an_equity_call_leaves_the_index_cooldown_alone`
- T-4、T-5、T-6：如上

## 驗證

都在 `apps/stock-desk/backend` 執行：
- `uv sync --frozen`：OK
- `uv run ruff check .`：All checks passed!
- `uv run ruff format --check .`：549 files already formatted
- `uv run mypy app tests`：Success: no issues found in 537 source files
- `uv run pytest --cov=app --cov-report=term-missing --cov-fail-under=90`（在 HEAD `92662c9f` 上跑）：
  - 12172 passed、2 xfailed、34 warnings，耗時 0:22:00，EXIT=0；
  - Total coverage 97.81%；
  - admission.py 100%、gate_wording.py 100%、service.py 99%（只剩 :587 沒覆蓋，這行原本就未覆蓋）。
- 根目錄 `python scripts/validate_agents.py`：OK（15 個 agents 全數通過）

**變異驗證**
- 變異 1：把 `admission.py:211` 的 `^` 檢查改成 `if False:`，先備份到 scratchpad。
  - 結果：新測試檔 26 failed、54 passed。
  - 變紅的有：T-1 8 組、T-2 6 組（含 load_bars）、T-3 2 組、T-4 9 組（含 TW／US 相同那 3 組）、D-3 1 組。
  - 還原後：MUTATION 標記 0 筆，`git status` 乾淨。
- 變異 2（加做）：讓 service 不依原因碼選句，把 `elif` 改成 `False`。
  - 結果：15 failed。
  - 還原後：`git status` 乾淨，新測試檔加 `test_f9b_admission_gate.py` 共 115 passed。

**`git diff --numstat origin/product/stock-desk`**
```
53	13	apps/stock-desk/backend/app/data/admission.py
16	1	apps/stock-desk/backend/app/data/gate_wording.py
17	5	apps/stock-desk/backend/app/data/service.py
2	1	apps/stock-desk/backend/tests/test_f9b_admission_gate.py
685	0	apps/stock-desk/backend/tests/test_p_idx_equity_path_index_symbol.py
```

**已知限制**
- 全形「＾」照 ADR-0047 列為殘留，由 `test_t1_the_full_width_caret_is_a_known_residual` 把現狀鎖住。
- 沿用舊分支的兩個判斷，請 qa-reviewer 確認：
  - US 無法正規化的代號回 `US_SHAPE_NOT_ADMITTED`，原因句是 W-a；
  - 新原因碼的 `rule_verified` 一律是 False。

**遵守的限制**：沒讀 `.env*`、沒碰 `backend/data/`、沒對 `apps/` 遞迴搜尋、沒打外部 API、只跑了自己的背景測試程序，沒有 kill 任何程序。

## 下一步

1. **qa-reviewer**：審 `origin/product/stock-desk..fix/p-idx-v2-equity-path-rejects-index-symbol`，含 Codex 第二意見。請照 B-1～B-8、RC-1545、RC-1546 逐條核對，並人工核對 `gate_wording.py:49-51` 的註記（RC-1546 第 10 點）。另外請確認公司禁用詞 8 個的清單來源是否正確。
2. **CEO**：要不要 push 這支分支，請你決定。舊分支 `fix/p-idx-equity-path-rejects-index-symbol` 要不要清掉，也一併請你決定。
3. **qa-e2e**（suggested，不擋合併）：在 375 寬度開 `/position/%5ETWII?market=TW`，確認兩處 W-e 都完整換行可見。
4. 合併後才滿足 F-3 的 X-7 (e)。X-7 (f) 還要等風控看過 ADR-0045 補修的 diff。
