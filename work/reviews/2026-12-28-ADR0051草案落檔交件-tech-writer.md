# ADR-0051（proposed）草案落檔與 ADR-0042 補註交件

- 審查者／交件者：tech-writer
- 日期：2026-12-28
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

ADR-0051（proposed）已落檔，ADR-0042 檔尾已附加補註。只動這兩個 `docs/adr/` 檔，沒有切分支、commit 或 push，沒有執行任何程式或測試。

**檔案**
- 新增：`/home/user/AICompany/docs/adr/0051-stock-desk-排程台today常駐揭露近期結算結果.md`。落檔前搜尋過，0051 沒有被占用。
- 修改：`/home/user/AICompany/docs/adr/0042-stock-desk-排程台結算的claim與動帳併入同一寫鎖交易.md`，只在檔尾附加「補註（2026-12-28）」。

**ADR-0051 章節**
1. 檔頭（狀態、決策者、來源簡稱、行號快照、字面規則）
2. Context
3. Options
4. Decision（1～11）
5. Consequences
6. 對實作的約束（A1～A4、B1～B12、風控十要素對應表）
7. 回歸測試（TA-1～3、TB-1～11）
8. 失效條件
9. 與既有 ADR 的關係
10. 上線順序與前置
11. 未確認事項

**複核時請留意**
- B9～B12 是我依風控裁示新增的編號，TA 原文只到 B8。
- 「失效條件」與「回歸測試」兩節，TA 和風控原文都沒有。回歸測試由約束導出；失效條件是我依本案前提擬的，請 TA 逐條確認。

**TA 與風控的分歧（已依風控寫入）**
- TA 認為 PR-A 可以先合，RC-2457 不採，要等 CEO 回報 PR-1 更新完成後才推送。
- TA 建議保留期 20 個交易日，但沒指定起算日；RC-2455 定為 `settled_at` 換成台北日期。
- TA 的 B4 欄位比 RC 要素 1 少了規則、指令股數、帳冊判定日期，已合併。
- TA 寫「既有 `settlement` 欄位維持語意」且 B2 要求零行為改動；RC-2460 要求「本次結算」清單也要處理。兩者可能衝突。

**需要 TA 回答**
1. 現行 `apps/stock-desk/backend/app/playbook/service.py:1819-1843` 仍是先 `claim_directive` 再 `settle`，ADR-0042 的 `claim_and_settle` 沒有實作。claim 成功而動帳失敗時，該列會是 `settled=1`、`executed`，帳冊卻沒動。新區塊會把它列為判定成交。這一點 TA 和風控都沒提到。
2. 要素 5（停損賣單「帳冊已減少股數」）對 N2 類列（判成交但帳冊已無持股，`service.py:1837-1842`）不成立。要怎麼寫？這題也要風控看。
3. `settled_at` 空值列怎麼處理？
4. 「今天」用哪個日期？`as_of` 是 UTC（`service.py:2345`），判定日是台北日期。用哪一份交易日曆？
5. ADR-0039 補充一 S-5 指出 authored 日曆可能稀疏，所以群組 B 的 SQL 不設 `settled_at` 下界。PR-B 的保留期是否照同一做法？
6. B8（未確認規則集時的行為）是什麼？
7. 「本次結算」清單選逐筆標示還是只保留新區塊？各自和 B2、EMERGENCY 排除怎麼相容？
8. G1 拒絕的買單維持 `settled=0`，不會進新區塊，是否要說明？

**需要風控回答**
- ADR-0039 群組 B 用 `settled_at` 的 UTC 日期，RC-2455 用台北日期。同一頁兩個區塊口徑不同，是否接受？
- 上面第 2 題的字面。

**其他缺口**
- 在 `backend/app/` 搜尋 `SETTLED_EXIT`、`settled_exit` 沒有結果，ADR-0039 群組 B 看起來尚未實作。所以「EMERGENCY 留在群組 B 追蹤」目前沒有任何畫面承接。
- 在追蹤清單 `work/dispatch/2026-10-17-後續追蹤清單.md` 搜尋 RC-2453、2455～2457 與「結算結果」沒有找到。請 coordinator 核對 RC-2464 的登記是否已做。
- 定稿 1 是否已送出，我沒有查證。

**佐證清單**

快照是 `product/stock-desk` 的 `bb33bf1d`（尚未含 PR-1）。行號會漂移，抽驗請以內容定位。前端路徑相對 `apps/stock-desk/frontend/app/`，後端相對 `apps/stock-desk/backend/app/playbook/`。

A 類（我親自讀過的程式）：

| 宣稱 | 位置 |
|---|---|
| 兩處呼叫同一個 query，沒有 `staleTime` | `playbook/page.tsx:61,150-153`、`playbook/PendingExitBlock.tsx:43`、`lib/queries.ts:417-424`、`providers.tsx:9` |
| 結算清單只印指令行 | `playbook/SettlementPanel.tsx:25-31` |
| 只讀 `settled=0` 的列 | `store.py:1721-1725` |
| 非下單列寫入即 `settled=1` | `store.py:848` |
| 無限價帶一律判成交 | `engine.py:1383-1386` |
| 結算句分支與常數 | `service.py:1780-1790,1865-1871`、`wording.py:1030,1043,1057` |
| `REBALANCE` 列的 `action` 是 `none` | `service.py:2092-2094` |
| claim 與 settle 分開、N2 類判定 | `service.py:1819-1843` |
| `as_of` 用 UTC 日期 | `service.py:2345` |
| 群組 B 常數與函式搜尋無結果 | 對 `backend/app/` 的 Grep |

B 類（轉錄，未另行重驗程式）：
- TA 分析（2026-12-27）第 1～6 節、ADR 草案、A1～A4、B1～B8、未確認。
- 風控裁示 RC-2452、2454～2457、2460、定稿 1 的日期、「沒有驗證到」。
- QA 代跑第 0.1 點與情境 16；QA 縮到 0 補跑（2026-12-27）；qa-e2e 判定第 3 題。
- ADR-0035、0039（含補充一 S-5、S-7）、0042、0049。
- 部位快照、賣出不清除成本、約 30ms 的時序等是引用 TA、風控、QA 的結論，我沒有重讀對應程式。
