# 審查紀錄:chore/agent-remove-mahjong-from-main

- 日期:2026-12-21
- 範圍:origin/main...chore/agent-remove-mahjong-from-main(覆核範圍 9fe7a30c..89036bfb)
- 審查者:qa-reviewer
- 第二意見:Codex 第二意見不可用(環境未安裝 Codex CLI),降級為強化人工複查:逐檔讀 sync-main、org-chart、work/.gitignore diff,
  檢視非產品碼 stat,並對 main 全域 grep 麻將相關關鍵字。
- 風控閘門:不適用(無面向使用者的建議類文案)。
- 依據:CEO 2026-12-21 決定把麻將產品碼搬出 main;麻將產品線已在 `product/mahjongapp`。

## 驗證證據(協調者實測)
- 自 main 刪除的 74 檔在 `origin/product/mahjongapp` 全數存在:57 個內容相同、17 個為產品線較新版本、缺 0。
- 其他產品線(stock-desk、flight-deals、groupbuy、manjong-unity)自分岔後改過 `apps/web`、`assets/avatars` 的檔數皆為 0。
- 本機模擬 product/mahjongapp 同步(未推送):舊做法直接 merge,有 58 個產品檔被刪而且不產生衝突;
  照定稿 `/sync-main` 逐步執行後未解衝突 0、`git diff --cached --check HEAD` exit=0、apps/web=64、avatars=11、launch.json=1,
  產品檔與同步前差異 0 行,員工線與本分支差異 0 行。
- 暫存 repo 實測:`git checkout --theirs -- .claude/ ':!.claude/launch.json'` 在衝突中仍會整批中止(排除寫法無效),
  改採「先處理 main 已刪的衝突、再整批取 main 版本」順序後正確;`git diff --cached --check HEAD` 能抓到已暫存的衝突標記(exit=2)。
- `python scripts/validate_agents.py` → `validate_agents: OK（16 個 agents 全數通過）`

## 第一輪(qa-reviewer,原文摘錄)
- PASS,BLOCKING_ISSUES=false。範圍乾淨、與敘述一致,無夾帶。
- medium:sync-main「.claude/ 一律以 main 為準」未排除 launch.json,與新增例外矛盾,照字面執行容易誤走 `git rm`。
- low:被刪清單不含衝突中的 modify/delete;未加 `--no-renames`;`qa-e2e.md:16` 的 launch.json 引用在 main 移除後懸空。

## 修正
- fdf1dd25:衝突處理改為 a(列出 main 已刪的衝突)→ b(launch.json 留產品版、其餘 git rm)→ c(整批取 main 版本);
  第 2 步加 `--no-renames` 並另列衝突檔;第 3 步提交前加衝突標記檢查。
- 89036bfb:qa-e2e 啟動設定改指向產品線自己的 launch.json。

## 覆核(qa-reviewer,原文摘錄)
- 三項修正都已確認,沒有新問題。
- 提醒(不擋,原文就有的行為):c 步 `git add .claude/` 會連同未追蹤檔一起加入。
- 唯讀權限判準常數:三道檢查皆無輸出,未觸及。

## Verdict
結論:PASS
BLOCKING_ISSUES=false
