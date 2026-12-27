# ADR-0049 PR-1：依風控 RC-2443／RC-2444 更新的裁示（已作廢：RC-2444 的 A、B 已由 RC-2448 取代）

- 審查者／交件者：tech-architect
- 日期：2026-12-27
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

> **coordinator 註記（2026-12-27）：本檔依風控已撤回的 RC-2444（定稿 A、B）撰寫，寫於 TA 收到 RC-2448 之前，不得用於任務單或派工。以 RC-2448 與 TA 之後的更新版為準。其中「新發現的同類問題」（買單有批次號但帳冊沒有那一批時 `_settle_batch_line` 什麼都不寫）仍須登記與送風控。以下為 TA 原文，未改動。**

# ADR-0049 PR-1：依風控 RC-2443／RC-2444 更新的裁示（取代我上一版第 1、3 節與「對實作的約束」）

依據是讀碼，沒有執行指令。行號是 worktree 目前的內容，請以內容定位。

## 評估摘要
1. **A、B 與 ADR-0049 相容，採用；我上一版的甲、乙作廢。** 不需要新 ADR，也不改 D1～D13。任務單要補登（第 1 節）。
2. **全部出清那一處的 B 留在本 PR。** `PlaybookService.emergency_exit` 可以維持零 diff，所以不移到階段二。
3. **有一處和風控舊裁示相衝，要風控補一句確認。** 不擋 dev-lead 開工，合併前要有：
   - 2026-11-04 第 3 點 (a) 規定「只要 message 含 W-B1p，W-B1p 前面就必須緊接 W-B1」；RC-2444 要求 B 插在兩者中間。
   - 我依較新、較具體的 RC-2444 裁定。例外只限「清單中有沒有批次號的買單」；其他情況 (a) 照舊。
4. **B 的「只出現一次」我解讀為每個清單一次。** 凍結期間，W-B6 和 `SAME_DAY_EARLIER_ENTRY_NOTE` 可能各有沒有批次號的買單。這時兩句後面各接一句 B，筆數各算各的，因為「上述買進指令」指的是前一句的清單。請風控一併確認。

## 1. 任務單補登文字（請 coordinator 貼入）

**貼在 3.5 節末尾：**

> - 沒有批次號的買單（風控 RC-2444；TA 2026-12-27 核准，為第 5 節「不得改其他字面」的例外）。新增兩個常數，字面見風控 RC-2444 定稿 A、B，逐字含標點：
>   - `SAME_DAY_EARLIER_ENTRY_ITEM_NO_BATCH`（定稿 A）：`batch_no` 是空值時，取代 `SAME_DAY_EARLIER_ENTRY_ITEM` 的清單項目；
>   - `PENDING_ENTRY_NO_BATCH_NOTE`（定稿 B）：清單中有一筆以上沒有批次號時，緊接在該清單所屬句子之後，每個清單輸出一次。
> - 例外只准動以下各處：
>   - `wording.py`：上述兩個常數；一個組出 B 的函式；`ExitEntries` 末尾新增一個有預設值的筆數欄位；`exit_entry_notes`；相關註解與 docstring；
>   - `service.py`：`_entry_item`、一個計數 helper、`_pending_entry_frozen_notes`、`same_day_warnings` 組出 `SAME_DAY_EARLIER_ENTRY_NOTE` 的那一段、`_exit_entries`。
> - 三個主句（`SAME_DAY_EARLIER_ENTRY_NOTE`、`PENDING_ENTRY_FROZEN_NOTE`、`EMERGENCY_EXIT_PENDING_ENTRY_NOTE`）與 `SAME_DAY_EARLIER_ENTRY_ITEM` 一字不改；`{entry_count}` 照算全部筆數。

**3.4 節「零 diff」那一行後面加：**

> `emergency_exit` 的零 diff 指 `PlaybookService.emergency_exit` 方法本體。它呼叫的 `_exit_entries`，可依 3.5 節的例外修改。

