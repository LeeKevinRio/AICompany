# 審查紀錄:chore/agent-sync-flow main 為員工能力唯一出口(/sync-main、/new-product、check_main_freshness)

- 審查者:qa-reviewer(兩輪;協調者依審查報告落檔)
- 日期:2026-12-11
- 審查範圍:`origin/main...chore/agent-sync-flow`
  - 第一輪:`a4af9aa0..0876aeb6`(local-run 轉介版、/sync-main、check_main_freshness.py、/new-product、章程 §1 §5)
  - 第二輪:退件修正 `0876aeb6..5fc9f343`
  - 覆核後協調者小修(`5fc9f343` 之後一個 commit):`check_main_freshness.py` 混合錯誤一律 exit 2、`core.quotepath=false`(對應覆核 low 建議,已實測)
- Codex 第二意見:不可用(本環境未安裝 Codex CLI),降級為強化人工複查

## 第一輪發現事項(PASS,BLOCKING_ISSUES=false)

- [medium] check_main_freshness.py 錯誤時 fail-open(無法檢查的分支被略過,可能印 [OK] exit 0)→ 已修:記錄 skipped,印 [ERROR] 並 exit 2。
- [medium] /new-product 範例用了真實產品名 → 改為 `my-product`。
- [low] 路徑前綴誤中、merge-tree 空輸出 IndexError、docstring 描述不實 → 已修。
- [low] /new-product 未先確認 work tree 乾淨、用目前分支的舊腳本 → 改為先 `git switch --detach origin/main` 再檢查。
- [low] /sync-main 未說明 modify/delete 衝突 → 已補 `git rm`。
- 唯讀權限判準常數:未觸及。

## 第二輪(覆核,PASS,BLOCKING_ISSUES=false)

7 項逐一確認已解決。兩項 low:
- exit code 文件與「skipped 加 blocking 回 1」不一致 → 協調者改為有 skipped 一律 exit 2。
- 非 ASCII 路徑可能被 git 引號跳脫,影響衝突標註 → 協調者加上 `core.quotepath=false`。

協調者實測:
- 正常執行 exit 1,結果與前次一致。
- 以無共同祖先的假 ref 測試:印 `[ERROR]`、exit 2、不出現 `[OK]`(測試 ref 已刪除)。
- `git -c core.quotepath=false ls-tree` 對 `回報格式.md` 輸出原字。
- `python3 scripts/validate_agents.py` → OK。

## 程序揭露

第一輪 qa-reviewer 在被容器重啟打斷前,曾在 Bash 執行 `git init` 與 merge-tree 實驗,超出唯讀白名單(僅 `git diff`、`codex`),由該 reviewer 自行揭露。
協調者事後檢查:實驗目錄不存在,repo 與各 worktree 皆無變更。此事件屬 ADR-0007 所述「唯讀邊界目前僅靠自律」的再一次實證,已回報 CEO。

結論:PASS
