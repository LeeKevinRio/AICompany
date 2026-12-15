# ADR-0048：stock-desk 排程台 REBALANCE 紀錄列的資料狀態與依據資料日，取自實際被加總的持倉序列

- 狀態：accepted（CEO 2026-12-14 書面核可本 ADR 的方向：題一「季末紀錄照實標示」選「核可，照這個方向修改」；CEO 未審閱修訂一及其補充的全文；不等於 RC-1810、RC-1862 解除。範圍與限制見檔尾「轉 accepted 紀錄（2026-12-14）」）
- 日期：2026-12-11
- 決策者：
  - tech-architect（草案）
  - risk-compliance-officer：RC-1810～RC-1815 的否決範圍、處置方向與驗收條件；本 ADR 涉及的字面逐字審
  - CEO（核可；轉 accepted 需 CEO 書面核可）
- 適用範圍：僅 product/stock-desk。後端路徑相對於 `apps/stock-desk/backend/`，前端路徑相對於 `apps/stock-desk/frontend/`。
- 來源簡稱（皆在 `work/reviews/` 下）：
  - [風控-1211] `2026-12-11-RC1803觸發處置-RC1810至RC1815-風控.md`
  - [DL-1211] `2026-12-11-RC1812-1813查證與REBALANCE修正提案-dev-lead.md`
  - [TA-1211] `2026-12-11-REBALANCE方案評估與ADR0048草案-tech-architect.md`
- 與既有 ADR 的關係：
  - 補充 ADR-0040 Decision 5：rebalance 適用 TTL 內快取時，漏處理 REBALANCE 列寫死的 `"fresh"`。與 ADR-0040 Decision 15、QB-6 無衝突，理由見 Decision 2。ADR-0040 以「補充二」指向本 ADR。
  - 補充（無衝突）：ADR-0005 I-3、:324；ADR-0015 C1、C-4；ADR-0035 Decision 2（`UNKEYED_RULE_IDS`）、N172-C11；ADR-0044（`record_directives` 寫入 `td_basis` 為 NULL 不變）。
  - 不取代任何 ADR，既有 ADR 原文不改（ADR-0001）。
- 程式位置：2026-12-11 工作樹，以內容定位。全部是讀碼判定，未執行。
- 字面規則：本檔只寫識別名，不抄字面。字面由 creative-lead 起草，經 risk-compliance-officer 逐字核可。

## Context（背景）

1. 季末 REBALANCE（`service.py` 的 `rebalance`）只在已投入市值超過新 TOTAL_DEPLOY 時寫入一列 REBALANCE。這一列目前：
   - `data_status="fresh"`、`source="playbook_rebalance"` 是寫死的；
   - 沒有 `data_reason`；
   - `data_date=as_of`（執行當天的 UTC 日期）。
2. 這一列的數字（deployed、overshoot）是各持倉 snapshot 的 `close × remaining_shares` 加總。
   - 每個 snapshot 都先經過 `is_usable` 篩選，所以輸入只可能是三種：`fresh`（可能帶拼接 reason）、`backup`、`cached_stale` 且 `is_within_ttl is True`。
   - 其他情況整次拒算（`REBALANCE_BLOCKED`），不寫任何列。
3. ADR-0040 Decision 5 讓 TTL 內的快取進入 rebalance，但沒有處理寫死的 `"fresh"`。
   - N-190 之後，全部由快取算出來的數字也會被記成 `fresh`。
   - 這和 ADR-0040 QB-6（TTL 情境下指令列記 `cached_stale`）、ADR-0015 C1／C-4（命中不得改標成 FRESH）的精神相反。
   - 這是 ADR-0040 起草時的遺漏，錯在條文。
4. 風控 [風控-1211]：
   - RC-1810：否決這一列的資料狀態呈現；
   - RC-1811：處置分顯示層與後端兩層，驗收條件為 AC1～AC7；
   - RC-1812：「依據資料日」可能過度宣稱。
5. dev-lead [DL-1211] 的查證結果：
   - RC-1812 成立：`as_of` 可能比被加總的 bar 晚 0 到 180 曆日；多檔持倉的最後 bar 日也可能不同。
   - REBALANCE 列不會出現在 `/today` 的 `directives`（`UNKEYED_RULE_IDS`）。前端 `app/playbook`、`app/lib` 目前沒有它的使用端。
   - 實際外露的位置是 `POST /api/playbook/rebalance` 的 JSON 與 directive_log。
6. 限制：
   - ADR-0005 :324：不新增 DataStatus；
   - ADR-0005 I-3：揭露只能往悲觀方向；
   - ADR-0040 Decision 15、QB-6；
   - 照實記、N172-C11：舊列不回寫；
   - CEO 裁決七：每一列都有依據資料日；
   - 最近一次季末是 2026-12-31。

## Options（選項比較）

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| A：沿用 4 值，`data_status` 取最差，`data_reason` 逐檔列出（採用） | 不新增狀態值、不改 schema 或 API 欄位；只往悲觀方向；任一輸入是快取時，這一列記 `cached_stale` | 彙總值會遺失 ttl，這一列讀起來是「可能過時」（悲觀方向）；逐檔明細只有文字 | 低 |
| A0：只改 `data_reason`，狀態維持 `"fresh"` | 零語意變更 | 不符合 RC-1811 後端第 1 點 | 否決 |
| B1：新增 DataStatus 值 | 語意直白 | 牴觸 ADR-0005 :324；動到 `app/data/**`、`types.ts`、各個標籤映射 | 高 |
| B2：列種類欄位，或輸入明細子表 | 結構化、可查詢 | 需要 migration、另立 ADR、CEO 核可；舊列為 NULL | 中（第二階段候選） |
| R1：`data_date` 取最早的 bar 日（採用） | 回到 `Directive.data_date` 的文件語意；悲觀方向；有 EMERGENCY 列取 `snapshot.data_date` 的前例 | 舊列仍是 `as_of` | 低 |
| R1′：取最晚 | 和 `/today` 頁面的 T 一致 | 會替較舊的那幾檔多報新鮮度 | 否決 |
| R2：`data_date` 維持 `as_of`，只改標籤 | 舊列也會跟著改 | 牴觸 CEO 裁決七 | 否決 |

## Decision（決策）

1. **`data_status` 取最差。**
   - 新寫入的 REBALANCE 列，`data_status` 等於「實際被加總進 deployed 的各持倉 snapshot」中，揭露上最悲觀的狀態。
   - 排序是 `fresh` < `backup` < `cached_stale`。
   - 這個排序由 ADR-0005 I-3 與 ADR-0015 C1／C-4 決定：快取不得被標成 BACKUP 或 FRESH，所以 `cached_stale` 必須排在最上面。
   - 寫入的值永遠等於某一個輸入的原狀態，不會比任何一個輸入好。
   - 三種以外的值不會出現，因為 `is_usable` 已經擋掉。萬一出現，排序函式直接報錯，不得靜默映射。
2. **與 ADR-0040 Decision 15 的關係。**
   - Decision 15「改寫 `data_status`／`source`，或新增 `DataStatus`」禁止的是兩件事：
     - 把資料層回報的狀態，在進入指令列的途中改標，尤其是往樂觀方向；
     - 新增列舉值。
   - 推導列沒有單一序列可以照抄，不在禁止範圍內。
   - 本決策不新增值、不改標任何 snapshot，也不動 `Directive` 欄位、store、`app/data/**`、`engine.py`。
   - 不論把 Decision 15 讀成只約束 N-190 的圍籬，還是常設禁令，本決策都不違反。
   - QB-6 對 REBALANCE 列的適用：任一輸入是 `cached_stale`，這一列的 `data_status` 就是 `"cached_stale"`。
3. **`data_date` 取最早的 bar 日。**
   - 新列的 `data_date` 等於被加總各 snapshot 的 `data_date`（最後一根 bar 的日期）中最早的那一天，而且不晚於 `as_of`。
   - `execution_date` 維持 `as_of`。
   - 各檔日期不一致時，每一檔的 bar 日必須能從 `data_reason` 讀出來。
   - 取最早、不取最晚：這是一則彙總宣稱，取最早才不會替任何一檔多報。和第 1 點是同一個悲觀方向。
   - 不影響 K1、K2：REBALANCE 屬 `UNKEYED_RULE_IDS`，而且鍵只用 `execution_date`。
   - 不影響 P3：只有 P3 列會讀 `data_date`。
   - 不影響結算：無單列在寫入時就已 settled。
4. **`data_reason`。**
   - 只能由 `wording.py` 的組句函式產生。
   - 必須包含：
     - 每一檔非 fresh 的持倉：symbol 與它的狀態；
     - 每一檔帶 reason 的持倉：symbol 與 reason 原句，逐字；
     - 依第 3 點，各檔日期不一致時的日期明細。
   - symbol 依字典序排列，同一 symbol 只出現一次。同一句 reason 被多檔共用時，可以只寫一次原句，但每一檔都要被點名。
   - 字面限制：
     - 不得出現 fresh 對應的狀態標籤（AC1）；
     - 不得出現 ADR-0040 QB-13 所列的 B-1 獨有片段。
   - 全部 fresh、都沒有 reason、日期也一致時，要寫 None 還是一句正面陳述，由字面核可決定。
5. **空輸入。**
   - 沒有任何持倉 snapshot 被加總，卻仍寫入 REBALANCE 列時（需要 `cash < 0`，是否可達待 dev-lead 確認）：
     - `data_status="unavailable"`；
     - `data_date=as_of`；
     - `data_reason` 用一句核可字面，說明這一列沒有使用任何持倉收盤價。
   - 不得落回 `"fresh"`。
6. **不變的部分。**
   - `source` 維持 `"playbook_rebalance"`；
   - `Directive`、`RebalanceResult`、`playbook_directives` schema、`types.ts`、`DataStatus`、`dataStatusLabel.ts`、`engine.py`、`app/data/**`、`store.py` 全部零 diff。
7. **舊列不回寫。** 依照實記與 N172-C11，DB 裡既有的 REBALANCE 列（`fresh`、`data_reason` 為 NULL、`data_date=as_of`）保持原樣，由第 8 點的顯示層涵蓋。
8. **顯示層。**
   - 指令帳冊只用 `rule_id === "REBALANCE"` 分流，不比對 `source`、`data_reason`、`rule_summary` 的文字。
   - REBALANCE 分支：
     - 不把 `data_status` 交給任何狀態轉字樣的映射或元件，包括 `dataStatusLabel`、`DataMetaStatusBadge`；
     - 在原狀態行的位置，以不低於 `text-xs text-neutral-400` 的樣式，顯示核可後的泛稱揭露句；
     - `data_reason` 有值時，以純文字接在後面；
     - `REBALANCE_NO_ORDER_NOTE` 照常顯示。
   - 非 REBALANCE 列行為零改動。
9. **字面的位置。**
   - 泛稱揭露句是顯示時依列種類決定的文字，後端沒有使用端，所以只定義在前端 `app/lib` 的新常數，用逐字測試釘住。後端不放副本。
   - `data_reason` 的句型只定義在後端 `wording.py`。
   - 日後若後端需要輸出泛稱句，改採 ADR-0046 D-6 的「後端為準、前端鏡像、兩邊各有一致性測試」。
10. **範圍限制。**
    - 取最差、取最早的彙總規則只適用 REBALANCE 列，不得自動套用到其他列。
    - 特別是 RC-1813 的 M1 列：風控方向是「個股與指數分開標示，不混成一個狀態值」。
    - 任何新的推導或彙總列，依 RC-1811 AC7-d 送風控，並由 tech-architect 另行訂定它的狀態與日期規則。
11. **第二階段（方案 B）。**
    - 不在本 ADR 範圍。如果需要結構化、可查詢的輸入明細，優先評估「輸入明細子表」：每一列推導列對應多筆輸入，各自帶 status、source、reason、is_within_ttl、data_date。
    - 新增 DataStatus 值要修訂 ADR-0005 :324，列為最後手段。
    - 任一做法都要另立 ADR，並經 CEO 核可。

## Consequences（後果）

**好處**
- REBALANCE 列不再宣稱一個不存在的主要供應商出處，狀態與依據資料日都只往悲觀方向。
- 任一輸入是快取時，這一列就記 `cached_stale`，補上 ADR-0040 Decision 5 的遺漏。
- 不動 schema、API 欄位與 DataStatus，季末前可以完成。

