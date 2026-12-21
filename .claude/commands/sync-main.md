---
description: 產品線同步員工線 — 從 origin/main 合併最新的 agents / skills / 章程到目前產品分支。
---

# /sync-main — 吸收員工線最新能力

在**產品分支**(`product/<名稱>`)上執行,把 main 的最新員工能力合併進來。

## 執行步驟

1. 先合併但**不要提交**，留下檢查的機會：

   ```bash
   git fetch origin && git merge --no-commit --no-ff origin/main
   ```

2. **列出這次合併刪掉的檔案**（main 清理歷史產品碼時，產品線沒改過的檔案會被直接刪除、**不會出現衝突**）：

   ```bash
   git diff --cached --name-only --diff-filter=D HEAD
   ```

   逐一判斷：
   - `.claude/`、`CLAUDE.md` 等員工線檔案被刪 → 照 main 的決定，讓它刪。
   - **本產品還在用的檔案**（產品碼、素材、產品文件、`.claude/launch.json` 啟動設定）被刪 → 還原：

     ```bash
     git checkout HEAD -- <路徑>
     ```

   - 不屬於本產品的檔案（別的產品留在 main 的舊東西）→ 讓它刪。

3. 解完衝突（見下節）並確認第 2 步清單都處理過，才 `git commit` 完成 merge。

## 衝突處理原則

- **`.claude/` 與 `CLAUDE.md` 的衝突:一律以 main 的版本為準**(員工線以 main 為唯一真相來源):

  ```bash
  git checkout --theirs .claude/ CLAUDE.md
  git add .claude/ CLAUDE.md
  ```

  若 main 刪除了某檔、產品線卻改過它（modify/delete 衝突），`--theirs` 會報
  「does not have their version」：照 main 的決定改用 `git rm <檔案>`。

- **例外：`.claude/launch.json` 是各產品自己的啟動設定**，main 不放這個檔。
  衝突或被刪時一律保留產品線版本（`git checkout HEAD -- .claude/launch.json`，再 `git add`）。
- 其他檔案(README、docs、產品碼)逐檔判斷:產品線自己的內容保留,員工線治理文件以 main 為準。
  產品碼的 modify/delete 衝突（main 刪了、產品線改過）→ 保留產品線版本：`git add <路徑>`，**不要** `git rm`。
- 解完衝突後 `git commit` 完成 merge,不要 `--abort` 後放著不同步。

## 為什麼用 merge 不用 rebase

這是**長命且已推送**的分支,rebase 會改寫歷史並強迫 force push(公司 git 守則禁止)。
merge 保留兩線的真實歷史,衝突也只需解一次。

## 紅線

- 絕不把產品分支 merge 回 main。
- 絕不在產品分支直接改 `.claude/` 或 `CLAUDE.md`;要改員工能力,從 origin/main 開 `chore/agent-*` 分支,併回 main 後再回來跑 `/sync-main`。
