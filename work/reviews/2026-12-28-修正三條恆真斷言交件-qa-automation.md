# D103 交件：修正三條恆真斷言

- 審查者／交件者：qa-automation
- 日期：2026-12-28
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## D103 交件（qa-automation）

commit `486db9c275b0d2c812f491e740e709247dc35634`，同一分支，未 push、未 amend，只動測試。`git diff 6a69c6e0 HEAD --stat`：`test_playbook_corporate_actions_repro.py` 5 行、`test_playbook_gaps_repro.py` 26 行；2 檔，+28／−3。

### 三處斷言（改前／改後）
改後的句子取自服務實際輸出的 `rule_summary`（先印出來再寫）。其他斷言沒有動。

| 案例 | 改前含有 | 改後含有 |
|---|---|---|
| `trailing_exit_fires_on_the_split_step` | `跌破 25MA` | `移動停利觸發：收盤 47.57 跌破 25MA 174.62` |
| `trailing_25ma_exit_fires_on_the_ex_dividend_day` | `跌破 25MA` | `移動停利觸發：收盤 74.05 跌破 25MA 74.78` |
| `trailing_peak_exit_day_also_buys_the_next_batch` | `波段最高收盤` | `移動停利觸發：收盤 92.00 < 波段最高收盤 110.00 ×0.88` |

分割案的 47.57 同時也低於波段高點 × 0.88，但引擎先取 25MA 那一支，斷言寫的是實際輸出的這一支。

### low
- 波段高點案的 docstring 寫明 `peak_close` 110 是直接寫入帳冊，日線裡沒有任何一根收在 110。
- 新增 `test_control_no_trailing_exit_with_a_lower_written_peak`：日線相同，高點寫 100。92 ≥ 88 且高於 25MA，沒有賣單，只開第 2 批 724 股。

### 驗證與證據
- 三個測試檔共 84 passed；ruff、format（594 檔）、mypy（577 檔）全過。全套沒有重跑。
- 證據在 `/tmp/claude-0/s/335715294643/scratchpad/d103-evidence/`：`versions.txt`、`ruff-check.txt`、`ruff-format.txt`、`mypy.txt`、`pytest-new.txt`、`git-status.txt`。各檔末行皆 `EXIT=0`，工作樹乾淨。