**代價**
- `data_status` 對 REBALANCE 列有了專屬語意（彙總值），和單一序列列不同。讀 API 或 DB 的人必須知道這一點，本 ADR 是唯一的定義處。
- 彙總後的 `cached_stale` 不帶 ttl（`Directive` 沒有這個欄位，ADR-0040 Decision 15 第 5 小點），所以讀起來比實際更悲觀，方向可以接受。
- 逐檔明細只存在文字裡，不可查詢。
- 拼接說明很長，多檔時 `data_reason` 會很長。

**殘留**
- S-1：舊列的狀態、日期都不回寫，只靠前端泛稱句涵蓋。DB 或 API 的直接讀者仍然會看到 `fresh` 與 `as_of`。
- S-2：rebalance 對 fresh、backup 序列沒有 bar 日期新鮮度閘門，理論落差上限 180 曆日。本 ADR 只讓落差可見（第 3、4 點），不擋計算。要不要加閘門屬於產品與風控決策，另案處理。
- S-3：`as_of` 使用 UTC 日期（[DL-1211] 第 1 節補充），本 ADR 不改。
- S-4：空輸入路徑（第 5 點）是否可達，未查證。

## 附錄：對實作的約束（qa-reviewer 逐條可查）

- Z-1：`service.py` 新增一個模組層級純函式，暫稱 `rebalance_provenance`。
  - 輸入是實際被加總的 snapshot（依 symbol 去重）。
  - 輸出是 (data_status, data_date, 組 `data_reason` 所需的逐檔資料)。
  - app/ 內只有 `rebalance` 一個呼叫點。
  - 不得放在 `engine.py`、`store.py`。
- Z-2：排序常數只涵蓋 `fresh`、`backup`、`cached_stale` 三個鍵，其他值直接報錯。用單元測試證明。
- Z-3：性質或表格測試，至少涵蓋：
  - 全 fresh → `fresh`；
  - 含 backup → `backup`；
  - 含 `cached_stale` → `cached_stale`；
  - backup 與 cached 混合 → `cached_stale`；
  - 結果一定屬於輸入狀態的集合。
- Z-4：`data_date` 等於最早的 bar 日，`data_date <= as_of`，`execution_date == as_of`。測試要包含各檔日期不同的情境。
- Z-5：`data_reason` 只由 `wording.py` 的函式產生。測試要涵蓋：
  - 逐檔點名；
  - 原 reason 逐字包含；
  - symbol 排序是確定的；
  - 同一 symbol 有多個批次時只出現一次。
- Z-6：測試斷言兩件事：
  - 新 REBALANCE 列的 `data_reason` 不含 `wording.data_status_label("fresh")` 的輸出；
  - `wording.py` 對 QB-13 片段的計數維持 0。
- Z-7：空輸入路徑依 Decision 5，有具名測試；不可構造時，對 Z-1 的函式做單元測試。
- Z-8：API 回應裡的 `directives[]`，與 directive_log 寫入的 `data_status`、`data_reason`、`data_date` 一致。比照 `tests/test_api_playbook.py` 既有的 rebalance 斷言做法。
- Z-9：以下檔案零 diff：
  - 後端：`models.py`、`store.py`（含 `_MIGRATIONS`）、`engine.py`、`app/data/**`、`app/services/**`；
  - 前端：`types.ts`、`dataStatusLabel.ts`。
- Z-10：沒有任何 UPDATE 既有 REBALANCE 列的程式或 migration。
- Z-11：`source` 字面維持 `"playbook_rebalance"`；`directive_line` 零 diff。
- Z-12：前端非測試檔，只能用 `rule_id === "REBALANCE"` 判斷這一列。在 REBALANCE 分流的範圍內，不得對 `source`、`data_reason`、`rule_summary` 做字串比對。
- Z-13：已由檔尾「修訂一」的 Z-13′ 取代（RC-1847、RC-1855）。原條文與核可字面矛盾，不得據以寫測試。
- Z-14：揭露句常數只定義在前端 `app/lib`，有逐字測試；後端 `wording.py` 不出現同一句。
- Z-15：AC3：狀態行的 class 含 `text-xs text-neutral-400`（或更高對比、更大字級），`limit_note` 照常顯示；非 REBALANCE 列既有的前端測試零改動並且通過。
- Z-16：取最差、取最早的函式只有一個呼叫點（同 Z-1），沒有在 M1 或其他列被重用（Decision 10）。

## 修訂一（2026-12-11）：依風控 RC-1841、RC-1842、RC-1844、RC-1846、RC-1847、RC-1851、RC-1853～RC-1855 補強

- 決策者：tech-architect（草案）；risk-compliance-officer 確認；CEO 核可本 ADR 時一併核可。
- 來源（皆在 `work/reviews/` 下）：
  - [風控-1211b] `2026-12-11-ADR0048風控面確認與CEO問句-RC1840至RC1849-風控.md`
  - [風控-1211c] `2026-12-11-REBALANCE揭露句逐字審-RC1850至RC1857-風控.md`（核可字面以其 RC-1857 為準）
- 性質與優先序：
  - 附加在本文之後。與本文衝突時以本修訂為準；本修訂沒提到的，維持本文。
  - 取代：Z-6、Z-13、Z-14。
  - 補充：Decision 1、3、4、5、8；Z-3、Z-4、Z-5；殘留。
  - 新增：Z-17～Z-20、S-5、S-6。
  - Decision 6 與 Z-9 的零 diff 範圍不變，本修訂不需要改 `store.py`。
- 程式位置：2026-12-11 工作樹，以內容定位，行號僅供參考。全部是讀碼判定，未執行。

### M-1：讀碼現況——`rebalance` 的寫入順序與交易邊界（RC-1841）

`service.py` 的 `rebalance` 依序：
1. `_load_symbol_bars`：向資料層載入各持倉 bar。
2. `read_rebalance_inputs`：一筆唯讀交易（DEFERRED `BEGIN`…`COMMIT`），不寫入。
3. 逐批建 snapshot、經 `is_usable` 篩選並加總 deployed；有 `missing` 就回傳 `insufficient_data`，不呼叫任何 store 寫入方法。
4. 超額時建構 REBALANCE `Directive`（約 :1902–1919）。
5. `set_total_deploy`（約 :1921）：經 `_set_state` 自開連線，`with conn` 自成一筆交易並 commit。
6. 建構 `RebalanceResult`。
7. 有列時呼叫 `record_directives`（約 :1935）：另開連線，另一筆交易 INSERT。

判定：
- 第 5、7 步是兩筆各自 commit 的交易；store 目前沒有把兩者放進同一交易的方法。
- 第 5 步之後、第 7 步完成之前若有例外，會留下「TOTAL_DEPLOY 已更新、REBALANCE 列沒寫入」的半套狀態。這個窗口在本 ADR 之前就存在。
- 本 ADR 新增的報錯點（Decision 1 的排序、Decision 4 的組句、M-3 的日期檢查）若放在第 5 步之後，會擴大這個窗口，所以由 Z-18 釘住位置。

### M-2：補充 Decision 1——報錯的時點（RC-1841）

- `rebalance_provenance`（含排序與 M-3 的日期檢查）在第 3 步的 `missing` 檢查之後、第 5 步 `set_total_deploy` 之前**無條件呼叫一次**，不論是否超額。`data_reason` 的組句與 REBALANCE `Directive` 的建構也在第 5 步之前完成。
  - 無條件呼叫的理由：同一組輸入，不應因為有沒有超額而一次失敗、一次成功；TOTAL_DEPLOY 也是由同一批收盤價算出來的。
  - 呼叫點仍然只有這一個（Z-1、Z-16 不變）。
- 報錯時，這次 rebalance 不呼叫任何 store 寫入方法：TOTAL_DEPLOY 的三個 state 鍵（值、source、時間戳）不變，也不寫任何 directive 列。例外原樣往上拋，不得吞掉，也不得改成成功或 `insufficient_data` 結果。
- 「store 寫入」指 `PlaybookStore` 的寫入方法。第 1 步載入 bar 時資料層自身的快取行為不在此限：它必然發生在計算之前，而且不帶 REBALANCE 語意。
- 第 5、7 步的先後順序不變。不得改成先 `record_directives` 再 `set_total_deploy`，那會形成反向的半套狀態（列寫了新上限，上限卻沒更新）。
- 第 5、7 步之間既有的跨交易窗口不在本修訂關閉，見 S-5。

### M-3：補充 Decision 3——bar 日晚於 `as_of` 時直接報錯（RC-1842）

- 任一被加總 snapshot 的 `data_date` 晚於 `as_of`：`rebalance_provenance` 報錯，依 M-2 在任何 store 寫入前中止。不截斷、不改寫成任何其他日期，也不寫列。
- 因此寫入的 `data_date` 一定等於最早的 bar 日，而且 `<= as_of`。
- 選報錯、不選「往前截到 `as_of` 並在 `data_reason` 揭露真實日期」的理由：
  1. 核可字面的區段 C（[風控-1211c] RC-1857）宣稱本列依據資料日是所列日期中最早的一天。截斷後這句會變成不實，必須另起一則字面送審，等於把字面審重新放回關鍵路徑。另外，區段 C 只在各檔日期不一致時輸出，單檔被截時不會出現，真實日期就會被靜默吞掉。
  2. 正式路徑 `POST /api/playbook/rebalance` 不帶 `today`，`as_of` 是當天的 UTC 日期。台股（twse、tpex）某個交易日的 bar，要到該交易時段開始後才會存在，而那時的 UTC 日期已經不早於 bar 日。所以 bar 日晚於 `as_of` 只會來自資料層或時鐘的異常，正常營運走不到。對異常採「拒算不猜」，與 `rebalance` 既有的拒算原則一致。
  3. 風控在 RC-1842 已預先接受「直接報錯，比照 RC-1841 的原子性」。
- 前例 `_evaluation_data_date` 以 `min(latest, as_of)` 處理同一種異常。那是規則組的生效日期，沒有對使用者的逐字宣稱，不適用於這一列。本修訂不改那個函式。
- 代價：異常發生時，季末 rebalance 無法執行，TOTAL_DEPLOY 不重算，也不會有超額提醒，後果同 RC-1848 所列。本修訂不新增使用者字面；若 dev-lead 要把這個例外對應成使用者看得懂的訊息，該字面須另送 risk-compliance-officer 逐字審。
- Decision 5 空輸入的 `data_date=as_of` 不變。

### M-4：補充 Decision 4、5——`data_reason` 的定案（RC-1841、RC-1844、RC-1853、RC-1854）

- 句型以 [風控-1211c] RC-1857 第二部分為準：
  - 區段 A：只列非 fresh 的持倉，標籤只能由 `data_status_label()` 產生；
  - 區段 B：帶 reason 的持倉，以完整原字串分組、逐字照抄；
  - 區段 C：各檔 bar 日不一致時，列出全部被加總的 symbol 與日期。
  - 依 A → B → C 相接，只輸出有內容的區段。
- 非空條件（RC-1841，硬性）：對非空輸入，`data_reason is None` 若且唯若「全部 `fresh`、全部沒有 reason、各檔 bar 日一致」。只要有任一檔非 fresh、帶 reason，或日期與其他檔不同，`data_reason` 就非 None，而且點名該 symbol。
- 全 fresh 時的寫法（RC-1844，依 RC-1853 定案為 (b)）：
  - 寫 None，不寫任何正面陳述或備選句。本文 Decision 4 末點的「一句正面陳述」選項作廢。
  - 因此新列可能和舊列長得一樣（`fresh`、NULL、`data_date == execution_date`），分界依 M-5 登記。
- 空輸入（Decision 5）：`data_reason` 只有 RC-1857 的空輸入句，A、B、C 都不輸出。
- 本修訂不抄寫任何字面。字面只在 `wording.py` 定義，並以 RC-1857 逐字測試釘住。

### M-5：新舊 REBALANCE 列的分界登記（RC-1844 (b)）

- 分界：以實作上線後第一筆 REBALANCE 列的 `execution_date` 為界。
- 只看 `execution_date` 無法精確判定：REBALANCE 不入鍵（`UNKEYED_RULE_IDS`），上線當天可能在上線前、後各寫一列，兩列的 `execution_date` 相同。所以同時登記下列可精確比對的值：
  - 上線的 commit 與上線時間。時間用 UTC ISO 8601，與 `playbook_directives.created_at` 同格式，可以直接比較；
  - 第一筆新邏輯 REBALANCE 列的 `playbook_directives.id`、`created_at`、`execution_date`。
