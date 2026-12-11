# ADR-0048：stock-desk 排程台 REBALANCE 紀錄列的資料狀態與依據資料日，取自實際被加總的持倉序列

- 狀態：proposed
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