**6.2 節 T-13 加：**

> RC-2444 的測試，見 TA 2026-12-27 更新裁示第 3 節。

## 2. 全部出清的 B：留在本 PR

| 函式 | 變動 |
|---|---|
| `PlaybookService.emergency_exit` | **零 diff**，它已經把 `entries` 整包傳給組句函式 |
| `_exit_entries` | 多填一個筆數欄位 |
| `wording.ExitEntries` | 末尾加 `no_batch_count: int = 0`；有預設值，既有測試的建構不用改 |
| `wording.exit_entry_notes` | 在 W-B1 之後、W-B1p 之前插入 B |
| `emergency_exit_message` | 程式零 diff，只更新 docstring 的順序說明 |
| `commit_emergency_exit`、`plan_emergency_exit`、鎖內讀寫、賣出列、解凍日 | 零 diff |

- C49-19 的必須零 diff 清單不含出清組句，所以沒有牴觸。
- ADR-0034 C-B5 要求 message 只能附加句子、不改三個分支模板，這裡符合。
- **不移到階段二的理由：** 移走的話，出清回應會保留一句已知不實的說明。變動只在組句，不碰賣出邏輯，延後的風險比較大。

## 3. 給 dev-lead 的最小修法與測試

### 修法
1. 新增常數 A、B。
2. `_entry_item`：`batch_no is None` 時用 A，否則照舊。
3. 新增計數 helper（例如 `_no_batch_count(lines)`），計算清單中 `batch_no is None` 的筆數。
4. `wording.py` 新增一個組句函式，比照 `same_batch_note`：筆數為 0 時回傳 `None`。三處共用，不得各寫一份。
5. 三個插入點：

| 位置 | 順序 |
|---|---|
| `/today` 凍結期間 | W-B6 → **B** → W-B1d → ENTRY →（ENTRY 自己的）**B** → W-B6b |
| `/today` 其他模式 | ENTRY → **B** → W-B6b |
| 全部出清 | W-B1 → **B** → W-B1p → W-B1d → W-B1b |

`/today` 的 B 是 `warnings` 中獨立的一筆，出清的 B 接在同一個 message 字串裡，都沿用各處現有做法。兩個 G1 擋下類清單和 W-B3 不加 B。

### `{no_batch_count}`
- **來源：** 和所屬主句的 `{entry_items}`、`{entry_count}` 同一份清單，也就是已依 K1 去重、已排除其他句子列過的那一份。不得另外讀 DB，不得取自 `cash_floor`，也不得從字串反推。
- **格式：** 半形整數，不補零、不加千分位，和 `{entry_count}` 相同。
- **已知限制：** 同一代號、規則、預定執行日的多筆無批次號買單，會依 K1 合併成一筆，和 `{entry_count}` 口徑一致。預留金額仍逐列計算，不受影響。

### 測試清單
**沒有批次號的買單**
1. **一般模式：** 執行日與本次評估同一天、`batch_no` 是空值、缺限價帶。斷言：
   - 原因 4 用 `UNBOUNDED_ITEM_NO_BATCH`；
   - ENTRY 用 A；
   - B 緊接在 ENTRY 之後。
2. **凍結模式：** W-B6 用 A，B 緊接在後。另加一案：同時有 W-B1d 時，B 在 W-B1d 之前。
3. **兩個清單各有一筆：** 凍結模式下，W-B6 和 ENTRY 各接一句 B，筆數各自正確。
4. **全部出清：** W-B1 用 A，B 緊接在後。另加一案：同時有 W-B1p 和 W-B1d 時，順序是 W-B1 → B → W-B1p → W-B1d。
5. **有、無批次號並存：** 兩種格式都正確，該清單的 B 只有一次，筆數只算沒有批次號的，`{entry_count}` 算全部。
6. **全部都有批次號：** 三處都沒有 B，輸出和現在逐字相同。由既有測試與 seam 不改動而全過來證明。
7. **沒有 `None`：** 第 1～5 案的回應 JSON，所有字串值都沒有「第 None 批」、`None` 或空白批次。欄位的 `null` 是合法值，不算。
8. **事實測試：** 給開盤價，讓沒有批次號的買單結算成交。斷言現金與全部批次不變，下一次評估仍計入預留（D 類）。
9. **字面：**
   - A、B 逐字等於 RC-2444；
   - 納入本 PR 的禁用句掃描；
   - 另掃描 `test_playbook_entry_before_exit.py` 的 `FORBIDDEN` 清單。我讀過，A、B 沒有命中；若實跑命中，退回風控，不得改字。

