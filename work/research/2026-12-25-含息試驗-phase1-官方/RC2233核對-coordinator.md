# RC-2233 人工描述性核對（run1，coordinator，2026-12-25T02:24:06Z）

依風控 RC-2233（規格修訂 7-1 第 3 點）。執行後、qa 審查前，只讀 `run1/factors_0050.csv`、`run1/factors_2330.csv`；**未讀**卡片、P1、報酬、`result.json` 判定段或 `summary.md`。

執行：結束碼 0；HEAD `33c09b93`；Codex 執行前確認仍不可用（`command -v codex` 無結果）。

## (i) 0050 2025-06-18 分割因子
- factors_0050.csv：`2025-06-18,split,188.65,47.57,...,0.24998674794593162,...,split: STOCK_DAY (close-change)/prev,True`
- 規格 2.2 印出值：0.249987（第 213、255 行）
- 四捨五入至規格印出位數（6 位）：0.249987 → **相同**

## (ii) 除息列來源
| 標的 | div 列 | usable=True | usable=True 但 source ≠ `official (TWSE TWT49U)` | usable=False 的 div 列 |
|---|---|---|---|---|
| 0050 | 19 | 19 | 0 | 0 |
| 2330 | 32 | 32 | 0 | 0 |

結論：(i)(ii) 皆一致，不觸發 RC-2222 使用條件 4(c)，可交 qa 審查。

## 揭露（RC-2235）
S6 敏感度與閘門 V8 的 B 端使用近似因子（mkt_approx），用途分別為描述與閘門自我檢查，不進摘要、不參與類別判定。
