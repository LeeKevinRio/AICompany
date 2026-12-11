# PR-E 結算摘要句交件（停在 golden 登記）

- 審查者：dev-lead
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

- **PR-E 的程式和測試都做完了，但停在 commit 前，沒有任何 commit。** 改動已經 `git add` 成 staged diff，共 11 個檔，+567／−30。
- **停下的原因是 golden 登記。** 全套測試只剩 1 個失敗：`test_playbook_today_seam.py::test_t2_without_the_new_keys_every_body_is_the_pre_seam_one`（SEAM-T2）。原因是 golden 有 1 個葉節點必須改，而 E-6、E-7 對這處改動要求另外登記，又撞到兩個要停的條件：
  1. 這處差異不在 E-8 預先核准清單內。依 E-7 第 3 點，要先由 tech-architect 書面逐一 id 核准；它又改變面向使用者的既有揭露，還要風控另外書面確認。
  2. 它和 n168 的 `N168-D5` 落在同一個 list（`after_exit.today_next_day.settlement.warnings`）。依 E-6 第 4 點，不同擁有者的差異落在同一個 list 時，PR 要停住，由 tech-architect 裁定。
- 依指示，我沒有自己建登記檔，也沒有改 golden。RC-1723 d 要求每個 commit 都綠燈，SEAM-T2 紅著就不能 commit，所以常數、呼叫點和測試都留在 staged 狀態。
- 其他項目：RC-1723 a～h、I1～I8 屬於 dev-lead 的部分都做了；I6 的清單見下；三項變異都被測試抓到，也都已還原並用 cmp 確認；前端 diff 為 0。

## 各部門回報

### dev-lead

#### 實作摘要
- **`wording.py`**
  - `SETTLEMENT_SUMMARY`（A）改成 RC-1730-A 的字面（`:975`）。
  - 新增 (B) `SETTLEMENT_SUMMARY_NONE_JUDGED`（`:988`），字面為 RC-1730-B。
  - 兩個常數的 docstring 都指向 PR-E 裁定檔（`work/reviews/2026-12-11-PR-E結算摘要句與PR-F出清版HOLDING_NOTE逐字審-RC1730至RC1746-風控.md`）。
- **`service.py` `_settle_pending`**（`:1686-1694`）
  - 分支條件是 `if settled:`：非空用 (A)，空用 (B)。
  - (A) 的參數是 `executed=result.executed, missed=result.missed, pending=len(unsettled)`；(B) 只有 `pending=len(unsettled)`。
  - 分支位於 `unsettled = self._with_stale_exit_notes(...)`（`:1681`）之後。
  - 原本的 `settled_on=` 代入已經移除。
- **`test_playbook_n190_wording.py`**
  - 新增 `RULING_1211D`；`RULED` 登記 `SETTLEMENT_SUMMARY`、`SETTLEMENT_SUMMARY_NONE_JUDGED`，兩者都用 `_after_bold`，標題行分別是「RC-1730-A SETTLEMENT_SUMMARY 逐字定稿」和「RC-1730-B 結算摘要句判定0筆變體 逐字定稿」。
  - `RULING_1211B`、`RULING_1211C` 沒有動。
  - 檔頭來源清單加了 [風控-1211d]。
- **新測試檔** `/home/user/AICompany/.claude/worktrees/pr-e-summary/apps/stock-desk/backend/tests/test_playbook_rc1716_settlement_summary.py`，22 個測試，下面逐點列出。

#### commit 清單
- **無。** 原因見「停下的項目」。staged 的檔案：
  - `apps/stock-desk/backend/app/playbook/service.py`
  - `apps/stock-desk/backend/app/playbook/wording.py`
  - `apps/stock-desk/backend/tests/test_playbook_rc1716_settlement_summary.py`（新增）
  - `tests/` 下 8 個既有測試檔（見後面的差異清單）

#### RC-1723 a～h 逐點對照
- **a｜做到。** `git diff` 對以下檔案都是 0：`models.py`、`api/playbook.py`、`frontend/`、`tests/golden/`。
  - `SETTLEMENT_NOTHING_PENDING`、`SETTLEMENT_NO_OPEN_PRICE`、`SETTLEMENT_UNAUTHORED_NOTE` 三個常數值的 diff 都是 0。diff 裡唯一提到 NOTHING_PENDING 的是 (B) 的新註解。
  - `SettlementResult.settled_on` 和 API 的 `settled_on` 欄位沒有動。測試斷言延後結算時它仍是結算執行日，例如 THU。
