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
- Z-13：前端 REBALANCE 分支不呼叫 `dataStatusLabel`，也不渲染 `DataMetaStatusBadge`。渲染測試涵蓋：
  - 舊列形態（`fresh`、`null`、`playbook_rebalance`）：不含「主要源」，含核可的揭露句；
  - 新列形態（`backup` 加 reason）：不含供應商層級的狀態字樣，含 reason。
- Z-14：揭露句常數只定義在前端 `app/lib`，有逐字測試；後端 `wording.py` 不出現同一句。
- Z-15：AC3：狀態行的 class 含 `text-xs text-neutral-400`（或更高對比、更大字級），`limit_note` 照常顯示；非 REBALANCE 列既有的前端測試零改動並且通過。
- Z-16：取最差、取最早的函式只有一個呼叫點（同 Z-1），沒有在 M1 或其他列被重用（Decision 10）。
