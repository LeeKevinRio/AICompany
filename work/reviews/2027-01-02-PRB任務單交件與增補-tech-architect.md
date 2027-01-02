# PR-B 任務單交件與增補（D04）

- 審查者／交件者：tech-architect
- 日期：2027-01-02
- 轉存：coordinator，逐字轉存 subagent 兩次回報（第一次：任務單全文與待決事項；第二次：依 RC-2609、2610 的增補）

---

## 第一次回報

以下分三部分：一、任務單全文（兩條 `=====` 之間逐字落檔）；二、待決事項；三、沒有驗證到。

=====

# 任務單：ADR-0051 PR-B（排程台常駐揭露近期結算結果）

- 狀態：spec（ADR-0051 已於 2027-01-02 accepted，可進 build）
- 建立：2027-01-02（tech-architect 起草）
- 負責：dev-lead（後端）、frontend-engineer（前端）、qa-automation（測試）；審查 qa-reviewer；實機 qa-e2e；字面與揭露確認 risk-compliance-officer
- 依據：ADR-0051（Decisions、B1～B17、TB-1～TB-17）；RC-2491～2497（字面與順序）；RC-2457、RC-2602、RC-2603（時點）；ADR-0035 補充四釐清八 E-34、釐清十 E-38（seam）；ADR-0034 J-6
- 字面唯一來源（下稱「字面附件」）：`work/reviews/2026-12-28-PRB字面附件最終版與逐字審-RC2491起-風控.md` 文末「PR-B 字面附件（最終版）」
- seam 核准（下稱「seam 裁定」）：`work/reviews/2026-12-28-買進側保護評估與ADR0052草案及seam裁定-tech-architect.md` 第 3 節
- 目標：2027-01-22 前合併，前提見第 9 節。2027-01-15 預估做不完就通知風控
- 分支：`feat/adr0051-settlement-disclosure`，從 `feat/adr0049-stage1` @ `f2bb3427` 開
- 和 ADR-0051 衝突時以 ADR 為準，並停下回報

## 1. 目的
買單和賣單判定成交或未成交（MISSED）的結果，現在只出現在做判定的那一次 `/today` 回應。重新整理、切回分頁或隔日開頁就看不到。
PR-B 每次從指令日誌讀出近期判定結果，固定列在排程台，並在「結算」區塊逐筆標明結果。

## 2. 範圍

### 2.1 要做
1. `/today` 新增 `recent_settlements`，列出近期判定過的買單，以及停損、停利、減碼的賣單。
2. 「結算」區塊每一筆已判定的指令新增 `result_text`，含全部出清的賣出。
3. 改寫三個結算句與 `SETTLEMENT_UNAUTHORED_NOTE`。
4. 前端新增常駐區塊與逐筆標示。
5. 測試與 seam 登記。

### 2.2 不做
- 「全部出清」賣出的近期結果：CEO 已定另案（ADR-0039 群組 B）。新區塊不列，只在「結算」區塊逐筆標示。
- 帳冊更正、補動帳、改寫任何已判定的列。
- 任何 R／S／P 判斷、股數計算、引擎輸入或輸出的改動。**發現非改不可就停下回報**，不得在 engine 之外過濾或後處理來達成（ADR-0034 補充四 J-6）。
- claim 與動帳合併（N-198，凍結中）、K1／K2／K3′／G1、資料表、索引、遷移。
- 部位快照（RC-2456）、`SHRINK_NOTE` 與停買原因句（RC-2496，階段二）、B-2 第 3 點與常駐 2 的改寫（RC-2494，另案，兩者必須同一個 PR）。
- PR-A 的去重、`providers.tsx`、`staleTime`。
- 12-31 那批的字面與區塊。
- 解除任何限制。本區塊上線不等於可以恢復加碼。

## 3. 分支與合併順序
1. 基底是 `f2bb3427`。開工前確認 `feat/adr0049-stage1` 仍指向它；不是就停下回報 coordinator。
2. **不得推進 `product/stock-desk`**。程式、測試、審查都在 feature 分支完成。
3. 合併順序固定：PR-1（ADR-0049）→ CEO 更新並回報完成 → PR-A → PR-B。風控 RC-2603 不給例外。
4. 字面附件 B3、B4、B5 的「占用買進額度」只在 PR-1 合入後成立（ADR-0051 上線順序第 12 點）。PR-1 若撤回，PR-B 不得合併；已合併則這幾句要一起撤下並回風控。
5. 基底前進時用 merge 併入，不 rebase。PR-1 若以 squash 方式合併，祖先關係會斷，先停下回報 coordinator 再處理。
6. PR-A 在 `feat/playbook-single-fetch`，本分支不含它。合併前從產品線併入，並重跑它的 `singleFetch.test.ts`。

## 4. 後端工作項（dev-lead）
路徑相對於 `apps/stock-desk/backend/`；行號是 `f2bb3427` 的快照，以內容定位。

### 4.1 `app/playbook/models.py`
- 新增 `RecentSettlementKind`（15 個分支共 14 個值）、`RecentSettlementRow`、`RecentSettlementsBlock`，形狀照 ADR Decision 2，frozen。改名或改形狀要回 TA。
- `PlaybookEvaluation`（:758）新增 `recent_settlements`，預設 `None`，只供純 engine 路徑；service 的兩條路徑都必須填。

### 4.2 `app/playbook/store.py`
- 新增一個唯讀方法，獨立連線，**只有一句 SELECT**，取：
  - 指令列必要欄位與 `settled_at`、`settled_open_price`；
  - 所屬批次狀態，以及能分辨「批次不存在」的值；
  - 同一 `(symbol, batch_no)` 的 executed 買單筆數，不限期間；
  - 該列在 `playbook_fill_moves` 的筆數、股數合計，各用一個子查詢。不得 JOIN，不得用 `COALESCE(SUM, 0)` 代替筆數。
