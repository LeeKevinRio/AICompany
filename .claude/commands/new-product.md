---
description: 開新產品線 — 先確認 main 已包含所有員工最新能力，再從 origin/main 長出 product/<名稱> 分支。
---

# /new-product — 從最新員工線開新產品

用法：`/new-product <名稱>`（名稱用小寫 kebab-case，例如 `my-product`）。產品名稱：$ARGUMENTS

目的：保證每個新產品一出生就帶著**最新**的員工能力。main 是員工能力的唯一出口，
所以開分支前要先確認沒有員工能力卡在別的分支上。

## 執行步驟

1. 確認 work tree 乾淨（`git status --short` 無輸出），有未提交變更先處理，不要硬切分支。

2. 更新遠端狀態，並切到最新的 origin/main（之後的檢查一律用 main 上的腳本版本，不用目前分支的舊副本）：

   ```bash
   git fetch origin --prune
   git switch --detach origin/main
   ```

3. 檢查 main 是否為最新員工線：

   ```bash
   python3 scripts/check_main_freshness.py
   ```

   - `[OK]`：繼續下一步。
   - `[PENDING]`：**先停下來回報 CEO**，列出每支分支與檔案。處理方式二選一，由 CEO 決定：
     - 走審查（qa-reviewer，必要時 tech-architect）後合回 main，再重跑本步驟；
     - CEO 明確決定廢棄或延後，並在回報中記錄。
     不得在 `[PENDING]` 未處理、也未取得 CEO 明確同意的情況下開新產品分支。
   - `[INFO]`：產品線自訂覆寫（例如自己放寬權限），不擋開分支，照實回報即可。
   - `[ERROR]`（exit 2）：有分支無法檢查，視同未通過，回報 CEO 並排除原因後重跑。

4. 確認 main 上的員工定義檔全綠：

   ```bash
   python3 scripts/validate_agents.py
   ```

5. 從 origin/main 開產品分支並推上遠端：

   ```bash
   git switch -c product/<名稱> origin/main
   git push -u origin product/<名稱>
   ```

## 紅線

- 產品分支只能從 **origin/main** 長出，不得從其他產品分支或過期的本地 main 分出。
- 產品分支永遠不 merge 回 main。
- 開發途中要改員工能力：從 origin/main 開 `chore/agent-*`，審查通過後合回 main，再用 `/sync-main` 吸收回產品線。
