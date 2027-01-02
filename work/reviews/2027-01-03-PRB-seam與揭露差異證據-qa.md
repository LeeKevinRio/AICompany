# PR-B：seam 與揭露差異證據（任務單第 13.3 節第 1～4 項）

- 準備者：qa-automation。分支 `feat/adr0051-settlement-disclosure`。
- 程式與測試的 HEAD：`d52ee5d2`（本檔之後的 commit 只有本檔）。
- 基底：`f2bb3427`（`feat/adr0049-stage1`）。撰寫時另查本機的 `product/stock-desk` @ `ef61a88a`：`tests/golden`、`seam_helpers.py` 和基底沒有差異（本機 ref，沒有 fetch）。合併目標前進後要重比。
- 本檔只列事實，不下審查結論。

## 1. 實際差異清單

做法：以 `git archive` 把 `f2bb3427` 與 `d52ee5d2` 的 backend 各匯出到暫存目錄，各跑一次 `python tests/seam_helpers.py`（三個 golden 情境，`as_of` 已去除），再逐葉比對兩份輸出。

既有鍵的值改變：**恰好四處**；沒有刪除任何鍵，清單長度沒有改變。

### ADR51-D1

- 情境：`after_exit`；回應：`today_next_day`；路徑：`["settlement", "warnings", 0]`

before
```
T+1 結算：各筆指令依其預定執行日的開盤價判定，成交 3 筆、未成交（MISSED）0 筆；本次結算範圍內另有未結算 0 筆，預定執行日在範圍之外的指令不計入；實際成交結果以你的券商回報為準。
```
after
```
T+1 結算：各筆指令依其預定執行日的開盤價判定。只算本次結算（含全部出清的賣出）：帳冊判定成交 3 筆、帳冊判定未成交（MISSED）0 筆；本次結算範圍內另有未結算 0 筆，預定執行日在範圍之外的指令不計入；實際成交結果以你的券商回報為準。逐筆判定請看排程台頁面的「近期帳冊判定紀錄」（該區塊不含全部出清的賣出，筆數不一定相同）。
```

### ADR51-D2

- 情境：`after_exit`；回應：`today`；路徑：`["settlement", "warnings", 0]`

before
```
T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。
```
after
```
T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。實際成交結果以你的券商回報為準。這一句不包含先前判定過的結果，不代表先前的單沒有成交，也不代表頁面和券商一致；請看排程台頁面的「近期帳冊判定紀錄」（全部出清的賣出不在那裡）。
```

### ADR51-D3

- 情境：`authored`；回應：`today`；路徑：`["settlement", "warnings", 0]`

before
```
T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。
```
after
```
T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。實際成交結果以你的券商回報為準。這一句不包含先前判定過的結果，不代表先前的單沒有成交，也不代表頁面和券商一致；請看排程台頁面的「近期帳冊判定紀錄」（全部出清的賣出不在那裡）。
```

### ADR51-D4

- 情境：`authored`；回應：`today_again`；路徑：`["settlement", "warnings", 0]`

before
```
T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。
```
after
```
T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。實際成交結果以你的券商回報為準。這一句不包含先前判定過的結果，不代表先前的單沒有成交，也不代表頁面和券商一致；請看排程台頁面的「近期帳冊判定紀錄」（全部出清的賣出不在那裡）。
```

另有新增鍵 9 個位置（只有 `recent_settlements`、`result_text` 兩種，已由 `added_keys` 登記）：

```
added new keys: 9
   after_exit/today/recent_settlements
   after_exit/today_next_day/recent_settlements
   after_exit/today_next_day/settlement/settled/0/result_text
   after_exit/today_next_day/settlement/settled/1/result_text
   after_exit/today_next_day/settlement/settled/2/result_text
   authored/today/recent_settlements
   authored/today_again/recent_settlements
   unauthored/today/recent_settlements
   unauthored/today_after_exit/recent_settlements
```

## 2. 保管者檔登記原文與四點比對（第 15.2 節）

### `n168.json`

1. 基底 6 筆 `deltas` 是新檔的前段（逐筆、逐欄、順序）：成立。
2. `owner`、`added_keys`、`filled` 相等，最外層鍵沒有增減：成立。
3. 多出的恰好是 ADR51-D1，順序一致：成立。
4. `git diff -U0` 的 `-` 行共 0 行（numstat：+15 -0），沒有重新排版或其他改動。

登記原文：

```json
{
 "id": "ADR51-D1",
 "source": "風控 RC-2491 定稿檔第 6 節 R1 SETTLEMENT_SUMMARY（work/reviews/2026-12-28-PRB字面附件最終版與逐字審-RC2491起-風控.md）；依 ADR-0035 補充四釐清八 E-34、釐清十 E-38",
 "approval": "work/reviews/2026-12-28-買進側保護評估與ADR0052草案及seam裁定-tech-architect.md 第 3 節",
 "scenario": "after_exit",
 "body": "today_next_day",
 "path": [
  "settlement",
  "warnings",
  0
 ],
 "op": "replace",
 "before": "T+1 結算：各筆指令依其預定執行日的開盤價判定，成交 3 筆、未成交（MISSED）0 筆；本次結算範圍內另有未結算 0 筆，預定執行日在範圍之外的指令不計入；實際成交結果以你的券商回報為準。",
 "after": "T+1 結算：各筆指令依其預定執行日的開盤價判定。只算本次結算（含全部出清的賣出）：帳冊判定成交 3 筆、帳冊判定未成交（MISSED）0 筆；本次結算範圍內另有未結算 0 筆，預定執行日在範圍之外的指令不計入；實際成交結果以你的券商回報為準。逐筆判定請看排程台頁面的「近期帳冊判定紀錄」（該區塊不含全部出清的賣出，筆數不一定相同）。"
}
```

