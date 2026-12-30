# 派工單:agent-delivery-discipline 審查

- 狀態:done
- 日期:2026-12-18
- 派工者:coordinator(主 session)
- 承辦:qa-reviewer(全範圍)、risk-compliance-officer(只審字面相關段落),背景平行
- 分支:chore/agent-delivery-discipline(範圍 origin/main...chore/agent-delivery-discipline)
- 預算:qa-reviewer 約 80k token;風控約 40k token;只審本分支 commit,不擴 scope
- 範圍:交接協定(派工預算基準、開工前衝突即停、小單通道、任務單回填)、審查清單(fail-closed、CI 版本、定稿字面測試鎖定)、
  UI 交付(375/390px、鍵盤焦點、實機證據表頭)、tech-architect 一則 ADR 一件事、ceo-communication 自檢補安撫語
- 恢復指引:看 `work/reviews/` 有無 `2026-12-18-agent-delivery-discipline-*` 審查紀錄;沒有就以同一份 prompt 補派。
- 結案:2026-12-18。首輪 qa-reviewer PASS(附 2 個 medium)、風控 VETO(R1–R4);修正 0725937e、10c6b9fe、152c1c5c 後
  覆核 qa-reviewer PASS、風控 APPROVE。紀錄見 `work/reviews/2026-12-18-agent-delivery-discipline-qa-reviewer.md`。
