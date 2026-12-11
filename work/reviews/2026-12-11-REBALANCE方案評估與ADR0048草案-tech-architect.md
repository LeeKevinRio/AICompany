# REBALANCE 修正方案窄範圍評估與 ADR-0048 草案

- 審查者：tech-architect
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

**方案 A 加 R1 可以採用，我不行使否決。** 這要記成一份新的短 ADR（暫編 ADR-0048，全文在下面）。ADR-0040 只追加一段指向它的「補充二」，等 ADR-0048 轉 accepted 時一起落檔。季末前會卡住的點只有兩個：CEO 核可 ADR-0048，以及字面逐字核可。其他判定就算有人不同意，也只是改一個常數的程度。

1. **方案 A 確實改變了 `data_status` 對 REBALANCE 列的語意，但不違反 ADR-0040 Decision 15，所以要寫進 ADR。**
   - 語意的變化：原本是一個沒有定義、實際上宣稱「主要源」的常數，改成「被加總各輸入中最悲觀的狀態」。
   - Decision 15 禁止的「改寫」，是指資料層回報的狀態在進入指令列的途中被改標。REBALANCE 列沒有單一序列可以照抄，所以不在禁止範圍內。
   - 方案 A 寫入的值一定是某一個輸入的原狀態，不會比任何輸入好。
   - 現行寫死 `"fresh"` 才是違反 QB-6 與 ADR-0015 C1／C-4 精神的那一方。根源是我起草 ADR-0040 Decision 5 時，讓 TTL 內快取進入 rebalance，卻漏看了這一列寫死 `"fresh"`。這是條文的錯，不是實作越界。
2. **排序 fresh < backup < cached_stale 成立，而且是既有 ADR 逼出來的唯一合法排序。**
   - 如果把 backup 排在 cached_stale 之上，快取輸入就會被標成 BACKUP，違反 ADR-0005 I-3 與 ADR-0015 C1／C-4。
3. **R1 取最早的 bar 日，不取最晚。**
   - 取最早，才不會替任何一檔多報新鮮度。這和「取最差狀態」是同一個悲觀方向。
   - 對 K1／K2、P3、CEO 裁決七都沒有副作用（依據見下方第 2 點）。
4. **顯示層用 `rule_id` 分流，沒有模組邊界問題。** 揭露句常數建議放前端 `app/lib`，也就是做法 (a)。
5. **方案 B 在季末前不做，只列為第二階段候選。這個安排妥當。** 如果真的要做，我會優先選「輸入明細子表」，不選新增 DataStatus。

## 各部門回報

### tech-architect（唯讀評估）

#### 一、方案比較

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| **A：沿用 4 值，`data_status` 取最差，`data_reason` 由 `wording.py` 逐檔列出（採用）** | 不新增狀態值、不改 schema、不改 API 欄位；只往悲觀方向；任一輸入是快取時，這一列就記 `cached_stale`，符合 QB-6 | `data_status` 是彙總值，`ttl` 資訊會遺失（這一列讀起來是「可能過時」，屬悲觀方向）；逐檔明細只有文字形式 | 低 |
| A0：只改 `data_reason`，狀態維持 `"fresh"` | 零語意變更 | 不符合 RC-1811 後端第 1 點，API JSON 仍然是 `"fresh"` | 否決 |
| B1：新增 DataStatus 值（例如 `derived`） | 語意最直白 | 牴觸 ADR-0005 :324，必須修訂 ADR-0005；會動到 `app/data/**`、`types.ts`、各個標籤映射 | 高，季末前做不完 |
| B2：列種類欄位，或輸入明細子表 | 結構化、可查詢；子表可以順便解掉 RC-1813（指數輸入）與 ADR-0040 C-8（指令列帶 ttl） | 需要 migration、另立 ADR、CEO 核可（比照 ADR-0044 `td_basis`）；舊列是 NULL，前端最後還是要靠 `rule_id` | 中，列為第二階段 |
| R1：`data_date` 取最早的 bar 日（採用） | 回到 `models.py:340-341` 定義的語意，悲觀方向，有 EMERGENCY 列的前例（`service.py:446` 取 `snapshot.data_date`） | 舊列仍是 `as_of`，泛稱揭露句要涵蓋這一點 | 低 |
| R1′：取最晚 | 和 `/today` 頁面上的 T 一致 | 會替較舊的那幾檔多報新鮮度，正好是 RC-1812 指出的那種過度宣稱 | 否決 |
| R2：`data_date` 維持 `as_of`，只改標籤 | 舊列也會跟著改 | 這一列會沒有依據資料日，牴觸 CEO 裁決七 | 否決，除非 CEO 另裁 |