- **b｜做到。** (A) 沿用 `SETTLEMENT_SUMMARY` 這個名稱，(B) 另外取名。
  - `test_each_template_is_formatted_once_in_app_inside_settle_pending`：兩者的 `.format(` 在 `app/` 下各只出現 1 次，都在 service.py 的 `_settle_pending` 裡。
  - `test_the_branch_is_on_settled_and_pending_is_the_post_pass_unsettled`：用 AST 斷言 `if` 的條件 unparse 後恰好是 `settled`，(A) 在 body、(B) 在 orelse，keyword 參數也全部比對。
- **c｜做到。** 兩者都登記在 `RULED`；用 `string.Formatter().parse` 檢查佔位符：(A) 是 {executed, missed, pending}，(B) 是 {pending}；兩者都檢查 `B_FORBIDDEN`。
- **d｜做到一半。** 常數、呼叫點和測試在同一份 staged diff 裡，但因為 golden 的關係沒有 commit，見下文。
- **e｜做到。** 全部走實際 API：
  - 晚補：`/today`，WED 走 (B)，THU 走 (A)，`open_price` 為 47.00。
  - 沒開頁面：THU `POST /settle`。
  - 當天結算：WED `POST /settle`。
  - 多個預定執行日：同一次判定 WED 和 THU 兩列。
  - 判定 0 筆，只有缺開盤價一種：(B)，pending=2。
  - 判定 0 筆，只有 G1 拒絕一種：(B)，pending=1。
  - 摘要句不含 ISO 日期。
- **f｜做到。** 前端 diff 為 0。我另外 grep 了 `apps/stock-desk/frontend/app/`，「T+1 結算」「開盤價判定」「本次結算沒有判定」除了 `SettlementPanel.tsx:4` 的註解之外沒有其他命中，前端沒有依這句文字分支。**I6 要求的前端確認仍要由 qa-reviewer 做**：我只搜了 `frontend/app`，沒有搜其他目錄。
- **g｜做到。** 清單見下面的「測試與 golden 差異清單」。golden 那一處停住。
- **h｜交 qa-reviewer（含 Codex）和 qa-e2e。** 不在我的範圍。

#### RC-1734 I1～I8 逐點對照
- **I1｜做到。** 兩個常數都用 `_after_bold` 從裁定檔的 RC-1730-A、RC-1730-B 標題重讀，見 `test_both_are_the_ruling_verbatim` 和 RULED 的參數化測試。
- **I2｜做到。** 共用的 `_assert_a` 會斷言 `executed + missed == len(settled) >= 1`。所有會渲染 (A) 的 API 測試都經過它，共 6 支，包括 N-185 那支。
- **I3｜做到。**
  - AST 斷言 `unsettled` 的賦值順序是 `[]` → `_with_batch_filled_reasons` → `_with_stale_exit_notes`，而且都在分支之前；兩處 `pending=` 都是 `len(unsettled)`。
  - 並行 claim 測試：在 `PlaybookStore` 上把 `claim_directive` stub 成回傳 False、`batch_blocking_claim` 回傳 None，結果走 (B)、pending=0、warnings 只有 (B) 一句。
  - 混合案例：並行 claim 加上兩檔缺開盤價，走 (B)、pending=2，`unsettled` 正是 2454 和 3008。
- **I4｜做到。** ISO 日期的 regex 只對摘要句那一個元素斷言，(A)、(B) 都做。
- **I5｜做到。** `test_n185_a_later_exit_in_the_block_is_outside_the_count`：
  - 情境：WED 的 R1 買單在範圍內，被判定；同一天 WED 提交出清，產生批次 2、預定執行日 THU 的賣單。
  - pinned=WED 走 `GET /today`，用 `today=` 注入，沒有 patch 時鐘。
  - 斷言區塊和 `pending_exit_directives` 有那一列 THU；斷言 (A) 出現、逐字含「預定執行日在範圍之外的指令不計入」、pending=0。
- **I6｜做到。** grep 清單和處置見下一節。另外加了守衛測試 `test_nothing_else_in_app_reads_the_two_templates_or_the_sentences`：`app/` 下除了 wording.py 之外，沒有任何檔案含「T+1 結算：」或「本次結算沒有判定任何指令」。
- **I7｜做到。** 兩個常數都斷言不含 `B_FORBIDDEN`、「今日」「即時」「最新」「已更新」「已處理」「已完成」，也不含 `依\s*{`。另外斷言 (B) 完全不含「依」。
- **I8｜不在我的範圍。** 畫面交 qa-e2e。

#### I6 grep 清單與處置

我在 `app/` 和 `tests/` 搜了「本次結算沒有判定任何指令」、`SETTLEMENT_NOTHING_PENDING`、`SETTLEMENT_SUMMARY`、`startswith`，以及結算句前綴。

