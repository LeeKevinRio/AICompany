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

用官方除息因子（`--factor-source official` 或 `both`）時，另外要加 `--official-events <CSV>` 和 `--official-provenance <官方來源紀錄檔>`；少了任一個、或紀錄檔格式不對，結束碼 3。

閘門補充說明：

- V8（偷看未來因子的偵測器自我測試）的通過條件是「至少偵測到 1 次」。出卡期間內若沒有任何除息日（X 日），沒有東西可測，V8 直接判 `passed: false`，本次結果作廢。
- RC-130（執行結束時不得載入 `app.forecast`／`app.outlook`）也列為閘門 `RC130`；失敗時 `result.json` 頂層寫 `void: true`，不給類別、不輸出各標的數字與卡片檔，結束碼 2。
- 區塊長度 ≥ 樣本天數的一半時，不產出 bootstrap 區間（填 NaN），並在 P1 標註 `insufficient_sample`，該次不給類別。
- 品管狀態（`--review-status` 等）是命令列自我聲明，manifest 會註明「未經工具驗證」。
- RC-2128（只在使用官方因子時）：(a)、(e) 由 `provenance.py` 依官方來源紀錄檔在執行時核對，見下一節。(a) 不成立的標的，`official_factors_usable` 為 false，走既有的 `official_factors_unusable` 排除（G2／G3）；(e) 不成立列為閘門 `RC2128`，整次執行作廢（`void: true`，結束碼 2），摘要走 `gate_failed` 句型，閘門名稱是風控核定的「證交所官方除息資料解析與審查紀錄」（RC-2201），排在 `RC130` 之後。

## 官方來源紀錄檔（`--official-provenance`，RC-2128 (a)、(e)）

YAML 或 JSON（JSON 也是合法 YAML）。字串一律加引號：YAML 會把沒加引號的 `0050` 讀成數字、把時間讀成日期物件，工具會拒絕。相對路徑以紀錄檔所在的目錄為準。欄位不能多也不能少；同一層出現重複的 key（含 YAML `<<` 合併帶進來的 key）也拒絕，結束碼 3。

紀錄中的路徑不限制於紀錄檔目錄；工具信任的是 sha256，不是路徑。路徑可以含 `..` 或是絕對路徑，符號連結會被跟隨；`result.json` 會寫出每個檔實際解析到的路徑。

```yaml
schema: "replay_eval.official_provenance/1"
raw_files:                      # (a) 每個官方原始回應一筆
  - path: "raw/req01_TWT49U_20160101-20261231.json"
    sha256: "<64 個小寫十六進位字元>"
    bytes: 12345
    url: "https://www.twse.com.tw/rwd/zh/exRight/TWT49U?startDate=20160101&endDate=20261231&response=json"
    fetched_utc: "2026-12-19T01:27:05Z"   # ISO 8601，要有時區
    http_status: 200
    symbols: ["0050", "2330", "2882"]      # 這個回應涵蓋的標的
events_csv:                     # 這次 --official-events 用的 CSV（解析程式的輸出）
  path: "official_factors.csv"
  sha256: "<…>"
parser:                         # (e) 解析程式
  path: "parse_twt49u.py"
  sha256: "<…>"
review:                         # (e) qa 審查結論檔
  path: "<審查紀錄 .md>"
  sha256: "<審查紀錄檔的 sha256>"
  parser_sha256: "<審查時解析程式的 sha256>"
  conclusion: "PASS"
```

執行時的核對（結果寫進 `result.json` 的 `official_provenance`，紀錄檔路徑與 sha256 寫進 `manifest.json`）：

- **(a)，逐標的**：重算每個原始檔的 sha256 與位元組數，和紀錄比對；另查網址是 `https://` 且主機是 `twse.com.tw`（含子網域）、抓取時間是帶時區的 ISO 8601、HTTP 狀態是 200。一個標的要有至少一個原始檔涵蓋它，而且涵蓋它的每個檔都通過，(a) 才成立。不成立 → 該標的 `gates.Q2.official_check.usable` 為 false（原本 (b)～(d) 的結果另存在 `usable_b_to_d`，(a) 明細在 `raw_files_a`），照既有規則排除，不作廢。
- **(e)，整次執行**：解析程式目前的 sha256 要同時等於 `parser.sha256` 和 `review.parser_sha256`；審查紀錄檔的 sha256 要等於 `review.sha256`、內文要寫出 `review.parser_sha256`、最後一個 `## Verdict` 段要有單獨一行 `PASS` 和 `BLOCKING_ISSUES=false`（不得有 `NEEDS_CHANGES` 或 `BLOCKING_ISSUES=true`）；`review.conclusion` 要是 `PASS`；`--official-events` 的 sha256 要等於 `events_csv.sha256`。任一不符 → 閘門 `RC2128` 失敗，整次作廢。解析程式改版就要重審，並更新紀錄檔。
- **(e) 審查紀錄的格式要求**：`## Verdict` 段只接受單獨一行 `PASS` 加上 `BLOCKING_ISSUES=false`；`PASS_WITH_NOTES` 不被接受。審查紀錄檔定稿後不可再修改（它的 sha256 寫在紀錄檔裡，改了就判 (e) 不成立）；要補充只能另開新檔、重新出具，並更新紀錄檔。
- **TAIEX**：`--symbols` 含 `TAIEX` 且使用官方因子時，(a) 一樣要求有涵蓋 `TAIEX` 的原始檔；沒有就判 (a) 不成立，`TAIEX` 走既有的 `official_factors_unusable` 排除（G2／G3）。這和加入 RC-2128 核對前的行為不同；目前流程不把 TAIEX 當官方除息標的。

核對的意義與限制（RC-2205 第 1 點）：通過核對代表紀錄齊全、前後一致、記錄後未被修改；網址、HTTP 狀態、抓取時間、涵蓋標的為紀錄者自行申報，工具只檢查格式；工具不重跑解析程式；不得描述為已獨立驗證官方資料。紀錄檔須由實際抓取資料的 data-engineer 建立。

補充：因為不重跑解析程式，工具無法證明 CSV 確實是審查過的解析程式從那些原始檔產生的；工具也不驗證審查紀錄出自誰、原始檔內容是否真的涵蓋所申報的標的。執行工具的人不可以臨時自己編寫紀錄檔。

## 模組

| 模組 | 內容 | 可否 import `app` |
|---|---|---|
| `twse_raw.py` | 解析 TWSE 月檔，保留 `X`／`**` 旗標，先切最長連續區段 | 否 |
| `factors.py` | 分割因子、除息因子（`mkt_approx`／`official`）、官方因子核對 (b)～(d) | 否 |
| `provenance.py` | 官方來源紀錄檔：RC-2128 (a) 原始檔 sha256、(e) 解析程式與 qa 審查版本 | 否 |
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
- 範本的 `gate_RC2128` 段是 RC-2201 核定的閘門名稱，直接加進範本（`gen_template.py` 沒有這一段）。
- 仍只輸出待核定句的情況：沒有核定名稱的閘門代號。