**順序與規則變動**

10. **RC-2443：** 停買原因、估算句、`BUY_REFERENCE_PRICE_MISSING_NOTE` 同時出現時，順序是開頭句 → 原因句 → 估算句 → 逐檔句。沒有停買原因時，是估算句 → 逐檔句。
11. **規則變動加上缺參考價：** 只有開頭句和第 5 號，沒有逐檔句，沒有寫入買進列。風控在 RC-2442 已接受。`commit_evaluation` 的 docstring 補一句說明。

既有測試零改動，包括 `assert_w_b1p_follows_w_b1`，它的案例都有批次號，應照常通過。seam／golden 核可檔也零改動。任一項變紅就停下來回 TA。

## 4. 對實作的約束（更新版，qa 逐條檢查，全部 BLOCKING）
1. A、B 逐字等於 RC-2444，只在 `wording.py`，各一份。
2. `SAME_DAY_EARLIER_ENTRY_ITEM` 與 A 只由 `_entry_item` 使用。
3. B 只由一個組句函式產生；三處的筆數都來自同一個計數 helper。
4. `{no_batch_count}` 與所屬主句用同一份清單；筆數為 0 時不輸出 B。
5. B 緊接在所屬主句之後，位置符合第 3 節的表；每個清單最多一次；G1 擋下類清單與 W-B3 沒有 B。
6. 三個主句與 `SAME_DAY_EARLIER_ENTRY_ITEM` 零 diff；全部都有批次號時，輸出逐字不變。
7. `PlaybookService.emergency_exit`、`commit_emergency_exit`、`plan_emergency_exit`、`settle`、`_settle_batch_line`、`_settle_pending`、`rebalance`、`_unauthored_evaluation` 零 diff。
8. 不為 B 新增任何 DB 讀取、API 欄位或持鎖工作；`app/api/playbook.py` 與前端產品碼零 diff。
9. 輸出順序符合 RC-2443，並有測試鎖住。
10. seam／golden 核可檔零 diff；既有測試不因 A、B 而修改。
11. 改動只在第 1 節列出的例外範圍內，沒有順手改其他字面或重構。
12. C49-1～C49-13、C49-18～C49-21，以及上一版第 5 節的審查重點，全部照舊適用。

## 5. 要登記或確認的事項
- **風控（合併前補一句）：** 確認評估摘要第 3、4 點。
- **coordinator 登記到階段二（期限 2027-01-22）：**
  1. RC-2444 的殘留：沒有批次號的買單判定成交後，結算摘要仍算成一筆成交。
  2. **新發現的同類問題：** 買單有批次號、但帳冊沒有那一批時，`_settle_batch_line` 同樣什麼都不寫（`store.py:2028` 起），主句的「記為持有批次並扣除帳冊現金」也不成立，而 B 不涵蓋這種列。它不會顯示 `None`，也不在 T-13 範圍，所以不擋本 PR。請風控看過這個處理。
  3. `SETTLEMENT_EXIT_ITEM` 遇到沒有批次號的出清賣單，可能顯示 `None`。

送 qa 前仍要完成上一版第 4 節的五項，並在最終 commit 重跑全套。RC-1907 維持否決，過渡規則照舊。
