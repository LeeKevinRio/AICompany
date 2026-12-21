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
   git diff --cached --no-renames --name-only --diff-filter=D HEAD
   ```

   逐一判斷：
   - `.claude/`、`CLAUDE.md` 等員工線檔案被刪 → 照 main 的決定，讓它刪。
   - **本產品還在用的檔案**（產品碼、素材、產品文件、`.claude/launch.json` 啟動設定）被刪 → 還原：

     ```bash
     git checkout HEAD -- <路徑>
     ```

   - 不屬於本產品的檔案（別的產品留在 main 的舊東西）→ 讓它刪。

   這份清單**不含衝突中的檔案**；main 刪了、產品線改過的檔（modify/delete 衝突）另用下面的指令列出，依下節處理：

   ```bash
   git diff --name-only --diff-filter=U
   ```

3. 解完衝突（見下節），並確認第 2 步的兩份清單都處理過。提交前確認沒有殘留衝突標記（有輸出就不能提交）：

   ```bash
   git diff --cached --check HEAD
   ```

   沒有輸出才 `git commit` 完成 merge。

## 衝突處理原則

- **`.claude/` 與 `CLAUDE.md` 的衝突:以 main 的版本為準**(員工線以 main 為唯一真相來源),
  **例外是 `.claude/launch.json`**:它是各產品自己的啟動設定,main 不放這個檔,一律保留產品線版本。
  順序很重要——只要有一個「main 刪了、產品線改過」的檔,`git checkout --theirs` 就會整批中止,
  其他檔案留著衝突標記;這時再 `git add` 會把衝突標記提交進去。所以**先處理 main 已刪的檔,再整批取 main 版本**:

  a. 列出 `.claude/`、`CLAUDE.md` 中「main 已刪除」的衝突檔:

     ```bash
     for f in $(git diff --name-only --diff-filter=U -- .claude/ CLAUDE.md); do git cat-file -e MERGE_HEAD:"$f" 2>/dev/null || echo "$f"; done
     ```

  b. 逐一處理清單:`.claude/launch.json` 保留產品版(`git checkout HEAD -- .claude/launch.json && git add .claude/launch.json`);
     其他員工線檔照 main 的決定刪除(`git rm <檔案>`)。

  c. 其餘衝突整批取 main 版本:

     ```bash
     git checkout --theirs .claude/ CLAUDE.md
     git add .claude/ CLAUDE.md
     ```

- 其他檔案(README、docs、產品碼)逐檔判斷:產品線自己的內容保留,員工線治理文件以 main 為準。
  產品碼的 modify/delete 衝突（main 刪了、產品線改過）→ 保留產品線版本：`git add <路徑>`，**不要** `git rm`。
- 解完衝突後 `git commit` 完成 merge,不要 `--abort` 後放著不同步。

## 為什麼用 merge 不用 rebase

這是**長命且已推送**的分支,rebase 會改寫歷史並強迫 force push(公司 git 守則禁止)。
merge 保留兩線的真實歷史,衝突也只需解一次。

## 紅線

- 絕不把產品分支 merge 回 main。
- 絕不在產品分支直接改 `.claude/` 或 `CLAUDE.md`;要改員工能力,從 origin/main 開 `chore/agent-*` 分支,併回 main 後再回來跑 `/sync-main`。