**「本次結算沒有判定任何指令」的命中，都不用改：**
- `app/playbook/wording.py`（NOTHING_PENDING 的定義）。
- `tests/golden/seam/approved/n171a.json:37,52,67`：登記檔的 `after` 值。
- `tests/test_playbook_wording.py:960,965`：對常數本身做全等比較，再檢查 `startswith`。這是對常數自身的檢查，不是用來辨識，所以不改。

**其他用前綴或子字串辨識結算句的地方，逐一處置：**
- `test_playbook_settle_on_request.py:111`：`SETTLEMENT_NOTHING_PENDING`、`SETTLEMENT_SUMMARY[:6]` 都是對 list 做成員判斷，本身就是全等比較，不改。
- `test_playbook_settle_on_request.py:214`：已經是全等比較，不改。
- `test_playbook_settle_on_request.py:113`：原本是 `startswith("T+1 結算：依")`，新字面下會變成永遠成立的空斷言。**改成**分別對 (A)、(B) 佔位符前的固定前綴做否定斷言。
- `test_playbook_settlement_stale_exit.py:186`：原本是 `startswith("T+1 結算：")`，NOTHING_PENDING、(A)、(B) 都會通過。**改成**和 (A) 全等比較。
- `test_playbook_entry_before_exit.py:816`、`:1690`：原本是 `startswith("T+1 結算：依")`，新字面下會拋 StopIteration。**改成**和 (A) 的完整渲染全等比較，計數分別是 2/0/0 和 3/0/0，是我實際跑出來確認的。
- `test_playbook_rc1672_settlement_label.py:457`：原本是 `startswith("T+1 結算：依 ")`，這個情境實際上判定 0 筆。**改成**斷言 `settled == []`，並和 (B) 全等比較。

**結論：** `app/` 裡沒有任何程式用前綴或子字串辨識 NOTHING_PENDING。tests 裡會把 (B) 和 NOTHING_PENDING 混在一起的前綴寫法都已經改掉。

#### 測試與 golden 差異清單
- **`test_playbook_wording.py:427-432`**：測試名稱從 `test_the_settlement_summary_names_the_day_it_judged_on` 改成 `test_the_settlement_summary_states_the_rule_and_no_date`。原本斷言含「依 2026-08-12 開盤價判定」，現在逐段斷言 (A) 的字面，加上不含 ISO 日期、句尾是券商句。
- **`test_playbook_settlement_stale_exit.py:154-156`**：拿掉 `settled_on=FRIDAY.isoformat()`。注意 `.format()` 會默默忽略多餘的參數，不拿掉也會綠，但留著會造成誤解。`:186` 改成全等比較，同上。
- **`test_playbook_settlement_g1.py:102-104`**：這次執行判定 0 筆（G1 拒絕），原本期望 (A)「成交 0、未成交 0、未結算 1」，改成斷言 `late.settled == []`，並和 (B) pending=1 全等比較。這正是 RC-1721 要消除的「成交 0 筆」寫法。
- **`test_playbook_n190_settlement_note.py:64-66`**：自建 fixture 的 `settled=[]`，摘要從 (A) 0/0/n 改成 (B) pending=n。
- **另外 4 處不在原清單上，但新字面一定要連動：**
  - `test_playbook_entry_before_exit.py:816`、`:1690`
  - `test_playbook_rc1672_settlement_label.py:457`
  - `test_playbook_settle_on_request.py:113`
- **golden：沒有改，停住。** 我用 scratch probe 比對實際回應和「golden 套上既有登記」的結果，差異**恰好 1 個葉節點**：
  - `scenario`：`after_exit`；`body`：`today_next_day`；`path`：`["settlement","warnings",0]`；`op`：`replace`
  - `before`：「T+1 結算：依 2026-08-12 開盤價判定，成交 3 筆、未成交（MISSED）0 筆、未結算 0 筆；實際成交結果以你的券商回報為準。」
  - `after`：「T+1 結算：各筆指令依其預定執行日的開盤價判定，成交 3 筆、未成交（MISSED）0 筆；本次結算範圍內另有未結算 0 筆，預定執行日在範圍之外的指令不計入；實際成交結果以你的券商回報為準。」
  - 登記檔的擁有者名稱、`id`、`approval` 都要等 tech-architect 決定。
  - `n168.json` 的 `N168-D5` 是在同一個 list 的 `[1]` 做 insert，這就是撞到 E-6 第 4 點的地方。

#### 變異表（每項還原後都用 `cmp` 和 scratchpad 的原檔比對過，結果一致）

