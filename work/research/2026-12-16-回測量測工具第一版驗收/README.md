# 回測量測工具第一版驗收紀錄（dev-lead，2026-12-16，第二輪；第三、四、五輪更新見文末）

本目錄存放 replay_eval 第一版的驗收證據。這些檔案不放在 scratchpad，因為 scratchpad 會被清掉。

| 檔案 | 內容 |
|---|---|
| `phase0-rerun/` | 用 CLI 重跑 Phase 0 的完整輸出：result.json、manifest.json、summary.md、cards、factors，以及 V5 卡片 |
| `t9_render_samples.md` | T9 渲染樣本，共 299 份，**全部是合成輸入，不是真實結果**；開頭是 RC-2075 第 4 點指定的 11 份 |
| `gen_template.py` | 從風控審查檔逐字切出摘要範本的腳本，範本不是手打的 |
| `gen_t9_samples.py` | 產生 T9 樣本與「相對上一版的異動清單」的腳本（第五輪起） |
| `cmp_result_json.py` | 逐葉比對 result.json 的腳本：數值用相對誤差 1e-9，NaN 與 NaN 視為相同 |

## 1. 重跑條件

- 工具版本：`e0167b31`，也就是 manifest 的 `tool_commit` 與 `product_ref`。重跑時 backend 工作區是乾淨的。
- 原始資料：上游 `f6971a76` 在 `2026-12-16-預測準確度盤點/data/raw/stock/0050/` 補進了 32 個月的資料。若直接讀工作區，最長連續區段會變長，就不是 Phase 0 的輸入了。所以這次改用 `git archive 81687c74` 取出 Phase 0 當時的 raw 目錄來跑。
  - 證據：manifest 的 `raw_files_sha256`（232 個檔案）與原型 `work/research/2026-12-16-含息試驗-phase0/manifest.json` 完全相同。
- 品管狀態參數：用 `--review-status reviewed --reviewers 1`，沒有加 `--review-rerun`，所以 summary.md 會寫「品管已審查，未重跑程式，1 位審查者」，用來對照上游 `8491bf17` 的 summary.md。
- 其餘參數與第一輪相同。

完整指令（在 `apps/stock-desk/backend` 下執行）：

```
uv run python -m scripts.replay_eval.run --target advice_card \
  --raw-dir <git archive 81687c74 取出的 work/research/2026-12-16-預測準確度盤點/data/raw> \
  --symbols 0050 --start 2016-01-01 --end 2026-12-15 \
  --variant-a scripts/replay_eval/variants/advice_1.1.0_nodiv.yaml \
  --variant-b scripts/replay_eval/variants/advice_1.1.0_div_asof.yaml \
  --factor-source mkt_approx --pinned-factors scripts/replay_eval/config/phase0_pinned_factors_0050.csv \
  --costs scripts/replay_eval/config/costs.yaml --horizons 5 20 60 --exec lag1 lag2 \
  --slippage-bps 0 10 --block-lengths 20 60 120 --reps 4000 --seed 20261216 \
  --prereg "work/research/2026-12-16-回測量測工具規格-quant.md#2.6 (+ 修訂 1、修訂 2)" --phase 0 \
  --v5-reference <盤點 out/advice_cards_TAIEX.csv> --v5-expected-cards 1935 --v5-spec-ref ad6eae48 \
  --review-status reviewed --reviewers 1 --out-dir <本目錄>/phase0-rerun
```

執行結果：結束碼 0，耗時 418.5 秒，類別「無法判定」。

## 2. summary.md 逐字比對

| 比對 | 結果 |
|---|---|
| `phase0-rerun/summary.md` 對上游 `2026-12-16-含息試驗-phase0/summary.md`（`8491bf17`）「白話摘要（範本渲染）」那一段 | **逐字相同** |
| 同一份 result.json 只重新渲染、品管狀態改用「尚未審查」，對 RC-2073 定稿中描述性觀察以上的範本部分 | **逐字相同** |

- 工具的 summary.md 只包含範本渲染的文字。上游檔案裡的標題、狀態列與研究部門技術附註不屬於範本；描述性觀察依 RC-2075 第 5 點也不寫進範本。
- 範本 sha256：`e95d62ffcfe7a8377fbc7d4782fc74bfc6b5e9be5ae34f224163cbf612cc4812`，已寫進 manifest，也由測試釘住。
- 範本與 quant 的 `summary_templates.json` 交叉比對：json 裡每一段固定文字（佔位符以外的部分）都能在工具範本裡找到。兩邊唯一的寫法差異是 R2-1 的「%」：工具範本照規格原文把「%」放在範本裡，quant 則放在填入的數值裡。兩種寫法渲染出來的結果相同。

