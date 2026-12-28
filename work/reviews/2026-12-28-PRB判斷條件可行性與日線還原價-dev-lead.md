# D63 PR-B 判斷條件可行性與日線還原價

- 審查者／交件者：dev-lead
- 日期：2026-12-28
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# D63 PR-B 判斷條件可行性與日線還原價（dev-lead，2026-12-28）

## 讀法
- 產品線＝`product/stock-desk` @ `842e17b8`，`backend` 程式與 D58 所讀的 `bb33bf1d` 相同。PR1＝`feat/adr0049-stage1` @ `f2bb3427`。
- 檔名前綴：`store.py`、`service.py`、`engine.py` 在 `/home/user/AICompany/apps/stock-desk/backend/app/playbook/`；`data/…`、`api/…`、`dividends/…` 在 `…/backend/app/`；`tests/…`、`scripts/…` 在 `…/backend/`。沒標 PR1 的行號都是產品線。
- 【讀】＝讀碼確認；【推】＝推論。唯讀：沒有改檔、commit、跑程式，也沒有讀任何 DB。

## 結論
1. **B3～B6、S2a～S2c 都能在同一句 SELECT 內判斷**，不必改資料表。X2、X3 現行程式寫不出來，但要留防禦分支。
2. **B6 有一個現在仍可能發生的成因**：兩個請求同時結算。G1 只在「認領」那一刻檢查。
3. **PR-1 的 D 類沒有期限。** (c) 永不解除；買單中斷列只有在同一批後來被另一張買單買成時才解除。沒有完整限價帶的 D 類會**停掉所有新買單**，不只是「可買股數變少」。
4. **結算用的是未還原原始價，限價帶的收盤價同口徑，系統不會回溯調整。** 但除權息日前後，基準價沒有扣除權息，會直接影響判定。
5. **TA 介面有兩處要先處理**：行事曆退化時保留期會變**短**，牴觸 RC-2470；S2 條件要加「沒有批次號」。另有既有測試限制寫法（第 4 節）。

---

## 1. 判斷條件可行性

**表與鍵【讀】**
- 批次表 `playbook_batches`，主鍵 `(symbol, batch_no)`（`store.py:79-99`）。用這兩欄 LEFT JOIN，每筆指令最多對到一列。
- `playbook_fill_moves.directive_id` 對應 `playbook_directives.id`（`store.py:182-195`）。沒有外鍵，也沒有唯一限制，S2 一筆指令可以有多列。

### B3 沒有批次號／B4 查不到那一批：可靠
- B3：`d.batch_no IS NULL`。B4：`d.batch_no IS NOT NULL` 且 JOIN 後批次欄為 NULL。
- **要先判 B3 再判 B4**，因為 `NULL = NULL` 不成立，B3 的 JOIN 結果也是空。
- 現行評估寫不出這兩種列：買單的批次號來自已存在的批次（`engine.py:1006-1010`）。`store.py` 也沒有刪除批次的程式【讀】。
- `ensure_batches` 在 `app/` 與兩個 scripts 目錄都沒有呼叫者，只有定義（`store.py:1012`）【讀】。批次列似乎由程式外部建立，所以 B4 的可能成因是手動增刪【推】。

### B5 判定成交而批次為 planned／skipped：可靠
- 依據【讀】：成交動帳必把批次改為 open（`store.py:1868-1885`）；批次更新函式只准把狀態寫成 skipped（`:1484-1489`）；唯一能整列覆寫的 `save_batch` 在 `app/` 沒有呼叫者。因此 planned／skipped 表示這筆沒有入帳。
- skipped 的成因【推】：中斷後批次仍是 planned，之後順延或 MISSED 滿次數才被跳過。
- 可能誤判的方向：
  - **短暫誤報「沒有記入」**：剛好讀到另一個請求在認領與動帳之間（`service.py:1819`～`:1843`），下次讀取就更正。
  - **不會漏報成「已記入」**，除非同批另有買單買成，那就落入 B6。
  - 手動改過 DB 則不保證。

### B6 同一批有兩筆以上判定成交的買單：可靠，要不限期間計數
- **正常只容許一筆的依據【讀】**：認領買單時要求批次尚未離開 planned（`store.py:1753-1757`，條件在 `:305-309`）；第一筆入帳後批次變 open，且不會回到 planned。
- **兩筆的可能成因**：

| 成因 | 帳冊實況 | 現在還會發生嗎 |
|---|---|---|
| G1 之前的重複列（`f79b4ad0` 決策冪等與 `390565b9` G1 都是 2026-11-01） | 兩筆都曾入帳。批次欄位被後一筆覆寫，現金扣兩次 | 不會新增，舊列可能存在【推】 |
| 第一筆中斷，之後同批再開單並買成 | 只有後一筆入帳 | 會【推】 |
| 同批有兩張待結算買單，兩個請求同時結算，都在批次變 open 前認領成功 | 兩筆都入帳，同第一列 | 會【推】 |