| 變異 | 抓到的測試 | 還原 |
|---|---|---|
| (A) 改一個字：「各筆指令」→「各筆命令」 | 3 failed：`test_both_are_the_ruling_verbatim`、`test_every_n190_sentence_is_the_ruling_verbatim[SETTLEMENT_SUMMARY]`、`test_the_settlement_summary_states_the_rule_and_no_date` | cmp ok |
| 分支條件改成 `result.executed + result.missed` | 1 failed：`test_the_branch_is_on_settled_and_pending_is_the_post_pass_unsettled` | cmp ok |
| `{pending}` 改用 `len(pending)`，兩處都改 | 13 failed：AST 檢查、9 支 API 測試（含 I3 並行 claim、I5 N-185），以及 stale_exit 2 支、entry_before_exit 2 支 | cmp ok |

- 分支條件那項只有 AST 抓得到，這是預期的：`executed + missed == len(settled)` 是不變式，所以兩種寫法的行為等價。

#### 已知限制
- `SETTLEMENT_NOTHING_PENDING` 的 docstring 寫「The only warning of a settlement that judged nothing」；`SETTLEMENT_UNAUTHORED_NOTE` 的 docstring 寫「never with NOTHING_PENDING or SUMMARY」，沒有提到 (B)。這兩段受 RC-1723 a 的 diff 為 0 約束，我沒有動，敘述已經不夠精確。要不要另外處理，請裁示。
- PR-F 如果也新增 `RULING_1211D` 或同名常數，合併時會衝突。我用的是 `RULING_1211D`，請 coordinator 告知 PR-F 改用別的名稱。

## 驗證

環境：`UV_PROJECT_ENVIRONMENT=.../scratchpad/venv-pre`、`COVERAGE_FILE=.../scratchpad/pre-e.coverage`、`MYPY_CACHE_DIR` 放 scratchpad、`PYTHONDONTWRITEBYTECODE=1`、`-p no:cacheprovider`。

- `uv sync --frozen`：成功。
- `ruff check .`：All checks passed。
- `ruff format --check .`：556 files already formatted。
- `mypy app tests`：Success: no issues found in 544 source files。
- `pytest --cov=app --cov-fail-under=90`：**1 failed, 12355 passed, 2 xfailed**，耗時 29:04。
  - 失敗的只有 SEAM-T2，原因就是上面那個 golden 葉節點。
  - Total coverage 97.82%，達到 90% 門檻。
  - log：`/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/pre-e-full.log`
- 相關的 9 個測試檔單獨跑：363 passed，含新檔的 22 個。
- `python scripts/validate_agents.py`：OK（15 個 agents 全數通過）。
- golden 差異 probe：`/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/pre-golden/test_pre_golden_probe.py`。只放在 scratch，沒有進 repo。
  - 揭露：它不在 `tests/` 底下，所以沒有套用 conftest 的護欄；不過情境只用 tmp_path 和 fake。
- 遵守事項：
  - 測試只用 tmp_path 和假資料；沒有碰 `*.db`，沒有讀 `.env*`，沒有遞迴搜尋 `apps/`，只搜了 `backend/app`、`backend/tests`、`frontend/app`。
  - 沒有 push、force、rebase、amend。
  - staged diff 的祕密關鍵字掃描：無命中。
- 行程：
  - 我第一次啟動的全套測試，收集的是改測試之前的版本，已經過時，而且會和變異測試互相干擾，所以我用 kill 結束了它。這是我自己的行程（pid 25247 及其父行程）。
  - 其他背景的等待迴圈都已經自然結束。
  - PR-F worktree 並行跑的測試不是我啟動的，我沒有動。

## 下一步

1. **tech-architect**（依 E-7 第 3 點、E-6 第 4 點）：書面裁定上面那筆 golden 差異。需要決定三件事：
   - 擁有者檔名，例如 `approved/rc1716.json`；
   - `id` 和 `approval`；
   - 和 `N168-D5` 落在同一個 list 時，要怎麼處置。
2. **risk-compliance-officer**：對這筆改變面向使用者既有揭露的 golden 差異做書面確認，比照 2026-11-04 結算句 golden 差異確認的做法。
3. **dev-lead（我）**：拿到上面兩份書面之後，依裁定建登記檔，再把常數、呼叫點、測試和登記放在同一個 commit，重跑全套確認綠燈後 commit。commit 訊息預計是 `fix: 結算摘要句改為規則層級說法並新增判定0筆變體（RC-1716、N-185）`。
4. **qa-reviewer（含 Codex）**：審 staged diff。其中 I6 的前端確認要在 `frontend/` 全範圍再查一次。
5. **qa-e2e**：依 RC-1723 h 和 I8 擷取兩張畫面：延後結算，以及 (B) 和區塊同頁，交風控書面複核。
6. **coordinator**：告知 PR-F 不要使用 `RULING_1211D` 這個名稱；請 CEO 裁示是否另外處理已知限制裡那兩段 docstring。