- 篩選（Decision 4）：`settled = 1`、`status` 為 executed 或 missed，且是買單，或 `rule_id` 不是 EMERGENCY 的賣單。沿用 `EMERGENCY_RULE_ID`（:384）與 `ORDER_ACTIONS`（:276），不另抄 `SETTLED_SINCE_RULE_IDS`（:293）。
- SQL 不設 `settled_at` 下界，不用 `date(settled_at)`。
- 未知的規則代號照樣讀出，不得排除。
- 零 diff：`_SCHEMA`（:84）、`_MIGRATIONS`（:209）、`claim_directive`（:1915）、`batch_blocking_claim`、`settle`（:1964）、`_settle_batch_line`、`_settle_s2_fill`、`commit_evaluation`（:1684）、`pending_directives`。
- `"S2"` 與 `"executed"` 在本檔的位置受 `tests/test_playbook_s2_fill.py` 限制，用參數綁定或 `s2_fill_entry_sql`（:332）。

### 4.3 新模組 `app/playbook/recent_settlements.py`（純函式，不做 I/O）
放這裡而不放 `service.py`，讓歸類與視窗可以單獨測。同一個 commit 把它加入 `tests/test_playbook_boundary.py:33` 的 `GUARDED_MODULES`。
- **歸類**：依 ADR Decision 8a 的表逐條判斷，順序不得更動，第一個成立就是結果：

  | 順序 | `kind` | 字面代號 |
  |---|---|---|
  | 1 | `unclassified`（買單，規則不是 R1） | X3 |
  | 2 | `buy_missed_no_batch` | B7 |
  | 3 | `buy_missed` | B2 |
  | 4 | `buy_no_batch_number` | B3 |
  | 5 | `buy_batch_not_found` | B4 |
  | 6 | `buy_not_opened` | B5 |
  | 7 | `buy_multiple_fills` | B6 |
  | 8 | `buy_recorded` | B1 |
  | 9 | `s2_no_move_record` | S2c |
  | 10 | `s2_nothing_moved` | S2b |
  | 11 | `s2_moved` | S2a |
  | 12 | `stop_sell_executed` | S1 |
  | 13 | `profit_sell_executed` | P1 |
  | 14 | `profit_sell_missed` | P2 |
  | 15 | `unclassified`（其他） | X3 |

  條件全文以 ADR 為準。S2 條件沿用 `is_s2_fill`（`store.py:343`）的定義。
- **視窗**（Decision 7）：
  - `window_end` 是注入時鐘換算的台北今天，不用 `as_of`，只供顯示，不當篩選上限。
  - `window_start` 取兩者較晚：(a) 台北今天之前（不含今天）往回數第 20 個有日線的日子，不足 20 個就沒有這項；(b) 台北今天減 60 個日曆天。由 (b) 決定時 `window_degraded = true`。兩者同一天時，視為由 (a) 決定。
  - 20 與 60 各一個具名常數。
  - 有日線的日子從 `evaluate_today` 傳給 `build_calendar` 的同一批日線直接取日期集合；不用 `TradingCalendar.shift`，不改 `app/data/calendar.py`。
  - 判定日大於等於 `window_start` 就列出。`settled_at` 換成台北日期，沒有時區視為 UTC。
- **分組與排序**（Decision 8）：`settled_at` 空值或無法解析的列進 `undated_rows`，依 id 由新到舊；其餘 `rows` 依判定時間、id 由新到舊。任一不空是 `listed`，兩者都空才是 `empty`。
- **壞值**（Decision 3）：
  - 開盤價空值或無法解析：只影響該列，`open_price = null` 並附 X2。`NaN`、無限大視為無法解析。
  - 其他必填欄無法解析：整塊 `unavailable`。批次狀態不在 `BatchStatus` 內也屬這一類，不得落到 `buy_recorded`。
- **組裝**：`heading`、`notes`（RC-2493 順序，見第 6 節）、每列 `text` 與 `notes`、`undated_note`。

### 4.4 `app/playbook/service.py`
- `PlaybookService.__init__`（:1682）新增可注入時鐘並給預設值；`app/api/deps.py:325` 不改。只有新區塊用它取現在時刻。
- `evaluate_today`（:2361）：在 `commit_evaluation`（:2466）返回之後讀取並填入 `recent_settlements`。
- `_unauthored_evaluation`（:2275）：呼叫**同一個**組裝函式，不載入日線，視窗用 60 天，`rule_set_confirmed = false`。除這一句 SELECT 外零改動，不結算、不寫入。
- 例外只包住新區塊的讀取與組裝：寫伺服器 log，回 `unavailable`（`rows`、`undated_rows` 空，`undated_note` 為 null，起訖日期仍填）。例外訊息不得進畫面。結算、評估、commit 的例外照舊拋出。
- `_settle_pending`（:1782）與 `settle_on_request`（:1753）的判定、動帳、清單與順序零 diff；只因常數改字而輸出新句。

### 4.5 `app/playbook/wording.py`
- 新增字面附件第 1～5、7 節的常數；改寫 `SETTLEMENT_SUMMARY`（:1117）、`SETTLEMENT_SUMMARY_NONE_JUDGED`（:1130）、`SETTLEMENT_NOTHING_PENDING`（:1144）、`SETTLEMENT_UNAUTHORED_NOTE`（:1156）。
- 區塊標題只有一個常數，R1～R3 由它代入（B16）。
- `{status_label}` 與 `result_text` 的判定用語由同一個函式產生（Decision 11）。
- 開盤價用 `_format_price`（:1429）的兩位小數，但要先判空；它遇空值回「—」，新區塊不得出現「—」。
- 同步更新這幾個常數上方已不符的註解。

### 4.6 `app/api/playbook.py`
- `SettledLineResponse`（:150）新增 `result_text: str`；`_settlement_response`（:468）填入，`/today` 與 `POST /settle` 都有。
- R4 對應：全部出清的賣出且判定成交用丙；其他判定成交用甲；其他判定未成交用乙。全部出清若出現判定未成交，沒有核可字面，不得套用乙。現行 engine 對沒有限價帶的指令一律判成交，所以不會發生；補一個測試守住，處理方式見第 11 節。
- `TodayResponse`（:295）新增 `recent_settlements: RecentSettlementsBlock`，不可為 null；`_to_response`（:556）填入。
- 既有欄位的值、筆數、順序零改動；`line` 不改。

