# ADR-0048 前端顯示層交件

- 審查者：frontend-engineer
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
ADR-0048 前端顯示層已完成，在 `fix/adr0048-rebalance-ledger-display` 做成單一原子 commit **bd04fabf**。沒有 push、merge 或 amend。typecheck、test、build 全過，沒有偏離規格。

## 各部門回報（frontend-engineer）
**改動檔**（路徑都在 `apps/stock-desk/frontend/app/` 下）
- `lib/rebalanceDisclosureWording.ts`（新）：常數 `REBALANCE_ROW_DISCLOSURE`，字面逐字取自 RC-1857 第一部分，不含前綴。
- `lib/__tests__/rebalanceDisclosureWording.test.ts`（新）：Z-14′。
  - 「equals RC-1857 part 1 verbatim」。
  - 「contains neither the fresh label nor the 資料狀態 prefix」。
- `lib/__tests__/componentWordingScan.test.ts`：`SCANNED_FILES` 新增一行，把新檔納入禁詞與「即時」掃描，掃描通過。
- `playbook/DirectiveLedger.tsx`：
  - 新增模組級常數 `DATA_STATUS_PREFIX = "資料狀態"`，REBALANCE 與非 REBALANCE 兩個分支共用，沒有另寫一份。
  - 只用 `directive.rule_id === "REBALANCE"` 分流（Z-12）。
  - REBALANCE 分支輸出同一個 `<p>`：前綴、泛稱常數、`data_reason`（有值時以換行接在後面，用 `whitespace-pre-line break-words text-xs text-neutral-400`）。
  - REBALANCE 分支不呼叫 `dataStatusLabel`、不渲染 `DataMetaStatusBadge`、不顯示 `source`，也沒有 truncate、line-clamp、tooltip 或收合。
  - 非 REBALANCE 分支輸出與原本一致，只是前綴改用共用常數。
  - 原註解（RC-1804）已更正：fresh 回 null 只指徽章，整列狀態行恆常顯示。
- `playbook/__tests__/DirectiveLedgerRebalance.test.ts`（新）：Z-13′ 與 Z-12。
  - 形態有六種：舊列 fresh 且 reason 為 null；backup 搭樣板 A；cached_stale 搭 A+B+C；backup 搭 B；cached_stale 搭 C；空輸入 unavailable。
  - 每種形態各跑 (a)、(c)、(d)、(e)、(f) 的案例，測試名稱以「(a)」到「(f)」開頭：
    - (a) 整列渲染不含 `dataStatusLabel("fresh")`。
    - (c) 狀態行以「資料狀態 」加泛稱常數開頭。
    - (d) `data_reason` 逐字完整出現。
    - (e) 不含 `source` 值，也不含「・來源」。
    - (f) 無 truncate、line-clamp、details、summary、title、tooltip，且 class 含 `text-xs text-neutral-400`。
  - 另有三個獨立案例：
    - 「(c) with data_reason null, all four data_status values render identical status-line text」：4 個 `data_status` 值渲染出的文字逐字相同。
    - 「(b) the REBALANCE branch does not call dataStatusLabel or render the badge」：讀 `DirectiveLedger.tsx` 原始碼，檢查 REBALANCE 分支的片段。這是原始碼層級的斷言，沒有用 spy。
    - 「Z-12: branching is by rule_id only…」：非 REBALANCE 列的 `rule_summary` 與 `source` 設成 "REBALANCE" 字樣，仍走舊狀態行。
- Z-15：既有 `DirectiveLedgerStatusLabel.test.ts` 等非 REBALANCE 測試零改動，且通過。

**零 diff 確認**：`types.ts`、`dataStatusLabel.ts`、`DataMetaStatusBadge.tsx`、後端全部都沒動。

## 驗證（在 worktree 的 `apps/stock-desk/frontend`）
- `npm ci`：成功（exit 0）。
- `npm run typecheck`（`tsc --noEmit`）：無錯誤。我寫測試時曾有一個 `PlaybookRuleId` 型別錯誤，已用正確型別修掉，沒有用 any 或斷言壓制。
- `npm test`（vitest）：147 個檔案、4371 個測試全過。
- `npm run build`（`next build`）：成功，各路由都有輸出。

## 下一步
- 交 qa-reviewer 審查，涉及 UI 所以再交 qa-e2e 實機驗收。
- 本次沒有跑 dev server，也沒有做 375px 實機視覺檢查。泛稱句很長，靠 `break-words` 換行，視覺確認請 qa-e2e 做。
- 泛稱句與 `data_reason` 在同一個 `<p>`，中間用換行分隔，符合 M-6 的「空白或換行」。
- 已知限制：目前沒有，除了上述 375px 尚未實機確認。
