# 第三輪退件處理交件

- 審查者／交件者：qa-automation
- 日期：2026-12-28
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 第三輪退件處理（qa-automation）

commit `8c191e36c4edb67a8272d9f69eebc6648fa8b2f8`，同一分支，未 push、未 amend，只動測試。`git diff faa7d1ad HEAD --stat`：`test_playbook_corporate_actions_buying_repro.py`，1 檔，+91／−38。

### 1（high，RC-2518）S1 案結算後的現行行為
序列多放 08-14 一根（開盤 89），前提仍是模擬持股、另一檔有獲利讓組合不凍結。
- 兩張指令都判 `executed`：S1 賣第 1 批（無限價帶），R1 買第 2 批（89 落在 87.22～90.78）。
- 帳冊：第 1 批 closed，第 2 批 open 749 股，第 3 批 planned。
- 0050 在結算後仍是暫停狀態。也就是停損當天同次開出的下一批買單會成交入帳，該檔同時處於暫停。

### 2（high，RC-2509）
兩個原本只斷言 `sells == []` 的案例，現在都斷言 snapshot 第 1 批收盤價（114 與 100.5）。第 8 節另外兩案也一併加上。

### 3（low）
- 對照臂拆成獨立的 `test_control_*`，原本的參數案改為兩個 `test_current_behaviour_*`，不需要在檔頭寫例外。
- 對照案 docstring 寫明：價差後的三根收盤與成本一起加 5，前 25 根相同，是算術構造。
- 移動停利提早案寫明前提：M1 防守模式、該批有獲利。
- S2／S1 同檔賣買三案的 docstring 寫明：帳冊只有這一檔持股時，觸發會讓組合超過凍結門檻而凍結，不會開這筆買單；本案靠另一檔有獲利的持股讓組合不凍結。

### 驗證與證據
- 兩檔共 55 passed；ruff、format、mypy（576 檔）全過。全套沒有重跑。
- 證據在 `/tmp/claude-0/s/335715294643/scratchpad/d78c-evidence/`：`versions.txt`、`ruff-check.txt`、`ruff-format.txt`、`mypy.txt`、`pytest-new.txt`、`git-status.txt`。各檔末行皆 `EXIT=0`，工作樹乾淨。