### 4.7 零 diff
`app/playbook/engine.py`、`app/data/calendar.py`、`app/api/deps.py`、`tests/seam_helpers.py`、golden、依賴、`dev-up.bat`、CI。

## 5. 前端工作項（frontend-engineer）
路徑相對於 `apps/stock-desk/frontend/`。後端型別 commit 後再開始。
1. `app/lib/types.ts`：新增兩個型別；`PlaybookSettledLine`（:1748）加 `result_text`，`PlaybookTodayResponse`（:1854）加 `recent_settlements`。兩者在前端標為選填，以相容舊後端與 seam 的舊回應；缺欄位時不渲染，不自撰替代句。
2. 新元件 `app/playbook/RecentSettlementsBlock.tsx`：
   - 渲染順序：`heading` → `notes` → `rows` → `undated_note` → `undated_rows`；每列是 `text` 接該列 `notes`。
   - 只渲染這些字串，不得用 `kind`、`status`、`state` 或其他欄位組句，也不得在前端補狀態說明。
   - 常駐展開，不收合、不截斷、不分頁；字級與對比不低於 `text-sm`、`neutral-200`；判定結果不能只靠顏色。
   - 日期斷行比照 `CashFloorGapNotice.tsx` 的 `withNoBreakDates`。它若改變字元，逐字測試比照該元件既有測試的做法。
3. `app/playbook/SettlementPanel.tsx`：已判定清單每筆在 `line` 之後另起一段顯示 `result_text`，不加自撰的連接字或標點；字級與對比不低於同列的 `line`。未結算清單不改。
4. `app/playbook/page.tsx` 的位置（TA 裁定）：**緊接在 `<SettlementPanel>` 之後**。
   - 它在 `CashFloorGapNotice` 之後，符合 B17，常駐 2、6 的「上方」成立。
   - 「結算」區塊不會被長清單推遠，R1～R3 的指向就在它上方。
   - 12-31 那批的新區塊都在 `CashFloorGapNotice` 與歸屬語之間，兩邊插入點不重疊。
   - 各模式都渲染，包括規則集未確認與 `settlement` 為 null。
   - 既有區塊的順序與條件零改動：待賣出區塊 → 現金底線揭露 → 歸屬語 → 總覽 → 警示 → 第 1 條揭露 → 規則集確認 → 帳冊 → 部位快照 → 結算 → **新區塊**。
5. 不改 `PendingExitBlock.tsx`、`providers.tsx`、`lib/queries.ts`。

## 6. 字面
- 一律從字面附件逐字複製，含標點。v1、v2 不得引用。**不得自擬、縮寫、補字**；缺字面或放不進畫面就停下回風控。
- 區塊 `notes` 順序（RC-2493）：L3（只在 `unavailable`）→ L4（規則集未確認）→ 常駐 1（`unavailable` 時不顯示）→ L2 或專用句（`empty` 用 L2；`rows` 空而 `undated_rows` 不空用專用句）→ 常駐 2～7（任何狀態都顯示）→ B1 區塊層（任一列是 `buy_recorded` 時，只出現一次）。
- 每列 `notes` 順序：後果句 → X1 → X2。`undated_rows` 每列都帶 X1。
- 內部代號（B1、S2a、X3 等）不得出現在畫面。
- 既有禁用詞測試若誤中定稿，退回風控，不得自行改字，也不得放寬規則。

## 7. 測試（qa-automation；dev-lead 隨程式附單元測試）

### 7.1 TB 對應
檔名是建議，同一情境不得只在一處以片段比對帶過。後端新檔在 `tests/`，前端在 `app/playbook/__tests__/`。

| 測試 | 檔案 | 情境重點 |
|---|---|---|
| TB-1 | `test_playbook_recent_settlements_today.py` | 結算後連續兩次 `/today`、換新 service 實例再讀，固定時鐘下內容相同 |
| TB-2 | 同上 | SQL trace：新路徑只有一句 SELECT，在 `commit_evaluation` 的 COMMIT 之後；schema 不變 |
| TB-3 | `test_playbook_recent_settlements_read.py` | 買賣 × 成交與 MISSED 逐欄比對；指令股數大於實際動帳時仍顯示指令股數 |
| TB-4 | `test_playbook_recent_settlements_window.py` | (a)～(i) 各一案，全用固定時鐘；(h) 是性質測試，固定 seed |
| TB-5 | `..._read.py`、`..._today.py` | 空日期、壞日期、空開盤價、壞開盤價；順延與跳過不混入；只有無日期列時是 `listed` |
| TB-6 | `..._read.py` | EMERGENCY、順延、跳過、`REBALANCE`、未結算都不出現；有出清戳記的買單照列 |
| TB-7 | `..._today.py` | 規則集未確認：有列、沒有列、讀取失敗；長假；沒有寫入 |
| TB-8 | `test_playbook_recent_settlements_wording.py` | RC-2475 每個代號至少一例，完整相等 |
| TB-9 | `..._today.py` | 讀取例外、必填欄壞值為 `unavailable` 且其餘欄位正常；結算或 commit 例外照舊拋出 |
| TB-10 | `..._wording.py`、`RecentSettlementsBlock.test.ts` | RC-2495 全部；前端文字等於後端字串 |
| TB-11 | `SettlementPanel.test.ts`，加實機 | 每筆都有 `result_text`，含 EMERGENCY；區塊展開不截斷 |
| TB-12 | `test_playbook_recent_settlements_kind.py` | 15 個分支與順序；ADR 列出的四種附加情形 |
| TB-13 | `..._kind.py`、`..._today.py` | 正常動帳、已無持股、claim 後未動帳三種 `kind` 相同；S2 部分動帳 |
| TB-14 | `..._kind.py` | 列舉 `RuleId`（`models.py:52`）全部 14 個，新增未歸類就失敗 |
| TB-15 | `..._today.py`、`test_playbook_settle_on_request.py` | 兩處判定用語一致；`/today` 與 `POST /settle` 都有 `result_text` |
| TB-16 | `..._wording.py` | R1～R3 內的名稱等於標題常數；`unavailable` 時指向句仍成立 |
| TB-17 | `PlaybookPageStates.test.ts` | 新區塊在 `CashFloorGapNotice` 之後，且緊接結算區塊；`settlement` 為 null 時仍顯示 |