#### 二、逐題判定

**1. 方案 A**
- **算不算改變語意：算。** REBALANCE 列的 `data_status` 從「無定義的常數」改成「被加總輸入中最悲觀的狀態」。這就是要寫進 ADR 的原因，我不主張豁免。
- **和 Decision 15 有沒有衝突：沒有。**
  - Decision 15 第 2 小點在條文脈絡裡（Context 5：ADR-0015 C1／C-4、ADR-0005 I-3；QB-6「`source` 照抄」）指的是：把資料層回報的狀態，在進入指令列的途中改標（尤其往樂觀方向），以及新增列舉值。
  - 推導列沒有可以照抄的單一序列，Decision 15 沒有涵蓋。
  - 不論把 Decision 15 讀成「只約束 N-190」還是「常設禁令」，方案 A 都不違反：
    - 不新增值（QB-6 第二句成立）；
    - 寫入值永遠等於某個輸入的原狀態；
    - 不動 `Directive` 欄位、store、`app/data/**`、`engine.py`。
  - 佐證 Decision 15 是 N-190 範圍的圍籬：第 5 小點「指令表新增欄位」，後來由 ADR-0044 經 CEO #137 另案核可加了 `td_basis`。
- **排序成立**，理由見「本次結論」第 2 點。另外有三個補充：
  - 實際能進到加總的只有這三種狀態：`is_usable` 會擋掉 demo 與其他狀態，`missing` 非空時整次拒算，不寫任何列。
  - 排序函式遇到這三種以外的值必須直接報錯，不得靜默映射。
  - 這裡的排序是「揭露上的悲觀程度」，不是「資料有多新」。TTL 內快取的資料可能比 backup 新，但依 I-3，揭露上不得把快取升級成 backup。
- **和 I-3、「照實記」的關係**
  - 取最差，就是 I-3「只能往悲觀方向」套用在多輸入列上。
  - 舊列不回寫（照實記、N172-C11），舊列的揭露由前端承擔。
  - 兩者一致。

**2. R1：取最早**
- 副作用逐項查過：
  - K1／K2 的鍵只用 `execution_date`（`store.py:554-562`）。REBALANCE 屬於 `UNKEYED_RULE_IDS`（`store.py:293`），本來就不進鍵。
  - `store.py:1898` 只在 `rule_id == "P3"` 時讀 `data_date`。
  - REBALANCE 的 `action="none"`，INSERT 時就已經 `settled=1`（`store.py:848`），不會進結算佇列。
  - store 不依 `data_status` 分支（只有 :161、:825、:844、:877 的照抄）。
  - **結論：無副作用。**
- CEO 裁決七：每一列仍有依據資料日。
- `execution_date` 維持 `as_of`，`directive_line` 格式不變，只有值變了。

**3. 顯示層：沒有邊界問題**
- `rule_id` 是後端宣告的列舉值，不是自由文字，不落在 ADR-0046 G-3 那類字串比對禁令裡。RC-1811 也明文指定用它。
- 必須遵守的條件：REBALANCE 分支不得把 `data_status` 交給任何「狀態轉字樣」的元件，包括 `dataStatusLabel` 與 `DataMetaStatusBadge`。否則新列是 backup 時，會畫出供應商層級的字樣，違反 AC1。
- **常數放哪裡：建議 (a)，放前端 `app/lib`。**
  - 泛稱揭露句是「顯示時依列種類決定的文字」，佔的是 `dataStatusLabel` 原本的位置。那個映射本來就由前端擁有（RC-1655'）。
  - 後端沒有任何使用端，也不經 API 輸出。放在 `wording.py` 只會多一份副本，外加一個跨語言的比對測試。ADR-0046 D-6 的鏡像模式，前提是後端會在 API 裡輸出那段文字，這裡不成立。
  - 分工原則：寫進每一列、會持久化的事實句（`data_reason`）由後端 `wording.py` 負責；顯示時的列種類揭露句由前端負責。兩者都不重複定義。

**4. 方案 B 的時程安排妥當**
- 風控已經接受第一階段用泛稱，方案 A 也已經能用文字具體列出 symbol。
- 第二階段建議做 B2 的子表，例如 `playbook_directive_inputs`，欄位是 directive_id、symbol、data_status、source、data_reason、is_within_ttl、data_date。一個子表可以同時涵蓋 RC-1813 與 ADR-0040 C-8。
- 不建議 B1：它要修訂 ADR-0005 :324，成本最高。