- 判定規則：
  - `created_at` 不早於上線時間的 REBALANCE 列是新列，更早的是舊列；
  - 第一筆新列出現後，以它的 `id` 為準：`id` 不小於它的就是新列。
- 只適用於正式環境的 DB；測試或其他環境的 DB 不套用。
- 程序：
  - 上線當下，dev-lead 回報 commit 與上線時間，tech-writer 以「登記一」附加到本 ADR 檔尾；
  - 第一筆新 REBALANCE 列出現後（只有超額時才會寫入，可能晚於上線），dev-lead 回報該列的 `id`、`created_at`、`execution_date`，再附加「登記二」。
  - 登記一完成前，RC-1844 的條件視為未滿足。
- 不得為了區分新舊列而 UPDATE 舊列或新增欄位（Decision 7、Z-9、Z-10 不變）。

### M-6：補充 Decision 8——狀態行的組成（RC-1847、RC-1851、RC-1854、RC-1855）

- REBALANCE 列的狀態行依序是：
  1. 「資料狀態」前綴：與其他列狀態行同一個元素、同一段字面、共用同一來源，不在 REBALANCE 分支另寫一份；
  2. 前端泛稱常數（RC-1857 第一部分），前綴不放進常數；
  3. `data_reason` 有值時接在後面，用空白或換行分隔（可用 `whitespace-pre-line`）。
- 不顯示其他列狀態行裡的來源段（「・來源」加 `source` 值）。`source` 仍保留在 JSON 與 directive_log（Z-11）。
- 泛稱常數一律顯示，不依 `data_status` 或 `data_reason` 的有無分流或隱藏，空輸入列也一樣（RC-1854）。
- 不得用 `truncate`、`line-clamp`、tooltip 或可收合區塊處理長度。泛稱句與 `data_reason` 的樣式都不低於 `text-xs text-neutral-400`。
- 「整列層級的狀態標籤」指由這一列的 `data_status` 對應出來的標籤，不得出現在狀態行。以下兩種不在此限：`data_reason` 內樣板 A 附屬於個別 symbol 的非 fresh 標籤，以及泛稱常數裡已核可的字樣。fresh 的標籤在整列任何位置都不得出現。
- 與 Decision 4 一致：Decision 4 要求 `data_reason` 逐檔帶出非 fresh 狀態；本點只禁止不屬於任何 symbol、由整列 `data_status` 映射出來的標籤，兩者同時成立。

### 附錄修訂：對實作的約束（qa-reviewer 逐條可查）

- Z-3、Z-5 補充：見 Z-17。Z-5 的逐字期望字串以 RC-1857 範例 1～3 與空輸入句為準。
- Z-4 補充：見 Z-19。

- **Z-6′（取代 Z-6；RC-1846）**
  - 對 `data_reason` 組句函式做性質測試或窮舉表格測試，輸入至少涵蓋：
    - 每一檔的狀態屬於 {`fresh`, `backup`, `cached_stale`}；
    - 每一檔的 reason 屬於以下三者之一：None；資料層所有可能傳進 rebalance 的 reason（由 dev-lead 整理成測試夾具）；不含 fresh 標籤的任意字串；
    - 1 檔到多檔、同一 symbol 多批次、各檔日期一致與不一致、多檔共用同一句 reason；
    - Decision 5 的空輸入。
  - 每一個輸出都斷言：不含 `wording.data_status_label("fresh")` 的輸出，也不含 ADR-0040 QB-13 所列的 B-1 獨有片段。
  - 另外斷言：夾具裡沒有任何一句 reason 含 `wording.data_status_label("fresh")` 的輸出。這條若失敗，代表 Z-5「原 reason 逐字包含」與本條衝突：停止實作該部分，退回 risk-compliance-officer 裁定，不得自行擇一。
  - 夾具要與資料層的實際定義連動（例如直接 import 常數），不得另抄一份清單。
  - `wording.py` 對 QB-13 片段的計數維持 0。
  - 不為性質測試新增測試依賴。若要引入，先由 devops-sre 查證版本、另案處理；否則用窮舉表格達成。

- **Z-13′（取代 Z-13；RC-1847、RC-1855 合併）**
  - 渲染測試涵蓋三種形態：
    - 舊列：`fresh`、`data_reason` 為 null、`playbook_rebalance`；
    - 新列：`backup`、`cached_stale`，帶樣板 A／B／C 的 `data_reason`；
    - 空輸入：`unavailable` 加空輸入句。
  - 斷言：
    - (a) 任何 REBALANCE 列的渲染結果，都不含 `dataStatusLabel("fresh")` 的輸出。
    - (b) REBALANCE 分支不呼叫 `dataStatusLabel`，也不渲染 `DataMetaStatusBadge`。
    - (c) 狀態行包含「資料狀態」前綴與核可的泛稱常數。`data_reason` 為 null 時，`data_status` 的 4 個值渲染出的狀態行文字逐字相同，證明狀態行沒有整列層級的標籤，也沒有依 `data_status` 分流。
    - (d) 新列的 `data_reason` 逐字、完整出現；其中附屬於 symbol 的非 fresh 標籤是允許的。
    - (e) 渲染結果不含 `source` 的值。
    - (f) 狀態行與 `data_reason` 的元素不帶 `truncate` 或 `line-clamp-*` class，也不放在 tooltip 或可收合區塊內。
  - 不得為了讓本條通過而修改 RC-1857 的核可字面。

- **Z-14′（取代 Z-14；RC-1846 擴大一）**
  - 泛稱常數只定義在前端 `app/lib`，有逐字測試，期望字串就是 RC-1857 第一部分；後端 `wording.py` 不出現同一句。
  - 同一個測試另外斷言：常數不含 `dataStatusLabel("fresh")` 的輸出，也不含「資料狀態」前綴。

- **Z-17（新增；RC-1841 required 一）**
  - 對 Z-6′ 的同一個輸入空間做性質測試：非空輸入時，`data_reason is None` 若且唯若全部 `fresh`、全部沒有 reason、各檔 bar 日一致。
  - `data_reason` 非 None 時：
    - 每一檔非 fresh 或帶 reason 的 symbol 都出現在其中；
    - 各檔日期不一致時，全部被加總的 symbol 都出現。
  - 至少一例經過 `rebalance` 的整合測試，API 回應與 directive_log 都看得到（同 Z-8）。

- **Z-18（新增；RC-1841 required 二）**
  - `rebalance` 內，`rebalance_provenance` 的呼叫、`data_reason` 的組句、REBALANCE `Directive` 的建構，都位於 `set_total_deploy` 呼叫之前。
  - `set_total_deploy` 與 `record_directives` 的先後不變，兩者之間不新增任何計算。
  - 測試：在會超額的情境下，分別讓 `rebalance_provenance` 與組句函式報錯，斷言：
    - 例外往上拋；
    - TOTAL_DEPLOY 的三個 state 鍵與呼叫前相同；
    - directive_log 沒有新增任何列。
  - 另一例：不超額的情境下讓 `rebalance_provenance` 報錯，斷言同上，用來驗證 M-2 的無條件呼叫。

- **Z-19（新增；RC-1842）**
  - 測試：任一檔 bar 日晚於 `as_of` 時（單檔、部分、全部三種情境），`rebalance` 報錯，而且 Z-18 的三項斷言都成立。
  - 正常情境下，寫入的 `data_date` 等於最早的 bar 日，而且 `data_date <= as_of`。
  - 既有的 rebalance 測試若有夾具的 bar 日晚於 `today`，改的是夾具，不是本規則，並在 PR 說明中列出。

- **Z-20（新增；RC-1844 (b)、M-5）**
  - 上線 PR 的說明列出 M-5 的登記程序與負責人。
  - qa-reviewer 確認上線後「登記一」已附加到本 ADR；第一筆新 REBALANCE 列出現後，「登記二」也已補上。

### 殘留補充

- S-4 補充：空輸入路徑是否可達（`cash < 0`）仍待 dev-lead 查證；若可達，依 RC-1843、RC-1854 另送風控。
- S-5（新增）：第 5、7 步是兩筆交易（M-1）。兩者之間若發生 DB 錯誤（例如 `database is locked` 超過 busy_timeout、磁碟滿），仍會留下半套狀態。
  - 這是既有窗口，不是本 ADR 造成的；Z-18 保證本 ADR 不擴大它。
  - 發生時 API 回錯誤，不是靜默。重跑時，現金未被第 5 步改動，價格沒變的話會重算出相同的 TOTAL_DEPLOY，並補寫 REBALANCE 列；但重跑回應裡的「前一值」會是已更新過的值。
  - 關閉方式：在 `store.py` 新增一個方法，以單一 `BEGIN IMMEDIATE` 同時寫入 TOTAL_DEPLOY 的 state 鍵並 INSERT 列，比照 `commit_evaluation`、`commit_emergency_exit`。這要放寬 Decision 6／Z-9 的 `store.py` 零 diff，屬另案。要不要列為季末前必做，由 risk-compliance-officer 判定，並讓 CEO 知悉。
- S-6（新增）：新列全 fresh 時 `data_reason` 為 None（M-4），DB 本身分不出新舊列，只能靠 M-5 的登記判定。登記遺失，或換到其他環境，就無法區分。

## 修訂一補充（2026-12-11）：依風控 RC-1881～RC-1888、RC-1900～RC-1909 補強修訂一

- 決策者：tech-architect（草案）；risk-compliance-officer：RC-1881～RC-1888、RC-1900～RC-1909；CEO 核可本 ADR 時一併核可。
- 風控確認：M-5′、Z-20′，以及依 RC-1900～RC-1909 改動的句子，經 risk-compliance-officer 於 `work/reviews/2026-12-14-ADR0048補充第二版確認與RC1907定級-RC1910至RC1918-風控.md`（RC-1910）確認。
- 來源（皆在 `work/reviews/` 下）：
  - [風控-1211d] `2026-12-11-ADR0048修訂一風控確認-RC1880至RC1889-風控.md`
  - [風控-1211e] `2026-12-11-ADR0048補充與S4裁定-RC1900起-風控.md`
  - [DL-1211b] `2026-12-11-ADR0048後端交件-dev-lead.md`
  - [DL-1211c] `2026-12-11-ADR0048後端M3專用例外-dev-lead.md`
  - RC-1848 的 C1～C4 原文見修訂一所列的 [風控-1211b]；RC-1862 原文見 `2026-12-11-RC1834新議題與RC1830範圍-RC1860至RC1872-風控.md`。
- 性質與優先序：
  - 附加在修訂一之後，不改本文與修訂一的既有段落。與本文或修訂一衝突時，以本補充為準；本補充沒提到的，維持原狀。
  - 取代：M-5 中「時間……可以直接比較」一句與「判定規則」（由 M-5′ 第 3、4 點取代）；Z-20（由 Z-20′ 取代）；修訂一「殘留補充」中的 S-4 補充（由本補充的「S-4 補充（RC-1906）」取代）。
  - 補充：M-2、M-3、M-4、S-5；Z-6′、Z-7、Z-14′、Z-17、Z-18、Z-19。
  - 新增：M-5′、S-4 補充（RC-1906）、Z-21、Z-22、Z-23。
  - Decision 6 與 Z-9 的零 diff 範圍不變。S-5 的關閉、S-4 的程式層拒算都另立 ADR，本補充不放寬 Decision 6、Z-9。
- 程式位置：2026-12-11 工作樹，以內容定位；工作樹可能仍在變動，未核對是否等於 `5745d7cb`。全部是讀碼判定，未執行。讀碼確認：
  - 帳上沒有 open 批次時，`rebalance` 的 deployed 為 0、`missing` 為空，會走到 `status="ok"` 的分支；
  - `RebalanceResult.status` 目前只允許 `"ok"`、`"insufficient_data"`（`models.py`）；API 的 `RebalanceResponse.status` 是 `str`，原樣轉送；前端 `types.ts` 沒有 rebalance 回應的型別；
  - `POST /api/playbook/rebalance` 呼叫 `rebalance()` 時不帶 `today`；`_load_symbol_bars` 以 `as_of` 當作 `end` 載入 bar。

### M-2 補充：組句函式也無條件呼叫（RC-1908 第 1 點）

- `data_reason` 的組句函式和 `rebalance_provenance` 一樣，在 `missing` 檢查之後、`set_total_deploy` 之前無條件呼叫一次，不論是否超額。理由同 M-2。
- 「無條件」指不論是否超額。`missing` 分支，以及 S-4 補充（RC-1906）的拒算分支（落地後），都在它之前整次拒算，不呼叫這兩個函式。
- 兩個函式各自只有一個呼叫點（Z-1、Z-16 不變）。