### 7.2 dev-lead D74 注意事項（必須照做）
1. 欄位名與 `kind` 值的禁用掃描要**區分大小寫**。欄位名 `missed` 若不分大小寫，會誤中定稿的「MISSED」。
2. 掃描只掃實際輸出的文字，不掃 JSON 鍵名，也不掃既有 `line`。「恢復加碼」只准常駐 2 整句完全相等時放行。
3. 新測試不要套用兩份既有清單：含「應」「對應」的（`test_playbook_n190_wording.py:186`），會誤中 B7；含「一定」的（`test_playbook_cash_floor_wording.py:100`），會誤中「不一定」。
4. `test_playbook_rc1716_settlement_summary.py:113-119` 要求 R1、R2 以「實際成交結果以你的券商回報為準。」結尾（RC-1722 第 5～7 條）。**這條由 RC-2491 取代**：改為逐字比對新定稿，並斷言免責句仍在句中。PR 說明要寫明取代關係。
5. 預期要更新的逐字斷言：`test_playbook_rc1716_settlement_summary.py:86-93`、`test_playbook_wording.py:968-970`、`test_playbook_settle_on_request.py:378-387`、`test_playbook_n190_wording.py:103-110`。行號取自 D74（產品線），在本分支可能不同。
6. 只准換成新定稿的逐字斷言，不得改寬鬆或刪除。逐條列「測試名稱：原值 → 新值」。**清單以外的既有測試需要改，先停下回 TA。**

### 7.3 seam（golden 不重錄，`seam_helpers.py` 零 diff）
- 新檔 `tests/golden/seam/approved/adr0051.json`：`added_keys` 登記 `recent_settlements` 與 `result_text`，內容逐字照 seam 裁定 3.2。
- 在保管者檔**末尾追加**，既有各筆零 diff：

| id | 檔 | 位置 | `before` → `after` |
|---|---|---|---|
| ADR51-D1 | `n168.json` | after_exit／today_next_day | RC1716-D1 的 `after` → R1（成交 3、未成交 0、未結算 0） |
| ADR51-D2 | `n171a.json` | after_exit／today | N171A-D1 的 `after` → R3 |
| ADR51-D3 | `n171a.json` | authored／today | N171A-D2 的 `after` → R3 |
| ADR51-D4 | `n171a.json` | authored／today_again | N171A-D3 的 `after` → R3 |

- path 都是 `["settlement","warnings",0]`，`op` 都是 `replace`；`source`、`approval` 照 seam 裁定 3.2。
- 登記、常數、逐字測試放同一個 commit。實際差異多一處或少一處，就停下送 TA。
- 另建 `test_playbook_adr0051_seam.py`，因為 T2 不比對 `added_keys`：
  - golden 三個情境以固定時鐘斷言 `recent_settlements` 完整內容；出清回應沒有這個鍵；
  - `after_exit.today_next_day` 三筆 `result_text` 精確值，其他回應的已判定清單為空；
  - `result_text` 只出現在 `settlement.settled` 的列內。
- `claim_directive` 自己取系統時間寫 `settled_at`，不受 service 的時鐘控制。固定日期的測試要在測試端替換該時間來源，不得為此改 `store.py`。

### 7.4 檢查
後端 ruff、format、mypy、pytest 全套；前端 typecheck、test、build；CI 全綠。交件附指令、HEAD SHA 與結果。

## 8. 和 12-31 那批的分工
12-31 那批有例外（RC-2602），可以先於 PR-1 合併；PR-B 沒有。PR-B 不得夾帶那批的任何字面，反之亦然。

| 情形 | 誰重做 | 重做什麼 |
|---|---|---|
| 那批先合（較可能） | PR-1 先併入新基底，依 RC-2602 重做全套、CI、revert 演練、字面核對；PR-B 再併入更新後的基底 | PR-B：解 `wording.py`、`service.py`、`api/playbook.py`、`types.ts`、`page.tsx` 衝突；核對區塊順序；`n168.json` 保留對方各筆，把 ADR51-D1 排到最末；重跑 seam、全套、CI；qa-reviewer 確認合併差異；補多個區塊疊在一起的實機畫面 |
| PR-B 先合 | 12-31 那批 | 同上的合併工作由那批做；它在 `n168.json` 的登記接在 ADR51-D1 之後；它的實機畫面要含新區塊 |

- 同一位置已登記過差異時，後者的 `before` 必須是套用前面各筆之後的值（E-38），合併後要重新核對。
- E-34 的上限是每檔 3 案。ADR51-D1 是 `n168.json` 第 2 案，那批若也登記就是第 3 案，達到上限；再有下一案前先回 TA。
- 衝突解法若動到任一定稿字面，停下送風控。
- PR-1 的更新步驟送給 CEO 之後、他回報之前，兩者都不得合併。
- dev-lead 估後合的一方要多約 0.5 個工作天。

## 9. 驗收與合併前條件

### 9.1 完整驗收（資料日期與狀態標示、警示，不適用簡化）
- qa-reviewer 逐條檢查 B1～B17，並人工核對掃不到的禁用寫法（RC-2473、RC-2478 共 26 條）。
- qa-e2e 實機驗收，用拋棄式 DB，不碰 CEO 的帳冊。需要代跑時依 `e2e-fallback`，由 qa-automation 執行、qa-e2e 判定。畫面至少要有：
  1. 一般清單：買單成交與 MISSED，停損、停利、減碼賣單；
  2. 每一種 `kind` 都看得到（可合併在少數幾個 DB）；
  3. 重新整理、切走再切回、隔日開頁後，結果仍在；
  4. 超過期間的列不再出現，起訖日期正確；
  5. `empty`；只有無日期列；有日期與無日期並存；沒有開盤價；
  6. 讀取失敗：只有這個區塊顯示失敗，頁面其他部分正常；
  7. 規則集未確認：有列、沒有列；
  8. 「結算」區塊逐筆標示，含全部出清的賣出；重新整理後全部出清那筆消失，和常駐 5、R4 丙的說法一致；
  9. R1、R2、R3 三句，以及它們指向的名稱等於區塊標題；
  10. 375px 寬與桌面寬：長字串不截斷、不重疊，批次與日期讀得到；
  11. 和 `CashFloorGapNotice`（12-31 那批已合併時，也含它的各區塊）同頁的整頁版面。