- 第三種可行，是因為動帳時不再檢查批次狀態（`store.py:1862-1886`）。同批兩張待結算買單可來自前一張缺開盤價、下一排程日又開單。
- 標 `unconfirmed` 正確。字面**不得寫「其中一筆沒有入帳」**，因為可能兩筆都入帳。
- 若只計保留期內的列，較舊的第一筆會漏算，誤標為 `recorded`。
- 只有一筆、且批次是 open／closed → 可判 `recorded`，誤判只剩手動改 DB。

### S2a 有動帳／S2b 合計 0 股／S2c 查不到：可靠
- 紀錄與動帳在**同一個交易**寫入（`store.py:1943-1988`），不會只成功一邊。
- 有動帳時每批一列且股數 >0；沒動到時恰好一列、批次號空、股數 0（`:1973`；CHECK 在 `:193-194`）。
- **S2 以外不會寫**：全 `app/` 只有這一處 INSERT（`:1975`）。欄位雖允許 `source='repair'`，目前沒有程式會寫。
- S2c 成因：`73ffbd12`（2026-11-07）之前判定的列、判定後中斷、或短暫讀到兩步之間。不推斷原因是對的。
- S2a 只表示「有動帳」。實際股數可能少於指令股數（`:1950-1969`），不得寫成「已依指令股數全數減少」。
- 計數與加總要分開取：**計數 0＝S2c；計數 >0 且合計 0＝S2b；合計 >0＝S2a**。只用 `COALESCE(SUM, 0)` 會把 S2c 誤當 S2b。

### X2 沒有判定用開盤價：現行程式不會出現【讀】
- 開盤價與 `status` 在同一個 UPDATE 寫入，型別不可空（`store.py:1734`、`:1752-1757`）；缺開盤價時根本不認領（`service.py:1805-1817`）。
- 只有手動改 DB 才會有。無法解析的值建議也當 X2，逐列處理。

### X3 不是整檔賣出，卻沒有批次號的賣單：現行程式不會出現【讀】
- S1、P1、P2、P3 都帶批次號（`engine.py:462`、`:509`、`:555`、`:592`、`:659`）。沒有批次號的賣單只有 S2（`:706`）。
- 若真的有：不是 S2 成交，`settle` 只更新 schedule 就返回（`store.py:1831-1833`），所以**判定成交時可確定帳冊沒動**。
- TA 表目前把 S1、P1～P3 一律標 `unconfirmed`，X3 會跟著進去。這是保守標法；若要標 `not_recorded`，須由 TA 增列。

### 可行的一句 SELECT（示意，未執行）
```sql
SELECT d.id, d.symbol, d.batch_no, d.action, d.rule_id, d.shares, d.execution_date,
       d.status, d.settled_open_price, d.settled_at,
       b.status AS batch_status,
       (SELECT COUNT(*) FROM playbook_directives AS x
         WHERE x.action = 'buy' AND x.settled = 1 AND x.status = 'executed'
           AND x.symbol = d.symbol AND x.batch_no = d.batch_no) AS executed_buys,
       (SELECT COUNT(*) FROM playbook_fill_moves AS m
         WHERE m.directive_id = d.id) AS move_rows,
       (SELECT SUM(m.shares_moved) FROM playbook_fill_moves AS m
         WHERE m.directive_id = d.id) AS moved
FROM playbook_directives AS d
LEFT JOIN playbook_batches AS b ON b.symbol = d.symbol AND b.batch_no = d.batch_no
WHERE d.settled = 1 AND d.status IN ('executed', 'missed')
  AND (d.action = 'buy' OR (d.action = 'sell' AND d.rule_id IN (?, ?, ?, ?, ?)))
ORDER BY d.id
```
- 單一 SELECT 讀到的是同一份快照，三張表不會互相錯開。
- **不要直接 JOIN `playbook_fill_moves`**，S2 會依批次重複成多列。
- 既有的 `_PENDING_SELECT` 欄名沒有表別名（`store.py:854-858`），JOIN 批次表後會有歧義，不能直接沿用。
- 三張表在 store 初始化時都會建立（`store.py:994-998`），舊 DB 不會缺表。

---

## 2. PR-1 之後的額度占用（D 類）
**程式位置【讀】（PR1）**
- 候選 SQL：`_RESERVE_CANDIDATE_SQL`，PR1 `store.py:1036-1039`，條件 `action = 'buy' AND (settled = 0 OR status = 'executed')`。註解明訂不得加時間、規則版本等條件（`:1032-1035`）。
- 分類：`_reserve_class`，PR1 `store.py:1042-1054`。已判定的買單只有批次是 open／closed 才算入帳，否則是 D。
- 批次狀態對照：PR1 `store.py:1065`、`:1073-1075`。沒有批次號或查不到批次，都是 None → D。
- 金額：股數 ×「限價帶上限」與「參考價 ×1.02」取大者（PR1 `engine.py:74`、`:1060-1064`），從額度全額扣除（`:1130-1137`）。

