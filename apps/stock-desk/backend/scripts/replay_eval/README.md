# replay_eval：歷史回測量測工具（第一版）

規格：`work/research/2026-12-16-回測量測工具規格-quant.md`（第三部分＋修訂 1、2）；
架構約束：tech-architect 2026-12-16 的 C1～C7、R1～R4。

- 只量測、不改產品：`app/` 不 import 本工具（C1），本工具也不隨 wheel 發佈。
- 第一版只支援乾淨的 HEAD：版本設定檔的 `product_ref` 不是 HEAD、或 backend 工作區有未 commit 的變更，一律以結束碼 3 拒絕。
- 不連網、不讀 `.env*`、不開 `*.db`、不碰大盤 3/5 日方向規則檔（執行期攔截，RC-130）。
- `summary.md` 只由 `templates/dividend_trial_summary.txt` 渲染；該檔是風控定稿三的逐字切片，sha256 由測試釘住，改任何一個字都要重送風控。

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
- 風控尚未定稿的摘要分支（跟卡部位完全相同、分歧區段不足、V4／V7／V8 失敗名稱）：工具輸出待核定句，測試以 `xfail(strict=True)` 標記 TODO。