- 風控實機終核（RC-2491）。

### 9.2 合併前全部成立
1. ADR-0051 為 accepted（已成立）。這只核可範圍，不是同意開合併申請或合併；要開合併申請，由 coordinator 依既有流程取得 CEO 同意。
2. PR-1 已合併，CEO 已更新並回報完成；PR-A 已通過驗收並合併。
3. 分支已併入最新產品線，以下各項都在最終 HEAD 成立。
4. qa-reviewer 無 `BLOCKING_ISSUES`，紀錄落檔 `work/reviews/`（含 `結論:PASS`）；Codex 不可用時註明降級。
5. qa-e2e 通過；風控實機終核通過；CI 全綠。
6. **風控書面確認 ADR51-D1～D4 四處既有揭露的改變。** RC-2491 核可的是字面，不能代替這一項。
7. TA 確認 seam 實際差異與核准內容一致，不多不少。
8. 第 11 節標「合併前」的項目已有結論。
9. PR 說明寫明：RC-2491 取代 RC-1722 的結尾規則；全部出清的賣出結果仍會消失；不更正帳冊；不代表可以恢復加碼。
10. 上線後給 CEO 的通知已起草並送風控審（RC-2497），不得寫成可以恢復加碼。

### 9.3 回滾
沒有遷移，以 revert 退回 PR-B 即可，不必還原 DB。字面、欄位、seam 登記要一起退。退回後「結算結果會消失」的缺口回來，當天告知風控與 coordinator。

## 10. 流程規則
1. 先寫派工單進 `work/dispatch/` 並 commit，才派工；prompt 寫明範圍與 token 預算。
2. 建議派工順序：dev-lead 後端與單元測試 → frontend-engineer → qa-automation 補齊 TB 與 seam → qa-reviewer → qa-e2e。同一時間只有一個 agent 寫這個分支。
3. agent 邊做邊 commit 存檔點，**不 push**；由 coordinator 推送 feature 分支。
4. 建議的 commit 切法：型別與純函式；store 讀取；字面、seam 登記與逐字測試（同一個）；service 與 API 組裝；前端；其餘測試。
5. 不 force push、不 rebase、不 amend。
6. 不讀 `.env*`；不碰 `apps/stock-desk/backend/data/*.db`，測試一律用 `tmp_path`。
7. commit 用繁中 Conventional Commits；程式與註解用英文；文件與 commit 不寫模型 ID。
8. **立刻停下回報的情形**：要改判斷邏輯或引擎輸入；要改資料表；字面和程式事實不符；seam 差異不是四處；清單外的既有測試要改；基底 SHA 不符。

## 11. 待決事項

| # | 事項 | 誰決定 | 期限 |
|---|---|---|---|
| 1 | 全部出清的賣出若被判定未成交，沒有核可字面。TA 建議：程式明確拋錯，不套用 R4 乙，並以測試證明現行走不到 | 風控確認 | API 組裝 commit 前；沒有答覆先照建議做，合併前要有結論 |
| 2 | 2027-01-01 起買單「先不照著買」，比暫停加碼更嚴。常駐 7「買進仍照頁面上方的暫停加碼做法」是否仍足夠 | 風控 | 合併前；不擋開工 |
| 3 | 新區塊放在「結算」之後（第 5 節第 4 點），位置偏頁尾 | TA 已裁定；風控實機終核時可提出異議 | 合併前 |
| 4 | PR-1 的合併方式（merge commit 或 squash） | coordinator | PR-1 合併前 |

## 12. 估計
dev-lead 2027-01-02 估計約 2 個工作天（樂觀 1，保守 3～4），已含審查一次退件；這裡的工作天是 agent 接續執行，不是人力工作天。最費工的是 TB-4 與 TB-12。
上線時間主要取決於第 9.2 節第 2 點。dev-lead 反推 CEO 回報 PR-1 更新完成的建議最晚日是 2027-01-19，01-20 已無緩衝。

=====

## 待決事項（給 coordinator）
四項已寫在任務單第 11 節，**都不擋開工**：
1. **風控**：全部出清的賣出若判定未成交，要怎麼處理。沒有核可字面，現行程式走不到。
2. **風控**：常駐 7 和 01-01 起「買單先不照著買」放在一起，會不會讓人以為只有暫停加碼這一項限制。RC-2600 改定稿 5 時處理過同類問題。這是我提出的疑慮，不是風控已有的裁定。
3. **風控可異議**：新區塊的位置我定在「結算」之後，ADR 只要求在 `CashFloorGapNotice` 之後。
4. **coordinator**：PR-1 用 merge commit 還是 squash。PR-B 疊在 PR-1 上，squash 會造成重複衝突，建議 merge commit。

另有兩件登記事項：
- ADR-0051 檔頭狀態已是 accepted，但「決策者」仍寫「CEO：尚未核可」。請 tech-writer 更正。
- 12-31 那批若也登記 `n168.json`，就達到 E-34 每檔 3 案的上限。請轉知負責那批的人。

## 沒有驗證到
- 沒有執行任何指令或測試，全部是讀檔判斷。「會變紅的測試」與 seam 追加都沒有實跑。
- 基底 `f2bb3427` 是從 git ref 檔確認的，本機與 origin 的紀錄相同。後端行號讀自 PR-1 的 worktree，沒有確認該 worktree 是否有未 commit 的改動。
- 前端行號讀自目前的產品線工作目錄，沒有和 PR-1 分支比對；ADR-0049 任務單寫 PR-1 前端產品碼零 diff。
- D74 列的既有測試行號是產品線的，沒有逐一在 PR-1 分支重新定位。
- 追蹤清單中 D74 那兩列太長，Grep 沒有顯示內容；我改讀 D74 交件原檔。清單若另有補充，請 coordinator 核對。
- 沒有讀 RC-2477～2482 原文，26 條禁用寫法中第 26 條以 ADR-0051 的轉述為準。
- `withNoBreakDates` 的實作沒有讀到，不確定它會不會改變字元，所以任務單寫成條件句。
- E-34 的 3 案上限引自我 2026-12-28 的裁定，這次沒有重讀 E-34 原文。

