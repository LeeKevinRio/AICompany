# 派工單:agent-review-flow 審查

- 狀態:done(2026-12-17 qa-reviewer 結論:PASS,BLOCKING_ISSUES=false;medium 一項已補第三道檢查,2026-12-18 覆核 PASS)
- 日期:2026-12-16
- 派工者:coordinator(主 session)
- 承辦:qa-reviewer(背景 agent)
- 分支:chore/agent-review-flow(範圍 origin/main...chore/agent-review-flow)
- 預算:輸出約 40k token;只審本分支 5 個 commit,不擴 scope
- 範圍:qa-reviewer 必跑檢查改為不接 pipe、分支區間審查、結論行統一、/review 移除無沙箱替代方案、章程 Codex 條文、審查紀錄命名、§4 ADR-0007 狀態
- 恢復指引:看 `work/reviews/` 有無本分支審查紀錄;沒有就以同一份 prompt 補派 qa-reviewer。