### M-3 補充：正式環境觸發時的程序（RC-1881、RC-1903）

- 適用範圍：正式環境的 `rebalance` 因 M-3（bar 日晚於 `as_of`）報錯。測試或其他環境不適用。
- 當天回報：dev-lead 在觸發當天回報 CEO 與 risk-compliance-officer，內容至少包括：
  - 觸發時間與 `as_of`；
  - 晚於 `as_of` 的 symbol 與各自的 bar 日（取自 `RebalanceBarAfterAsOfError` 的 `late` 欄位）；
  - 初步判斷的異常來源（資料層或時鐘）；
  - TOTAL_DEPLOY 沒有重算、也沒有超額提醒的事實。
- 後續處理比照 RC-1848 C1～C4（以 [風控-1211b] 原文為準）：
  - C1：觸發當天無法排除異常並重跑時，延後要由 CEO 書面決定，並書面確認知悉 RC-1848 所列的兩點後果（上限沿用上一季；收不到超額提醒，上限也可能比應有值寬鬆）。
  - C2：延後必須有界。
    - 異常排除後的第一個交易日內重跑。
    - 2026-12-31 季末那一次，硬上限是 2027-01-15。
    - 之後各季觸發時，硬上限由 CEO 當次書面訂定，並經 risk-compliance-officer 同意，不得無期限。原則上不晚於觸發後 15 個曆日；超過時要在書面上說明理由。
    - 到期仍未重跑成功，退回 CEO 重新裁決，不得自動續延。
  - C3：由 quant-researcher 評估延後是否可能讓上限比應有值寬鬆，以及依目前持倉估算的量級。
    - 評估完成前，先當作「可能變寬鬆」處理：CEO 採用操作規則，不依新的買進建議加碼；減碼、停損、停利賣出照常。
  - C4：重跑的那一次必須是 ADR-0048 修正後的版本，M-3 的檢查完整保留。
  - 重跑屬於實際資料執行，受 RC-1862 執行閘門與 S-4 補充（RC-1906）的過渡控制管制。
- 禁止事項：
  - 不得默默等到下一次季末再跑；
  - 不得為了讓它跑過去，臨時把這個檢查改成截斷、略過或放寬；
  - 不得以任何方式讓 `as_of` 晚於實際的 UTC 當日，包括手動指定 `today`、調整主機時鐘、改時區設定；
  - 不得手動改寫 TOTAL_DEPLOY 的 state 鍵來代替重算。
- 正式 DB 上的 rebalance 只能經由 `POST /api/playbook/rebalance` 執行（該端點不接受 `today`），不得直接呼叫 service 並指定 `today`，不論日期早晚：
  - 較晚會繞過 M-3；
  - 較早時，資料層會把 bar 截到那一天，M-3 不會觸發，卻會用今天的現金去配舊的價格（RC-1896 的時點錯配，rebalance 範圍）。
- 修正異常來源（資料層或時鐘）屬於一般修正，照常走審查流程。手動清理資料層快取裡的 bar 也屬於修正異常來源：要在事件紀錄裡寫明刪改了什麼、為什麼，並照常審查，不得當作臨時繞過的手段。
- 本補充不新增使用者字面（同 M-3 末句）。

### M-4 補充：空字串的 reason（RC-1908 第 3 點）

- 某一檔的 reason 是空字串 `""` 時，視同 None：不進區段 B，也不算 M-4 非空條件裡的「帶 reason」。
- 只含空白字元的 reason（例如 `"  "`）不視同 None，依 Decision 4 逐字照抄進區段 B，`data_reason` 因此非 None。
  - 理由：Decision 4 要求原句逐字；依 [DL-1211b]，資料層不會產生空字串，這只是防禦性的邊界。照抄不會藏掉任何資訊，只是不好看（RC-1908）。

### M-5′：補充 M-5——上線時間的悲觀定義、回滾與還原登記、時間比較（RC-1882、RC-1901）

- 誤判方向：把舊列判成新列，等於把不可信的 fresh 當成可信，這是樂觀方向的錯誤，不允許；把新列判成舊列只是比較保守，可以接受。以下規則一律偏向後者。
- 1. 上線時間的定義
  - 「上線時間」指舊版程式確認已經不可能再寫入正式 DB 的時刻，也就是所有可能寫入正式 DB 的舊版程序（API 伺服器、排程、背景工作、手動腳本）全部停止之後。不是開始部署的時刻，也不是新版開始服務的時刻。
  - dev-lead 確認舊版程序全部停止之後，才取時間；這樣取到的時間不會早於實際停止的時刻。
  - 新、舊版重疊期間寫入的列，包括新版寫入的，一律當舊列。
- 2. 回滾、重新部署與還原的登記
  - 上線後，正式環境只要有任何程序改跑不含 ADR-0048 邏輯的版本（回滾、重新部署舊版、臨時除錯版；只有部分程序也算），都附加一則「回滾登記 R-n」，分兩次附加：
    - 起：開始部署該版本的時刻（不是部署完成的時刻）、該版本的 commit、原因；
    - 訖：依第 1 點的定義，該版本程序全部停止的時刻，以及重新上線的 commit。
  - 「起」在開始部署時當場依第 4 點產生並回報，不得等到事後補登。真的漏了而事後補登時，要註明「事後補登」，「起」取部署紀錄能支持的最早時刻。
  - 「訖」還沒附加之前，這個區間視為仍在進行。
  - 回滾區間內，RC-1862 執行閘門的條件 (i)「ADR-0048 後端修正已經上線」不成立，不得在實際資料上執行 rebalance。
  - 回滾期間舊版寫入的列，會重現 RC-1810 所否決的情形。dev-lead 在回滾開始當天回報 risk-compliance-officer 與 CEO；「訖」附加時再回報一次，寫明整個回滾區間內有沒有發生任何 rebalance 執行。有的話，列入事件紀錄，逐列指出 `id` 與 `created_at`。
  - 正式 DB 從備份還原時，附加一則「還原登記」，寫明：
    - 還原時刻（依第 4 點產生）；
    - 備份時點；
    - 備份來源是不是正式 DB；
    - 來源不是正式 DB，或者無法確認時：還原完成後、任何新寫入之前，`playbook_directives` 全表的最大 `id`（沒有任何列時記 0）。
  - 還原後，如果登記二那一列已經不存在，或它的 `id`／`created_at` 與登記不符，第 3 點的條件 (c) 停用。
  - RC-1862 過渡路徑的每一次執行紀錄，加記當時正式環境正在跑的 commit，作為回滾登記的交叉比對來源；查不出來時如實記「無法確定」。
  - 回報人與落檔人同 M-5：dev-lead 回報，tech-writer 附加到本 ADR 檔尾。
- 3. 判定規則（取代 M-5 的「判定規則」）
  - 正式 DB 的一筆 REBALANCE 列，要同時滿足以下四點才算新列：
    - (a) `created_at` 晚於登記一的上線時間；
    - (b) `created_at` 不落在任何回滾登記的 [起, 訖] 區間內，含兩端；「訖」還沒登記的，區間算到目前為止；
    - (c) 登記二存在而且沒有依第 2 點停用時，`id` 不小於登記二的 `id`；
    - (d) 對每一則來源不是正式 DB 或無法確認的還原登記，`id` 大於該登記記下的最大 `id`。
  - 任何一點不滿足或無法判定，就當舊列。這類還原登記沒有記下最大 `id` 時，(d) 對所有列都無法判定，一律當舊列，並告知 risk-compliance-officer。
  - 登記二登記的是依登記當時的 (a)、(b)、(d) 判定為新列的第一筆，不是新版程式寫入的第一筆。
  - 判定結果只代表判定當時登記狀態下的結論。之後補上任何回滾或還原登記時，先前的判定全部重算。
- 4. 時間的產生與比較（取代 M-5「可以直接比較」一句）
  - 登記的所有時間，一律在寫入正式 DB 的同一台主機上，用 `datetime.now(UTC).isoformat()` 產生，和 `record_directives` 寫入 `created_at` 的方法相同。不手打，不用 `Z` 結尾，不用其他機器的時鐘。
  - 比較時，兩邊都先解析成帶時區的 datetime 再比，不得直接比較字串。
- 5. 與 RC-1810 的關係
  - 登記一完成前，RC-1844 視為未滿足（M-5 不變）。登記一也是 RC-1810 的解除條件之一。
  - 登記二不設期限，也不擋 RC-1810 解除（RC-1882）。

### S-4 補充（RC-1906）：帳冊現金為負時整次拒算

- 取代修訂一「殘留補充」中的 S-4 補充。依 [DL-1211b] 讀碼，「空輸入而且超額」有條件可達：跨評估時未結算的買單不扣預算，cash 可能變負；持倉全數賣出後，`rebalance` 會寫出空輸入的超額列，並把 TOTAL_DEPLOY 寫成負值。
- 裁定（RC-1906）：
  - `portfolio.cash < 0` 時，不論有沒有持倉，`rebalance` 都整次拒算。`cash == 0` 不在拒算範圍。
  - 拒算發生在任何 `PlaybookStore` 寫入之前：不寫 TOTAL_DEPLOY 的三個 state 鍵，也不寫任何列。
  - 結果要明確告知「帳冊現金為負、重算沒有執行、TOTAL_DEPLOY 沒有更新」，不得靜默；不得標成資料不足或收盤價缺漏。字面由 creative-lead 起草，送 risk-compliance-officer 逐字審。
  - 觸發當天，dev-lead 回報 CEO 與 risk-compliance-officer。
- 程式位置（約束）：
  - 判斷用的 cash 取自同一次 `read_rebalance_inputs` 讀到的 `portfolio`（N-196），不另外讀。
  - 檢查緊接在該讀取之後，在逐批建 snapshot 與 `missing` 檢查之前。現金為負、同時有收盤價缺漏時，回拒算，不回 `insufficient_data`。
  - 拒算時不呼叫 `rebalance_provenance` 與組句函式（M-2 補充）。
- 回傳形態：
  - 採用：`RebalanceResult.status` 新增一個專屬值（暫稱 `"negative_cash"`），HTTP 200。`total_assets`、`new_total_deploy`、`deployed_value`、`overshoot` 為 None；`directives` 為空；`previous_total_deploy` 比照 `missing` 分支的寫法；`message` 與 `warnings` 放核可字面。
  - 這要改 `models.py` 的 `RebalanceResult`，牴觸 Decision 6 與 Z-9 的零 diff，所以另立 ADR，由 tech-architect 起草。可以和 S-5 關閉的 ADR 合併起草，但兩者各自落地，拒算不得等 S-5 的部分。
  - 讀碼判定的影響範圍：`api/playbook.py` 不必改，前端 `types.ts` 維持零 diff。另案 ADR 起草時要重新讀碼確認。
  - 否決以下做法：拋專用例外轉成 HTTP 500（回應本身說不出事由，畫面按鈕上線時還要再改一次）；沿用 `insufficient_data`（RC-1906 禁止）；在 API 層把例外轉成 4xx JSON（同一個端點會出現兩種結果形態）。
  - 程式層拒算落地時，RC-1862 轉告模板要有對應的拒算分支，字面送 risk-compliance-officer 逐字審。
- 過渡控制（立即生效，零程式改動）：
  - RC-1862 過渡路徑的每一次執行（包括 M-3 補充與 S-5 補充的重跑）之前，執行者緊接著以唯讀方式確認帳冊現金不為負。途徑由 dev-lead 指定；確認的時間、途徑、結果記進該次執行紀錄。
  - 現金為負：不執行，當天回報 CEO 與 risk-compliance-officer。
  - dev-lead 指定不出唯讀途徑時：過渡路徑不得執行，退回 risk-compliance-officer。
- 期限：
  - 程式層拒算必須在 RC-1862 長期解法（畫面呼叫端）上線之前落地，而且不晚於 2027-03-31，以先到者為準。
  - 程式層拒算落地之前，畫面呼叫端不得上線（Z-23）。
  - 到期沒做完，退回 CEO 重新裁決，不得自動續延。
- Decision 5 不變：`rebalance_provenance` 與組句函式對空輸入的處理保留。拒算落地後，依讀碼推論，經由 `rebalance` 已經寫不出空輸入的列（cash ≥ 0 而且沒有持倉時，不會超額）。
- 本裁定不擋 ADR-0048 本案的合併與上線，也不影響 RC-1810 的解除條件。
- 根因 RC-1907（未結算的買單不扣預算）另立議題。本拒算只是下游防線，不是修正。

