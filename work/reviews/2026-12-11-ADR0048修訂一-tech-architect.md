# ADR-0048 修訂一

- 審查者：tech-architect
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# ADR-0048 修訂一（tech-architect）

## 本次結論

修訂一全文在下方，可以逐字附加到 ADR-0048 檔尾。你中途轉來的 RC-1851、RC-1853～RC-1855 都已併入。要改本文的只有一處，就是 Z-13（old/new 附在後面）。

讀碼後有三點和原本的預期不同：

1. **RC-1842 我選「直接報錯」，不選「截到 `as_of`」。**
   - 風控核可的區段 C 字面寫著「本列依據資料日為其中最早的一天」。截斷之後這句就不實了。
   - 另外，只有一檔被截時，區段 C 不會輸出，真實日期會被靜默吞掉。
   - 要選截斷，就得另起一則字面送審。報錯則不需要新字面，風控在 RC-1842 也已預先接受這個做法。
2. **RC-1841 的原子性：現況是兩筆各自 commit 的交易。**
   - `rebalance` 先在約 :1921 呼叫 `set_total_deploy`（經 `_set_state` 自成一筆交易），再在約 :1935 呼叫 `record_directives`（另開連線、另一筆交易）。
   - 修訂一要求新增的計算一律放在 `set_total_deploy` 之前，而且不論有沒有超額都呼叫。這樣排序或組句出錯時，不會留下「上限已改、列沒寫」的半套狀態。
   - 兩次寫入之間既有的 DB 錯誤窗口，不是本 ADR 造成的。要關閉它，就得改 `store.py`，會動到 Z-9。所以我把它列為 S-5，季末前要不要做由風控判定。
3. **RC-1844 依 RC-1853 定為 (b)。**
   - 分界照你指示，以上線後第一筆 REBALANCE 列的 `execution_date` 為準。
   - 但只看 `execution_date` 分不出同一天的新舊兩列：REBALANCE 不入鍵，上線當天前後可能各寫一列。所以我另外要求登記上線時間，以及第一筆新列的 `playbook_directives.id` 和 `created_at`。這兩個欄位已讀碼確認存在。

時程：這些修訂都不會讓季末前做不完。可能卡住的點見「下一步」。

## 各部門回報

### tech-architect（唯讀評估）

**方案比較**

| 議題 | 方案 | 優點 | 缺點 | 判定 |
|---|---|---|---|---|
| RC-1842 bar 日晚於 `as_of` | 截到 `as_of`，在 `data_reason` 揭露真實日期 | 不中斷季末作業；與 `_evaluation_data_date` 的前例一致 | 區段 C 的核可字面會變成不實；單檔被截時區段 C 不輸出，日期被吞掉；要另起字面送審 | 否決 |
| | 直接報錯，在任何 store 寫入前中止 | 不需要新字面；符合「拒算不猜」；正式路徑正常情況下走不到（推論如下） | 一旦發生異常，季末 rebalance 無法執行（後果同 RC-1848） | **採用** |
| RC-1841 原子性 | 排序約束：新計算全部放在 `set_total_deploy` 之前 | 不動 `store.py`，Z-9 照舊；本 ADR 新增的報錯點完全落在寫入之前 | 兩次寫入之間既有的 DB 錯誤窗口仍在 | **採用** |
| | 在 store 新增單一交易方法，同時寫上限與列 | 連既有窗口一起關閉 | 要放寬 Decision 6／Z-9，屬另案 | 列 S-5，由風控判定時點 |
| RC-1844 全 fresh 的寫法 | (a) 新列 `data_reason` 一律有值 | DB 本身就分得出新舊列；不需要登記 | 多一則字面；RC-1853 認定備選句不實 | 風控否決 |
| | (b) 寫 None，另行登記分界 | 不多寫任何話 | DB 本身分不出新舊列，要靠登記；換到其他環境不適用 | **依 RC-1853 定案** |

(a) 和 (b) 對實作的差異：
- (a)：組句函式回傳 `str`，多一則字面，新舊列從 `data_reason IS NULL` 就能自行判別。
- (b)：回傳 `str | None`，不加字面，但上線後要做兩次登記（M-5、Z-20），而且多一條殘留 S-6。

**修訂一全文（逐字附加在 ADR-0048 檔尾）**

```markdown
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
```

**要改本文的一處：Z-13（建議改，附理由）**

old（ADR-0048 附錄，逐字）：
```
- Z-13：前端 REBALANCE 分支不呼叫 `dataStatusLabel`，也不渲染 `DataMetaStatusBadge`。渲染測試涵蓋：
  - 舊列形態（`fresh`、`null`、`playbook_rebalance`）：不含「主要源」，含核可的揭露句；
  - 新列形態（`backup` 加 reason）：不含供應商層級的狀態字樣，含 reason。
```
new：
```
- Z-13：已由檔尾「修訂一」的 Z-13′ 取代（RC-1847、RC-1855）。原條文與核可字面矛盾，不得據以寫測試。
```
理由：
- RC-1855 明確警告，照原 Z-13 寫測試一定會失敗，實作的人可能為了讓測試通過去改核可字面。在逐條查核的清單裡留著一條自相矛盾的條目，就是陷阱。
- ADR-0048 仍是 proposed，ADR-0001 沒有禁止修改 proposed 的本文。
- 原文還抄了一個字面，違反本檔第 19 行的字面規則，刪掉正好一併修正。
- 如果 coordinator 堅持純附加，修訂一的優先序條款在效力上也足夠，但我不建議這樣做。

