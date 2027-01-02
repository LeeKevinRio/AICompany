# PR-B 後端第二段交件（D05；後端完成）

- 審查者／交件者：dev-lead
- 日期：2027-01-03
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 結論
- **PR-B 後端程式與單元測試做完**，HEAD `eaebf830`，工作區乾淨，未 push。
- ruff、format、mypy 通過；**後端全套 13820 passed、2 xfailed，涵蓋率 97.85%**，跑的就是這個 HEAD。
- 本段沒有停下項目；RC-2616（R4 丁）、RC-2617（常駐 7）已照辦。下一步可交 frontend-engineer。

## Commit（接在 `aec578f0` 之後）
| SHA | 內容 |
|---|---|
| `94a63c34` | 改第 15.1 節核准的那一筆既有測試 |
| `d79020dd` | 區塊組裝（RC-2493 順序、`undated_rows`、`unavailable`）、禁用字串掃描 |
| `eaebf830` | `service.py`、`api/playbook.py` 兩個新欄位、R4 對應與 log、seam 精確值測試 |

## 既有測試「原值 → 新值」
本段只改 `tests/test_playbook_wording.py::test_the_settlement_summary_states_the_rule_and_no_date`，沒有用到第 15.1 節的同類授權：
- **片段**：`…開盤價判定，成交 1 筆、未成交（MISSED）2 筆；` → `…開盤價判定。只算本次結算（含全部出清的賣出）：帳冊判定成交 1 筆、帳冊判定未成交（MISSED）2 筆；`
- **結尾**：`endswith(免責句)` → 免責句恰好一次，加上整句完整相等。期望值是寫死的完整字串，取自風控附件。
- **docstring**：RC-1730-A → RC-2491 R1，RC-1733 保留。「範圍外指令不計入」與「沒有日期」兩個斷言零 diff。

前一段改的四處見上次交件。

## seam：恰好四處，照第 15.2 節核對（基底 `f2bb3427`）
| id | 檔 | 情境／回應 |
|---|---|---|
| ADR51-D1 | `n168.json` | after_exit／today_next_day |
| ADR51-D2 | `n171a.json` | after_exit／today |
| ADR51-D3 | `n171a.json` | authored／today |
| ADR51-D4 | `n171a.json` | authored／today_again |

- 路徑都是 `["settlement","warnings",0]`。
- 兩個檔四點都成立：既有各筆逐欄相同、其他鍵相同、只多出核准的各筆、`git diff -U0` 沒有 `-` 行（最後一點在 `aec578f0` 查的，之後沒再動這兩個檔）。
- `test_playbook_adr0051_seam.py` 已用固定時鐘斷言六個 `/today` 回應的 `recent_settlements` 完整內容、三筆 `result_text` 精確值，以及 `result_text` 不出現在其他位置。

## RC-2616 三個測試都有
- (a) 出清流程實際產生的指令，試 4 個開盤價，都判成交。
- (b) 直接餵入「全部出清＋未成交」，輸出與 R4 丁完全相等，並寫伺服器 log。
- (c) 同一回應的其他指令照常輸出。這是在組回應的函式層測的；現行 engine 走不到，所以沒有端到端案例。

## 請審查時留意
1. **R4 對應與 log 放在 `service.py`，不在 `api/playbook.py`**：既有的邊界測試限制 router 可以 import 哪些模組，我沒有放寬它，改由 `service.py` 提供 `settled_result_text`、`recent_settlements_of`。
2. **純 engine 路徑沒有讀過日誌時，API 回 `unavailable`**，不拋錯，也不說成沒有紀錄。正式的兩條路徑都會填值，走不到這裡。
3. **既有限制，不是本案造成**：未結算或其他列的 `execution_date` 若損壞，既有的 `read_cash_floor_inputs` 會先拋錯，整個 `/today` 失敗，輪不到新區塊顯示 `unavailable`。我沒有改它。
4. 兩份風控裁定檔與主工作目錄的版本逐位元相同。
5. commit 署名同前一段，用 `Claude Opus 5.6`，不是派工單寫的名稱。

## 沒做或沒有驗證到
- TB-1～TB-17 由 qa-automation 補齊。我寫了其中多數情境，但沒有逐條對照完整性；TB-10 前端部分、TB-11、TB-17 都沒做。
- 前端、CI、實機驗收；大量歷史筆數下的讀取速度。
- 全套有 84 則警告，其中有幾則是 `store.py` 的 `ResourceWarning: unclosed database`。我沒有和基底比對是否原本就有。

## 零 diff（對 `f2bb3427`）
`engine.py`、`app/data/`、`app/api/deps.py`、`seam_helpers.py`、golden、依賴檔與 CI 都沒有變更。`store.py` 只有新增行；`service.py` 與 `api/playbook.py` 被取代的既有行只有 import。

## 指令結尾
```
ruff check .                         All checks passed!
ruff format --check .                606 files already formatted
mypy app tests scripts/replay_eval   Success: no issues found in 589 source files
pytest -q --cov=app --cov-fail-under=90
  Required test coverage of 90% reached. Total coverage: 97.85%
  13820 passed, 2 xfailed, 84 warnings in 2267.77s (0:37:47)   exit 0
```