### S-5 補充：事後處理程序與關閉期限（RC-1883、RC-1904、RC-1905）

- 適用範圍：正式環境的 `rebalance` 有下列情形之一（不含 `insufficient_data`、M-3 的例外、S-4 補充的拒算）：
  - 以 M-3 以外的例外失敗（HTTP 500，依 Z-21 條件 3 查 log 判定）；
  - 請求逾時或斷線，結果不明（Z-21 條件 2）。
- 事後處理程序：dev-lead 依序處理。讀 directive_log 與 state 鍵一律用唯讀方式，不得改動。
  1. 先查 directive_log 有沒有這一次的 REBALANCE 列。
     - 已經寫入的話，就不是半套狀態，不得重跑，以免重複寫列。執行者從該列與 TOTAL_DEPLOY 的 state 鍵重建這次的結果，用轉告模板的「列已寫入、回應遺失」分支告知 CEO，並註明原始回應已經遺失、前一值取自哪裡（依第 5 步查出的真正前一值）。這個分支的字面由 creative-lead 起草，送 risk-compliance-officer 逐字審。
     - 只有「列存在」能證明這次已經完整寫入。不超額時本來就不會有列，這時依第 2 步判定。
  2. 讀 TOTAL_DEPLOY 的三個 state 鍵。source 是 rebalance 的 source，而且時間戳不早於這次失敗請求開始的時間，就判定第 5 步已經 commit（半套狀態）。無法判定時，當作已經 commit。
  3. 第 5 步沒有 commit：重跑，重跑回應裡的「前一值」可以採信。
  4. 第 5 步已經 commit：重跑以補寫 REBALANCE 列。重跑回應裡的「前一值」已經是更新後的值，不可採信，也不得轉述給使用者當作前一值。
  5. 在 `work/` 記錄這次事件：失敗時間、錯誤、重跑前的 state 鍵、第 5 步是否已 commit、真正的前一值及其出處、重跑的授權出處與現金確認結果、重跑的 `as_of` 與回應。當天回報 CEO，告知真正的前一值。真正的前一值要從事件前就有的紀錄查出（例如失敗前最後一次讀到的值、DB 備份）。查不到的話，如實告知 CEO 查不到，並說明為什麼重跑回應裡的值不可採信。
- 第 3、4 步的重跑（RC-1904-R1）：
  - 重跑是一次新的實際資料執行，受 RC-1862 執行閘門管制，要有 CEO 對這次重跑的書面授權。原本那次的授權不涵蓋重跑，但可以在同一則訊息裡一併取得。
  - 重跑前同樣要做 S-4 補充（RC-1906）的現金確認。
  - 盡量在原失敗的同一個 UTC 日重跑。跨日時，轉告 CEO 要說明 TOTAL_DEPLOY 依不同日期算過兩次，以後面那次為準。
- 上線前提：S-5 可以延後，前提是 Z-21 的條件 1～5 在上線前成立、條件 6 在畫面呼叫端上線前成立。任一條不成立，就退回 risk-compliance-officer 重新判定 S-5。
- 關閉期限：
  - 另立 ADR，由 tech-architect 起草。內容是放寬 Z-9 的 `store.py` 零 diff，新增一個以單一 `BEGIN IMMEDIATE` 同時寫入 TOTAL_DEPLOY state 鍵並 INSERT 列的方法，比照 `commit_evaluation`。可以和 S-4 補充（RC-1906）的另案合併起草，但兩者各自落地。
  - 必須在下一次季末 2027-03-31 之前上線。到期沒做完，退回 CEO 重新裁決，不得自動續延。CEO 知悉這條殘留。

### 附錄修訂補充：對實作的約束（qa-reviewer 逐條可查）

- **Z-6′ 補充（RC-1887）**
  - 另外斷言：夾具裡沒有任何一句 reason 含 ADR-0040 QB-13 所列的 B-1 獨有片段。片段清單和 Z-6′ 的輸出斷言共用同一份來源，不另外抄一份。
  - 這條斷言失敗時，處理方式和 fresh 標籤那條相同：停止實作該部分，退回 risk-compliance-officer 裁定，不得自行擇一（包括刪改原 reason，或放寬輸出斷言）。

- **Z-7 補充（RC-1884、RC-1906）**
  - `rebalance_provenance` 遇到空輸入不得報錯：
    - 「取最差」「取最早」不得對空序列使用會拋錯的寫法（例如直接呼叫 `max()`、`min()`）；
    - 回傳 Decision 5 的值：`unavailable`、`as_of`，以及組空輸入句所需的資料；
    - M-3 的日期檢查遇到空輸入不觸發；
    - Z-2「其他值直接報錯」只適用於非空輸入裡出現的值。
  - 組句函式遇到空輸入，回傳 RC-1857 的空輸入句，不報錯。不論非超額的路徑有沒有呼叫它，都要成立。
  - 測試：
    - 單元測試：`rebalance_provenance` 對空輸入回傳 `unavailable` 與 `as_of`；組句函式對空輸入回傳的空輸入句逐字正確。
    - 具名整合測試（必做）：帳上沒有任何 open 批次、沒有超額時，斷言：
      - `rebalance` 回傳 `status="ok"`；
      - TOTAL_DEPLOY 的三個 state 鍵照常更新；
      - API 回應的 `directives` 是空的；
      - directive_log 沒有新增任何列。
  - 「空輸入而且超額」（需要 `cash < 0`）：
    - S-4 補充（RC-1906）的程式層拒算落地之前，由 `test_z7_an_empty_book_with_negative_cash_writes_the_unavailable_line` 釘住過渡期的行為（RC-1906 接受它暫時存在）。
    - 落地之後，這條路徑經由 `rebalance` 已經走不到。該測試要改寫成斷言拒算（Z-23），不得直接刪除。函式層對空輸入的單元測試保留。
  - 上面那個無超額空倉的整合測試不受影響。

- **Z-14′ 補充（RC-1886 suggested 2）**
  - 同一個逐字測試另外斷言：泛稱常數不含 ADR-0040 QB-13 所列的 B-1 獨有片段。

- **Z-17 補充（RC-1908 第 3 點）**
  - Z-17 的「沒有 reason」指 reason 為 None 或 `""`（M-4 補充）。
  - 測試：
    - 同一組輸入，某一檔的 reason 為 `""` 與為 None 時，`data_reason` 完全相同；
    - 某一檔的 reason 只含空白字元時，該字串逐字出現在區段 B，`data_reason` 非 None。

- **Z-18 補充（RC-1908 第 1 點）**
  - 報錯測試補上「不超額時組句函式報錯」一例，斷言同 Z-18 的三項，用來驗證 M-2 補充的無條件呼叫。

- **Z-19 補充（RC-1881、RC-1909）**
  - M-3 的例外必須可以辨識（專用例外類別，或固定的識別碼），讓 dev-lead 能從紀錄判定是 M-3 觸發。測試要斷言例外型別或識別碼。
  - qa-reviewer 以最後的 commit 查核：這個例外確實是從 `rebalance_provenance` 的日期檢查拋出，並經由 `rebalance` 往上拋，而且有測試以型別斷言。只定義了類別不算。
  - 修改既有測試夾具的日期時，qa-reviewer 確認改的只有夾具日期，原本的斷言沒有被放寬。

- **Z-20′（取代 Z-20；RC-1882、RC-1888、RC-1902）**
  - 上線 PR 的說明列出 M-5 與 M-5′ 的全部登記程序與負責人，包括回滾登記、還原登記，以及第 4 點的時間產生方式。
  - qa-reviewer 以 devops-sre 提供的正式環境部署紀錄為依據，查核：
    - 登記一已經附加。時間可以用 `datetime.fromisoformat` 解析、時區是 UTC，並以 `+00:00` 表示（不是 `Z`）；附上 dev-lead 在寫入正式 DB 的主機上產生時間的指令與原始輸出。不以「帶微秒」作為條件，因為微秒剛好是 0 時，`isoformat()` 不會輸出小數。
    - 部署紀錄裡每一次回滾或重新部署成不含 ADR-0048 邏輯的版本，都有對應的回滾登記；已經結束的，起、訖都齊全；事後補登的有註明。另外和 RC-1862 執行紀錄所記的 commit 交叉比對。
    - 每一則還原登記都寫明備份來源；來源不是正式 DB 或無法確認的，有記下最大 `id`。
    - 登記二出現後已經補上，而且該列依 M-5′ 第 3 點確實是新列。
  - 部署紀錄不存在或不完整時，qa-reviewer 不得判這一項通過：改記「無法查核」，寫明缺哪一段，並告知 risk-compliance-officer，由其裁定。

- **Z-21（新增；RC-1883 required 1；依 RC-1905 判定附條件滿足）**
  - 判定（RC-1905）：正式環境目前唯一的呼叫途徑，是技術人員帶 header 直接呼叫。失敗時回純文字 HTTP 500、沒有 JSON，不可能被讀成成功或部分結果，對執行者是明確的失敗。API 層的證據是 `test_z18_rc1883_the_api_answers_a_failed_rebalance_with_a_plain_500`。
  - 以下條件缺一就不成立，S-5 補充的「上線前提」也隨之不成立：
    1. 轉告模板有失敗分支：非 2xx（含 403）、逾時、斷線都走這個分支。轉告 CEO 時只說明這次季末重算失敗、結果待查、後續依 S-5 處理，不轉述任何數字。字面由 creative-lead 起草，和 RC-1896 的補句一起送 risk-compliance-officer 逐字審。
    2. 逾時或斷線一律當作「結果不明」：伺服器端可能已經跑完，先走 S-5 第 1～2 步，不得直接重跑。
    3. 收到 HTTP 500 時，先查伺服器 log 的例外型別：
       - `RebalanceBarAfterAsOfError`（M-3）：走 M-3 補充的程序。M-3 發生在任何寫入之前，不會有半套狀態；
       - 其他例外：走 S-5 補充的程序；
       - log 查不到，或判定不了型別：走 S-5 補充的程序；
       - 正式環境的 traceback 至少要保留到事件紀錄完成。
    4. RC-1862 的「留存原始回應」，在原有內容之外另加：HTTP 狀態碼、`content-type`、請求開始與結束的時間、M-5′ 第 2 點的 commit、S-4 補充（RC-1906）的現金確認結果。時間依 M-5′ 第 4 點，在寫入正式 DB 的主機上產生；做不到時，記下實際產生時間的主機，S-5 第 2 步的時間比較一律當作無法判定。
    5. 上線時，frontend-engineer 重新確認前端沒有呼叫這個端點，附上搜尋證據，寫進本條的確認內容（RC-1861 的確認早於這次前端改動）。
    6. 畫面上一旦出現呼叫端（例如 RC-1862 長期解法），那個版本上線前，本條的畫面條款要重新成立：畫面明確顯示失敗，不留著先前的成功結果，也不顯示部分數字；確認內容附呼叫位置與測試證據；失敗字面送 risk-compliance-officer 逐字審。同一個版本也受 Z-23 約束。
  - 確認內容由 dev-lead 彙整，上線前交給 qa-reviewer 與 risk-compliance-officer。

- **Z-22（新增；RC-1886 suggested 1）**
  - qa-reviewer 逐字比對 `wording.data_status_label("fresh")` 與前端 `dataStatusLabel("fresh")` 的輸出，並把兩者記錄在審查紀錄裡。
  - 兩者不同時，Z-6′ 與 Z-13′ 的測試都要同時斷言兩種字樣都不出現：在測試檔內以鏡像字串列出另一邊的字樣，並註明出處。

- **Z-23（新增；RC-1906）**
  - 程式層拒算的 PR（另案 ADR 核可後），由 qa-reviewer 查核：
    - 整合測試（都在 `tmp_path` 上）：
      - cash < 0、沒有 open 批次：回拒算的 status；TOTAL_DEPLOY 的三個 state 鍵與呼叫前相同；directive_log 沒有新增任何列；`message` 逐字等於核可字面；
      - cash < 0、有持倉：同上；
      - cash < 0，同時有收盤價缺漏：回拒算，不回 `insufficient_data`；
      - cash == 0、沒有 open 批次：`status="ok"`，沒有列。
    - 拒算分支不呼叫 `rebalance_provenance`、組句函式，也不呼叫任何 `PlaybookStore` 寫入方法。
    - 拒算的 status 值不等於 `"insufficient_data"`；拒算字面不含 `REBALANCE_BLOCKED` 的內容。
    - `test_z7_an_empty_book_with_negative_cash_writes_the_unavailable_line` 已改寫成拒算測試。
  - RC-1862 長期解法（畫面呼叫端）的 PR：qa-reviewer 確認程式層拒算已經合併進產品分支；還沒合併的話，判 BLOCKING。