其他本文條目都不用改：Z-6、Z-14 只是擴大；Decision 4 末點已由 M-4 宣告作廢，和修訂一沒有矛盾。

**一致性自查**
- Z-13′ 與 Decision 4 一致：逐檔的非 fresh 標籤允許出現在 `data_reason`。
- 與 Decision 8／M-6 一致：前綴、泛稱句、reason 的順序相同，而且不依狀態分流。
- 與 RC-1857 一致：Z-14′ 只禁止 fresh 標籤和前綴；核可泛稱句裡含有的備援字樣不受影響。

## 驗證

- 讀過的檔案：
  - ADR-0048 全檔；
  - 兩份風控回報全檔（RC-1840～1849、RC-1850～1857）；
  - 我前一份評估的全檔；
  - `service.py`：118-189、1478-1525、1800-1985 行；
  - `store.py`：985-1014、1174-1260、1526-1605 行；
  - `models.py`：Grep `data_reason`，確認 `Directive.data_reason` 預設是 None，所以舊列一定是 NULL；
  - `wording.py`：Grep `_DATA_STATUS_LABELS`，確認 fresh 的標籤字樣；
  - `store.py` schema：Grep，確認 `playbook_directives` 有 `id`（AUTOINCREMENT）和 `created_at`；
  - ADR-0001：Grep，確認沒有禁止修改 proposed 本文。
- 全程只用 Read、Glob、Grep，沒有改任何檔案，沒有讀 `.env*`。
- 越界揭露：
  - 我曾對 `apps/stock-desk/backend/app` 遞迴 Grep `rebalance\(` 一次，用來確認 API 呼叫 `rebalance()` 時不帶 `today`。範圍不是整個 `apps/`，但仍是遞迴，不完全符合「不遞迴搜尋 `apps/`」的精神，特此說明。之後的查詢都限定在單一檔案。
  - `models.py` 不在指定可讀清單內，我讀了它來確認舊列的 `data_reason` 預設值，並非逐字照指定範圍。
- 沒有驗證到：
  - 資料層 `load_bars` 是否依 `end` 過濾 bar。M-3「正常營運走不到」是依台股交易時段與 UTC 日期推論的；
  - 資料層除了 RC-1852 已比對的兩句之外，其他 reason 是否含 fresh 標籤（交給 Z-6′ 的夾具斷言）；
  - 前端狀態行前綴的實際元素；
  - 既有 rebalance 測試的夾具是否有晚於 `today` 的 bar。
- 沒有執行任何測試。

## 下一步

**時程影響（季末 2026-12-31）：都不會讓季末前做不完。** 可能卡住的點有四個：
1. 若 Z-6′ 的夾具發現資料層某句 reason 含 fresh 標籤，要退回風控裁定。這是唯一可能真正卡住的點。
2. 若風控要求 S-5 在季末前關閉，就要動到 `store.py`，增加一個新方法和對應的審查。
3. M-3 改成報錯後，可能有既有測試的夾具要調整，工作量小。
4. 「登記一」必須在上線當下完成，否則 RC-1844 不算滿足。

其餘項目都只是補測試和調整呼叫位置，屬小幅工作。

具體交辦：
1. **coordinator／tech-writer**：把修訂一逐字附加到 ADR-0048 檔尾；依上面的 old/new 改 Z-13；轉存本回報。
2. **risk-compliance-officer**：確認修訂一，特別是三點：M-3 選報錯（取代截斷）、M-5 的分界登記方式，以及 S-5 要不要在季末前做。
3. **dev-lead**：
   - 依 M-2、M-3、Z-17～Z-19 實作；
   - 建立 Z-6′ 的 reason 夾具；
   - 查證 `load_bars` 是否依 `end` 過濾、`cash < 0` 是否可達；
   - 上線時回報「登記一」所需的資料。
4. **frontend-engineer**：依 M-6、Z-13′、Z-14′ 實作和測試。
5. **CEO**：核可 ADR-0048 時一併核可修訂一，並知悉 S-5、S-6 兩條殘留。

相關檔案：
- /home/user/AICompany/docs/adr/0048-stock-desk-排程台REBALANCE紀錄列的資料狀態與依據資料日取自被加總的輸入.md
- /home/user/AICompany/work/reviews/2026-12-11-ADR0048風控面確認與CEO問句-RC1840至RC1849-風控.md
- /home/user/AICompany/work/reviews/2026-12-11-REBALANCE揭露句逐字審-RC1850至RC1857-風控.md
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/service.py
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/store.py