相關檔案：
- `/home/user/AICompany/docs/adr/0051-stock-desk-排程台today常駐揭露近期結算結果.md`
- `/home/user/AICompany/work/reviews/2026-12-28-PRB字面附件最終版與逐字審-RC2491起-風控.md`
- `/home/user/AICompany/work/reviews/2026-12-28-PRB最終字面改字句核對-dev-lead.md`
- `/home/user/AICompany/work/reviews/2026-12-28-買進側保護評估與ADR0052草案及seam裁定-tech-architect.md`
- `/home/user/AICompany/work/reviews/2027-01-02-定稿5第二版與1231批例外及日期更正-RC2600起-風控.md`
- `/home/user/AICompany/work/reviews/2027-01-02-PRB與0122同批工期估計-dev-lead.md`

---

## 第二次回報

我已先交件，以下是增補。請把「第 13 節」接在任務單全文最後；它和前文不同時，以第 13 節為準。

**先更正一處**：我原稿第 8 節把 `n168.json` 的上限寫得太寬，說第 3 案仍可追加。這次重讀 E-34 第 6 點原文是「達 3 案時，停止使用本條」，所以第 3 案本身就不能直接追加，已在 13.4 改正。

=====

## 13. 依 RC-2609、RC-2610 的增補

依據：`work/reviews/2027-01-02-CEO核可ADR0051後的字面與順序-RC2607起-風控.md`。本節和前文不同時，以本節為準；取代第 8 節的 E-34 上限那一點，以及第 9.2 節第 6 點。

### 13.1 現在可以做與不可以做（RC-2609）
**可以做**
- 以 `feat/adr0049-stage1` 為基底開 feature 分支，寫程式、跑測試、登記 seam。
- qa-reviewer 審查、qa-e2e 實機驗收。
- 推送 feature 分支（由 coordinator 推送，agent 不 push）。

**不可以做**
- 推送或合併到 `product/stock-desk`。PR-A、PR-B 都不給例外；不得以「CEO 已核可」為由提早。
- **先替 PR-B 開合併申請**，草稿也不行。它的內容包含 PR-1，先開等於繞過還沒有回覆的合併申請題。等 PR-1 合併後再開。
- 請 CEO 用 feature 分支試看。
- 改動 RC-2491 附件的任何一字，含標點。

**「全部出清」**
- 不得順便做進新區塊。
- 仍要照 ADR 做兩件事：常駐 5 寫明它不在清單內；「本次結算」逐筆標示（R4 丙）。

PR-1 若因首次啟動的結果而改動，PR-B 要重新對齊，重做受影響的測試與審查。

### 13.2 合併前五項條件（RC-2609，全部成立）
1. PR-1 已合併，CEO 已回報更新完成。
2. PR-A 已合併。
3. 最終 HEAD 的全套測試與 CI 全綠，qa-reviewer 通過。開合併申請之前的本機全套結果，不能代替 CI。
4. qa-e2e 通過。先前的實機結果，只有在合入最新基底後，產品碼、字面與版面都沒有改變時才能沿用，並由 qa-reviewer 書面確認；有變就補驗。
5. 風控對 ADR51-D1～D4 的確認仍有效（見 13.3）。

第 9.2 節其他各點照舊，和這五項同時適用。

### 13.3 四處既有揭露改變的確認（RC-2610）
- 風控已在 RC-2534 附條件確認 ADR51-D1～D4。條件是 seam 裁定第 3.2 節「核准」所列四點全部成立，而且字面沒有再改。現在要補的是**實作後的核對**，不是重新核可。
- **時點**：qa-reviewer 在 feature 分支判 PASS 之後、合併之前，由 coordinator 送風控。
- **要送的六項資料**：

| # | 資料 | 準備者 |
|---|---|---|
| 1 | 實際差異清單：情境、回應、路徑、`before`、`after` 原文，恰好四處。多一處或少一處，先送 TA | qa-automation |
| 2 | `n168.json` 一筆、`n171a.json` 三筆的登記原文，以及既有各筆零 diff 的證據 | qa-automation |
| 3 | golden 與 `seam_helpers.py` 零 diff 的證據 | qa-automation |
| 4 | `approved/adr0051.json` 的內容，以及 `recent_settlements`、`result_text` 精確值測試的結果 | qa-automation |
| 5 | 對 RC-2491 附件的逐字比對結論 | qa-reviewer |
| 6 | 分支、commit 與基底 commit | coordinator |

- **第 2 項的檢查方式**（比照 E-36）：每個保管者檔以 `git diff -U0` 看，`-` 開頭的內容行恰好 1 行，就是最後一個既有物件的結尾 `}` 改成 `},`；其餘都是末尾新增。
- **之後換基底**：四處的 `before`、`after` 都沒有變，由 qa-reviewer 書面確認即可；任何一處改變，重新送風控。

### 13.4 `n168.json` 的追加順序（TA 排定）
**上限**
- E-34 第 6 點：同一個保管者檔追加的發起案「達 3 案」時，停止使用追加方式，改由 TA 評估是否以 test-only PR 修改機制。
- 已有 1 案（RC1716）。PR-B 在自己的分支上是第 2 案，**可以照常登記，不擋開工與審查**。
- 12-31 那批若也登記在這個檔，兩者中**後合併的一方是第 3 案，不得直接追加**。

**順序：依實際合併先後，不預留位置**

