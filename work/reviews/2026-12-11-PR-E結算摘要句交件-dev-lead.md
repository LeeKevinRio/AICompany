# PR-E 結算摘要句交件

- 審查者：dev-lead
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

- **PR-E 已經 commit：`d18015c2`**（`fix: 結算摘要句改為規則層級說法並新增判定0筆變體（RC-1716、N-185）`）。
  - 照 TA 修訂一 C-1，所有改動收成一個原子 commit，恰好 12 個檔，+633／−36。
  - 這個 commit 上全套測試 **12357 passed、0 failed、2 xfailed**，coverage 97.82%。
  - 沒有 push、rebase、amend。
- golden 登記用的是修訂一 B′ 節的 JSON，逐字照抄；`source`、`approval` 的路徑都沒有自己替換。三個依據檔都確認存在於主 checkout 的 `work/reviews/`。
- docstring 依 RC-1784 處理：`SETTLEMENT_NOTHING_PENDING`（必修）和 `SETTLEMENT_UNAUTHORED_NOTE`（選修）兩段都改了，只動 `#:` 行，常數值逐 byte 不變。
- **有一項和 TA 的文字預期不一致，請 qa-reviewer 判定：C-2「以 `-` 開頭的內容行恰好 1 行」實測是 0 行。**
  - 檔案內容確實是照規定做的：D5 結尾的 `  }` 改成 `  },`，末尾追加 RC1716-D1。
  - 但 git 的 myers、minimal、patience、histogram 四種演算法，都把它顯示成在原本 `  }` 之前純插入 15 行（`@@ -92,0 +93,15 @@`）。
  - 另外用 JSON 層級核對過：`owner`、`added_keys`、`filled`、N168-D1～D5 都和原檔相等。

## 各部門回報

### dev-lead

#### commit 與 `git show --stat HEAD`
```
d18015c2 fix: 結算摘要句改為規則層級說法並新增判定0筆變體（RC-1716、N-185）
 apps/stock-desk/backend/app/playbook/service.py    |  15 +-
 apps/stock-desk/backend/app/playbook/wording.py    |  42 +-
 .../backend/tests/golden/seam/approved/n168.json   |  15 +
 .../tests/test_playbook_entry_before_exit.py       |   4 +-
 .../tests/test_playbook_n190_settlement_note.py    |   5 +-
 .../backend/tests/test_playbook_n190_wording.py    |  18 +
 .../tests/test_playbook_rc1672_settlement_label.py |   5 +-
 .../test_playbook_rc1716_settlement_summary.py     | 534 +++++++++++++++++++++
 .../tests/test_playbook_settle_on_request.py       |   4 +-
 .../backend/tests/test_playbook_settlement_g1.py   |   6 +-
 .../tests/test_playbook_settlement_stale_exit.py   |   8 +-
 .../backend/tests/test_playbook_wording.py         |  13 +-
 12 files changed, 633 insertions(+), 36 deletions(-)
```

commit 正文寫明了以下幾點，結尾有指定的 trailer：
- RC1716-D1 依釐清八 E-34 登記在保管者檔；
- SEAM-T2 在登記前為紅、差異只在 RC1716-D1、登記後轉綠；
- 兩段 docstring 只是更正敘述，常數值 diff 為 0（RC-1784）。