## 3. result.json 逐項比對（不含 manifest）

`cmp_result_json.py` 的輸出：

```
leaves {'leaves': 2026, 'exact': 2023, 'close': 0}
missing_in_new 1
   pooled/diff_B_minus_A
extra_in_new 10
   gates/V8/leaky_factors
   gates/V5/spec_product_ref
   gates/V5/app_files_changed_since_spec_ref
   gates/V5/note
   pooled/symbols
   pooled/note
   pooled/P1
   pooled/eligible_symbols
   pooled/descriptive_only_symbols
   target
diffs 3
   gates/V5/product_ref 'e0167b31…' 'ad6eae48…'
   variants/A/product_ref 'e0167b31…' '05df66de…'
   variants/B/product_ref 'e0167b31…' '05df66de…'
```

- **數值**：兩邊都有的 2,026 個葉值中，2,023 個逐位元相同；沒有任何一個要靠 1e-9 容差才算一致。不同的只有 3 個 `product_ref`。
- **結構差異**（qa 第一輪備註 2 更正措辭）：原型的 `pooled/diff_B_minus_A`（一句字串）已由結構化的 `pooled` 取代；除此之外都是新增欄位，沒有任何既有數值改變：
  - `target`：多 target 的預留欄位。
  - V5 多 3 欄：第一版只跑 HEAD，所以另外記下規格指定的 ref、`ad6eae48..HEAD` 在 app/ 的異動檔，以及說明。
  - V8 多 `leaky_factors`：qa 非阻擋建議 1。
  - `pooled`：原型是一句字串，現在是結構化內容；其中 `P1` 與 `per_symbol.0050` 的 P1 完全相同。
- `cards_0050_A.csv`、`cards_0050_B.csv`、`factors_0050.csv` 與原型逐位元組相同。
- V5：1,935／1,935 張完全一致，0 處差異。`ad6eae48..HEAD` 在 app/ 只有 `app/data/providers/twse.py` 一個檔不同。
- manifest 依設計不同：多了工具檔 sha、範本 sha、prereg 檔的 sha 與最後 commit、variant 原文等欄位。`raw_files_sha256` 與 factor table 跟原型相同。

## 4. T9 樣本涵蓋（RC-2075 第 4 點）

- 理由四：單標的兩份（一份併理由一、二，一份只有理由四）；多標的兩份（「（3 檔加總）」，其中一份併理由三）。理由四一律排在最前面。
- 跟卡進出完全相同：單標的暫定一份，多標的正式一份。
- V4、V7、V8 各自失敗一份；多項同時失敗兩份，用來呈現依 Q1、Q2、V1～V8 排序、同名只列一次。
- 其餘是全分支組合：類別 × 理由 × 暫定／正式 × 單／多標的 × 方向相反附加句 × 終點狀態。
- 多標的的終點讀數填空字面（「{標的}：{讀數}」，以「；」連接）**尚待風控核定**。

## 5. 第三、四輪重跑（qa M1～M5／L1～L6 與 RC-2081～2088 之後）

- `phase0-rerun/` 已改成這一輪的輸出（第二輪的輸出留在 git 歷史，`43d0d847`）。工具程式版本是 `b783edce`；執行時的 HEAD 是 `6095a6b5`，這個 commit 只刪除舊的重跑目錄。指令、原始資料（`git archive 81687c74`）與品管狀態參數都和第 1 節相同。結束碼 0，耗時 393.3 秒，類別「無法判定」。
- **result.json**：2,026 個葉值中 2,023 個逐位元相同，0 個要靠容差，數值不同的仍然只有 3 個 `product_ref`。與第二輪相比，新增欄位多了 `gates/RC130`（qa M2，通過）。M1 改成從 `costs.yaml` 讀手續費，值仍是 0.001425，數字沒有變。
- 三個 CSV 與原型逐位元組相同。manifest 的 `raw_files_sha256` 與原型相同，`raw_pages_skipped` 是空的。範本 sha256 是 `076cd1b0…abb7`。
- **summary.md 逐段比對**（對照上游 `8491bf17` 的範本部分，也就是已轉給 CEO 的版本）：
  1. 第 1 段（開頭）：逐字相同。
  2. 第 2 段（類別句與理由四、一、二）：逐字相同。
  3. 第 3 段（句尾共通段）：只差一處，在「約 14 筆。」和「樣本最後一天是」之間多了 RC-2086 的簡短版「分歧區段的天數：訊號日收盤成交共 70 個交易日，次一交易日收盤成交共 70 個交易日。」。因為理由四成立，所以用簡短版。這是預期內的差異；其餘文字逐字相同。
