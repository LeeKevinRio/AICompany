# ADR-0048 前端追加測試（qa low 兩項）

- 審查者：frontend-engineer
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
兩項 low 都已處理，另做了新 commit **748e8821**，疊在 bd04fabf 上。沒有 amend、rebase 或 push。

## 各部門回報（frontend-engineer）
- 項目 1：`apps/stock-desk/frontend/app/lib/__tests__/rebalanceDisclosureWording.test.ts` 新增一條斷言。斷言內容是常數不含 QB-13 的 B-1 片段「資料層判定這份快取仍在有效期間內」。
- 項目 2：`apps/stock-desk/frontend/app/playbook/__tests__/DirectiveLedgerRebalance.test.ts` 的 (b) 案例加了英文註解。註解說明它是讀原始碼的結構性補強，行為證明在 (a)、(c)、(e)。
- 只改了這兩個測試檔，元件和常數沒動。

## 驗證
- `npm run typecheck`：無錯誤。
- `npm test`：147 個檔案、4372 個測試全過，比先前多 1 條，就是新斷言。
- 這次沒有重跑 `npm run build`，因為只改了測試檔。

## 下一步
可併入 qa 流程繼續，沒有未結項目。