**5. 記錄形式：新的短 ADR（ADR-0048），加上 ADR-0040「補充二」的指向段落**
- 不全部追加進 ADR-0040，理由有三：
  - 前例「補充一」明文「不改任何產品行為與字面」，方案 A 會改變產品寫入的值；
  - ADR-0040 的核可範圍是 CEO #110，不應該被擴大；
  - 推導列的語意是獨立主題，AC7-d 與第二階段之後都需要一個可以直接引用的錨點。

**6. 時程**：見「下一步」的分級。

**我另外發現的三點（dev-lead 提案沒有涵蓋，已寫進約束）：**
- **「主要源」可能經由 `data_reason` 漏進這一列。** 某一檔是 fresh，但帶有拼接 reason 時，逐檔列出如果附上它的狀態標籤，「主要源」就會出現在 REBALANCE 列，違反 AC1。約束 Z-6 規定逐檔標籤不得使用 fresh 的標籤。
- **QB-13 的地雷。** 快取那一檔的字面，不得含 B-1 獨有的片段「資料層判定這份快取仍在有效期間內」。
- **空輸入的邊角。** `deployed=0` 卻仍有 overshoot，需要 `cash<0`。我無法確認這個情況是否可達，所以規定明確的行為與測試（Decision 5），不讓它靜默落回 `"fresh"`。

#### 三、ADR-0048 全文（可逐字落檔）

檔名建議：`docs/adr/0048-stock-desk-排程台REBALANCE紀錄列的資料狀態與依據資料日取自被加總的輸入.md`。落檔前請 coordinator 確認 0048 沒有被別人先用掉。

```markdown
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
  - [TA-1211] tech-architect 2026-12-11 窄範圍評估（coordinator 轉存後補檔名）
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
```

#### 四、ADR-0040 追加段落（只追加，不改本文；建議在 ADR-0048 轉 accepted 時一起落檔）

```markdown
## 補充二：REBALANCE 紀錄列的資料狀態（2026-12-11，指向 ADR-0048）

- 決策者：tech-architect。性質：補充本文，不改本文；不擴大 CEO #110 的核可範圍；CEO 可推翻。
- 來源：`work/reviews/2026-12-11-RC1803觸發處置-RC1810至RC1815-風控.md`（RC-1810～RC-1812）、`work/reviews/2026-12-11-RC1812-1813查證與REBALANCE修正提案-dev-lead.md`。
- Decision 5 的遺漏：讓 TTL 內快取進入 rebalance 時，沒有處理 REBALANCE 列寫死的 `data_status="fresh"`，導致快取輸入算出的數字被記成 fresh。這是條文的錯，不是實作越界。處置見 ADR-0048。
- Decision 15「改寫 `data_status`／`source`，或新增 `DataStatus`」的讀法：禁止的是把資料層回報的狀態在進入指令列的途中改標（尤其往樂觀方向），以及新增列舉值。不禁止為沒有單一序列可照抄的推導列，依輸入狀態訂定只往悲觀方向的彙總規則。ADR-0048 Decision 1、3 合於這個讀法。
- QB-6 對 REBALANCE 列的適用：任一被加總的輸入是 `cached_stale` 時，REBALANCE 列的 `data_status == "cached_stale"`（ADR-0048 Z-3）。DataStatus 仍然只有 4 個值。
```

### 其他部門
本次沒有參與。我的評估需要後續處理的部門有：
- risk-compliance-officer：審字面，確認 R1 與排序。
- creative-lead：要多出兩處字面。一是 Decision 5 的空輸入句；二是逐檔標籤不得使用 fresh 的標籤，以及 QB-13 的限制。
- dev-lead、frontend-engineer：依 Z-1～Z-16 實作。
- CEO：核可 ADR-0048。

## 驗證

- **讀過的檔案（全程只用 Read、Glob、Grep，沒有改檔，沒有讀 `.env*`）**
  - dev-lead 提案與風控裁定的全文；
  - ADR-0040：1-68、118-367、385-604 行；
  - ADR-0005：I-3、:324 一帶；
  - ADR-0001 模板；
  - ADR-0044：60-119 行，加上 Grep；
  - ADR-0046：Grep，看 D-6 的鏡像前例；
  - `service.py`：80-190、1810-1963、2385-2399 行，並 Grep EMERGENCY 列；
  - `engine.py`：40-79 行；
  - `models.py`：320-374、505-536 行；
  - `store.py`：278-302、550-569、675-704、805-854、1526-1565、1880-1904 行，並 Grep `data_status`／`data_date`；
  - `wording.py`：Grep `directive_line`、`data_status_label`、`REBALANCE_NO_ORDER_NOTE`；
  - `回報格式.md`。
