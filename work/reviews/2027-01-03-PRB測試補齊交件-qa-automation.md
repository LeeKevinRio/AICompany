# PR-B 測試補齊交件（2027-01-03 D02）

- 審查者／交件者：qa-automation
- 日期：2027-01-03
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 結論
- 分支 HEAD `fb7f9faf`（測試在 `d52ee5d2`，之後只加證據檔）。TB-1～TB-17 的自動化部分已補齊，TB-11 的實機部分仍待 qa-e2e。
- 後端全套 13863 passed、2 xfailed，覆蓋率 97.85%（門檻 90%）；ruff、format、mypy 通過。前端 typecheck 通過，`app/playbook` 318 passed。
- 沒有改產品碼，沒發現產品碼缺陷。seam 既有值的差異恰好四處。

## 測試摘要（TB 對照）
檔名省略前綴 `test_playbook_recent_settlements_`。「原有」是接手前已有。

| TB | 狀態 | 檔案：主要測試 |
|---|---|---|
| 1 | 原有 | `today`：`test_the_outcomes_stay_after_the_settling_response` |
| 2 | 原有只驗「一句讀取、在寫入之後」，已補 | `today`：`test_the_new_path_is_exactly_one_select_and_keeps_the_schema`（兩條路徑）。engine 零 diff 見證據檔 |
| 3 | 原有只逐欄驗買單，補賣單 | `read`：`test_a_sell_field_by_field_with_its_ordered_shares` |
| 4 | (d)(e)(h)(i) 原有；(a)(b)(c)(f)(g) 補齊 | `window`：`test_the_twentieth_trading_day_lists_...`、`test_a_long_holiday_...`、`test_each_kind_of_gap_keeps_the_start`、`test_a_line_judged_long_after_its_date_is_listed`；`today`：`test_a_failed_index_load_...`、`test_just_after_taipei_midnight_...` |
| 5 | 原有 | `block`：`test_grouping_order_and_bounds`、`test_the_notes_order`；`kind`、`read` |
| 6 | 原有 | `read`：`test_what_is_listed_and_what_is_not` |
| 7 | 有列、長假下限原有；沒有列、讀取失敗、整庫無寫入補上 | `today`：`test_an_unconfirmed_rule_set_says_so_without_rows_too` |
| 8 | 欄位行標籤原本只比片段，補整行相等 | `wording`：`test_each_label_in_the_whole_field_line` |
| 9 | 原有；補「壞值時其餘欄位相同」 | `today`：`test_a_bad_required_field_leaves_the_rest_of_the_page` |
| 10 | 原有；補 R1～R3 實際輸出掃描 | `wording`：`test_the_settlement_sentences_as_rendered_...`；前端 `RecentSettlementsBlock.test.ts` |
| 11 | 自動部分原有；**實機仍缺** | `SettlementPanel.test.ts` |
| 12 | 15 分支與順序原有；四種附加情形補到帳冊層 | `read`：`test_a_twin_buy_outside_the_period_still_counts`、`test_an_s2_is_one_line_...`、`test_an_s2_with_no_move_record_is_one_line` |
| 13 | 原本沒有真的跑三種情形，已補 | `read`：`test_a_batch_sell_reads_the_same_whatever_the_book_did` |
| 14 | 原有 | `kind`：`test_every_rule_id_is_accounted_for` |
| 15 | `/settle` 原本沒走 HTTP，已補 | `today`：`test_post_settle_carries_result_text` |
| 16 | 名稱等於標題原有；`unavailable` 情形補上 | `today`：`test_the_pointing_sentence_holds_when_...` |
| 17 | 原有；補 `settlement` 為 null 時的順序斷言 | `PlaybookPageStates.test.ts` |

**D74 第 1～3 點**
- 區分大小寫、只掃實際輸出、沒套用那兩份清單：原本已落實。
- 原掃描清單漏了結算回應的欄位名 `missed`（D74 第 1 點點名的那個）。已在 `recent_settlement_helpers.py` 加入 `missed`、`executed`、`result_text`、`settled_at`、`batch_status`。
- 另補一個守住大小寫與「恢復加碼」整句放行的測試。

## 覆蓋率（實測）
| 模組 | 覆蓋率 |
|---|---|
| `app/playbook/recent_settlements.py` | 100% |
| `app/api/playbook.py` | 100% |
| `app/playbook/models.py`、`service.py`、`store.py`、`wording.py` | 99% |
| 後端全專案 | 97.85%（門檻 90%） |

前端沒有量覆蓋率。

## commit 清單（未 push）
- `d52ee5d2` test: 補齊 ADR-0051 TB-1～TB-17 缺少的情境與 D74 掃描項
- `fb7f9faf` docs: PR-B 送風控的 seam 與揭露差異證據

## 改了哪些既有測試
基底就有的測試沒有改任何斷言。`PlaybookPageStates.test.ts` 只改本分支自己新增的那一案，原本的斷言保留，另加「區塊在現金水位提示之後」。

## 證據檔
`/home/user/AICompany/.claude/worktrees/prb-adr0051/work/reviews/2027-01-03-PRB-seam與揭露差異證據-qa.md`（第 13.3 節第 1～4 項，第 15.2 節四點兩檔都成立；`-` 行為 0）

## 給 coordinator / TA
- TB-13 的 ADR 原文寫「可能已減少」，風控定稿實際是「帳冊可能已依這筆減少股數」。測試以定稿為準，意思相同，沒有停下。
- 本機 `product/stock-desk` @ `ef61a88a` 不是本分支的祖先。它的 `tests/golden` 與 `seam_helpers.py` 和基底 `f2bb3427` 沒有差異。沒有 fetch，合併前要用最新版重比。

## 沒有驗證到
- 實機畫面（TB-11 展開、不截斷）。
- 前端全套與 `npm run build`（全套的 28 個既有失敗依指示未處理）。
- CI。
- 兩份風控裁定檔與產品線最新版是否逐位元相同（第 15.3 節交給 qa-reviewer）。
- 新增測試沒有做 mutation 驗證。

## 指令原始結尾
後端（`apps/stock-desk/backend/`）
```
ruff check .            -> All checks passed!
ruff format --check .   -> 606 files already formatted
mypy app tests scripts/replay_eval -> Success: no issues found in 589 source files
pytest -q tests/test_playbook*.py  -> 1886 passed, 1 warning in 106.48s (0:01:46)
pytest -q --cov=app --cov-fail-under=90
  Required test coverage of 90% reached. Total coverage: 97.85%
  13863 passed, 2 xfailed, 84 warnings in 2185.77s (0:36:25)
  exit 0
```
全套跑在 `fb7f9faf`。警告裡有 `store.py:777`、`782` 的 `ResourceWarning: unclosed database`，本案沒有追查。

前端（`apps/stock-desk/frontend/`，內容同 `d52ee5d2`）
```
npm run typecheck -> tsc --noEmit（無錯誤輸出）
npx vitest run app/playbook
  Test Files  16 passed (16)
       Tests  318 passed (318)
```
