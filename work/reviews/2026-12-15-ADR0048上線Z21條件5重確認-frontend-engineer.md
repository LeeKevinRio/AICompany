# ADR-0048 上線 commit Z-21 條件 5 重確認

- 審查者：frontend-engineer
- 日期：2026-12-15
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

**結論：在上線 commit `102b757e` 上，stock-desk 前端沒有任何程式路徑呼叫 `POST /api/playbook/rebalance`，RC-1934 第 3 點（ADR-0048 Z-21 條件 5）的查證通過。**

但有兩點偏離指示，請先看：

1. **搜尋範圍偏離。** 你指定的 `apps/stock-desk/frontend/src` 在該 commit 下有 0 個檔案（`git ls-tree -r` 計數為 0），所以對 `src` 搜尋的零命中沒有證明力。前端實際原始碼在 `apps/stock-desk/frontend/app`（Next.js app router，311 個檔案）。我把同一組搜尋改在 `frontend/app` 上跑，這超出你寫的字面範圍。它仍是對指定 commit 的唯讀搜尋，沒有搜整個 `apps/`，也沒有讀 `.env*`、碰 `.db`、啟動服務。若風控要求字面上的 `src`，這份報告需要說明路徑差異。
2. 後端檔案的實際 rebalance 路徑是 `POST /api/playbook/rebalance`（`playbook.py:76` 的 `prefix="/api/playbook"` 加 `:692` 的 `@router.post("/rebalance")`）。

## 各部門回報

**frontend-engineer（本人）：**

- **apps/ 無差異。** `git diff --stat 102b757e 639bbbb7 -- apps/` 輸出為空，exit=0。目前 HEAD `639bbbb7` 與上線 commit 在 `apps/` 下完全一致，所以這份結論同時適用於目前 HEAD。
- **後端端點。** `playbook.py` 在 `102b757e` 的路由有 `GET /today`、`POST /settle`、`GET /rule-set`、`POST /confirm-rules`、`POST /rebalance`（`:692`）、`POST /emergency-exit`（`:718`）。
- **前端實際呼叫的 playbook 路徑**只有四條，全在 `app/lib/api.ts`，都是寫死的字串常值：
  - `:438` `GET /api/playbook/today`
  - `:447` `GET /api/playbook/rule-set`
  - `:458` `POST /api/playbook/confirm-rules`
  - `:471` `POST /api/playbook/emergency-exit`
- **前端沒呼叫的 playbook 端點。** `POST /settle` 與 `POST /rebalance` 都沒有前端呼叫。`/settle` 只出現在 `types.ts:1764` 的型別註解。
- **API client 無路徑拼接。** `request<T>(path, init)`（`api.ts:167`）是唯一的 fetch 包裝。`request(` 的呼叫裡，沒有以變數當路徑的 playbook 呼叫。唯一的模板字串路徑是 `/api/kelly-inputs/${symbol}/import-backtest` 與 `/api/alerts/events/${id}/ack`，都與 rebalance 無關。
- **逐筆命中分類。** `git grep -n -i rebalance` 在 `frontend/app` 共 33 行命中，全部屬於「顯示、型別、文案」，沒有任何一筆是呼叫端點：

| 檔案 | 行 | 分類 |
|---|---|---|
| `app/lib/types.ts` | 1699 | 型別：`PlaybookRuleId` union 的成員 `"REBALANCE"`（ledger 的 rule_id） |
| `app/lib/rebalanceDisclosureWording.ts` | 3、10、13 | 文案：`REBALANCE_ROW_DISCLOSURE` 常數（RC-1857 揭露句） |
| `app/lib/playbookView.ts` | 84、90、145 | 註解：`ruleFamily` 把 REBALANCE 歸入 `OTHER` |
| `app/playbook/DirectiveLedger.tsx` | 4、93、98、100、103 | 顯示：`directive.rule_id === "REBALANCE"` 時，在帳冊列渲染狀態行與揭露句，只讀 ledger |
| `app/playbook/__tests__/DirectiveLedgerRebalance.test.ts` | 2、11、20、22、65、76、107、113、115、125、127、128、130、131 | 測試：驗證 REBALANCE 列的渲染 |
| `app/lib/__tests__/rebalanceDisclosureWording.test.ts` | 1、4、7、9、11、15、16、20 | 測試：揭露句逐字比對 |
| `app/lib/__tests__/componentWordingScan.test.ts` | 477、478 | 測試：文案掃描白名單 |
| `app/lib/__tests__/playbookView.test.ts` | 97 | 測試：`ruleFamily("REBALANCE")` 為 `OTHER` |