| 情形 | 先合的一方（第 2 案） | 後合的一方（第 3 案） |
|---|---|---|
| 12-31 批先合（較可能） | 它的各筆接在 RC1716-D1 之後 | PR-B：停下，等 TA 書面裁定 ADR51-D1 的登記方式，才可合併 |
| PR-B 先合 | ADR51-D1 接在 RC1716-D1 之後 | 12-31 批：停下，等 TA 書面裁定 |
| 12-31 批不需要登記在 `n168.json` | 不觸發上限 | PR-B 照第 7.3 節追加 |

- 同一案的多筆差異算一案，必須在同一個 PR 內連續追加，不得拆開或穿插。
- 雙方都不得改動對方或既有各筆的內容與順序。合併衝突時，先合的一方原樣保留。
- 12-31 批的各筆仍須有自己的 TA 逐 id 核准與風控確認，本節不代替。
- `n171a.json`：PR-B 是第 1 案，不受影響。12-31 批若也要登記在這個檔，同樣先送 TA。

**提前處理，避免卡在合併前**
1. 12-31 批的 dev-lead 算出 seam 差異後，立刻把清單（檔、情境、回應、路徑）送 TA。
2. 清單含 `n168.json` 時，TA 隨即評估第 3 案的做法並出書面裁定，不等先合的一方合併。
3. 裁定若需要修改 seam 機制，走獨立的 test-only PR。PR-B 與 12-31 批都不得自行改 `seam_helpers.py`。

=====

## 待決事項（更新）
- **新增**：`n168.json` 第 3 案的登記方式，由 TA 裁定。需要 12-31 批先交差異清單。只擋後合的一方合併，不擋 PR-B 開工。
- **原四項不變**。RC-2607～2612 沒有回答第 1 項（全部出清判定未成交）與第 2 項（常駐 7 和「買單先不要照著買」並列是否足夠），仍請風控確認。第 2 項若要改常駐 7，就會動到凍結附件，所以只能由風控改。
- ADR-0051 第 9 行的更正，RC-2612(d) 已排給 tech-writer，01-05 前，不必另外登記。
- RC-2612(c) 指定 TA 在 **2027-01-20 12:00（台北）前**提出「全部出清」結果的預估日期與前提，並說明 ADR-0039 群組 B 改用台北日期的做法。請 coordinator 另開派工單，並先請 dev-lead 估工期。

## 沒有驗證到
- 12-31 批實際要登記幾處、是否一定落在 `n168.json`，還沒有清單。我只用搜尋確認該檔有 5 行含「照常評估」，沒有逐筆判斷。
- E-34 原文讀自 `work/reviews/2026-11-03-ADR0035補充四與N171評估-tech-architect.md` 釐清八。
- 沒有查推送 feature 分支時會不會自動跑 CI；任務單以合併申請上的 CI 為準。
- 沒有執行任何指令或測試。

---

## 第三次回報（依後端第一段交件的裁定）

三項都裁定，dev-lead 可以接著做 service 與 API。下面 `=====` 之間可直接貼為第 15 節。

=====

## 15. 依後端第一段交件的裁定（tech-architect，2027-01-02）

依據：`work/reviews/2027-01-02-PRB後端第一段交件-dev-lead.md`，分支 @ `aec578f0`。本節取代第 13.3 節「第 2 項的檢查方式」，並增補第 7.2 節第 5 點。

### 15.1 清單外的既有測試：核准修改
`tests/test_playbook_wording.py` 的 `test_the_settlement_summary_states_the_rule_and_no_date` 列入第 7.2 節第 5 點清單，照 dev-lead 的建議改：
1. 第 441 行片段換成新定稿的對應片段。
2. 第 444 行的 `endswith` 改為兩個斷言：免責句在句中恰好一次；以 `executed=1, missed=2, pending=3` 代入後，整句完整相等。期望值取自風控附件或寫成完整字串，**不得由 `wording.SETTLEMENT_SUMMARY` 自己產生**。
3. 第 442、443 行零 diff。docstring 的依據由 RC-1730-A 改為 RC-2491 R1，RC-1733（沒有日期）保留。
4. PR 說明把它和 `rc1716` 那組並列，寫明 RC-2491 取代 RC-1722 的結尾規則。

**同類情形的處理**：之後再發現清單外的既有測試變紅，下列三點全部成立時可以直接改，不必停下，但要在交件逐條列出「原值 → 新值」：
- 變紅的唯一原因，是它鎖著四個結算常數（第 4.5 節）的舊字面；
- 新斷言和定稿完整相等，不比原斷言寬鬆；
- 沒有刪除任何斷言，也沒有動到非字面的斷言。

有一點不成立，照舊停下回 TA。

### 15.2 保管者檔的檢查方式（取代「`-` 行恰好 1 行」）
不再用 `-` 行數當通過條件；0 行或 1 行都可能是正確的末尾追加。改為以下四點全部成立，兩個檔各查一次：
1. 解析 JSON 後，基底的 `deltas` 等於新檔 `deltas` 的前段，逐筆、逐欄、順序都相同。
2. `owner`、`added_keys`、`filled` 和基底完全相等，最外層沒有新增或減少鍵。
3. 多出來的恰好是核准的各筆，順序一致：`n168.json` 是 ADR51-D1；`n171a.json` 是 ADR51-D2、D3、D4。
4. `git diff -U0` 若有 `-` 行，只能是最後一個既有物件的結尾 `}`；不得有重新排版或其他改動。

比對的基底是合併目標的最新 commit，要寫在證據裡。送風控的第 2 項資料改附這四點的結果。

### 15.3 分支內的兩份風控裁定檔：保留
1. 保留在 `work/reviews/` 的原路徑，供測試重讀。不得改從 worktree 以外的絕對路徑或網路讀取，也不得另存到別的路徑。
2. **產品線的版本是唯一正本**，分支上的是逐位元相同的複本。分支不得編輯這兩份，包括排版與註記。
3. 正本有更新時，coordinator 通知 dev-lead，以獨立 commit 整份同步，並重跑逐字測試。測試變紅就表示字面有改，照新定稿處理，不得放寬測試。
4. 合併衝突時一律取產品線版本，再重跑逐字測試。
5. 合併前，qa-reviewer 確認兩份和產品線最新版逐位元相同，並寫進審查紀錄。

=====