### 本補充的代價

- 登記程序變重：要依賴 devops-sre 的部署紀錄，以及同一台主機上產生的時間。只要有一次漏登，相關的列就會依 M-5′ 一律當舊列，判定會偏保守。部署紀錄不齊時，Z-20′ 無法打勾，要等風控裁定。
- 從非正式 DB 的備份還原時，還原當下已存在的 REBALANCE 列全部當舊列，可能把真正的新列判成舊列。
- M-3 觸發時，季末 rebalance 會延後，也要多一次 CEO 書面裁決。這是拒算不猜要付的代價。
- 每一次過渡執行（含重跑）前，要多一道唯讀的現金確認，重跑還要多一次 CEO 書面授權。
- S-4 的程式層拒算要另案放寬 Decision 6；畫面呼叫端的上線會被它綁住。
- S-5 在 2027-03-31 前仍然存在，只能靠事後處理程序和 Z-21 控制。

## 轉 accepted 紀錄（2026-12-14）

- 狀態變更：proposed → accepted。依 ADR-0001，只改檔頭「狀態」行，其餘既有段落不改。
- 起草：tech-architect。風控意見：risk-compliance-officer RC-1912（不反對，附三個條件），見 `work/reviews/2026-12-14-ADR0048補充第二版確認與RC1907定級-RC1910至RC1918-風控.md`。
- 依據：
  - CEO 於 2026-12-14 以 AskUserQuestion 書面回答題一「季末紀錄照實標示」，選「核可，照這個方向修改」。
  - 題目原文：`work/reviews/2026-12-11-CEO問句四題定稿-RC1890至RC1896-風控.md` 的 RC-1895 題一。回答紀錄：`work/dispatch/2026-10-17-後續追蹤清單.md` 的 CEO 決策（12-14）。
  - 本 ADR 檔頭寫明「轉 accepted 需 CEO 書面核可」。tech-architect 判定題一的回答可以作為這項書面核可，理由是：題目明白說明這是技術部門的提議，並請 CEO 核可；選項 1 就是核可。做法與 ADR-0047 相同（CEO 選同一個選項後轉 accepted）。
- CEO 核可的範圍，以題一的題目與選項 1 的描述為限：
  - 任一檔持股的價格不是來自主要供應商時，整筆紀錄標成其中最保守的那一種（Decision 1）；題目並說明，這會改變 CEO 先前核可過的資料規則的適用方式（Decision 2）；
  - 逐檔寫出哪幾檔不是來自主要供應商，以及用了哪一天的價格（Decision 4；修訂一 M-4）；
  - 依據資料日改用各檔之中最早的一天（Decision 3）；
  - 舊紀錄不改寫，由畫面另外加說明（Decision 7、8；修訂一 M-6）；
  - 說明文字先經風控逐字審定才上線（Decision 4、9；修訂一 M-4）；
  - 代價：紀錄的說明會變長；舊紀錄仍然帶著舊的標示，要靠畫面另加的說明涵蓋。
  - 細化但 CEO 沒有看過的兩點：各檔日期一致時，不逐檔列日期，只以依據資料日表示（M-4 區段 C）；全部 fresh、沒有 reason、日期一致時，`data_reason` 為 None（M-4）。兩者提供的資訊不少於題一所述。
- CEO 沒有審閱的內容：
  - CEO 沒有審閱本 ADR 本文、修訂一、修訂一補充的全文，也沒有審閱修訂一補充之二（RC-1911）。不得記載或轉述成 CEO 審閱過、或逐條核可過這些內容。
  - 修訂一、修訂一補充標頭所寫「CEO 核可本 ADR 時一併核可」，在此的意思是：這些段落隨本 ADR 轉 accepted 一併生效，不表示 CEO 看過它們。
  - 依 RC-1912，這些段落只增加比較保守的控制，沒有放寬任何風險上限。其中題一沒有提到、但對 CEO 有實際影響的事項，依下一點告知。
  - 修訂一補充之二，不論落檔在本紀錄之前或之後，都屬於本 ADR 的附加段，以附加方式生效，不改本紀錄。
- 告知 CEO（RC-1912 條件 2；只需要知悉，不另發問）：coordinator 在下一次回報時告知下列事項。
  1. 本 ADR 已依題一的回答正式採用（TA 自加）；
  2. 每一次重跑都要 CEO 逐次書面授權；
  3. M-3 觸發時，季末重算會延後，本季硬上限是 2027-01-15；
  4. 拒算與 S-5 的殘留要到 2027-03-31 才關閉；
  5. 畫面按鈕被拒算綁住，拒算落地前不能上線；
  6. RC-1911：M-3 以外的例外重跑仍然失敗時，延後同樣要由 CEO 書面決定，本季同樣以 2027-01-15 為硬上限。
  - 告知完成後，coordinator 在 `work/dispatch/2026-10-17-後續追蹤清單.md` 登記告知日期。在此之前，修訂一補充「S-5 補充」中「CEO 知悉這條殘留」一句尚未成立。
- accepted 的效力界線：
  - accepted 只表示本 ADR 的決策採用，不表示可以出貨，也不表示可以在實際資料上執行。
  - 不等於 RC-1810、RC-1862 解除，解除條件不變；RC-1862 的放行條件另加修訂一補充之二落檔（RC-1911）。RC-1830、RC-1907 也不受影響。
  - CEO 的核可不涵蓋任何字面。字面一律以 risk-compliance-officer 逐字審的定稿為準，修改要重新送審。
- 之後的修改：依 ADR-0001，本 ADR 不得原地改寫。M-5／M-5′ 的各項登記、回滾登記與還原登記，照原程序附加在檔尾。決策層級的變更另立 ADR。

## 修訂一補充之二（2026-12-14）：依風控 RC-1911 補例外先後、S-5 的晚到 bar 檢查與 M-3 以外例外的延後期限

- 決策者：tech-architect（草案）；risk-compliance-officer：RC-1911（required）、RC-1910 suggested 1；CEO 知悉依 RC-1912 條件 2。
- 風控確認：經 risk-compliance-officer 於 `work/reviews/2026-12-14-ADR0048補充之二確認-RC1950起-風控.md`（RC-1950）確認。
- 來源（皆在 `work/reviews/` 下）：
  - [風控-1214] `2026-12-14-ADR0048補充第二版確認與RC1907定級-RC1910至RC1918-風控.md`（RC-1910、RC-1911、RC-1914）
  - [QA-1211] `2026-12-11-ADR0048後端審查-qa.md`（例外先後的讀碼）
- 性質與優先序：
  - 附加在修訂一補充之後，不改本文、修訂一、修訂一補充的既有段落。衝突時以本段為準；本段沒提到的，維持原狀。
  - 補充：Z-21 條件 3、S-5 補充、M-3 補充、M-5′ 第 2 點、Z-19。
  - 不取代任何條文。Decision 6 與 Z-9 的零 diff 範圍不變。本段不改程式行為，只新增程序與一項測試。
- 時效：依 RC-1911，本段經風控確認並落檔之前，RC-1862 不放行任何一次實際資料執行。
- 程式位置：依 [QA-1211] 對 `fix/adr0048-rebalance-provenance`＠`8c62d8a8` 的讀碼。tech-architect 未另行讀碼。

### E-1：補充 Z-21 條件 3——例外的先後（RC-1911 第 1 點）

- `rebalance` 內的拒算與報錯，依下列先後發生，先發生的那一項決定拋出什麼：
  1. S-4 補充（RC-1906）的現金拒算（程式層落地後）；
  2. `missing` 檢查（回 `insufficient_data`）；
  3. `rebalance_provenance` 內的未知狀態檢查（Z-2）：在逐檔迴圈內，遇到就拋一般 `ValueError`；
  4. `rebalance_provenance` 內的 M-3 檢查：迴圈結束後彙整全部晚到的 bar，才拋 `RebalanceBarAfterAsOfError`；
  5. `rebalance_provenance` 內其他防禦性檢查（例如同一 symbol 內容不一致），排在 M-3 之後；
  6. 組句函式，在 `rebalance_provenance` 之後呼叫。
- 因此，同一次輸入同時有未知狀態與晚到的 bar 時，不論兩者在輸入中的先後，拋出的都是一般 `ValueError`，不是 M-3 例外。依 Z-21 條件 3，這屬於「其他例外」，走 S-5 補充的程序，並依 E-2 檢查晚到的 bar。
- Z-21 條件 3 的分流只看拋出的例外型別。即使 traceback 或錯誤訊息顯示有晚到的 bar，也不得略過 S-5 第 1、2 步，直接改走 M-3 補充；晚到的 bar 由 E-2 處理。
- M-3 例外拋出時，排在它之後的檢查都沒有執行。依 M-3 補充排除異常後重跑，如果改以 M-3 以外的例外失敗，從那一次起依 S-5 補充與 E-3 處理。延後的硬上限見 E-3。（TA 自加）
- Z-19 補充二（測試；TA 自加）：
  - 在函式層對 `rebalance_provenance` 測試：同一次輸入同時含未知狀態與晚到的 bar，涵蓋「未知狀態那一檔排在晚到那一檔之前」與「之後」兩種情境。斷言拋出 `ValueError`，而且不是 `RebalanceBarAfterAsOfError`。
  - 隨下一個觸及 `service.py` 的 ADR-0048 相關 PR 合併，由 qa-reviewer 查核。這個測試合併之前，本點所述的先後只有 [QA-1211] 的讀碼為據。本測試不是 RC-1862 的放行條件。

### E-2：補充 S-5 補充第 1～2 步——判定沒有寫入後，檢查晚到的 bar（RC-1911 第 2 點）

- 適用：依 S-5 補充處理的失敗，第 1 步查無這一次的 REBALANCE 列，而且第 2 步判定 M-1 第 5 步沒有 commit。第 2 步無法判定、依原文當作已經 commit 時，也照本點檢查（TA 自加）。
- 在 S-5 第 3、4 步的重跑之前，dev-lead 在可以判定時，檢查這一次被加總的輸入裡，有沒有 bar 日晚於這一次 `as_of` 的持倉：
  - 檢查途徑由 dev-lead 指定，只能唯讀。依據可以是這次失敗的 traceback 與 log，或資料層對當時持倉的 bar 紀錄。
  - 讀到晚於 `as_of` 的 bar：判定為「有」，即使無法確認它在失敗當時已經存在。
  - 沒讀到，但無法確認讀到的內容與失敗當時的輸入相同（例如資料層在失敗之後有更新、清理或重新載入）：判定為「無法判定」，不得判定為「沒有」。
- 依結果處理：
  - 有：同時啟動 M-3 補充的「當天回報」與 C1～C4。
    - 當天回報中，晚到的 symbol 與 bar 日取自本點的檢查（不是 `late` 欄位），並註明檢查途徑。
    - 另外寫明：這次拋出的是 M-3 以外的例外、例外型別，以及 E-1 的先後。
    - 重跑前，要同時排除晚到的 bar 與造成原例外的原因。M-3 補充與 S-5 補充「第 3、4 步的重跑」的要求同時適用。
  - 沒有：照 S-5 補充原程序。
  - 無法判定：照 S-5 補充原程序。在 S-5 第 5 步的當天回報裡，如實寫「無法判定」與原因，不得寫成「沒有」。
- 檢查的途徑、時間、結果，記進 S-5 第 5 步的事件紀錄。

### E-3：M-3 以外的例外重跑仍失敗時的延後（RC-1911 第 3 點）

- 適用：正式環境的 `rebalance` 依 S-5 補充處理後，經授權的重跑又以 M-3 以外的例外失敗，或者逾時、斷線，而依 S-5 第 1、2 步仍需要再重跑。
  - RC-1911 只點名「寫入前發生」的例外。寫入後（半套狀態）與結果不明的情形，由 tech-architect 一併納入（TA 自加），方向是加上期限與 CEO 決定。
  - 每一次失敗的重跑，本身照樣走 S-5 第 1～5 步與 E-2。