### `n171a.json`

1. 基底 3 筆 `deltas` 是新檔的前段（逐筆、逐欄、順序）：成立。
2. `owner`、`added_keys`、`filled` 相等，最外層鍵沒有增減：成立。
3. 多出的恰好是 ADR51-D2、ADR51-D3、ADR51-D4，順序一致：成立。
4. `git diff -U0` 的 `-` 行共 0 行（numstat：+45 -0），沒有重新排版或其他改動。

登記原文：

```json
{
 "id": "ADR51-D2",
 "source": "風控 RC-2491 定稿檔第 6 節 R3 SETTLEMENT_NOTHING_PENDING（work/reviews/2026-12-28-PRB字面附件最終版與逐字審-RC2491起-風控.md）；依 ADR-0035 補充四釐清八 E-34、釐清十 E-38",
 "approval": "work/reviews/2026-12-28-買進側保護評估與ADR0052草案及seam裁定-tech-architect.md 第 3 節",
 "scenario": "after_exit",
 "body": "today",
 "path": [
  "settlement",
  "warnings",
  0
 ],
 "op": "replace",
 "before": "T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。",
 "after": "T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。實際成交結果以你的券商回報為準。這一句不包含先前判定過的結果，不代表先前的單沒有成交，也不代表頁面和券商一致；請看排程台頁面的「近期帳冊判定紀錄」（全部出清的賣出不在那裡）。"
}
{
 "id": "ADR51-D3",
 "source": "風控 RC-2491 定稿檔第 6 節 R3 SETTLEMENT_NOTHING_PENDING（work/reviews/2026-12-28-PRB字面附件最終版與逐字審-RC2491起-風控.md）；依 ADR-0035 補充四釐清八 E-34、釐清十 E-38",
 "approval": "work/reviews/2026-12-28-買進側保護評估與ADR0052草案及seam裁定-tech-architect.md 第 3 節",
 "scenario": "authored",
 "body": "today",
 "path": [
  "settlement",
  "warnings",
  0
 ],
 "op": "replace",
 "before": "T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。",
 "after": "T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。實際成交結果以你的券商回報為準。這一句不包含先前判定過的結果，不代表先前的單沒有成交，也不代表頁面和券商一致；請看排程台頁面的「近期帳冊判定紀錄」（全部出清的賣出不在那裡）。"
}
{
 "id": "ADR51-D4",
 "source": "風控 RC-2491 定稿檔第 6 節 R3 SETTLEMENT_NOTHING_PENDING（work/reviews/2026-12-28-PRB字面附件最終版與逐字審-RC2491起-風控.md）；依 ADR-0035 補充四釐清八 E-34、釐清十 E-38",
 "approval": "work/reviews/2026-12-28-買進側保護評估與ADR0052草案及seam裁定-tech-architect.md 第 3 節",
 "scenario": "authored",
 "body": "today_again",
 "path": [
  "settlement",
  "warnings",
  0
 ],
 "op": "replace",
 "before": "T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。",
 "after": "T+1 結算：本次結算沒有判定任何指令；預定執行日在本次結算範圍之外的指令，維持待結算。實際成交結果以你的券商回報為準。這一句不包含先前判定過的結果，不代表先前的單沒有成交，也不代表頁面和券商一致；請看排程台頁面的「近期帳冊判定紀錄」（全部出清的賣出不在那裡）。"
}
```

## 3. golden 與 `seam_helpers.py` 零 diff

指令（輸出為空）：

```
$ git diff --stat f2bb3427..HEAD -- apps/stock-desk/backend/tests/golden/seam/pre_seam_responses.json apps/stock-desk/backend/tests/seam_helpers.py apps/stock-desk/backend/app/playbook/engine.py
(no output)
$ sha256sum apps/stock-desk/backend/tests/golden/seam/pre_seam_responses.json
3e2d4bfe01321a8b6936b37056d9cb2f4c69db86a29a8146fba127de012abf7c  apps/stock-desk/backend/tests/golden/seam/pre_seam_responses.json
$ git diff --name-status f2bb3427..HEAD -- apps/stock-desk/backend/tests/golden
A	apps/stock-desk/backend/tests/golden/seam/approved/adr0051.json
M	apps/stock-desk/backend/tests/golden/seam/approved/n168.json
M	apps/stock-desk/backend/tests/golden/seam/approved/n171a.json
```

該 sha256 等於 `seam_helpers.GOLDEN_SHA256`。

## 4. `approved/adr0051.json` 與精確值測試

```json
{
 "owner": "adr0051",
 "added_keys": [
  {
   "key": "recent_settlements",
   "source": "ADR-0051 Decision 2"
  },
  {
   "key": "result_text",
   "source": "ADR-0051 Decision 11"
  }
 ],
 "filled": [],
 "deltas": []
}
```

`tests/test_playbook_adr0051_seam.py`（固定時鐘，三個 golden 情境）：

- `test_the_block_on_every_golden_response`：六個回應的 `recent_settlements` 完整相等；出清回應沒有這個鍵。
- `test_the_result_text_of_every_settled_line_and_nowhere_else`：`after_exit.today_next_day` 三筆 `result_text` 精確值，其他位置沒有。
- `test_the_registrations_are_appended_last`：ADR51-D1～D4 在各檔末尾。

結果（`d52ee5d2`）：

```
$ pytest -q tests/test_playbook_adr0051_seam.py tests/test_playbook_today_seam.py tests/test_playbook_recent_settlements_wording.py
87 passed, 1 warning
```