## 理由
1. **第 1 項是同一個原因。** 該測試鎖的就是 `SETTLEMENT_SUMMARY` 的 RC-1730-A 舊句，和 `rc1716` 那組相同，是 D74 漏列。改成整句相等比原本更嚴。期望值不能取自常數本身，否則常數改錯也會通過。另外開放同類情形，是避免每漏列一筆就停一次。
2. **第 2 項是我寫錯了條件。** 我沿用 E-36 的寫法，但同樣是末尾追加，git 可以顯示成純新增。真正要守的是「既有各筆不變、只在末尾追加」，解析後比對才直接。這只更正本任務單，不改 E-36 原文。
3. **第 3 項保留成本最低。** 測試要在 CI 和乾淨的 checkout 都能跑，裁定檔就必須在 repo 內；既有逐字測試也是這樣讀的。兩邊內容相同時，合併不會有內容衝突；不同時，衝突正好提醒字面有變。

## 沒有驗證到
- 沒有跑測試或 git 指令；0 行的結果採用 dev-lead 的實測。
- 兩份裁定檔沒有逐位元比對，只確認 RC-2491 附件的增修註記在兩邊相同。
- 我讀了該測試與 `approved/` 的差異順序，沒有審其餘實作；這不代表 `aec578f0` 通過審查。

---

## 第四次回報（徽章改字確認、TB-13、RC-2623 分工）

結論：徽章改字放進 PR-B，**不必增修 ADR-0051，也不必退回風控**。TB-13 不算衝突。RC-2623 已收到，分工如下。

=====

## 16. 依 RC-2622、RC-2623 的裁定（tech-architect，2027-01-03）

依據：`work/reviews/2027-01-03-跨年測試失敗與字數上限及兩項旁支-RC2619起-風控.md`

### 16.1 帳冊列狀態徽章：書面確認
**確認：這屬於 ADR-0051 決策 11 的一致性要求，不必增修 ADR。**
- 決策 11 的條文只點名「本次結算」清單與新區塊，沒有寫到帳冊列徽章。但三處顯示的是同一個 `status`，也就是同一個帳冊判定結果；用語不一致，就達不到決策 11 要的效果。
- 這次只換兩個顯示字串，不改判定、動帳、API 欄位、資料來源或模組邊界，也不牴觸 B2、B4、B15。B4 的「前端不自行組句」管的是新區塊；徽章維持既有的前端對照表，不改成後端欄位。

**實作約束（frontend-engineer，送 qa-reviewer 前完成）**
1. 只改 `frontend/app/lib/playbookView.ts` 的 `DIRECTIVE_STATUS_LABELS` 兩個值，逐字如下；`待結算` 不變：
   - `executed`：`成交` → `帳冊判定成交`
   - `missed`：`未成交（MISSED）` → `帳冊判定未成交（MISSED）`
2. 該對照表上方的註解若仍引用舊結算句，一併更正。`DirectiveLedger.tsx` 的結構、樣式與顯示條件零 diff；375px 下若有問題，停下回報，不得縮寫。
3. 獨立 commit，不和其他前端改動混在一起。
4. 既有測試只授權改 `playbookView.test.ts:167-168` 的期望值，交件列「原值 → 新值」。其他既有測試變紅就停下回 TA；第 15.1 節的「同類情形」不適用於徽章。
5. 新增一個跨端測試：前端這兩個字串和後端 `JUDGED_STATUS_LABELS` 逐字相同。必須實際讀取兩端的值，不得在測試裡各抄一份再比對；任一端單獨改字都要變紅。
6. qa-e2e 補看 375px 下的徽章換行，並確認同一頁的帳冊列、「結算」區塊與新區塊用語一致。

### 16.2 TB-13 的用語
不算 ADR 與字面衝突。ADR 的「可能已減少」是語意約束：可以說可能，不得斷言「已減少」。ADR-0051 也寫明該檔不含畫面字面的定稿。測試以風控定稿「帳冊可能已依這筆減少股數」做完整相等比對，並保留「已減少股數」為 0 的掃描。

### 16.3 `execution_date` 損壞（RC-2623）
- 不在 PR-B 範圍，PR-B 不得順手修。
- PR-B 的交件、PR 說明與審查紀錄，不得寫「任何損壞都會顯示 `unavailable`」。正確說法是：`/today` 其他部分載入成功，而新區塊自己讀取或組裝失敗時，才顯示 `unavailable`。
- 三題另案回答，不列為 PR-B 的合併條件。若判定 PR-1 必須先修，PR-B 隨新基底重新對齊。

=====

## RC-2623：確認收到與分工
期限是 **2027-01-12 前**書面回答。請 coordinator 另開派工單，建議如下：

| 題 | 主責 | 做什麼 | 建議交件 |
|---|---|---|---|
| 1 會不會產生損壞日期 | dev-lead | 查正常寫入、升級、還原備份三條路徑；用 `tmp_path` 重現整頁失敗 | 01-07 |
| 2 產品線還有哪些讀取會同樣失敗 | dev-lead 列清單，TA 複核 | 逐一列出讀取點、是否含已結算列、失敗的影響範圍；產品線與 PR-1 分開列 | 01-07 |
| 3 修法 | TA | 依前兩題出方案比較與約束；dev-lead 估工期 | 01-11，留一天合併成一份送風控 |

- **第 1 題一旦是「有可能」，dev-lead 當天回報，不等 01-07**，因為 PR-1 合併前必須先修，並立即送風控。
- 第 3 題我會先判斷要不要新的 ADR。「買進停止」會改變買進結果，可能落入 ADR-0034 J-6，也就是需要自己的 ADR、風控審查與 CEO 核可。現在還沒有結論，請先不要把它排成單純的錯誤修正。

## 沒有驗證到
- 只讀檔，沒有跑測試。徽章在 375px 的換行沒有看過。
- 我只搜尋了相關字串，沒有找到其他鎖住徽章舊字的測試；實際以跑測試為準。
- `execution_date` 損壞導致整頁失敗，採用 dev-lead 與風控的說法。我只確認 PR-B 工作區的預留查詢確實包含已判定成交的買單，沒有重現。
