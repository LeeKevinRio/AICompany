# L-8 小 PR 交件（候選卡方向列不印持有動作標籤）

- 審查者：frontend-engineer
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
L-8 小 PR 已完成並 commit，沒有 push。
- 分支：`fix/candidate-direction-no-held-labels-l8`，worktree `/home/user/AICompany/.claude/worktrees/l8-direction-labels`。
- SHA：`114d7fd8`，父 commit 是 `5582deb1`。
- 候選卡（`held !== true`，含 null／undefined）的方向列只剩「方向：權重 X」。持有卡輸出不變。
- 我沒有發現候選卡有其他地方會渲染這些標籤，沒有需要停下回報的項目。

實作重點：
- `/home/user/AICompany/.claude/worktrees/l8-direction-labels/apps/stock-desk/frontend/app/position/[symbol]/page.tsx` 新增 `held={advice.data.held}`。
- `/home/user/AICompany/.claude/worktrees/l8-direction-labels/apps/stock-desk/frontend/app/position/[symbol]/AdviceCardView.tsx` 新增 `held?: boolean | null`，預設 null。只有 `held === true` 才渲染「（命中動作：…）」。元件內沒有自行推斷。
- 持有卡的括號用 Fragment 包住，文字節點切法和原本一致，所以 `renderToString` 時的 `<!-- -->` 位置也不變。
- 區塊標題、權重條、`has_conflict` 句、W-20 都沒動。

## 各部門回報
**numstat**（符合 RC-1087 第 5 項：只有 page、元件、測試檔、快照）：
```
2    2   app/lib/__tests__/componentWordingScan.test.ts
15   2   app/position/[symbol]/AdviceCardView.tsx
2    2   app/position/[symbol]/__tests__/__snapshots__/decisionCardSnapshot.test.ts.snap
165  0   app/position/[symbol]/__tests__/candidateDirectionRowsL8.test.ts  (新檔)
1    0   app/position/[symbol]/__tests__/decisionCardSnapshot.test.ts
1    0   app/position/[symbol]/page.tsx
```
`HELD_ACTION_LABELS`、`actionRawLabel`、`format.ts`、`adviceWording.ts`、`RULE_DIRECTION_LABELS` 都是零差異。停損格和「關鍵價位參考」面板也沒碰。

**既有測試的兩處必要改動**（都在測試檔內）：
- `decisionCardSnapshot.test.ts`：直接渲染 `AdviceCardView` 的地方補傳 `held: response.held`。不補的話，三張持有卡快照會被誤判為候選卡而變動。補了之後持有卡快照零差異。
- `componentWordingScan.test.ts`：原始碼守門的 regex 本來釘死 `<AdviceCardView>` 的 prop 順序，現在在最後多加 `held={advice.data.held}`。

**快照**（逐張列出，一共 2 張，都是候選卡 `candidate (add, 12/11/1)`）：
1. `…usable > candidate (add, 12/11/1): advice card`
2. `…usable > candidate (add, 12/11/1): whole page`

兩張的 word-diff 完全一樣，其他位元組都沒變：
```
-  建設性：權重 0.50（命中動作：加碼參考）</li>
+  建設性：權重 0.50</li>
```
持有卡的快照（reduce、add、hold）都沒變。

**新測試**：`candidateDirectionRowsL8.test.ts`，21 個。
- fixture 的 `direction_weights[].actions` 涵蓋 add／hold／reduce／stop_loss／take_profit 五種，另有一個測試專門驗證這點。
- 有「一般判定卡」和「候選資料不足卡路徑 B」兩張卡，各自測 `held` 為 false、null、未傳三種情況。
- 整張建議卡不得含 `HELD_ACTION_LABELS` 裡 `insufficient_data` 以外的任何值，也不得含「（命中動作：」。我用「包含該字串的 li／p 元素」定位，失敗時會列出元素文字，不是數次數。
- 同一筆 advice 以 `held=true` 渲染時，方向列和現況逐字相同。
- 候選輸出等於持有輸出拿掉括號。
- 整頁渲染測試涵蓋 `held` 為 false、null、true。
- 我沒有改 W-21 測試，它在全套測試中仍然綠燈。

## 驗證
都在 worktree 內實跑：
- `npm ci`：完成，只有 `npm audit` 的提醒。
- `npx tsc --noEmit`：無錯誤。新測試一開始有 TS2532 和 TS1501 錯誤，我改掉了，沒有用型別逃生口。
- `npx vitest run`：129 個檔、3762 個測試全過。base 是 128／3741，多出 1 個檔、21 個測試，就是新測試檔。
- `npm run build`：Compiled successfully，8 頁靜態頁面都產生了。
- `python scripts/validate_agents.py`：`OK（15 個 agents 全數通過）`。
- backend `uv run --frozen pytest tests/test_advice_wording.py -q -p no:cacheprovider`：47 passed。
- commit 後 `git status` 是乾淨的。