- {D} 使用 `diff_B_minus_A.P1.lag{1,2}.divergent_days`（Phase 0 兩端都是 70），沒有用 `disagreement.days_differ`（103）。
- `t9_render_samples.md` 已換成第二版，共 414 份，全部是合成輸入。開頭 24 份是 RC-2090 指定的分支與情境；不可能出現的組合已移除，改由「預期中止」測試涵蓋。

## 6. 第五輪重跑（RC-2102～2111、RC-2120～2124、RC-2126～2127、RC-2140、修訂 4 之後）

- `phase0-rerun/` 已改成這一輪的輸出（第三、四輪的輸出留在 git 歷史，`bbbfd10c`）。工具版本是 `8e880d78`，也就是 manifest 的 `tool_commit`。原始資料與指令照舊。結束碼 0，耗時 350.4 秒，類別「無法判定」。
- **result.json**：2,026 個葉值中 2,023 個逐位元相同，0 個要靠容差，數值不同的仍然只有 3 個 `product_ref`。新增欄位比上一輪多了 `pooled/exclusion_reasons`；Phase 0 沒有排除標的，所以是空的。
- `pooled/note` 改成「single eligible symbol: P1 is that symbol's own P1 (nothing combined)」（RC-2127，單標的不寫成合併）。
- 三個 CSV 與原型逐位元組相同；範本 sha256 是 `e731cc92…73ec`。
- **summary.md 逐段比對**（對照第三、四輪重跑的版本）：
  1. 第 1 段：逐字相同。
  2. 第 2 段：逐字相同。
  3. 第 3 段：只有 RC-2110 簡短版那一句不同。原句「分歧區段的天數：訊號日收盤成交共 70 個交易日，次一交易日收盤成交共 70 個交易日。」改為「分歧區段裡兩個版本實際一個持有、一個空手的交易日：訊號日收盤成交共 70 個，次一交易日收盤成交共 70 個。」，其餘逐字相同。
  - 和已轉 CEO 的版本相比，仍然只多這一句。
- **T9 樣本第三版**（`t9_render_samples.md`，共 435 份，合成輸入）：異動清單由 `gen_t9_samples.py` 對照第二版的標題產生。

## 7. 第六輪（RC-2153～2157、qa N9～N12）

- **範本**：只有 `insufficient_official_clause` 與 `all_excluded` 兩行的「不一定會」改成「可能不會」（RC-2153）。做法是 `gen_template.py` 從 RC-2150 起的風控檔第 71、73 行逐字切出新定稿，並斷言兩句與上一版只差這個詞；範本開頭的出處註解多兩行。範本 sha256 改為 `08548bd0…0053`，全檔不含「一定」。
- **Phase 0 沒有重跑**：`phase0-rerun/manifest.json` 裡的範本 sha 仍是上一輪的 `e731cc92…73ec`，這是刻意保留的執行紀錄，不手動改。範本 sha 已更新，Phase 0 分支字面不變：Phase 0 沒有排除標的，用不到這次改的兩行，`summary.md` 裡也沒有「不一定會」或「一定」。
- **禁用詞檢查不可關閉**（RC-2154）：`render_summary` 拿掉 `enforce_banned` 參數。`gen_t9_samples.py` 同步改寫，所有樣本都在檢查開啟時產生，不再有【注意】標記。
- **T9 樣本第四版**（`t9_render_samples.md`，共 435 份）：對照第三版標題，只有第 33、34、40、41、42、43 份字面改變，編號不變；沒有新增或移除。全檔「一定」出現 0 次（含檔頭），「注意」0 次。
- 另修一個 bug（由 qa N10 的端到端測試發現）：官方除息事件的官方前收跟 STOCK_DAY 收盤對不上時，原本用 STOCK_DAY 前收去建產品的 DividendEvent，產品算出的因子跟工具不同而中止。現在改用官方前收。Phase 0 走 derived 來源，不受影響。
