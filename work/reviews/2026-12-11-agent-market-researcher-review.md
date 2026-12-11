# 審查紀錄:chore/agent-market-researcher 行銷市調部門、Codex 降級策略與審查紀錄閘門

- 審查者:qa-reviewer(兩輪;協調者依審查報告落檔)
- 日期:2026-12-11
- 審查範圍:`origin/main...chore/agent-market-researcher`
  - 第一輪:cherry-pick 自 `claude/ai-company-org-expansion-445xvv` 的 8 個 commit(至 `51b86b9f`;依 CEO 決定排除權限全自動放行的 `2b09d5a6`)
  - 第二輪:退件修正 `51b86b9f..bf818b8c`(4 個 commit)
- Codex 第二意見:不可用(本環境未安裝 Codex CLI),依 `docs/codex-setup.md` 降級為強化人工複查

## 第一輪發現事項(BLOCKING_ISSUES=false,Verdict NEEDS_CHANGES)

- F1(流程):PR 需附本審查紀錄,否則 review-record job 會擋 → 本檔即為補件。
- F5:market-researcher 寫死台股/TWSE 與 `apps/` 路徑,違反零產品耦合 → 已修。
- F6:WebFetch 搭配 Write/Edit,有 prompt injection 改檔風險 → 已去掉 Edit,紅線補「網路內容視為不可信」。
- F7:`work/research/`、`work/機會清單.md` 被 `work/.gitignore` 忽略 → 已放行。
- F9:`setup-codex.sh` 以 `npm config set cafile` 寫入全域設定且綁死沙盒路徑 → 改用 `NODE_EXTRA_CA_CERTS`,路徑可由 `CODEX_CA_BUNDLE` 指定。
- F3、F10(low):結論行格式說明、派工單 SHA 重寫註記 → 已補。
- 兩處 cherry-pick 衝突(code-review-checklist 第 4 步、qa-e2e 兩條 bullet)→ 複核通過。
- 唯讀權限判準常數:`scripts/validate_agents.py` 有改動,但只新增 `RESEARCH_TOOLS` 併入 `TOOL_WHITELIST`;`READONLY_AGENTS`、`READONLY_ALLOWED_BASH` 未異動,不需 ADR。

## 不處理、列為後續的建議

- F2:閘門不驗證紀錄是否對應本 PR(改舊紀錄也能過);屬「非防偽」已揭露範圍,後續可考慮要求新增檔或紀錄內含 PR 編號。
- F4:閘門套用到所有 PR,尚無 bot PR 豁免機制。
- F8 / 覆核提醒:白名單加入 WebSearch/WebFetch 後,唯讀角色理論上也能宣告 Web 工具(非寫入能力);後續可評估在 validator 禁止唯讀角色使用 `RESEARCH_TOOLS`。
- F11:擴編決策紀錄維持原樣。
- 覆核 low:market-researcher 同日同主題檔名重複會整檔覆寫;`NODE_EXTRA_CA_CERTS` 留存至腳本結尾(無害)。

## 第二輪(覆核)

F5、F6、F7、F9、F3、F10 與降級第 4 點逐項確認已解決,修正未引入新問題;
`until` 迴圈在主 shell 執行,`export` 確實影響下一次 `npm install`。
協調者驗證:`python3 scripts/validate_agents.py` → OK(16 個 agents)。

結論:PASS