- **拆字與同義規避。** `re['"\` ]*\+['"\` ]*balance`、`['"]re['"] *\+`、`balanc` 的搜尋，除上列命中外只多出 6 筆無關結果：
  - `unbalanced` 錯誤訊息（`htmlTree.ts:51`、`EmergencyExitPortal.test.ts:62`、`EmergencyExitPortal.test.ts:191`、`PendingExitBlock.test.ts:86`）
  - Tailwind 的 `text-balance`（`AlertRulesSection.tsx:134` 等）
  - `types.ts:646` 註解裡的 "account balance"

  沒有拆字拼接。

**風控（risk-compliance-officer）：** 本次不涉及面向使用者的建議文案變更，沒有送審項目。`REBALANCE_ROW_DISCLOSURE` 是既有的 RC-1857 揭露句，我沒有改動。

## 驗證

指令與關鍵輸出：

```
$ git diff --stat 102b757e 639bbbb7 -- apps/        -> (空輸出) exit=0
$ git ls-tree -r --name-only 102b757e apps/stock-desk/frontend/src | wc -l   -> 0
$ git ls-tree -r --name-only 102b757e apps/stock-desk/frontend/app | wc -l   -> 311
$ git show 102b757e:apps/stock-desk/backend/app/api/playbook.py | grep -n -i -E "router|@.*(get|post|...)|rebalance"
  76: router = APIRouter(prefix="/api/playbook", ...)
  692: @router.post("/rebalance", response_model=RebalanceResponse)
$ git grep -n -i -e rebalance 102b757e -- apps/stock-desk/frontend/app
  -> 33 行，全為上表的顯示／型別／文案／測試
$ git grep -n -o -E "[\"'\`/]api/playbook[...]*" 102b757e -- apps/stock-desk/frontend/app
  -> 程式碼僅 today / rule-set / confirm-rules / emergency-exit；其餘為 types.ts、queries.ts 的註解
$ git grep -n -E "\"/api/playbook|\`/api/playbook" 102b757e -- apps/stock-desk/frontend/app（排除 __tests__）
  -> api.ts:438、447、458、471，共 4 筆
$ git grep -n -i -e "playbook/rebalance" ...   -> 無命中
```

所有搜尋都針對指定 commit 物件，沒有用工作區。沒改任何檔案，沒有 commit。

**限制：**

- 這是靜態文字搜尋，不是執行期證明。它能排除程式碼裡的字串、拼接與同義路徑，但無法排除建置產物或執行期動態載入的外部腳本。搜尋範圍內沒有看到這類用法。
- 我沒有跑測試或 build。CI 三項綠是你提供的前提，我沒有重新驗證。

## 下一步

1. 請 CEO 或風控確認：接受把搜尋範圍從 `frontend/src` 改為 `frontend/app`（`src` 在該 commit 不存在）。若不接受，需另行授權範圍。
2. 若風控要求更強證據，可請 qa-reviewer 加一個守門測試：掃 `frontend/app` 的非測試原始碼，斷言不得出現 `/api/playbook/rebalance`。目前只有 `DirectiveLedgerRebalance.test.ts:115` 對單一元件做原始碼檢查，沒有針對 API client 的守門。這是建議，不在本次只查證的範圍內，我沒有動手。
3. 本結論可附進 RC-1934 第 3 點的回覆。相關檔案：
   - `/home/user/AICompany/apps/stock-desk/backend/app/api/playbook.py`（後端端點，以 `102b757e` 的版本為準）
   - `/home/user/AICompany/apps/stock-desk/frontend/app/lib/api.ts`（前端 API client，僅 4 條 playbook 路徑）
   - `/home/user/AICompany/apps/stock-desk/frontend/app/playbook/DirectiveLedger.tsx`（REBALANCE 列只讀顯示）