- **親自核對過的 dev-lead 結論**
  - `data_date=as_of`、`"fresh"` 寫死（`service.py:1910`、`:1916`）；
  - UNKEYED 排除（`store.py:293`、`:687`）；
  - K1 只用 `execution_date`（`:554-562`）；
  - 無單列 INSERT 時就是 settled（`:848`）；
  - P3 只讀自己那一列的 `data_date`（`:1898`）；
  - store 不依 `data_status` 分支；
  - `directive_line` 不含狀態標籤。
- **超出授權的部分**：Glob 了 `docs/adr/00[4-9]*`，用來確認下一個編號與 ADR-0044 有沒有衝突，屬於 `docs/adr/` 授權範圍內。沒有遞迴搜尋 `apps/`；Grep 都限定在 `app/playbook` 下的指定檔案或目錄。
- **沒有驗證到的事項**
  - `portfolio.cash` 能不能為負，也就是 Decision 5 的路徑是否可達；
  - `wording.data_status_label` 對 backup、cached_stale 的實際字樣；
  - `MIXED_SOURCES_REASON` 的長度；
  - 前端 `DataMetaStatusBadge` 的行為；
  - 0048 這個編號是否被並行的工作先用掉。
- **沒有跑任何測試**（唯讀評估）。
- **CEO 要確認的**：是否核可 ADR-0048 的方向（方案 A 加 R1，排序 fresh < backup < cached_stale）。

## 下一步

**時程分級（最近季末 2026-12-31，週四；今天 12-11，約剩 20 曆日）**

- **會卡住時程的點（不同意就卡）**
  1. **CEO 核可 ADR-0048。** 建議 dev-lead 現在就依約束開工（和 accepted ADR 沒有衝突），把 CEO 核可設為合併閘門。CEO 如果否決方案 A，就只剩 A0（不符合 RC-1811）和方案 B（季末前做不完），會直接卡住。
  2. **有人主張改採 R2，或主張日期維持 `as_of`。** 這要 CEO 另裁裁決七，會卡住。
  3. **有人主張第一階段就必須是結構化明細（方案 B）。** 季末前做不到，會卡住。不過風控已經表示可以接受泛稱作為第一階段。
  4. **字面逐字核可**（creative 起草，風控審）：泛稱揭露句、`data_reason` 句型、空輸入句。這是實際的關鍵路徑，不在我的職權內。
- **不會卡住的點（不同意只是改常數或位置）**：排序順序、常數放 (a) 或 (b)、空輸入時用哪個狀態值、全 fresh 時 `data_reason` 寫 None 還是正面句。
- **給 CEO 的取捨資訊**
  - 會在 12-31 寫入新列的是後端（而且只在 overshoot 時才寫）。前端修正目前沒有使用端，屬防禦性質。
  - 如果真的只能分批上線，先上後端，才能擋下 12-31 那一列的過度宣稱。
  - REBALANCE 是手動觸發，「修正上線前暫不執行」在架構上可行，零程式改動。但延後重算 TOTAL_DEPLOY 有它自己的後果，要由 CEO 裁決並送風控審，不是我能決定的。

**具體交辦**
1. **coordinator／tech-writer**：
   - 現在落檔 ADR-0048（proposed），先確認編號；
   - ADR-0048 轉 accepted 時，再追加 ADR-0040「補充二」；
   - 把本回報轉存到 `work/reviews/`，補上 ADR-0048 裡的 [TA-1211] 檔名。
2. **creative-lead → 風控**：在 dev-lead 4.4 的清單之外，加上 Decision 5 的空輸入句，以及 Z-6 的兩條字面限制。
3. **dev-lead／frontend-engineer**：
   - 依 Z-1～Z-16 實作；
   - dev-lead 先查證 `cash < 0` 是否可達；
   - 交 qa-reviewer 時，在 PR 說明引用 ADR-0048 與本回報。

相關檔案：
- /home/user/AICompany/docs/adr/0040-stock-desk-排程台以交易日判定為最新的快取日線視為可用.md
- /home/user/AICompany/docs/adr/0005-stock-desk-指數來源與美股額度管理.md
- /home/user/AICompany/docs/adr/0044-stock-desk-排程台REBALANCE之後-未結算的R系列買進列如何處置.md
- /home/user/AICompany/docs/adr/0046-stock-desk-候選卡字面由後端依持有狀態產生.md
- /home/user/AICompany/work/reviews/2026-12-11-RC1812-1813查證與REBALANCE修正提案-dev-lead.md
- /home/user/AICompany/work/reviews/2026-12-11-RC1803觸發處置-RC1810至RC1815-風控.md
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/service.py
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/store.py
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/models.py
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/engine.py
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/wording.py