**何時解除**

| 列 | 何時解除 |
|---|---|
| (c) 沒有批次號 | **永不**。沒有批次可對應 |
| (d) 查不到那一批 | 只有該批次被建立且變成 open／closed 時。正常流程不會發生，實務上等於永不【推】 |
| 中斷，批次 planned | 同一批**後來另一張買單判定成交並入帳**時。批次變 open，D 隨之消失 |
| 中斷，批次 skipped | **永不**。skipped 批次不會再開單 |

- MISSED 買單不在候選內，不占額度。
- planned 中斷列解除時，那筆錢既沒從現金扣除，也不再預留。若券商兩筆都買成，之後額度會**偏高**【推】。這也支持「已下過單的那一批不要再買」。

**比「可買股數變少」更重的情況【讀】**：D 類買單若缺限價帶任一端，最高價無上限（PR1 `engine.py:1060-1061`），預留總額算不出來，**每次評估都不開任何新買單**（`:1128-1130`、`:1151-1152`、`:1197`、`:1208-1209`）。R1 正常都有限價帶，只有舊資料或手動資料才會這樣。

**字面建議**：寫「可能持續占用買進額度，使之後可買股數變少，或不開新買單」。產品線現況沒有預留機制，這句**只在 PR-1 合入後才成立**；PR-B 排在 PR-1 之後，順序沒問題。

---

## 3. 結算用的日線開盤價
**結論：未還原的原始價；限價帶的收盤價同口徑；系統內沒有除權息回溯調整。**

**讀取路徑【讀】**
- 排程台用台股資料鏈（`api/deps.py:323-329`）：TWSE 為主，TPEx、FinMind 備援，全部寫入同一快取（`:124-127`）。yfinance 不在台股個股鏈內，只用在指數與美股。
- 三個 adapter 都直接取來源的開盤與收盤欄，沒有乘任何係數：
  - TWSE STOCK_DAY：`data/providers/twse.py:235-246`
  - TPEx 個股日成交資訊：`data/providers/tpex.py:324-335`
  - FinMind 用 `TaiwanStockPrice`：`data/providers/finmind.py:69`、`:174`
- `PriceBar` 規定值直接來自來源，不合成、不內插（`data/interface.py:46-54`）。寫快取也是原值（`data/cache.py:205-231`）。
- 還原計算只在 `dividends/adjust.py`，檔頭寫明**只供回測**，估值與風控上限用原始收盤（`:1-18`）。只有 `backtest/event_study.py` 與 `api/backtest.py` 匯入，`playbook/` 沒有。
- PR1 的 `app/data/` 與 `services/market.py` 和產品線相同。

**來源端是否為原始成交價**：TWSE、TPEx 端點名稱與 adapter 文件都是日成交資訊；TWSE 與 FinMind 曾比對 3 檔 × 7 個交易日，收盤價與成交量 21/21 相符（`data/providers/twse.py:18-21`）。據此推論三者都是未還原價【推】。限制：只比對收盤與量，**沒有比對開盤價，也沒寫是否涵蓋除權息日**。

**會不會被回溯改寫**
- 不會因除權息調整【讀】。
- 但快取會被同一天的新資料覆寫（`data/cache.py:219-228`），通常只重抓最後一根所在的月份（`data/service.py:670-695`），所以來源更正時日線值可能改變。
- 已判定的列不受影響：`settled_open_price` 是判定當下存下的，認領後不再改【讀】。
- 指令的參考價與限價帶在開單時存下，之後也不重算【讀】。

**同口徑，但除權息日有落差**
- 參考價＝依據資料日最後一根收盤（`service.py:162-167`、`engine.py:97-103`），和結算開盤價同一條資料鏈、同為原始價【讀】。
- 若主備來源切換，兩天可能來自不同來源；三者都是原始價，口徑仍相同【推】。
- `playbook/` 沒有任何除權息處理【讀】，因此【推】：
  - **預定執行日是除權息日**：限價帶以前一日未扣除權息的收盤計算，開盤自然下降。降幅加上當日漲跌若超過 2%，買單與 P 系列賣單會判 MISSED，即使當天沒有實質下跌。
  - **持有期間除權息**：成本不調整，跌幅含除權息，可能較早觸發 S1／S2，較晚觸發 P1／P2。配股時帳冊股數也不會增加。
  - S1／S2 沒有限價帶，不受 MISSED 影響。

