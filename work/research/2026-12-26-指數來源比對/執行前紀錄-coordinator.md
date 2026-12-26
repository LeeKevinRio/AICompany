# 指數來源比對：執行前紀錄（coordinator，2026-12-26）

依風控 RC-2356(b)、RC-2358、RC-2369 第 6 條件與 qa 新增行核對的建議落檔。**寫下本紀錄時尚未取數、核可卡片尚未提出，沒有人看過任何 Yahoo 資料。**

## 1. 事先判讀標準（含兩次取數前補充）
- 檔案：`work/research/2026-12-26-指數來源比對判讀標準-quant.md`
- commit：`6de69b82592ac0798c9b217c502f9859d1233146`
- sha256：`cfc8e0d48e77918e817b65489b2ac2a697b27fd3aab48f2fd1d5c69b34e1ddf7`（先前的 `de9c39a5…` 作廢）
- push 時間（本機遠端參照更新時間，UTC）：原文 `cbc8b503` 2026-12-26T11:54:34Z；取數前補充 `29688893` 2026-12-26T12:06:56Z；取數前補充二 `6de69b82` 2026-12-26T12:13:20Z。
- 審查：qa 核對補充 PASS（`work/reviews/2026-12-26-指數來源比對取數前補充核對-qa.md`）；補充二新增行核對 PASS（`work/reviews/2026-12-26-指數來源比對取數前補充二核對-qa.md`）；風控 RC-2350～2361、RC-2362～2370。
- coordinator 機械核對：補充二第 331～415 行與風控定稿第 107～191 行 `cmp` 相同；前 329 行 sha256 與補充一全檔相同。

## 2. 比對程式
- commit：`a697fdbf769983cd231f560a9295e62969519a86`（分支 `feat/return-range-ledger`）；push 時間 2026-12-26T12:00:15Z。
- `scripts/compare_index_source.py` sha256：`941b2f347c56977be84ba039d610f23e2a04ac72371c520db4bfc4ae7c4317f3`
- qa 審查 PASS：`work/reviews/2026-12-26-指數來源比對程式審查-qa.md`

## 3. 執行環境（RC-2358 卡片前清單）
- 獨立 detached worktree：`/tmp/claude-0/s/335715294643/scratchpad/cmp-run`，HEAD = `a697fdbf`，`git status` 乾淨（建立後與測試後各確認一次）。
- **全新虛擬環境** `/tmp/claude-0/s/335715294643/scratchpad/venv-cmp`（不是 `venv-dev3`）；相依套件已用 `uv sync --frozen` 裝好，正式執行加 `--no-sync`。editable 路徑指向 `/tmp/claude-0/s/335715294643/scratchpad/cmp-run/apps/stock-desk/backend`。
- 匯入位置確認：`app.__file__`、`app.return_range.job.__file__`、`app.return_range.methods.__file__` 都在 `/tmp/claude-0/s/335715294643/scratchpad/cmp-run/apps/stock-desk/backend/app/` 之下。
- 新環境跑過 `tests/test_compare_index_source.py`：30 passed。
- 該 worktree 內沒有任何 `.env*` 檔；`UV_ENV_FILE` 未設定。
- 連線設定：目前環境為個人環境、可編輯；工具可只加單一主機（`add_allowed_hosts`），也可移除（`remove_allowed_hosts`），兩者都需 CEO 在核可卡片上同意。主機移除後若要再執行，須重新提出核可卡片。

## 4. 預定執行指令（全文；不加 `--official`、`--commit`；`--attempts` 用預設 1）
```bash
cd /tmp/claude-0/s/335715294643/scratchpad/cmp-run/apps/stock-desk/backend
unset UV_ENV_FILE
PYTHONDONTWRITEBYTECODE=1 UV_PROJECT_ENVIRONMENT=/tmp/claude-0/s/335715294643/scratchpad/venv-cmp \
uv run --no-sync --no-env-file python scripts/compare_index_source.py \
  --out /home/user/AICompany/work/research/2026-12-26-指數來源比對/run1/summary.json
```
- 再執行（只限 `status=fetch_failed`，同一次開放最多 3 次、間隔至少 10 分鐘；`failure=http_status` 直接停）時只把 `run1` 換成 `run2`、`run3`。
- 「取數時間」以**指令開始執行的時間**為準（JSON 的 `fetched_at_utc` 是取數完成後才記）；執行時另記開始時間，並確認它晚於上列所有 push 時間。
- 執行後立即記下 `--out` 檔是否存在、exit code、開始與結束時間；摘要 JSON 原檔先 commit＋push 再交 quant（每次執行都列入，含失敗）。
- 判讀一律看 JSON：`status=compared` 就停（不論好壞）；`status=fetch_failed` 才算取數失敗；沒有產生新檔不算取數。
- 補二-3 的驗算腳本用 `ln`（與程式一致）。

## 5. 開放期間的紀律
- 只跑上列指令。不啟動後端、scheduler、端對端驗收；dev-lead 與 qa 暫停執行產品程式與 pytest；不用 `curl` 或瀏覽器試連 Yahoo；不關閉 TLS 驗證、不繞過代理。
- 提出卡片前確認：本工作階段沒有其他背景測試或 agent 在執行產品程式（D18 合併前全套、D24 修正全套都要先結束）。
- 結束後立即提出移除 `query1.finance.yahoo.com`，不等 quant 判讀；記錄開放與移除時間；確認移除後才恢復其他執行。
- 放行後不作其他用途（含 N-83）。