- 處理方式比照 M-3 補充的 C1、C2：
  - C1′：第一次重跑仍然失敗，而且當天無法排除原因並重跑成功時，延後要由 CEO 書面決定，並書面確認知悉後果。後果依實際狀態如實寫：
    - 沒有寫入：RC-1848 所列兩點（上限沿用上一季；收不到超額提醒，上限也可能比應有值寬鬆）；
    - 半套狀態（M-1 第 5 步已 commit，列沒有寫入）：TOTAL_DEPLOY 已依某一次計算更新，超額提醒列沒有寫入；真正的前一值依 S-5 第 5 步查出，查不到時如實寫查不到（TA 自加）；
    - 無法判定是哪一種：兩種後果都列出，並說明無法判定。
  - C2′：延後必須有界。
    - 原因排除後的第一個交易日內重跑。
    - 2026-12-31 季末那一次，硬上限是 2027-01-15。
    - 之後各季：硬上限由 CEO 當次書面訂定，並經 risk-compliance-officer 同意，不得無期限。原則上不晚於第一次失敗後 15 個曆日；超過時要在書面上說明理由。
    - 同一季的季末重算，M-3 補充的延後與本點的延後共用同一個硬上限，不因例外種類改變而重新起算，也不相加（TA 自加）。
    - 到期仍未重跑成功，退回 CEO 重新裁決，不得自動續延。
- CEO 的延後決定不等於重跑授權。延後期間的每一次重跑，仍然要有 CEO 對該次重跑的書面授權與 S-4 補充（RC-1906）的現金確認，並受 RC-1862 執行閘門管制（S-5 補充「第 3、4 步的重跑」）。
- 禁止事項：M-3 補充的「禁止事項」全部適用。其中第 2 點的「這個檢查」，在本點讀作「導致失敗的檢查或程式路徑」，包括 Z-2 的未知狀態檢查，以及 M-2「例外原樣往上拋，不得吞掉」。
- 修正失敗原因屬於一般修正，照常走審查流程。修正若落在 RC-1914 的否決範圍內，依 RC-1914、RC-1915 處理，不得以「讓季末重算能跑」為由例外放行（TA 自加）。
- 本段不新增使用者字面（同 M-3 末句）。

### E-4：補充 M-5′ 第 2 點——事後補登時「起」的取法（RC-1910 suggested 1）

- 事後補登回滾登記時，如果部署紀錄也支持不了「起」的時刻：
  1. 改取最後一次能確認正式環境仍在跑含 ADR-0048 邏輯版本的時刻。依據限於 devops-sre 的部署紀錄，或 M-5′ 第 2 點要求 RC-1862 執行紀錄所記的 commit。登記中要註明依據；該時刻不是在寫入正式 DB 的主機上產生時，寫明產生時刻的主機。
  2. 連這個時刻也無法確認時，依 M-5′ 第 3 點當作無法判定：`created_at` 不晚於該則登記「訖」的 REBALANCE 列（「訖」還沒附加時，為全部列），條件 (b) 一律當作不滿足，當舊列，並告知 risk-compliance-officer。

### 本段的代價

- 同一季可能要多一次 CEO 書面裁決（E-3），重跑失敗的處理變重。
- E-2 的「無法判定」可能很常見（資料層在失敗後被更新），回報時要多一段說明。
- E-3 的硬上限可能在原因還沒排除時就到期，屆時退回 CEO。這是不讓季末重算無期限停著的代價。
- E-4 第 2 小點可能把真正的新列判成舊列（保守方向）。

## 修訂一補充之三（2026-12-15）：依風控 RC-1951～RC-1955 補季末重算未完成時的延後觸發、C3′，以及現金為負與 `insufficient_data` 的期限

- 決策者：tech-architect（草案）；risk-compliance-officer：RC-1951～RC-1955（required）、RC-1958 suggested 1～4；CEO：依 RC-1912 條件 2 告知（日期見追蹤清單）。
- 風控確認：經 risk-compliance-officer 於 `work/reviews/2026-12-15-ADR0048補充之三確認-RC1970至RC1976-風控.md`（RC-1970）確認。
- 來源（皆在 `work/reviews/` 下）：
  - [風控-1214b] `2026-12-14-ADR0048補充之二確認-RC1950起-風控.md`（RC-1950～RC-1958）
  - [風控-1214c] `2026-12-14-ADR0048合併前把關-RC1930至RC1939-風控.md`（RC-1936、RC-1937）
  - CEO 2026-12-15 對 RC-1941 第二題的回答：`work/dispatch/2026-10-17-後續追蹤清單.md` 的 CEO 決策（12-15）。
- 性質與優先序：
  - 附加在修訂一補充之二之後，不改本文、修訂一、修訂一補充、修訂一補充之二的既有段落。衝突時以本段為準；本段沒提到的，維持原狀。
  - 取代：E-3「適用」第一句與 C1′ 第一句的觸發條件（由 F-1 取代）；E-4 第 1 小點末句（由 F-6 第 4 點取代）。
  - 補充：M-3 補充的 C2、C3、C4；E-2；E-3；S-4 補充（RC-1906）的過渡控制與程式層拒算；M-2 的 `missing` 分支。
  - 新增：F-2 的「季末重算未完成」與同一季單一硬上限；C3′、C4′；F-4、F-5 的程序。
  - Decision 6 與 Z-9 的零 diff 範圍不變。本段不改程式行為，只新增程序與對轉告模板的要求。
  - 轉 accepted 紀錄的更正（RC-1956）另以「轉 accepted 紀錄更正（2026-12-15）」附加。RC-1955 所稱「修訂一補充之三落檔」，指本段與該更正段都已附加。
- 時效：依 RC-1955，本段與上述更正段都經風控確認並落檔之前，RC-1862 不放行任何一次實際資料執行。
- 程式位置：tech-architect 未讀碼。`missing` 檢查先於 `rebalance_provenance`，依 M-2、M-2 補充與 E-1；`insufficient_data` 以 HTTP 200 回應，依 RC-1954 與修訂一補充的讀碼確認。

### F-1：E-3 在第一次失敗即適用（RC-1951；取代 E-3「適用」第一句與 C1′ 第一句）

- E-3 的適用改為：正式環境的 `rebalance` 以 M-3 以外的例外失敗，或者逾時、斷線，依 S-5 補充第 1、2 步判定需要重跑（第 3、4 步），而且失敗當天（UTC）沒有重跑成功。
  - 不論有沒有嘗試過重跑，也不論沒有重跑的原因（例如原因未排除、沒有取得該次重跑的書面授權）。
  - S-5 第 1 步查到這一次的 REBALANCE 列已經寫入（不得重跑）的情形，不屬 E-3。
- C1′ 第一句讀作：「第一次失敗當天（UTC）無法排除原因並重跑成功時，延後要由 CEO 書面決定，並書面確認知悉後果。」後果的寫法不變，其中半套狀態一項依 F-6 第 3 點。
- 之後每一次失敗的重跑，照樣走 S-5 第 1～5 步與 E-2（E-3 原文）。
- C2′「原則上不晚於第一次失敗後 15 個曆日」的起算點，與本點的觸發點相同；同一季另依 F-2 共用硬上限。
- 這項更正源自 RC-1911 原文「重跑仍然發生」的寫法，風控已在 RC-1951 自我更正。

### F-2：季末重算未完成與同一季的單一硬上限（RC-1953、RC-1954 共通部分）

- 本段所稱「季末重算未完成」，指正式環境同一季的季末重算有下列任一情形，而且發生當天（UTC）沒有重跑成功：
  1. M-3 報錯（M-3 補充）；
  2. E-3 的情形（依 F-1）；
  3. 帳冊現金為負而不執行或拒算（F-4）；
  4. 回 `insufficient_data`（F-5）。
- 「重跑成功」指一次經 CEO 書面授權的實際資料執行，收到回應而且 `status="ok"`。`insufficient_data` 與拒算的回應雖然是 HTTP 200，都不算成功（TA 自加）。
- 硬上限：
  - 上述四種情形共用同一季的一個硬上限，從該季第一次「未完成」起算。之後換了原因，或再次未完成，都不重新起算，也不相加。
  - 2026-12-31 季末：2027-01-15。
  - 之後各季：依 C2、C2′，由 CEO 當次書面訂定，並經 risk-compliance-officer 同意，原則上不晚於第一次未完成後 15 個曆日；超過時要在書面上說明理由。
  - 到期仍未重跑成功，退回 CEO 重新裁決，不得自動續延。
  - 該季第一次實際資料執行時，硬上限已經過了（例如 RC-1862 閘門延後成立）：任一情形發生當天就退回 CEO 裁決，不另起算延後期限（TA 自加）。
- 不屬「未完成」的情形：RC-1862 閘門條件還沒成立而沒有執行（包括 dev-lead 指定不出現金確認的唯讀途徑，依 S-4 補充退回 risk-compliance-officer）。這類延後依 RC-1936 的時程處理，本段不改（TA 自加，釐清範圍）。
- 每一次重跑都要 CEO 對該次重跑的書面授權、S-4 補充（RC-1906）的現金確認，並受 RC-1862 執行閘門管制。CEO 的延後決定不等於重跑授權（同 E-3）。
- 原因排除後的第一個交易日內重跑（同 C2、C2′）。

### F-3：C3′、C4′（RC-1952）

- 適用：F-2 所列四種「未完成」全部適用。M-3 的情形原本就適用 C3，本點與 C3 一致。
- C3′：quant-researcher 評估延後是否可能讓上限比應有值寬鬆，並依目前持倉估算量級。
  - 評估完成前，先當作「可能變寬鬆」處理：CEO 採用操作規則，不依新的買進建議加碼；減碼、停損、停利的賣出照常。
  - 半套狀態也適用。此時向 CEO 寫明：現有部位可能已經超過更新後的上限；如果有超額，提醒沒有送達，是否超額無法從現有紀錄確認。
  - 這條操作規則與 CEO 2026-12-15 對 RC-1941 第二題的選擇（以自己的下單紀錄為準暫停加碼）同時有效，兩者衝突時以較嚴的為準。
    - 引用更正：[風控-1214b] RC-1952 寫的是「RC-1921 第二題」。RC-1921 已由 RC-1941 取代，CEO 回答的是 RC-1941 原文，所以這裡引用 RC-1941（TA 自加）。
  - 結束：持續到季末重算成功為止。評估結論是「不會變寬鬆」時，要經 risk-compliance-officer 書面同意才可以提前結束；結論是「可能變寬鬆」或無法判定時，不提前結束（TA 自加）。
- C4′：任何重跑都必須是 ADR-0048 修正後的版本，M-3 的檢查完整保留。這已由 E-3 的禁止事項、RC-1862 閘門條件 (i) 與 M-5′ 第 2 點（回滾區間內條件 (i) 不成立）涵蓋，本點不另增程序。

### F-4：帳冊現金為負而不執行或拒算（RC-1953）

- 適用：
  - 過渡控制下：RC-1862 過渡路徑執行前的唯讀現金確認結果為負，依 S-4 補充（RC-1906）不執行；
  - 程式層拒算落地之後：`rebalance` 回拒算的 status。
- 當天無法排除並重跑成功時，依 F-2 計為「未完成」，比照 C1′、C2′、C3′：
  - CEO 書面決定延後，並書面確認知悉後果：
    - 上限沿用上一季；收不到超額提醒，上限也可能比應有值寬鬆；
    - 帳冊現金為負，表示帳冊和實際帳戶可能不符，或者已經超買。
  - 硬上限依 F-2，與其他原因共用；到期退回 CEO，不得自動續延。
- 排除的方式：
  - 帳冊要修正，只能依實際帳戶的對帳結果。修正的依據、寫入途徑與內容寫進 `work/` 的事件紀錄，經 CEO 書面同意，並照常走審查，之後才可以寫入。
  - 修正後的重跑，仍要 CEO 對該次重跑的書面授權，並重新做現金確認。
- 禁止事項：
  - 不得為了讓重算能跑，手動改寫帳冊現金，包括使用 `set_capital`。依 RC-1913，`set_capital` 可以分別寫入 cash 與 TOTAL_DEPLOY，兩者之間沒有一致性檢查。
  - 修正帳冊時不得同時改寫 TOTAL_DEPLOY；TOTAL_DEPLOY 只能由重算更新（M-3 補充禁止事項第 4 點）。
  - M-3 補充的「禁止事項」全部適用。其中第 2 點的「這個檢查」，在本點讀作「執行前的現金確認，以及程式層拒算」。
  - 帳冊修正若落在 RC-1914 的否決範圍內，依 RC-1914、RC-1915 處理，不得以「讓季末重算能跑」為由例外放行（同 E-3）。
