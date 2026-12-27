# D55 交件：恆真斷言修正與 revert 演練

- 審查者／交件者：dev-lead
- 日期：2026-12-27
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# D55 交件：恆真斷言修正與 revert 演練

## 結論
- (a) 已修好並 commit。
- (b) revert 演練從合併、撤回到撤回後檢查全部通過，沒有觸發停下條件。「演練通過」的判定請 qa-reviewer 看 log 後落檔。
- (c) 結論是「**沒有調整**」，以推定的 `CEO_LAST` 為前提。
- 全程沒有 push，也沒有合併到遠端；沒有碰 CEO 的 DB，沒有讀 `.env*`。

## (a) 恆真斷言
- worktree：`/home/user/AICompany/.claude/worktrees/agent-ae070499455a2cd91`，分支 `feat/adr0049-stage1`。
- commit：`f2bb342777c159b30bcee7484e1fd38ddbfda01f`，接在 `cf834914` 之後。
- 改法：週五評估後重新讀帳冊的買單股數，再斷言 `1,000,000 − 總股數 × 102 ≥ 30% × 1,000,000`。其他斷言沒動，斷言成立。
- `git diff cf834914 HEAD --stat -- apps/stock-desk`：只有 `test_playbook_cash_floor_reserve.py`，+3／−2。
- 該檔 86 passed；排程台相關 2429 passed；ruff、format、mypy 全過。
- 對 `e78f35dc`，`frontend/` 只有 `LongSentences.test.ts` 這個測試檔。

## (b) revert 演練

| 名稱 | 完整 SHA |
|---|---|
| BASE | `053169e63e23447d0838b87b3d709af83bf8a1ce` |
| HEAD_PR | `f2bb342777c159b30bcee7484e1fd38ddbfda01f`（本機分支，未 push） |
| MERGE | `a1ed2a4ecc35a7266e91f64cfd829f66ff982693` |
| REVERT | `06e52f50aac2e74e782e864bcfbf359366c78844` |

log 都在 `/tmp/claude-0/s/335715294643/scratchpad/drill-adr0049/logs/`。

| 步驟 | 結果 | log |
|---|---|---|
| 1 起點 | PR-0 盤點工具已在 BASE | `01-start.txt` |
| 2 `git merge --no-ff` | exit 0，沒有衝突 | `02-merge.txt` |
| 3 `git revert -m 1 --no-edit` | exit 0，沒有衝突 | `03-revert.txt` |
| 4 對 BASE 比對 | `git diff --exit-code BASE HEAD -- apps/stock-desk .github` 沒有輸出，exit 0；整個 repo 也和 BASE 相同 | `04-compare.txt` |
| 4 文件還原 | 清單是空的：相對 BASE，PR 只動 `apps/`。所以不需要還原，也沒有另做 commit | 同上 |
| 5 資料相容 | 兩個情境的檢查全部 PASS | `05-*` |
| 6 撤回後檢查 | 全部 exit 0 | `06-*` |
| 7 收尾 | 拋棄式 worktree 與分支都保留，等 qa 看完 | — |

### 步驟 5：資料相容
用 MERGE 的程式寫入，再用撤回後的程式開同一個拋棄式 DB。資料含已結算買單、待成交買單、無批次號買單、缺限價帶買單。

| 項目 | 正常情境 | 現金為負情境 |
|---|---|---|
| 撤回前現金 | 266,800 | −5,000 |
| 舊版結算 4 筆後現金 | 132,600 | −139,200 |
| 下一個排程日（8/18）評估 | 1101 第 3 批 126 股 | 沒有指令 |

- `/today` 與 `/rule-set` 在兩天都回 200。
- schema 前後相同；原有 6 列都還在，不受結算影響的欄位逐列相同。
- 畫面資料是舊的 B-1、B-2 最後一段與 IRON1，沒有新句。
- 無批次號買單判定成交後沒有扣現金，和 RC-2448 的說法一致。

### 步驟 6：撤回後的 HEAD

| 檢查 | 結果 |
|---|---|
| ruff check、ruff format、mypy（573 檔） | 通過 |
| 後端全套 | **13537 passed、2 xfailed、0 failed，覆蓋率 97.85%** |
| frontend `npm ci`、typecheck、build | 通過 |
| frontend test | 149 檔、4398 passed |
| `docker compose config`、Shared database guard | 通過（環境有 docker） |

### MERGE 上的後端檢查（log：`07-*`）
- ruff check、ruff format、mypy（579 檔）全過。
- 後端全套：**13665 passed、2 xfailed、0 failed，覆蓋率 97.83%**。

撤回後比 MERGE 少 128 個測試，是 PR-1 新增的測試一起撤回。

## (c) 資料格式確認：沒有調整
- `CEO_LAST` 是 `813e9975812dedb6e7c64ad8cfc1859db7ade913`（PR-0 合併 commit）。這是**推定的最舊版本**，不是 CEO 回報的。
- `git diff 813e9975 06e52f50 -- apps/stock-desk/backend/app` 是空的，整個 `apps/stock-desk` 也沒有差異。所以 schema、遷移、JSON 欄位、狀態值都不可能有調整。
- 依據：`08-ceo-last.txt`、`08-ceo-last-app.diff`（0 行）。
- 發通知乙之前，要用當時實際的 SHA 再查一次。

## 要注意的事
- **Python 版本不同**：本機用 3.13，CI 用 3.12，所以這些數字不能取代 CI。
- MERGE 上只跑了後端，沒有跑前端檢查；撤回後的 HEAD 兩邊都跑了。
- 沒有另外在 BASE 跑全套。撤回後的整個 repo 內容和 BASE 相同，所以視為同一結果。
- 兩份後端全套是同時跑的，耗時比單獨跑略長。
- PR HEAD 或產品線的 `apps/stock-desk/` 之後有變動，就要重做演練。交件前又 fetch 一次，產品線仍是同一個 BASE。

## 保留給 qa 的位置
都在 `/tmp/claude-0/s/335715294643/scratchpad/drill-adr0049/` 下：
- `wt`：分支 `drill/adr0049-revert`，停在 REVERT
- `wt-merge`：停在 MERGE
- `tools`：步驟 5 與後端檢查用的腳本
- `data`：拋棄式 DB，含撤回前的複本

暫存區在環境回滾後會消失，請 qa 儘早看。
