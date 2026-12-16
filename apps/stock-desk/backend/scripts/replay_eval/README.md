# replay_eval：歷史回測量測工具（第一版）

規格：`work/research/2026-12-16-回測量測工具規格-quant.md`（第三部分＋修訂 1、2）；
架構約束：tech-architect 2026-12-16 的 C1～C7、R1～R4。

- 只量測、不改產品：`app/` 不 import 本工具（C1），本工具也不隨 wheel 發佈。
- 第一版只支援乾淨的 HEAD：版本設定檔的 `product_ref` 不是 HEAD、或 backend 工作區有未 commit 的變更，一律以結束碼 3 拒絕。
- 不連網、不讀 `.env*`、不開 `*.db`、不碰大盤 3/5 日方向規則檔（執行期攔截，RC-130）。
- `summary.md` 只由 `templates/dividend_trial_summary.txt` 渲染；該檔是風控定稿三與 RC-2070～RC-2072 的逐字切片，sha256 由測試釘住，改任何一個字都要重送風控。

## 執行方式

在 `apps/stock-desk/backend` 下：

```
uv run python -m scripts.replay_eval.run \
  --target advice_card \
  --raw-dir <原始月檔目錄> --symbols 0050 \
  --start 2016-01-01 --end 2026-12-15 \
  --variant-a scripts/replay_eval/variants/advice_1.1.0_nodiv.yaml \
  --variant-b scripts/replay_eval/variants/advice_1.1.0_div_asof.yaml \
  --factor-source mkt_approx \
  --pinned-factors scripts/replay_eval/config/phase0_pinned_factors_0050.csv \
  --costs scripts/replay_eval/config/costs.yaml \
  --prereg "<規格檔>#2.6" --phase 0 \
  --v5-reference <盤點的 advice_cards_TAIEX.csv> --v5-expected-cards 1935 --v5-spec-ref ad6eae48 \
  --out-dir <新的空目錄，不可在 apps/ 底下>
```

結束碼：0 完成且閘門全過；2 閘門失敗（`result.json` 仍寫出閘門與原因）；1 程式錯誤；3 前置條件被拒（什麼都不寫）。

閘門補充說明：

- V8（偷看未來因子的偵測器自我測試）的通過條件是「至少偵測到 1 次」。出卡期間內若沒有任何除息日（X 日），沒有東西可測，V8 直接判 `passed: false`，本次結果作廢。
- RC-130（執行結束時不得載入 `app.forecast`／`app.outlook`）也列為閘門 `RC130`；失敗時 `result.json` 頂層寫 `void: true`，不給類別、不輸出各標的數字與卡片檔，結束碼 2。
- 區塊長度 ≥ 樣本天數的一半時，不產出 bootstrap 區間（填 NaN），並在 P1 標註 `insufficient_sample`，該次不給類別。
- 品管狀態（`--review-status` 等）是命令列自我聲明，manifest 會註明「未經工具驗證」。

## 模組

| 模組 | 內容 | 可否 import `app` |
|---|---|---|
| `twse_raw.py` | 解析 TWSE 月檔，保留 `X`／`**` 旗標，先切最長連續區段 | 否 |
| `factors.py` | 分割因子、除息因子（`mkt_approx`／`official`）、官方因子核對 | 否 |
| `paths.py` | 還原路徑：一律走產品 `back_adjust_bars`；工具自己的還原只供 V6／T5 比對 | 是 |
| `variants.py` | 版本設定檔解析（純設定） | 否 |
| `replay_advice.py` | 建議卡逐日重放、V1 斷言 | 是 |
| `checks.py` | 閘門 Q1～Q2、V1～V8 | 是 |
| `stats.py`／`compare.py`／`report.py` | 統計、比較與判定、輸出與摘要 | 否 |
| `run.py` | CLI | 否（經 `replay_advice` 間接） |

## 第一版未做

- `m1_switch`、`backtest_page` 兩個 target（規格 3.5 第 7 點允許順延）。
- 跨版本執行（`ref_runner.py`）：待 tech-architect 的 ADR。
- 摘要字面來源：風控定稿三、RC-2070～RC-2072、RC-2082～RC-2088、RC-2106、RC-2110、RC-2120～RC-2123，全部由驗收目錄的 `gen_template.py` 逐字切出。
- 摘要渲染前先做一致性檢查（RC-2081、RC-2102、RC-2107、RC-2111、RC-2126），不符就丟 `SummaryInconsistent` 中止：`result.json`、`manifest.json` 已寫出，`summary.md` 不產出，結束碼 1。
- 被排除的標的依兩項事實分組（卡片期間是否不足 730 日曆天或沒有卡片、`official_factors_usable`）：G1 只有期間不足、G2 兩者都有、G3 只有官方除息資料未通過核對。`pooled.exclusion_reasons` 逐標的記錄原因，被排除標的的 `per_symbol` 另有 `exclusion` 說明。沒有合格標的時不計算合併 P1（`pooled.P1` 為 null）。
- 沒有卡片的標的（已裁示，RC-2157）：CLI 直接丟 `NoCards`，結束碼 1，stderr 寫明「資料不足、非程式錯誤」；不走 RC-2085／2088 的「沒有卡片」揭露路徑，那段字面只在合成輸入的 T9 樣本出現。**不可以**把沒有卡片的標的從 `--symbols` 拿掉再重跑來繞過：拿掉事先登記的標的等於改變試驗範圍，要由 quant 寫附加修訂（註明當時已看過結果）並送風控審，這樣產出的摘要也不適用直接轉。日後若改走揭露路徑，就算新分支，要附經過 `decide` 產生的樣本送審。
- 已裁示（RC-2153、RC-2154）：RC-2121、RC-2123 的「不一定會隨時間解決」改為「可能不會隨時間解決」，禁用清單不動；`render_summary` 不再有關閉禁用詞檢查的參數。
- 仍只輸出待核定句的情況：沒有核定名稱的閘門代號。
