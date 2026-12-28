# D98 與第五輪後續交件

- 審查者／交件者：qa-automation
- 日期：2026-12-28
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## D98 與第五輪後續（qa-automation）

分支同前，HEAD `6a69c6e0b266d72e53ad0cf60031546afae96a9d`，未 push、未 amend，只動測試。全部是現況描述。

### A　D98（commit `cb7bbfea`，與上一次回報相同）
`git diff 7ed35cd7 cb7bbfea`：`test_playbook_gaps_repro.py`，+82。
1. **股價下跌時的最後一批**：收 93 時第 3 批 818 股（單批份額 716），三批累計 209,274，高於配額 200,000。對照：收 100 為 668 股、200,000；收 110 為 486 股、186,660。
2. **全部出清後凍結**：恢復日固定 09-10。插 5 個休市平日時，實際 15 個交易日（對照 20）。09-10 仍凍結，09-11 為 `normal`，09-15 開第 2 批 666 股。

### B　第五輪後續（commit `6a69c6e0`）
`git diff cb7bbfea HEAD --stat`：同一檔，+189／−100。
1. **medium**：第 2 批成本 75 改 92，實際執行結果和審查手算相同。
   - 組合 −7.29%，沒有凍結。
   - S1 只賣第 1 批 666 股，同次開第 3 批 915 股，次日兩張都成交。
   - docstring 寫明帳冊是直接建立的。
2. **low：對照臂**：黑名單、S3 凍結、已賣完批次三處拆成 `test_current_behaviour_*` 與 `test_control_*`。D98 的兩處參數案也照同樣做法拆開。原斷言全部保留。
3. **low：docstring 前提**：
   - 凍結案寫明 08-14 起回到 93，是為了避免 S3 期滿後再次凍結。
   - `defer_count=3` 且仍 planned 是直接寫入。
   - 第 1 批是直接建成 closed。
   - `sessions` 只比對測試自建的日線，用來說明情境。
4. **low：移動停利對照**：啟用移動停利但沒跌破均線（平盤 100），只開第 2 批 666 股。
5. **suggested，兩項都做了**：
   - **元旦 P2**：12-31 同次開 P2 賣 100 股與第 2 批 666 股，兩張都停在未結算。01-04 重開 P2，01-05 成交。
   - **波段高點回落**：收 92 低於 110 × 0.88 = 96.80，但仍在 25MA 90.08 之上。P2 出清 300 股，同次開第 2 批 724 股，次日兩張都成交。

### 驗證與證據
- 三個測試檔共 83 passed（gaps 檔 28）；ruff、format（594 檔）、mypy（577 檔）全過。全套沒有重跑。
- B 的證據在 `/tmp/claude-0/s/335715294643/scratchpad/d98b-evidence/`：`versions.txt`、`ruff-check.txt`、`ruff-format.txt`、`mypy.txt`、`pytest-new.txt`、`git-status.txt`。各檔末行皆 `EXIT=0`，工作樹乾淨。
- A 的證據仍在 `/tmp/claude-0/s/335715294643/scratchpad/d98-evidence/`。
