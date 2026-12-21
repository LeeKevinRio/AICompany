# RC-2201 樣本：RC2128 閘門名稱的渲染結果

- 產生者：dev-lead，2026-12-21
- 依據：`work/reviews/2026-12-21-RC2128程式化裁示-RC2201起-風控.md` RC-2201 條件 2
- 範本：`apps/stock-desk/backend/scripts/replay_eval/templates/dividend_trial_summary.txt`，sha256 `6d28485facd2084429565418ed25e6a7d9bad4dd03d66c72b69dad403ecc9865`（舊值 `08548bd0f70ed5adfa3823c52a2ed90414c0c8d6dce10688c0e286b48a210053`；只新增 `@@ gate_RC2128` 一段）
- 產生方式：兩份都走完整流程 `run.execute(RunConfig)`，和既有端到端測試同一套造法（`tests/replay_eval_helpers.py` 的合成月檔、通過 (b)～(d) 的官方事件 CSV、假的原始檔／解析程式／qa 審查紀錄／來源紀錄檔，全部在 tmp 目錄）。沒有直接構造 `SummaryInputs` 或 `result.json`。summary 由 `finish()` → `report.summary_inputs(result)` → `render_summary` 產生，禁用詞檢查在 `render_summary` 內執行，測試另外斷言 `report.banned_hits(summary) == []`。
- 指令（在 `apps/stock-desk/backend`）：

```
PYTHONDONTWRITEBYTECODE=1 uv run pytest -p no:cacheprovider tests/test_replay_eval_provenance.py -k rc2201 --basetemp=<空目錄>
```

  輸出留在 `<空目錄>/test_e2e_rc2201_sample_i_only_0/o/` 與 `<空目錄>/test_e2e_rc2201_sample_ii_q2_a0/o/`（`result.json`、`manifest.json`、`summary.md`；目錄名是 pytest 截短後的測試名）。以下內容取自這兩個目錄。
- 和既有端到端測試相同，測試把 `guard.forbidden_modules_loaded` 換成回傳空清單（同一個 pytest 行程裡其他測試可能已載入 `app.forecast`），所以兩份的 `RC130` 都是通過；其餘流程未替換。
- 兩份的 `manifest.json` 中 `summary_template_sha256` 都是新值 `6d28485f…9865`。
- 結束碼都是 2（`EXIT_GATE_FAILED`），`result.json` 沒有 `per_symbol`，也沒有 `cards_0050_*.csv`。

## 樣本 (i) 只有 RC2128 失敗

- 產生方式：測試 `tests/test_replay_eval_provenance.py::test_e2e_rc2201_sample_i_only_rc2128_fails`。官方因子、單一標的 0050、`phase=1`（正式，無【暫定結果】標記）；紀錄檔建立後把 `parse_twt49u.py` 改掉（模擬審查後解析程式被改），其他輸入都能通過。
- `result.json`：`void: true`，`status: formal_phase1`，`verdict.failed_gates: ["RC2128"]`，`verdict.category: null`
- `gates` 摘要（`all_passed: false`）：
  - `Q1`：`passed: true`
  - `Q2`：`passed: true`
  - `V1`：`passed: true`
  - `V2`：`passed: true`
  - `V3`：`passed: true`
  - `V4`：`passed: true`
  - `V5`：`passed: true`
  - `V6`：`passed: true`
  - `V7`：`passed: true`
  - `V8`：`passed: true`
  - `RC2128`：`passed: false`，`problems: ["parser_sha256_differs_from_record", "parser_is_not_the_reviewed_version"]`
  - `RC130`：`passed: true`
- `summary.md` sha256：`f205fa2e74c0c0313687ae96ce1c7ede18b837def4f1d57c567a8f0159f71679`
- `summary.md` 全文（逐字，檔尾一個換行）：

```
這次量測沒有通過事先設定的證交所官方除息資料解析與審查紀錄檢查，結果作廢，不提供類別，也不引用任何報酬數字。修正後會重跑，重跑前後的紀錄都保留。
```

## 樣本 (ii) RC2128 與 Q2 同時失敗

- 產生方式：測試 `tests/test_replay_eval_provenance.py::test_e2e_rc2201_sample_ii_q2_and_rc2128_fail`。同 (i)，另給 `pinned_factors`（CLI 的 `--pinned-factors`）：一張只有一列 `2001-01-02,div,0.99,true` 的事先登記因子表，和資料中的除息日對不上，所以 Q2 失敗。
- `result.json`：`void: true`，`status: formal_phase1`，`verdict.failed_gates: ["Q2", "RC2128"]`，`verdict.category: null`
- `gates` 摘要（`all_passed: false`）：
  - `Q1`：`passed: true`
  - `Q2`：`passed: false`，`pinned_table_mismatches: [["2020-07-29", "not in pinned table"], ["2021-07-14", "not in pinned table"], ["2021-08-04", "not in pinned table"], ["2001-01-02", "pinned but no X day in data"]]`
  - `V1`：`passed: true`
  - `V2`：`passed: true`
  - `V3`：`passed: true`
  - `V4`：`passed: true`
  - `V5`：`passed: true`
  - `V6`：`passed: true`
  - `V7`：`passed: true`
  - `V8`：`passed: true`
  - `RC2128`：`passed: false`，`problems: ["parser_sha256_differs_from_record", "parser_is_not_the_reviewed_version"]`
  - `RC130`：`passed: true`
- `summary.md` sha256：`c81658ee45000f96635b1d92bd980f915e3ef28b2231e7092269db220a09b29e`
- `summary.md` 全文（逐字，檔尾一個換行）：

```
這次量測沒有通過事先設定的除權息與分割資料、證交所官方除息資料解析與審查紀錄檢查，結果作廢，不提供類別，也不引用任何報酬數字。修正後會重跑，重跑前後的紀錄都保留。
```

## 附註

- 兩份都是 `phase=1`，所以沒有【暫定結果】標記，和 RC-2201 裁示中「渲染後的樣子」逐字相同。`phase=0`（或非官方因子）的執行會依既有規則在句首加「【暫定結果】」；`test_e2e_e_parser_changed_voids_the_run`（phase 0）斷言的就是「【暫定結果】」加上樣本 (i) 的全文。
- 閘門名稱順序依 `report.GATE_NAME_ORDER`：Q1、Q2、V1～V8、RC130、RC2128，所以 (ii) 是「除權息與分割資料、證交所官方除息資料解析與審查紀錄」。
- 本分支一合併，(e) 不成立就會改輸出上面的句子。依 RC-2201 條件 2「核過之前照現行作法只輸出待核定句」，合併時機請 coordinator 安排在風控核過這兩份樣本之後；在那之前 `product/stock-desk` 上仍是待核定句，並適用條件 3 的暫行規定。