- 晚到的 bar：不執行或拒算時，`rebalance_provenance` 不會被呼叫，M-3 也不會執行。dev-lead 依 E-2 的方式，以唯讀途徑檢查觸發當時帳上 open 持倉在資料層的 bar 紀錄，有沒有 bar 日晚於當天的 UTC 日期；程式層拒算時，改為晚於該次 `as_of`（過渡控制下以當天 UTC 日期代替 `as_of`：TA 自加）：
  - 判定「有」「沒有」「無法判定」的標準同 E-2；沒有做檢查時依 F-6 第 2 點。
  - 有：同時啟動 M-3 補充的「當天回報」與 C1～C4，晚到的 symbol 與 bar 日取自本點的檢查，並註明檢查途徑。硬上限依 F-2 共用。
  - 檢查途徑由 dev-lead 預先指定，涵蓋 S-5、本點與 F-5 三種情形。
- 當天回報（S-4 補充原有）另外寫明：
  - 現金為負是 RC-1907 的表徵之一，RC-1907 的否決維持；
  - 晚到 bar 的檢查途徑、時間與結果。

### F-5：季末重算回 `insufficient_data`（RC-1954）

- 適用：正式環境的季末重算回 `status="insufficient_data"`（HTTP 200）。
- 當天無法排除並重跑成功時，依 F-2 計為「未完成」，比照 C1′、C2′、C3′。CEO 書面確認知悉的後果：上限沿用上一季；收不到超額提醒，上限也可能比應有值寬鬆。
- 當天回報：dev-lead 在觸發當天回報 CEO 與 risk-compliance-officer，內容至少包括：
  - 觸發時間與 `as_of`；
  - 缺漏的 symbol，取自回應或 log，並註明出處；取不到就如實寫取不到；
  - TOTAL_DEPLOY 沒有重算、也沒有超額提醒的事實；
  - 下一點晚到 bar 檢查的途徑、時間與結果。
- 晚到的 bar：依 M-2，`missing` 檢查排在 `rebalance_provenance` 之前。回 `insufficient_data` 時 M-3 沒有執行，同時存在的晚到 bar 會被藏起來。dev-lead 依 E-2 的方式，以唯讀途徑檢查這一次各持倉的 bar 日有沒有晚於該次 `as_of`：
  - 判定標準同 E-2；沒有做檢查時依 F-6 第 2 點。
  - 有：同時啟動 M-3 補充的「當天回報」與 C1～C4，硬上限依 F-2 共用。重跑前要同時排除缺漏與晚到的 bar。
- 重跑是新的實際資料執行，要 CEO 對該次重跑的書面授權與現金確認，並受 RC-1862 執行閘門管制。原因排除後的第一個交易日內重跑。
- 禁止事項：
  - 不得手動補 bar；
  - 不得把缺漏的持倉排除在加總之外，或當作 0；
  - 不得改寫 `missing` 的判定；
  - 不得改用未經核可的資料來源；
  - M-3 補充的「禁止事項」全部適用，其中第 2 點的「這個檢查」讀作 `missing` 的判定。
  - 上面幾種做法都屬於規則修改，要經 quant-researcher 評估與 CEO 核可，並由 tech-architect 另立 ADR 或修訂，不在本段範圍。
  - 持續缺漏（例如停牌、下市、資料源長期缺漏）時，到期退回 CEO 裁決，不得臨時想辦法繞過。
- 轉告模板：
  - 第一次實際資料執行之前，RC-1862 的轉告模板必須依 `status` 分流，並有 `insufficient_data` 分支：不轉述任何數字；說明重算沒有執行、上限沒有重算、TOTAL_DEPLOY 沒有更新；不得轉述成已重算（RC-1954、RC-1937 第 2 點）。
  - 字面由 creative-lead 起草，送 risk-compliance-officer 逐字審。模板已經有這個分支時，附上證據即可。

### F-6：採納 RC-1958 suggested 1～4

1. 修訂一補充之二標頭「CEO 知悉依 RC-1912 條件 2」讀作：「依 RC-1912 條件 2 告知 CEO，告知日期以追蹤清單的登記為準」。不得引用成 CEO 已經知悉或核可修訂一補充之二。本段標頭同此。
2. E-2，以及 F-4、F-5 的晚到 bar 檢查：沒有做檢查，視同「無法判定」，在回報與事件紀錄中照實寫明沒有檢查及原因，不得略過不寫。
3. E-3 C1′ 半套狀態後果中「超額提醒列沒有寫入」，讀作「如果有超額，提醒沒有送達；是否超額無法從現有紀錄確認」。F-3 C3′ 半套狀態的寫法同此。
4. E-4 第 1 小點：該時刻不是在寫入正式 DB 的主機上產生時，一律當作無法確認，改走第 2 小點（取代第 1 小點末句「寫明產生時刻的主機」的處理）。理由：主機之間的時鐘差可能讓「起」偏晚，屬於樂觀方向的誤判。

### 本段的代價

- 季末重算「未完成」的情形從兩種變成四種，每一種都要 CEO 書面決定延後；同一季可能多次請 CEO 裁決。
- C3′ 讓延後期間不能依新的買進建議加碼，可能錯過加碼時機；持續缺漏時，這個限制可能延續到 CEO 重新裁決。
- 停牌、下市等持續缺漏時，本段不提供技術解法，硬上限到期幾乎一定退回 CEO；規則修改要另案。
- 帳冊現金的修正要經對帳、事件紀錄、CEO 同意與審查，排除時間會變長，更可能在硬上限內排除不了。
- 不執行或拒算時沒有實際被加總的輸入可以對照，晚到 bar 的檢查結果可能常常是「無法判定」。
- F-2 對「硬上限已過」的處理，在 RC-1862 閘門延後成立時，會讓第一次執行一失敗就要 CEO 裁決。
- E-4 第 1 小點收緊後，更多事後補登會落到第 2 小點，可能把真正的新列判成舊列（保守方向）。

## 轉 accepted 紀錄更正（2026-12-15）：依風控 RC-1956、RC-1957

- 起草：tech-architect。風控意見：risk-compliance-officer RC-1956、RC-1957，見 `work/reviews/2026-12-14-ADR0048補充之二確認-RC1950起-風控.md`。
- 風控確認：經 risk-compliance-officer 於 `work/reviews/2026-12-15-ADR0048補充之三確認-RC1970至RC1976-風控.md`（RC-1970）確認。
- 性質：
  - 附加更正。不改檔頭的「狀態」行，也不改「轉 accepted 紀錄（2026-12-14）」的原文。依據：ADR-0001「決策生效後不得原地改寫內容」，以及本 ADR 轉 accepted 紀錄「之後的修改」一點。
  - 狀態行括號內的說明屬於內容，轉 accepted 時已經寫定；ADR-0001 允許的狀態變動只有狀態值本身的轉換。再改一次狀態行的說明文字，就是 accepted 之後的原地改寫，所以改以本段附加。
  - 狀態行與轉 accepted 紀錄的讀法，以本段為準。本段不變更任何決策，也不改變 CEO 核可的範圍。
  - 本段與「修訂一補充之三」都附加之後，RC-1955 所稱的「修訂一補充之三落檔」才成立。

### (a) 狀態行漏列「本文」（RC-1956 (a)）

- 狀態行「CEO 未審閱修訂一及其補充的全文」漏列本文，讀起來像 CEO 審閱過本文。
- 讀作：「CEO 未審閱本 ADR 本文、修訂一、修訂一補充、修訂一補充之二、修訂一補充之三的全文，也未審閱本更正與之後附加的任何段落。」這和轉 accepted 紀錄「CEO 沒有審閱的內容」第一點一致。
- CEO 核可的範圍，仍以題一的題目與選項 1 的描述為限（轉 accepted 紀錄「CEO 核可的範圍」）。
- 不得只引用狀態行，記載或轉述成 CEO 審閱過本文。

### (b) RC-1912 判斷的對象（RC-1956 (b)）

- 轉 accepted 紀錄「CEO 沒有審閱的內容」第三點寫「依 RC-1912，這些段落只增加比較保守的控制，沒有放寬任何風險上限」。這裡的「這些段落」涵蓋本文、修訂一與修訂一補充之二，但 RC-1912 判斷的對象只有修訂一補充；修訂一補充之二在 RC-1912 時還不存在。
- 更正為：RC-1912 的判斷對象是修訂一補充。本文、修訂一、修訂一補充之二、修訂一補充之三的風控意見，見各自的風控回報（皆在 `work/reviews/` 下）：
  - 本文：`2026-12-11-RC1803觸發處置-RC1810至RC1815-風控.md`、`2026-12-11-ADR0048風控面確認與CEO問句-RC1840至RC1849-風控.md`；
  - 修訂一：`2026-12-11-ADR0048修訂一風控確認-RC1880至RC1889-風控.md`；字面以 `2026-12-11-REBALANCE揭露句逐字審-RC1850至RC1857-風控.md` 為準；
  - 修訂一補充：`2026-12-11-ADR0048補充與S4裁定-RC1900起-風控.md`、`2026-12-14-ADR0048補充第二版確認與RC1907定級-RC1910至RC1918-風控.md`（含 RC-1912）；
  - 修訂一補充之二：`2026-12-14-ADR0048補充之二確認-RC1950起-風控.md`；
  - 修訂一補充之三：見該段的「風控確認」行。
- 另依 RC-1863「不執行不是中性」：M-3 與 S-4 補充（RC-1906）新增的報錯、拒算或不執行路徑，會讓季末重算沒有執行、上限沿用上一季，不是單純的保守控制。所以才需要 C1～C4、E-3，以及修訂一補充之三的 F-2～F-5。
- 「這些段落只增加比較保守的控制，沒有放寬任何風險上限」一句，不得引用成風控對本文、修訂一、修訂一補充之二或之三的判斷。同一點的第二句（題一沒有提到、但對 CEO 有實際影響的事項，依告知處理）仍然有效。

### (c) 追蹤清單的「ADR-0048＋修訂一方向核可」（RC-1956 (c)）

- 轉 accepted 紀錄「依據」所引的回答紀錄，是 `work/dispatch/2026-10-17-後續追蹤清單.md` 的 CEO 決策（12-14）。該筆括號內的「ADR-0048＋修訂一方向核可」是 coordinator 的摘要，不是 CEO 的回答。
- CEO 選的是題一的選項「核可，照這個方向修改」：核可的是題一的方向，沒有審閱修訂一。本 ADR 引用該筆時，只引用 CEO 所選的選項。
- coordinator 在該筆旁加註：「CEO 核可的是題一方向，未審閱修訂一（RC-1912 條件 1、RC-1956）」。
- coordinator 若依 RC-1958 第 5 點，把 AskUserQuestion 的原始回答逐字轉存到 `work/`，轉存後以轉存檔作為回答紀錄的出處，並在追蹤清單登記檔名。

### (d) 告知 CEO 的事項（RC-1957；TA 自加入檔）

- 轉 accepted 紀錄「告知 CEO」的第 1、6 項，依 RC-1957 補充：
  - 第 1 項之後，明白請 CEO 表示是否同意以題一的回答作為正式採用的依據；不同意時請 CEO 告知。CEO 不同意時，由 tech-architect 另立 ADR 處理，不在本檔改回。
  - 第 6 項的範圍與 E-3（依修訂一補充之三 F-1）一致：失敗的原因不論是程式報錯、請求逾時或斷線，延後都要由 CEO 書面決定；同一季不論原因，只有一個硬上限，本季是 2027-01-15。
- 修訂一補充之三落檔之後，另外告知 CEO：延後期間不依新的買進建議加碼（C3′）；帳冊現金為負或價格缺漏時，同樣有延後期限。
- 告知用白話、不帶編號，不得出現保證性字眼（例如「沒有風險」「不影響」「已解決」）。
- 告知日期照原程序登記在追蹤清單。登記之前，修訂一補充「S-5 補充」中「CEO 知悉這條殘留」一句仍未成立。

### (e) RC-1862 的放行條件（RC-1955；TA 自加）

- 轉 accepted 紀錄「accepted 的效力界線」第二點「RC-1862 的放行條件另加修訂一補充之二落檔（RC-1911）」不是完整列舉。依 RC-1955，另加修訂一補充之三落檔（含本段）。
- RC-1862 的放行條件以 risk-compliance-officer 的紀錄為準（RC-1936 及之後各則），本 ADR 不重述。