## 下一步
1. 交 qa-reviewer 審查，Codex 不可用時依 CEO #58 單家。
2. qa-e2e 用 375 和 1280 兩種視口確認候選頁和持有頁（e2e-fallback）。
3. 把快照 diff 附給風控。F-2、F-3 誰後合併誰 rebase，F-3 也動 `AdviceCardView.tsx`。
4. 合併後，「RC-1084（L-8）」方向列部分結案，RC-1088 兩項繼續列管。

## PR 說明草稿

**標題**：fix: 候選卡命中規則方向列不再印持有模式動作標籤（L-8）

**摘要**
- 候選（未持有）卡的「命中規則方向」每列只顯示「方向：權重 X」，不再渲染「（命中動作：…）」。持有卡零差異。
- `page.tsx` 把 `advice.data.held` 傳進 `AdviceCardView`。元件內不自行推斷，`held !== true`（含 null／undefined）一律當候選卡。
- 依據與核可：風控 RC-1085（選項 C，不印括號）、RC-1086、RC-1087。RC-1211 確認 RC-1085 仍然成立，依據改為 PV 重訂後的 §3-2（事實正確性）。RC-1214：停損格與「關鍵價位參考」面板維持過渡到 Phase 4，本 PR 未碰。
- 零差異：`HELD_ACTION_LABELS`、`actionRawLabel`、`format.ts`、`adviceWording.ts`、`RULE_DIRECTION_LABELS`。區塊標題、權重條、`has_conflict` 句、W-20 不變。

**RC-1087 第 7 項：`app/` 底下非測試檔對 `actionRawLabel`、`HELD_ACTION_LABELS` 的逐檔 grep**

| 檔案 | 使用處 | 是否為候選卡渲染位置 |
|---|---|---|
| `position/[symbol]/AdviceCardView.tsx:2,234` | import 並渲染 `actionRawLabel`，這是本 PR 改的位置 | 是，已處理 |
| `lib/format.ts:25,298,529-530` | 定義 `actionRawLabel` | 否，零差異 |
| `lib/adviceWording.ts:47,89` | 定義 `HELD_ACTION_LABELS` 和內部 lookup | 否，零差異 |
| `lib/quantityAbsenceWording.ts:32,61-74` | 組股數缺席句 | 非本卡，本 PR 未改 |
| `lib/limitNotices.ts:1,126` | `HELD_ACTION_LABELS[card.action]` | 非方向列，本 PR 未改 |
| `lib/operationSummary.ts:40,429` | `HELD_ACTION_LABELS.insufficient_data` | 非方向列，本 PR 未改 |
| `lib/riskRemediationWording.ts:70`、`settings/SettingsForm.tsx:80`、`lib/adviceWording.ts` 其餘 | 只是註解 | 否 |

- 另外，`OperationSummaryPanel.tsx` 用的是 `HELD_ACTION_LABELS_LEGACY.insufficient_data`，不是這兩個符號，也不在本 PR 範圍。
- 「方向列」以外，沒有其他位置會用這兩個符號在候選卡上渲染除 `insufficient_data` 以外的動作標籤。
- 上表是依 grep 輸出的歸類：`quantityAbsenceWording`、`limitNotices`、`operationSummary` 三處的渲染位置我只查到呼叫端的符號層級，沒有逐一追到頁面。這三處被誰在候選頁上渲染，請風控或 qa-e2e 在實機時一併留意。
- 新測試以整張 `AdviceCardView` 為範圍，斷言不含上述標籤。

**驗證**：tsc 無錯誤；vitest 129 檔 3762 測試全過；`npm run build` 成功；`validate_agents.py` OK；backend `test_advice_wording.py` 47 passed。

**快照**：只有 `decisionCardSnapshot.test.ts.snap` 的 2 張候選卡快照變動，內容為移除「（命中動作：加碼參考）」，持有卡快照零差異。

**已知可接受**：候選卡的 `has_conflict` 句仍會出現。qa-e2e 若覺得讀起來誤導，回報風控。

**待辦**：qa-reviewer 審查、CI、qa-e2e 在 375／1280 視口確認候選頁與持有頁。

🤖 Generated with [Claude Code](https://claude.com/claude-code)

https://claude.ai/code/session_01WfgD8MUGHNitQHywjXPu4E
