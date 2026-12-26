# 派工單:agent-remove-mahjong-from-main 審查

- 狀態:done
- 日期:2026-12-21
- 派工者:coordinator(主 session)
- 承辦:qa-reviewer(背景 agent)
- 分支:chore/agent-remove-mahjong-from-main(範圍 origin/main...chore/agent-remove-mahjong-from-main)
- 預算:約 80k token;只審本分支 commit,不擴 scope
- 範圍:CEO 2026-12-21 決定把麻將產品碼搬出 main。自 main 移除 `apps/web`、`assets/avatars`、
  `.claude/launch.json`、`work/mahjong-app-*.md` 四份產品文件與 `work/.gitignore` 對應白名單;
  `/sync-main` 補「先合併不提交、檢查被刪檔案」防護;org-chart 待辦標記完成。
- 不需風控閘門:無面向使用者的建議類文案。
- 恢復指引:看 `work/reviews/` 有無 `2026-12-21-agent-remove-mahjong-from-main-*` 審查紀錄;沒有就以同一份 prompt 補派。
- 結案:2026-12-21。首輪 qa-reviewer PASS(附 medium:launch.json 例外與 .claude 以 main 為準矛盾);
  修正 fdf1dd25、89036bfb 後覆核 PASS。紀錄見 `work/reviews/2026-12-21-agent-remove-mahjong-from-main-qa-reviewer.md`。
