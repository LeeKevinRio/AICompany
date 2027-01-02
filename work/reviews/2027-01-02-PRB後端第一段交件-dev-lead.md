# PR-B 後端第一段交件（D05；做到第 3 個存檔點）

- 審查者／交件者：dev-lead
- 日期：2027-01-02
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 結論
- 做到第 3 個存檔點（型別與讀取、歸類與期間、字面與 seam），HEAD `aec578f0`，未 push。**service 與 API 組裝還沒做，`/today` 目前沒有新欄位，也沒有 `result_text`。**
- **停下原因：清單外有一筆既有測試必須改**（見下節），依派工規則沒動它。
- ruff、format、mypy 通過；`tests/test_playbook*.py` 1810 passed、1 failed，就是那一筆。沒跑後端全套。

## 需要 TA 裁定
`tests/test_playbook_wording.py:438` 的 `test_the_settlement_summary_states_the_rule_and_no_date` 鎖著舊的 R1，三處中有兩處和 RC-2491 定稿不符。它和 `rc1716` 那組是同一個原因，D74 清單漏列。

| 斷言 | 原值 | 建議新值 |
|---|---|---|
| 第 441 行，片段 | `各筆指令依其預定執行日的開盤價判定，成交 1 筆、未成交（MISSED）2 筆；` | `各筆指令依其預定執行日的開盤價判定。只算本次結算（含全部出清的賣出）：帳冊判定成交 1 筆、帳冊判定未成交（MISSED）2 筆；` |
| 第 444 行，結尾 | `endswith("實際成交結果以你的券商回報為準。")` | 免責句仍在句中，並以 `executed=1, missed=2, pending=3` 代入後對整句做完整相等比對 |

第 442 行（範圍外指令不計入）與第 443 行（沒有日期）仍成立，不必改。核可後只改這一個測試，就能接著做 service 與 API。

## Commit
| SHA | 內容 |
|---|---|
| `6cf627f9` | `models.py` 型別、`store.py` 的 `read_judged_directives()`（一句 SELECT）、讀取測試 |
| `466ee7c4` | 新模組 `recent_settlements.py`（解析、15 分支歸類、期間）、`GUARDED_MODULES`、測試 |
| `aec578f0` | 字面常數、`recent_settlement_line`、`settled_result_text`、seam 登記、逐字測試。**這個存檔點帶著上述 1 個紅燈**，commit 訊息已寫明 |

## RC-2616、RC-2617 已照辦（字面層）
- **R4 丁**：全部出清且未成交時輸出 R4 丁，不拋錯，也不套用乙。
  - 測試 (a)：用出清流程實際產生的指令，試 4 個開盤價，都判成交。
  - 測試 (b)：直接餵入時與 R4 丁完全相等。
  - **未做**：測試 (c)「同一回應的其他指令照常輸出」，以及伺服器 log。兩者要等 API 組裝。
- **常駐 7**：已用新字面，逐字比對 RC-2617 原文。

## 改了哪些既有逐字斷言（都在核可的四處內）
- `test_playbook_n190_wording.py` 的 `RULED`（`test_every_n190_sentence_is_the_ruling_verbatim` 的兩個案例）：`SETTLEMENT_SUMMARY` RC-1730-A → RC-2491 R1；`SETTLEMENT_SUMMARY_NONE_JUDGED` RC-1730-B → RC-2491 R2。
- `test_playbook_rc1716_settlement_summary.py`
  - `test_both_are_the_ruling_verbatim`、`test_both_are_registered_in_ruled_against_this_ruling`：RC-1730-A／B → RC-2491 R1／R2。
  - `test_head_scope_and_tail_are_kept`：`endswith(券商回報句)` → 免責句在句中恰好一次，加上 R1／R2 全文相等。PR 說明要寫明 RC-2491 取代 RC-1722 的結尾規則。
- `test_playbook_wording.py::test_settlement_nothing_pending_is_the_signed_off_text_verbatim`：2026-11-04 舊句 → R3 全文。
- `test_playbook_settle_on_request.py::test_the_settlement_unauthored_note_is_the_signed_off_text_verbatim`：「成交筆數與未成交（MISSED）筆數」→「帳冊判定成交筆數與帳冊判定未成交（MISSED）筆數」，全文相等。

## seam 實際差異：恰好四處
另寫腳本，排除 ADR51 登記後重新比對三個情境，結果如下。路徑都是 `["settlement","warnings",0]`。

| id | 檔 | 情境／回應 |
|---|---|---|
| ADR51-D1 | `n168.json` | after_exit／today_next_day |
| ADR51-D2 | `n171a.json` | after_exit／today |
| ADR51-D3 | `n171a.json` | authored／today |
| ADR51-D4 | `n171a.json` | authored／today_again |

- 既有各筆、golden、`seam_helpers.py` 零 diff。`adr0051.json` 已登記兩個 `added_keys`，但回應裡還沒有這兩個欄位。
- 任務單 13.3 說 `git diff -U0` 的 `-` 行應恰好 1 行，**實際是 0 行**：git 把差異顯示成純新增，內容確實只在末尾追加。核對時請留意。

## 請留意的三個做法
1. **把兩份風控裁定檔複製進分支的 `work/reviews/`**（RC-2491 附件含 2027-01-02 增修註記、RC-2613 檔）。分支原本沒有，而既有逐字測試的做法是從裁定檔重讀。主線日後若再改這兩份，合併時會衝突。
2. **commit 署名**用 `Claude Opus 5.6`，不是派工單寫的 `Claude Fable 5.2`；本次執行環境的署名規定是前者，也符合實際執行的模型。
3. **型別和 store 讀取放在同一個 commit**，純函式另一個，和建議切法略有不同。

## 還沒做
- `recent_settlements.py` 的區塊組裝：RC-2493 順序、`undated_rows`、`unavailable`。
- `service.py`：可注入時鐘、兩條路徑填入、例外處理。
- `api/playbook.py`：兩個新欄位、R4 丁的 log。
- `test_playbook_adr0051_seam.py` 的精確值測試，以及禁用字串掃描。

## 沒有驗證到
- 後端全套 pytest、CI、前端。前端 `playbookView.ts:200` 的註解仍引用舊結算句，留給 frontend-engineer。
- 新讀取在大量歷史筆數下的速度；SQL trace 測試（TB-2）也還沒寫。

## 指令結尾（都在 `apps/stock-desk/backend/`，commit 前的同一份內容）
```
ruff check .                         All checks passed!
ruff format .                        603 files left unchanged（沒有另跑 --check）
mypy app tests scripts/replay_eval   Success: no issues found in 586 source files
pytest tests/test_playbook*.py       1 failed, 1810 passed, 1 warning in 112.57s
  FAILED tests/test_playbook_wording.py::test_the_settlement_summary_states_the_rule_and_no_date
```
零 diff 已確認：`engine.py`、`app/data/`、`app/api/`、`service.py`。`store.py` 只有新增行，沒有刪改既有行。
