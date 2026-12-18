---
description: 跨廠商 code review — 呼叫 OpenAI Codex CLI 對 staged diff 或分支區間做 headless review，輸出結構化結果。
---

# /review — 跨廠商第二意見審查

這個 command 換一家模型（OpenAI Codex）來審查 staged diff，目的是抓出 Claude 自己看不到的盲點。
主要由 **qa-reviewer** 在審查流程中呼叫。

## 前置條件
- 已安裝 Codex CLI（`codex`），可執行。
- 已設定認證：`OPENAI_API_KEY`（在 `.env` 或環境變數），或已用 ChatGPT 帳號登入 Codex。
- 審查範圍已確定：staged diff（已 `git add`），或分支區間 `<base>...<head>`。

若上述任一前置條件不成立（CLI 未安裝、認證缺失、或執行時逾時 / 額度不足），
**不要**卡住審查流程：依 [`docs/codex-setup.md`](../../docs/codex-setup.md#降級策略cli-或金鑰不可用時)
的降級策略，在 qa-reviewer 報告的「第二意見（Codex）」段落註明不可用原因，
改採強化人工複查後繼續給出 Verdict。

## 執行步驟

1. 先確認審查範圍不是空的：

   ```bash
   git --no-pager diff --staged --stat          # 審 staged diff；為空就提示先 git add
   git --no-pager diff --stat <base>...<head>   # 審分支或 PR 區間
   ```

   審分支區間時，把下一步 prompt 裡的「目前 staged 的 git diff（請自行執行 git --no-pager diff --staged 取得內容）」
   換成「`<base>...<head>` 的 git diff（請自行執行 git --no-pager diff <base>...<head> 取得內容）」，其餘不變。

2. 呼叫 Codex 做 read-only headless review：

   ```bash
   codex exec --sandbox read-only "你是資深 code reviewer。請審查目前 staged 的 git diff（請自行執行 git --no-pager diff --staged 取得內容）。用繁體中文（台灣用語）輸出，技術名詞保留英文，格式如下：

   ## Summary
   （整體評估）

   ## 各檔問題
   逐檔列出：bug、edge case、安全、效能、可維護性，每項標 severity（critical/high/medium/low）與修正建議。

   ## Verdict
   PASS 或 NEEDS_CHANGES。
   若有任何 critical 或 high 問題，請在最後一行明確輸出：BLOCKING_ISSUES=true；否則輸出 BLOCKING_ISSUES=false。"
   ```

3. 把 Codex 的輸出整理進 qa-reviewer 的審查報告「第二意見（Codex）」段落。
4. 只要結果含 `BLOCKING_ISSUES=true`，即退回 dev-lead 修正。

## 備註
- `--sandbox read-only` 確保 Codex 只讀不改，符合審查只讀原則。
- 若改用 ChatGPT 登入而非 API key，請先依 Codex CLI 文件完成 `codex login`。
- 指令語法已對 **codex-cli 0.142.3** 驗證：`codex exec` 子指令存在，`-s, --sandbox read-only` 為合法值。
- **只准用步驟 2 的形狀**（`codex exec --sandbox read-only "<prompt>"`）。Codex 內建的 `codex exec review`
  子指令不帶 `--sandbox read-only`，實際沙箱取決於本機 `~/.codex/config.toml`，不在 repo 控制內；
  一旦被設成可寫，唯讀審查者就等於持有一個能改工作區的 agent，違反章程 §4，因此不列為替代方案。
- prompt 裡避免 ASCII 的 `( ) $ ! { }` 與反引號（範例 prompt 用全形標點），以免被 shell 展開或被權限守衛擋下。