#### 這一輪新增的改動（前一輪的內容不變）
- **`approved/n168.json`**：在 N168-D5 之後追加 RC1716-D1。
  - 做法是用程式從 TA 檔取出第 2 個 ```json 區塊（B′）原樣寫入，D5 結尾改成 `},`。
  - 寫入後用 JSON 解析確認 deltas 的順序是 D1～D5，再接 RC1716-D1；前 5 筆和原檔相等。
- **`wording.py` docstring**：
  - **NOTHING_PENDING**：改成只在 `pending_directives(on_or_before=as_of)` 為空時才渲染，也就是範圍內沒有任何列。範圍內有列、但一筆都沒判定時，改用 `SETTLEMENT_SUMMARY_NONE_JUDGED`，兩者用全等比較區分，不用前綴（RC-1734 I6、RC-1784）。「Static, one element of ``settlement.warnings``」和定稿出處、golden D1～D3 出處這幾行原樣保留。
  - **UNAUTHORED_NOTE**：never-with 清單補上 `SETTLEMENT_SUMMARY_NONE_JUDGED`，並註明 RC-1785（它在進入 `_settle_pending` 之前就 return 了）。回審觸發句原樣保留。
- **C-12**：在 `test_playbook_rc1716_settlement_summary.py` 新增 `test_the_registered_settlement_list_is_exactly_the_summary_then_w_b3`。
  - 用 `load_registrations()` 和 `expected_bodies(golden, registrations)`，以 `==` 斷言 `after_exit.today_next_day.settlement.warnings == [SETTLEMENT_SUMMARY.format(executed=3, missed=0, pending=0), <N168-D5 after>]`。
  - 同一支測試也斷言 D5 的 `source`、`approval` 等於寫死的現值（取自 `n168.json:82-83`）。
  - `seam_helpers.py` 和 `test_playbook_today_seam.py` 都沒有改。

#### 點名測試（C-13、RC-1781），都在 commit 狀態的全套測試中執行，`-rA` 輸出
| 測試 | 結果 |
|---|---|
| `test_playbook_today_seam.py::test_t2_without_the_new_keys_every_body_is_the_pre_seam_one`（SEAM-T2） | PASSED |
| `test_playbook_rc1716_settlement_summary.py::test_both_are_the_ruling_verbatim` | PASSED |
| `test_playbook_n190_wording.py::test_every_n190_sentence_is_the_ruling_verbatim[SETTLEMENT_SUMMARY]` | PASSED |
| `test_playbook_n190_wording.py::test_every_n190_sentence_is_the_ruling_verbatim[SETTLEMENT_SUMMARY_NONE_JUDGED]` | PASSED |
| C-12 `test_the_registered_settlement_list_is_exactly_the_summary_then_w_b3` | PASSED |

#### C-7 變異表

每項都在 commit 之前做。做完後把 `n168.json` 從 scratchpad 的最終版複製回來，用 `cmp` 比對一致，並確認 `approved/` 下只剩 `.gitkeep`、`n168.json`、`n171a.json`。

| 變異 | 結果 | 還原 |
|---|---|---|
| (i) 拿掉 RC1716-D1 | T2 紅、C-12 紅（2 failed）。只差 `[0]` 一個葉節點，這點在前一輪登記前的 probe 已經確認過，就是同一個狀態 | cmp ok |
| (ii) RC1716-D1 移到新檔 `rc1716.json`（owner rc1716） | T2 紅，訊息是 `RegistryError: rc1716.json:RC1716-D1: shares (...)` | cmp ok，rc1716.json 已刪除 |
| (iii) `after` 改一個字（指令→命令） | T2 紅、C-12 紅 | cmp ok |
| (iv) RC1716-D1 移到 N168-D5 之前 | T2 和 C-12 都綠（55 passed） | cmp ok |

前一輪已經做過的程式變異（改 (A) 一個字、分支條件改成 executed+missed、`len(pending)`）結果不變，見前一份交件。

#### C-1～C-14 逐條核對
- **C-1｜符合。** 一個 commit，`git show --stat` 恰好 12 個檔，內容是原本 11 個檔加上 `n168.json`。docstring 在 `wording.py` 裡，沒有增加檔數。
- **C-2｜內容符合，行數形狀和預期不同。**
  - `git diff -U0 HEAD~1 HEAD` 的結果是 `-` 0 行、`+` 15 行，原因見「本次結論」。
  - 新增的內容就是 `  },`，加上 B′ 的片段。
  - `owner`、`added_keys`、`filled`、D1～D5 在 JSON 層級逐值相等。
  - 請 qa-reviewer 判斷 E-36 這條是不是改成用 JSON 層級核對。
- **C-3｜符合。** `approved/` 下只有 `.gitkeep`、`n168.json`、`n171a.json`，`n171a.json` 的 diff 為 0。
- **C-4｜符合。** `pre_seam_responses.json`、`seam_helpers.py`、`test_playbook_today_seam.py`、`frontend/`，以及 `models.py`、`api/playbook.py`，diff 都是 0。
- **C-5｜符合。** `approved/` 下 grep `<<` 是 0 筆；`RC1716-D1` 只在 `n168.json` 出現 1 筆。
- **C-6｜交 qa 手算。** 不過 C-12 已經在程式裡用 `SETTLEMENT_SUMMARY.format(3,0,0)` 和登記套用後的值做 `==` 比對，而且是綠燈。
- **C-7｜符合。** 見上面的變異表。
- **C-8｜符合。**
  - pytest：0 failed，coverage 97.82%。
  - `ruff check`：All checks passed。
  - `ruff format --check`：556 files already formatted。
  - `mypy app tests`：Success，544 source files。
  - `uv sync --frozen`：OK。
- **C-9｜符合。** `service.py` 新增的 8 行裡沒有 `self._store.`，也沒有 `pending_directives(`。
- **C-10｜符合。** 三個路徑在 `/home/user/AICompany/work/reviews/` 都存在：TA 核准檔、風控確認檔、RC-1730 檔，JSON 字串和實際路徑一致。
  - 附註：這個 worktree 分支（從 `3dc67444` 開出）的 `work/reviews/` 裡還沒有 TA 核准檔和風控確認檔，它們只在主 checkout。`seam_helpers` 不檢查路徑是否存在。
- **C-11｜交 coordinator。** PR 說明和合併方式由 coordinator 處理。commit 正文已經寫了 RC1716-D1、T2 由紅轉綠、E-34，以及 RC-1784 指定的那句話。我沒有建 PR，也沒有 push。
- **C-12｜符合。** 見上文，綠燈。
- **C-13｜符合。** 見點名測試表。
- **C-14｜符合。**
  - 我用 AST 比對 HEAD 和 staged 的版本：`SETTLEMENT_NOTHING_PENDING`、`SETTLEMENT_UNAUTHORED_NOTE` 的值相等，只有 `#:` 註解不同；`SETTLEMENT_NO_OPEN_PRICE` 的值和註解都相等。
  - 整份檔案裡值有變的常數，只有 `SETTLEMENT_SUMMARY` 和 `SETTLEMENT_SUMMARY_NONE_JUDGED`。
  - 定稿出處、golden D1～D3 出處、回審觸發句都確認還在。
  - `diff -U0` 中位於 `@@ -974`、`@@ -986` 的兩個 hunk 只有 `#:` 行。`@@ -966,0 … SETTLEMENT_NO_OPEN_PRICE = (` 那個 hunk 的標頭只是 git 抓的上下文名稱，實際內容是 (A) 新增的 docstring，插在 NO_OPEN_PRICE 的右括號之後。
  - `service.py` 的 hunk 只在 `@@ -1686`、`@@ -1693`（`_settle_pending` 的摘要分支），`plan_emergency_exit` 是 0 hunk。

#### 已知限制
- C-2 的行數形狀，見上文。
- 釐清八要附加到 ADR 補充檔，以及 ADR-0035 檔頭的註記，屬於 tech-writer 的範圍，不在這個 commit 裡。

## 驗證
- 全套測試：`pytest -rA --cov=app --cov-fail-under=90` 在 commit 前的 staged 狀態執行，當時沒有未 stage 的改動。結果是 12357 passed、2 xfailed、0 failed，耗時 29:22，exit=0。
  - log：`/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/pre-e2-full.log`
  - COVERAGE_FILE：`/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/pre-e2.coverage`
- `python scripts/validate_agents.py`：OK（15 個 agents 全數通過）。
- staged diff 的祕密關鍵字掃描：無命中。commit 之後 `git status` 是乾淨的。
- 變異和比對用的備份檔都放在 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/pre-mut/`。
- 遵守事項：venv 和 mypy cache 都在 scratchpad；只用 tmp_path 和假資料；沒有碰 `*.db`，沒有讀 `.env*`，沒有遞迴搜尋 `apps/`。
- 這一輪啟動的背景行程（全套測試和等待迴圈）都已經自然結束，沒有結束任何不是我啟動的行程。

## 下一步
1. **qa-reviewer（含 Codex）**：審 `d18015c2`，範圍包括：
   - QB-12 加 E-36；
   - C-1～C-14，C-2 的行數形狀請裁定；
   - RC-1784 第 1～3 點、RC-1786 的 hunk 範圍；
   - I6 的前端全範圍確認。
2. **qa-e2e**：依 RC-1723 h 和 I8 擷取兩張畫面（延後結算，以及 (B) 和區塊同頁），交風控書面複核。
3. **coordinator**：
   - 依 C-11 開 PR，以 merge commit 合併，不 rebase；
   - 把釐清八（E-35 用修訂一的版本）交給 tech-writer；
   - 提醒 PR-F：如果它也要在 `n168.json` 末尾追加，或使用 `RULING_1211D` 這個名稱，合併時會衝突。