**對 PR-B 字面**
- 可以寫「判定用的開盤價是日線的原始開盤價，沒有做除權息還原」。
- 不要寫「等於你在券商的成交價」。另外，指令股數可能是零股，零股交易的成交價與整股開盤價未必相同【推，領域常識，不是讀碼所得】。
- MISSED 的原因只寫「開盤價超出限價帶」，不要推斷漲跌原因。
- 除權息對限價帶與停損的影響是既有缺口，**建議另立追蹤列**，由風控判斷要不要告訴 CEO。它不屬於 PR-B。

**還缺什麼**：要完全確認，需在 CEO 電腦挑一檔近期除權息股票，核對除息日前後的快取開盤、收盤與交易所公布值。TPEx 檔頭也註明第二次實機確認尚未完成（`data/providers/tpex.py:7-22`）。

---

## 4. TA 介面的實作問題
**`SETTLED_SINCE_RULE_IDS`：正好是 `("S1", "S2", "P1", "P2", "P3")`**（`store.py:288`；PR1 `store.py:293`），且已有測試釘住（`tests/test_playbook_n190_settlement_note.py:180`）。可直接使用。

**需要 TA 先處理**
1. **行事曆退化會讓保留期變短，牴觸 RC-2470。** 觀測範圍外只看週一到週五（`data/calendar.py:82-85`），假日被當成交易日，`shift(-20)` 走過的日曆天較少，起始日變**晚**，列會提早消失。三種情況：
   - 日線全部取不到；
   - 規則集未確認時用的 `TradingCalendar(())`；
   - 最後一根日線之後遇到假期。

   TA 說「稀疏時保留期變長」只在**觀測範圍內**缺日時成立。最簡單的修法：範圍外一律不算交易日並設日曆天上限，或退化時改用固定較長的日曆天數（例如 45 天）。數值由 TA 定。退化時也不得寫「20 個交易日」。
2. **S2 的判斷要加「沒有批次號」。** 帳冊認定的整檔賣出要求 `batch_no IS NULL`（`store.py:324`、`:338-345`），TA 表只看規則代號。有批次號的 S2 會走逐批動帳、不寫動帳紀錄，會被誤標 `not_recorded`。現行程式不會產生這種列，直接用 `is_s2_fill` 的條件即可避免。
3. **單列解析失敗的範圍。** TA 4.1 寫解析失敗時整個區塊 `unavailable`；但 `settled_at` 無法解析要走選項 A（逐列列出）。建議明訂：`settled_at` 與開盤價壞值逐列處理，其他必填欄壞掉才整塊 `unavailable`。
4. **X3 要標哪一種**，見第 1 節。

**實作時自行處理即可**
- **既有測試限制 `store.py` 的寫法**：
  - `"S2"` 字面不得再出現，SQL 也不得寫 `'S2'`（`tests/test_playbook_s2_fill.py:720-742`）。要用常數加參數綁定，或用 `s2_fill_entry_sql("d")`。
  - Python 字串 `"executed"` 只准出現在兩處（`:774-780`）。`booking_state` 純函式若放進 `store.py` 會讓測試失敗，**應放 `service.py` 或新模組**。SQL 長字串內含 executed 不受影響。
- **時鐘**：`PlaybookService` 目前沒有可注入的時鐘（`service.py:1640-1646`），`evaluate_today` 只收 `today` 日期。台北今天需要新增時鐘參數，且要有預設值，避免改動既有建構處。
- **接線**：在 `evaluate_today` 的 `commit_evaluation`（`service.py:2418`）返回之後；未確認路徑在 `_unauthored_evaluation`（`:2233`）另接一次。兩處共用同一函式。
- **`result_text`**：`SettledLineResponse` 由 `/today` 與 `POST /settle` 共用（`api/playbook.py:468-494`），兩個端點都會多這個欄位。要涵蓋 EMERGENCY。
- **empty 的定義**：期間內沒有列、但有「沒有判定日期」的列時，狀態仍應是 `listed`。
- **seam 登記**：機制是一個 owner 一個 `approved/<owner>.json`，支援 `added_keys`（`tests/seam_helpers.py:57-58`、`:127`、`:160-162`）。看起來可直接登記，但未執行驗證。
- **效能**：SQL 不設日期下界，每次 `/today` 會讀全部已判定列，並逐列跑子查詢；目前沒看到這幾張表有索引。單人帳冊的量應可接受【推】，不需為此加索引（那會動到資料表）。

---

## 沒有驗證到
- 沒有讀 DB：不知道是否真有 B3～B6、S2b、S2c、X2、X3 的列。唯讀清點可參考 `scripts/n177_n190_backtrack_probe.py:139-147`（無紀錄的 S2）與 `:207-215`（批次缺失）。
- SQL 示意沒有執行；B6 的並發成因沒有重現。
- 來源端未還原的性質沒有連網確認。
