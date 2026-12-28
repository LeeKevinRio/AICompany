# ADR-0051：stock-desk 排程台 `/today` 常駐揭露近期結算結果（補充 ADR-0035；與 ADR-0039 劃界；不取代任何 ADR）

- 狀態：proposed（tech-architect 2026-12-28 複核並依 RC-2465～2482 增修；待風控確認與 CEO 核可）
- 日期：2026-12-28
- 決策者：
  - tech-architect：分析與 ADR 草案（[TA]）；
  - risk-compliance-officer：2026-12-27 裁示 RC-2452～RC-2464，PR-B 字面方向 APPROVE_WITH_CONDITIONS（[風控]），有否決權；
  - tech-writer：落檔，合併兩份來源；
  - CEO：尚未核可。
- 來源簡稱（都在 `work/reviews/` 下）：
  - [TA]：`2026-12-27-排程台重複取數與結算結果消失分析-tech-architect.md`
  - [風控]：`2026-12-27-結算結果消失缺口與PR1合併前核對裁示-RC2452起-風控.md`
  - [QA]：`2026-12-27-ADR0049PR1實機驗收代跑證據-qa-automation.md`
  - [E2E]：`2026-12-27-ADR0049PR1實機驗收判定-qa-e2e.md`
  - [風控-1228a]：`2026-12-28-PRB事實表裁定與定稿1補充-RC2465起-風控.md`（RC-2465～RC-2476）
  - [風控-1228b]：`2026-12-28-MISSED後再開單與ADR0042處置及ADR0051核可問句-RC2477起-風控.md`（RC-2477～RC-2482）
  - [TA-1228]：`2026-12-28-ADR0051複核與ADR0042實作狀態-tech-architect.md`
  - [DL-D58]：`2026-12-28-PRB結算結果事實表-dev-lead.md`
  - [DL-D63]：`2026-12-28-PRB判斷條件可行性與日線還原價-dev-lead.md`
- 適用範圍：只有 product/stock-desk。程式路徑相對於 `apps/stock-desk/backend/` 或 `apps/stock-desk/frontend/`。
- 行號：除另註明外，是 2026-12-28 `product/stock-desk`（`bb33bf1d`，尚未含 ADR-0049 PR-1）的快照，請以內容定位。[風控] 引的行號取自 PR-1 分支，兩者不同。
- 標註約定：程式事實是讀碼判定，沒有執行。
- 字面規則：本檔不寫任何面向使用者文字的定稿，只寫識別名與必備要素。字面由風控定稿，前端逐字顯示。這些字面屬於 CLAUDE.md 最高原則 5 的風險閘門範圍。

## Context（背景）

1. **缺口**：結算結果（買單／賣單判定成交或未成交 MISSED）只出現在執行了那次結算的那一次 `/api/playbook/today` 回應。之後任何一次 `/today` 都不再有，不限同日。重新整理、切走分頁再切回、前一晚開過頁面，都會讓它消失（[TA] 第 2 節）。
2. **成因有兩層**：
   - **前端先後取數兩次**：`page.tsx:61` 先發出第一次請求；`PendingExitBlock` 在 `today.isSuccess` 之內才掛載（`page.tsx:150-153`），在 `PendingExitBlock.tsx:43` 再呼叫 `usePlaybookToday`。該 query 沒有設 `staleTime`（`lib/queries.ts:417-424`；`providers.tsx:9` 的 `QueryClient` 沒有預設選項），所以掛載時再抓一次。TanStack 的去重只在請求進行中有效，這兩次是先後發生（[TA] 第 1 節；[QA] 第 0.1 點實機量到第二次在第一次完成後約 30ms 開始）。
   - **後端只揭露本次結算**：待結算列只讀 `settled = 0`（`store.py:1721-1725`）。已判定的列不再進入 `settlement`，第二次回應的 `settlement` 依 `service.py:1780-1790` 或 `:1865-1871` 組出「沒有待結算」或「沒有判定任何指令」類的句子（`wording.py:1030`、`:1043`、`:1057`）。冪等是設計；沒有另外揭露先前結果是缺漏。
3. **使用者影響**（[TA] 第 3 節、[風控] RC-2452、RC-2454）：
   - 買單 MISSED：沒有明說。券商若已成交而帳冊記 MISSED，帳冊沒有這批持股，停損停利與全部出清都不涵蓋。
   - 停損停利賣出成交：部位快照不顯示剩餘股數，部分賣出看不出來。
   - 反向情形：沒有限價帶的指令一律判成交（`engine.py:1383-1386`）。停損單在券商沒成交（例如跌停）時，帳冊仍當作賣出。依 [風控] RC-2454 讀碼，賣出不清除成本、快照列出全部批次，已賣完的批次看起來仍像持有。
   - 現行結算句字面為真，但省略「先前的判定結果不在這裡」，風控判定構成遺漏性誤導（RC-2452）。
   - 即使是首次回應，結算清單逐筆只印指令行，不標成交或 MISSED（`SettlementPanel.tsx:25-31`；[E2E] 第 3 題）。
4. **B-2 第 3 點做不到**：暫停加碼的恢復條件要 CEO 比對結算結果與券商是否一致，畫面上看不到結果。照條文繼續不加碼，方向偏保守，但無法照步驟恢復（[TA] 評估摘要、RC-2452）。
5. **只修前端不夠**：去掉重複取數只讓首次回應的內容留得住；切回分頁、F5、隔日開頁仍會消失（[TA] 第 1、4 節）。
6. **限制**：
   - 不改資料表，engine 零 diff（[TA] B2）；
   - ADR-0049 C49-8 使「儲存首次回應整份重播」不可行（[TA] 方案 (ii′)）；
   - EMERGENCY 賣出的「近期已結算」屬 ADR-0039 群組 B。該設計已核可，但另有風控閘門，**尚未實作**（`app/` 內搜尋 `SETTLED_EXIT`、`settled_exit` 沒有結果），目前沒有任何畫面承接。
7. **判定不等於動帳**：claim 與動帳仍是兩個交易（`service.py:1819`、`:1843`）。ADR-0042（accepted）已決定合併，但 N-198 尚未實作，依 CEO #144（2026-11-14）凍結，CEO 於 2026-12-15 選擇維持暫停。中途失敗時，列已是 executed 或 missed，帳冊沒有動，之後不會重做。另外，賣出判定成交時若帳冊已無持股，實際減少 0 股。

## Options（方案比較）

取自 [TA] 第 4 節。

| 方案 | 優點 | 缺點 | 風險 | 判定 |
|---|---|---|---|---|
| (i) 前端去重：`PendingExitBlock` 改用 `usePlaybookToday(false)`，只訂閱快取 | 改動最小；仍只讀 `["playbook-today"]`，符合 ADR-0039；少一次 I/O | 切回分頁或 F5 後仍消失；前一晚開過頁面也看不到 | 被誤認為已修好 | 只作為 PR-A，不能單獨結案 |
| (i′) 改用 props 傳資料 | 資料流最清楚 | 改元件契約與較多測試；要修訂 ADR-0039 附錄 A | 同上 | 不採 |
| (i″) 調高 `staleTime` 或關閉自動重抓 | 改動小 | 畫面可能停在舊資料；F5 仍消失 | 下單頁資料過期 | 否決 |
| (ii) 後端常駐揭露近期結算：由 `playbook_directives` 唯讀查出 | 治本；F5、切分頁、隔日都看得到；既有欄位已有 `status`、`settled_at`、`settled_open_price` | 要新字面、新欄位、保留期 | 與 ADR-0039 群組 B 重疊，須劃界 | 作為 PR-B |
| (ii′) 儲存首次回應整份重播 | 看似完整 | 新增資料表；重播過時警示，與鎖內重算衝突 | 違反 ADR-0049 C49-8 | 否決 |
| (iii) (i)＋(ii) | 治本，也去掉多餘請求 | 兩個 PR | 低 | **採用** |

## Decision（決策）

1. **分兩個 PR**：
   - **PR-A（前端去重）**：開頁只發一次 `/today`。它不修正結算結果消失，任何紀錄與對 CEO 的說明都不得寫成「已修正」（[風控] 否決理由）。
   - **PR-B（後端常駐揭露）**：本缺口的修正。
2. **新欄位**：`TodayResponse.recent_settlements`，永遠不為 null，列出期間內已判定（成交或 MISSED）的買單與 S／P 賣單。前端只渲染 `heading`、區塊 `notes`、`undated_note`，以及每列的 `text` 與 `notes`，不得用其他欄位組句。改名或改形狀要回 tech-architect。
```python
class RecentSettlementRow(BaseModel):
    directive_id: int
    symbol: str
    batch_no: int | None
    action: Literal["buy", "sell"]
    rule_id: str
    shares: int                    # ordered shares, never shares moved
    execution_date: str
    status: Literal["executed", "missed"]
    open_price: str | None         # None when missing or unreadable
    settled_on: str | None         # Asia/Taipei date; None when missing or unreadable
    kind: RecentSettlementKind     # Decision 8a
    text: str
    notes: list[str]

class RecentSettlementsBlock(BaseModel):
    state: Literal["listed", "empty", "unavailable"]
    rule_set_confirmed: bool
    window_start: str              # Asia/Taipei date, inclusive
    window_end: str                # Asia/Taipei today
    window_degraded: bool
    heading: str
    notes: list[str]
    rows: list[RecentSettlementRow]
    undated_note: str | None       # set only when undated_rows is not empty
    undated_rows: list[RecentSettlementRow]
```
3. **資料來源與讀取位置**：每次由指令日誌讀出，不依賴本次有沒有執行結算。
   - 在 `commit_evaluation` 返回之後，以獨立連線用**一句 SELECT** 讀出：指令列、所屬批次狀態、同批 executed 買單筆數（不限期間）、該列在 `playbook_fill_moves` 的**筆數**與**股數合計**。
   - 筆數與合計各用一個子查詢，合計不得以 `COALESCE(SUM, 0)` 代替筆數判斷；不得直接 JOIN `playbook_fill_moves`，否則 S2 會依批次重複成多列。
   - 壞值的處理範圍：
     - `settled_at` 空值或無法解析 → 只影響該列，依 Decision 8 處理；
     - 判定用的開盤價空值或無法解析 → 只影響該列，`open_price = null`，用替代字；
     - 其他必填欄無法解析，或查詢、組句失敗 → 整個區塊 `state = unavailable`，寫伺服器 log。不得只略過壞掉的列。
   - 新區塊的任何失敗都不讓 `/today` 失敗；只接這個新區塊的例外。
4. **篩選條件**：`settled = 1`，`status` 為 executed 或 missed，並且是買單，或是 `rule_id` 不為 EMERGENCY 的賣單。
   - 不得只看 `settled = 1`：順延、跳過、`REBALANCE` 寫入時就是 `settled=1`、`pending`（`store.py:848`），沒有判定結果。
   - 規則代號不在已知範圍的列照列，歸 `unclassified`，不得默默排除。
5. **既有 `settlement` 欄位**維持「本次結算」的語意；既有欄位的值、筆數與順序不變，只新增 `result_text`（Decision 11）。三個結算句的字面依 Decision 10 改。
6. **EMERGENCY 排除**（RC-2472），三個條件：
   - 區塊常駐句寫明全部出清的**賣出**不列在這裡，而且它的判定結果目前只會出現在做判定的那一次開頁，之後以券商紀錄為準；
   - 「本次結算」清單保留 EMERGENCY 並逐筆標示；
   - ADR-0039 群組 B 在追蹤清單登記負責人與預估日，2027-01-22 前交風控；到期沒有日期，退回風控重新裁定。
   - 出清當下未結算的買單仍屬本區塊範圍。
7. **保留期：以 20 個交易日為下限，只能較長，不能較短**（RC-2470、RC-2482）：
   - 判定日：`settled_at` 換成台北日期，沒有時區的視為 UTC；不得用 SQL 的 `date(settled_at)`。
   - 台北今天取自現在時刻，不用 `as_of`；它就是 `window_end`，只供顯示，不作為篩選上限。
   - `window_start` 取下列兩者中**較晚**的一天，判定日大於等於它就列出：
     - (a) 台北今天之前（不含今天）往回數第 20 個**有日線的日子**。日子來源與 `evaluate_today` 組行事曆用的日線相同；不得用 `TradingCalendar.shift`，因為它在觀測範圍外會把休市的平日算成交易日。不足 20 個時沒有這一項。
     - (b) 台北今天減 60 個日曆天。
   - 不會變短的理由：有日線的日子是真實交易日的子集，缺日線時 (a) 只會更早；(b) 的 60 天內至少有 42 個平日。
   - 起點由 (b) 決定時 `window_degraded = true`。
   - 20 與 60 各只有一個常數。SQL 不設 `settled_at` 下界，由 Python 判定。
   - 字面只印 `window_start` 與 `window_end`，任何情形都不寫交易日數。
8. **`settled_at` 空值或無法解析**：先依 Decision 4 篩選，再一律列入 `undated_rows`，標明沒有判定日期紀錄；`undated_note` 註明這些列不受期間限制。
   - `rows` 依判定時間、id 由新到舊；`undated_rows` 依 id 由新到舊。
   - `rows` 或 `undated_rows` 任一不空，`state = listed`；兩者都空才是 `empty`。`rows` 空而 `undated_rows` 不空時，區塊 `notes` 仍要說明期間內沒有紀錄。
   - **8a. 每列歸類 `kind`**：純函式，依序判斷，第一個成立的就是結果。它描述讀取當下，不推算、不顯示實際動帳股數。

     | 順序 | 條件 | `kind` | 風控代號 |
     |---|---|---|---|
     | 1 | 買單，規則不是 R1 | `unclassified` | X3 |
     | 2 | 買單 missed，沒有批次號或批次不存在 | `buy_missed_no_batch` | B7 |
     | 3 | 買單 missed，其他 | `buy_missed` | B2 |
     | 4 | 買單 executed，沒有批次號 | `buy_no_batch_number` | B3 |
     | 5 | 買單 executed，批次不存在 | `buy_batch_not_found` | B4 |
     | 6 | 買單 executed，批次為 planned 或 skipped | `buy_not_opened` | B5 |
     | 7 | 買單 executed，同一批有兩筆以上 executed 買單（不限期間） | `buy_multiple_fills` | B6 |
     | 8 | 買單 executed，其他 | `buy_recorded` | B1 |
     | 9 | S2 executed、沒有批次號，動帳紀錄筆數為 0 | `s2_no_move_record` | S2c |
     | 10 | 同上，筆數大於 0 且股數合計為 0 | `s2_nothing_moved` | S2b |
     | 11 | 同上，股數合計大於 0 | `s2_moved` | S2a |
     | 12 | S1 executed，批次存在 | `stop_sell_executed` | S1 |
     | 13 | P1～P3 executed，批次存在 | `profit_sell_executed` | P1 |
     | 14 | P1～P3 missed，批次存在 | `profit_sell_missed` | P2 |
     | 15 | 其他（含沒有批次號的非 S2 賣單、有批次號的 S2） | `unclassified` | X3 |

     - 風控代號 S1、P1、P2 是狀態，不是同名的規則代號；只供送審，不得出現在畫面上。
     - 沒有開盤價（X2）與沒有判定日期（X1）可與任何 `kind` 並存，寫在該列 `notes`。
     - 字面依 `kind` 選句，一個 `kind` 一種句子；後果逐列放在 `notes`，不分組。
     - `buy_multiple_fills`：兩筆都入帳（G1 之前的舊重複列，或兩個請求同時結算）與只有一筆入帳（前一筆中斷）都可能。只能寫「可能只有一筆記入」這類不確定的說法，不得斷言有一筆沒有入帳，也不猜是哪一筆。另一筆可能在期間外，不得寫成兩筆都列在這裡。
     - `s2_no_move_record` 只寫「查不到帳冊動帳紀錄」，不推斷原因（RC-2481）。
     - 讀取剛好落在判定與動帳之間時，`buy_not_opened` 與 `s2_no_move_record` 可能短暫誤標。字面要寫「讀取時」，並請讀者重新整理後仍然如此再告訴我們（RC-2481）。
   - **8b. 規則集未確認**（RC-2470）：仍以同一個函式讀出並列出已判定的列；這條路徑不載入日線，`window_start` 用 60 天，不用 `TradingCalendar(())`。只有 SELECT，不結算、不寫入。`rule_set_confirmed = false`，區塊 `notes` 另加一句說明目前不會執行結算；`state` 仍為三態，讀取失敗仍為 `unavailable`。
   - **8c. 尚未判定的單**（缺開盤價、G1 拒絕、未到期）不進本區塊，維持在 `settlement.unsettled`，由區塊常駐句說明。
9. **字面**：creative-lead 依 RC-2473～2475 與 RC-2478 一次交齊對照表，dev-lead 核對觸發條件與 `檔案:行號`（註明分支與 commit），風控逐字審；不得先寫進程式再補審。長度寫不下時退回風控，不得自行刪要素。前端逐字顯示後端字串，不自行組句。
10. **三個既有結算句**在 PR-B 同一個 PR 改寫（RC-2452、RC-2471），不併入 ADR-0049 PR-1：
    - `SETTLEMENT_SUMMARY`：用「帳冊判定成交」「帳冊判定未成交（MISSED）」；寫明只算這一次結算，且包含全部出清的賣出，所以筆數和新區塊不會相同；指向新區塊。
    - `SETTLEMENT_SUMMARY_NONE_JUDGED`：保留「本次沒有判定」；補先前判定過的結果不在這一句裡，不代表沒有成交，也不代表和券商一致；指向新區塊，並寫明全部出清的賣出不在那裡。
    - `SETTLEMENT_NOTHING_PENDING`：同上一句，再補「以券商回報為準」。
    - 指向的名稱與區塊標題用同一個常數。用「請看」，不用「都列在」，使新區塊讀取失敗時仍成立。
    - 這些句子也會出現在 `POST /settle` 的回應，該回應沒有新區塊，所以要指明是排程台頁面上的區塊。
    - `SETTLEMENT_UNAUTHORED_NOTE` 一併送審；不改時附理由。
11. **既有「本次結算」清單採逐筆標示**（RC-2471）：後端在 `SettledLineResponse` 新增 `result_text: str`，寫明帳冊判定結果、判定用的開盤價，並標明股數是指令股數；EMERGENCY 列也要標示。前端逐字顯示。
    - 判定結果的用語與新區塊由同一個函式產生。剛判定的列會同時出現在兩處，兩處都有標示。
    - 這是增加顯示字串，不改變判定、動帳或既有欄位，不牴觸 B2。
    - 不採「只保留新區塊」：EMERGENCY 會失去唯一的逐筆顯示處。

## Consequences（後果）

好處：
- 重複取數、重新整理、隔日開頁都不影響近期判定結果的揭露。
- 上線並另行通知後，CEO 可以重新使用 B-2 第 3 點。本區塊上線不等於解除暫停加碼。

壞處與代價：
- 頁面更長：區塊常駐展開，後果逐列寫出。每次 `/today` 多一次讀取，而且讀全部已判定列，成本隨歷史筆數增加；目前不為此加索引。
- 兩個 PR，各自審查與驗收。
- 日線缺漏時期間會變長，列出的筆數可能比平常多。
- 必填欄有任何一列損壞，整個區塊就顯示讀取失敗，直到修好。寧可如此，也不默默漏列。

殘留：
- EMERGENCY 的結算結果仍會消失；ADR-0039 群組 B 尚未實作，目前沒有畫面承接（Decision 6）。
- 超過保留期仍會消失。連續停市超過約 22 個平日時，60 天上限可能不足 20 個交易日。
- 帳冊只用開盤價判定，和券商實際結果可能不一致；停損與 P 系列賣單都可能在券商沒賣掉，而帳冊已減少股數。本案只揭露，不修正帳冊，也沒有更正帳冊的做法。收到 CEO 回報不一致時，依 RC-2454 由 coordinator 當天送 dev-lead 查明並通知風控；不得請 CEO 自己改帳冊，更正做法要先有書面並送審。
- 有批次號的賣單（S1、P1～P3）判定成交後，無法逐筆確認帳冊是否真的減少股數，只能靠字面說明。claim 與動帳之間的中斷由 ADR-0042（N-198）處理，本 ADR 只揭露；N-198 上線後舊的中斷列仍在，相關字面不得撤下（RC-2467）。
- 同一批有兩筆判定成交的買單，可能兩筆都已扣現金，也可能只有一筆入帳，現有資料分不出來。
- ADR-0049 PR-1 合入後，判定成交但沒有記入的買單會持續占用買進額度，沒有期限：沒有批次號、查不到批次或批次已 skipped 的，正常流程不會解除；批次仍 planned 的，要等同一批另一張買單入帳才解除。缺限價帶任一端時，系統不開任何新買單。
- MISSED 買單的批次仍是 planned，之後可能再開同一批買單；K1、K2、G1 與 ADR-0049 的 K3′ 都不擋。每一筆 CEO 沒有照做、但開盤價落在限價帶內的買單，帳冊也會記為持有，之後可能出現實際沒有的持股的賣出指示。本 ADR 不改這些行為，依 RC-2465、RC-2478 揭露，且不得放寬「下過單就不再買」。
- 讀取剛好落在 claim 與動帳之間時會短暫誤標，下次讀取會更正（Decision 8a）。
- 部位快照不顯示批次狀態與剩餘股數，已賣完的批次看起來仍像持有。另立一案，P1，目標 2027-01-22，不併入 PR-B（RC-2456）。
- `SHRINK_NOTE` 原因說明不完整（RC-2460）屬階段二，不在本 ADR。
- 頁面層 `SHRINK_NOTE` 不需要後端保留，帳冊列的 `rule_summary` 已帶同一句（[TA] 第 2、4 節）。

## 對實作的約束（qa-reviewer 逐條檢查，全部 BLOCKING）

### PR-A（前端去重）
- **A1**：開頁到穩定，只發一次 `/api/playbook/today`；dev 與 production build 各驗一次。
- **A2**：出清與確認規則後的 `invalidateQueries` 仍會更新 `PendingExitBlock`。
- **A3**：不改 `providers.tsx`，不加 `staleTime`，不關自動重抓。
- **A4**：PR 說明須寫明「結算結果在重新整理後仍會消失，由 PR-B 處理」。

### PR-B（後端常駐揭露）
- **B1**：新讀取只有一句 SELECT，在 `commit_evaluation` 返回之後以獨立連線執行，不在寫鎖交易內；規則集未確認的路徑也只有這一句新增的 SELECT。
- **B2**：engine 零 diff；claim、動帳、K1／K2 零行為改動；資料表與索引零改動；`settlement` 既有欄位的值、筆數、順序零變動。例外只有新增 `result_text`，以及依 Decision 10 改寫的結算句。
- **B3**：同一 DB、相同行情載入結果與時鐘下連續兩次 `/today`，新欄位內容相同；用新的 service 實例讀也相同。
- **B4**：每筆欄位依 RC-2474 第 7～9 點；開盤價或日期缺值要有替代字，不得留空。前端逐字顯示後端字串，不自行組句。
- **B5**：不得推算或顯示實際動帳股數；股數標明是指令股數。`playbook_fill_moves` 只用來分辨有動、動 0 股、查不到；筆數與合計分開取，不得直接 JOIN。
- **B6**：保留期、日期換算、空值處理依 Decision 7、8；不得用 `TradingCalendar.shift` 計算起點；字面不寫交易日數。
- **B7**：篩選依 Decision 4；EMERGENCY 不出現；`SETTLED_SINCE_RULE_IDS` 不得另抄一份。
- **B8**：規則集未確認時依 Decision 8b。
- **B9**：順延、跳過、`REBALANCE` 不列。
- **B10**：RC-2474（含 RC-2478 增修）與 RC-2475 全部狀態成立；RC-2473 與 RC-2478 的禁用寫法（共 26 條）為 0。
- **B11**：三個結算句依 Decision 10；「本次結算」清單依 Decision 11。
- **B12**：字面經風控逐字定稿後才寫進程式，範圍包括 `result_text`、結算句與所有狀態句。
- **B13**（RC-2481）：`kind` 依 Decision 8a，寫成純函式。
  - `stop_sell_executed` 與 `profit_sell_executed` 可以寫帳冊「可能已減少」股數，不得寫「已減少」。
  - `s2_moved` 只代表有動帳，不得寫成已依指令股數全數減少。
  - 只有 `buy_recorded` 可以寫帳冊因這筆記為持有。
  - `buy_multiple_fills` 不得斷言有一筆沒有入帳，也不得斷言只有一筆入帳。
  - `buy_no_batch_number`、`buy_batch_not_found`、`buy_not_opened`、`buy_multiple_fills`、`s2_no_move_record` 的字面都必須請讀者告訴我們。
- **B14**：壞值處理範圍依 Decision 3：`settled_at` 與開盤價逐列處理，其他必填欄才整塊 `unavailable`，不得略過壞列而不說明。`unavailable` 不得呈現為沒有紀錄，也不得讓 `/today` 失敗；例外處理不得涵蓋結算、評估或 commit；例外訊息不得進入畫面。
- **B15**：PR-A 不新增欄位，不改 `types.ts` 與 `SettlementPanel.tsx`；新欄位與型別全部由 PR-B 加入。
- **B16**：區塊標題只有一個常數，三個結算句的指向由它代入。

**實作註記（非約束，供 dev-lead）**
- `kind` 純函式放新模組或 `service.py`，不放 `store.py`：既有測試限制 `"S2"` 與 `"executed"` 在該檔的出現位置（`tests/test_playbook_s2_fill.py:720-742`、`:774-780`）。用新模組時，套件模組清單的測試要一併更新。
- S2 的條件沿用 `is_s2_fill` 的定義（`store.py:324`、`:338-345`），SQL 用參數綁定或 `s2_fill_entry_sql`。
- `PlaybookService` 新增可注入時鐘並給預設值，不改既有建構處；新區塊只從這個時鐘取現在時刻。
- `evaluate_today` 與 `_unauthored_evaluation` 共用同一個組裝函式。
- seam golden 不重錄，依 `approved/<owner>.json` 的 `added_keys` 登記。

### 風控必備要素（RC-2474，含 RC-2478 增修；取代 RC-2455 的十點）與約束的對應

RC-2455 的資料範圍、前置與期限不變。狀態字面依 RC-2475 對照表，代號與 `kind` 的對應見 Decision 8a。

| # | 必備要素 | 對應 |
|---|---|---|
| 1 | 標題，以及實際起訖日期（帳冊判定日，台北） | Decision 7、B6、B16 |
| 2 | 帳冊只用預定執行日的開盤價判定，不知道有沒有下單、券商有沒有成交，以券商回報為準 | 字面 |
| 3 | 判定成交不代表帳冊股數一定有變動；這裡無法逐筆確認；同一批再出現賣出指示時先核對券商剩餘股數，並對照自己的下單紀錄（RC-2467、RC-2478 第 26 條） | 字面、B13 |
| 4 | 範圍只有買單與停損、停利、減碼的賣出；不含尚未判定的、期間以前的、全部出清的賣出（後者依 Decision 6 寫明目前只出現一次） | Decision 4、6、8c |
| 5 | 券商結果和這裡不一致，請告訴我們 | 字面 |
| 6 | 買進仍照頁面上方的暫停加碼做法 | 字面 |
| 7 | 每筆有標的、批次、買賣、規則（附白話名稱）、指令股數、預定執行日、帳冊判定結果、判定用的開盤價、帳冊判定日期 | B4、B5 |
| 8 | S2 寫「整檔」；買單沒有批次寫異常句；兩者不同句 | Decision 8a |
| 9 | 開盤價或日期缺值時有替代字 | B4 |
| 10 | 各狀態後果，一種狀態一句 | Decision 8a |
| 10a | 買單判定成交、已記入（B1）：你如果沒有下單或沒有買到，帳冊仍記為持有，之後可能出現這一批的賣出指示；請對照自己的下單紀錄，沒有買到的那一批不要照著賣，即使手上有同一檔的其他批（上限 110 字） | 字面 |
| 10b | 買單 MISSED（B2）：之後可能再出現同一批的買進指示，下過單的那一批不要再買；之後同一批的買單若被判定成交，帳冊會記為持有，即使你沒有再買（上限 130 字） | 字面 |
| 10c | 買單沒有記入（B3～B5）：查明前可能持續占用買進額度，使之後可買股數變少，或不開新買單（RC-2468；前提見「上線順序與前置」第 12 點） | 字面 |
| 11 | 有清單、確認期間內沒有、讀取失敗、規則集未確認，四種各自不同 | `state`；規則集未確認由 `rule_set_confirmed` 與 `notes` 表示 |
| 12 | 讀取失敗不得讓 `/today` 失敗，也不得顯示成沒有紀錄 | B14 |
| 13 | 常駐展開，不收合、不截斷；字級與對比不低於 B-2（`text-sm`、`neutral-200`） | 前端 |
| 14 | 前端逐字顯示後端字串 | B4 |
| 15 | 每筆判定結果用文字寫明，不能只靠顏色 | 前端 |

其他狀態的後果句上限 90 字，區塊常駐說明合計上限 300 字；要素 10a～10c 是摘要，完整要求以 RC-2465、2467～2469、2478 為準。

## 回歸測試（由約束導出，逐條可檢查）

**PR-A**
- **TA-1**（A1）：開頁只發一次 `/today`；dev 與 production build 各一份紀錄。
- **TA-2**（A2）：出清、確認規則之後，`PendingExitBlock` 內容隨 `invalidateQueries` 更新。
- **TA-3**（A3）：`providers.tsx` 零 diff；沒有新增 `staleTime` 或關閉重抓的選項。

**PR-B**
- **TB-1**（B3）：結算後連續兩次 `/today`、換新 service 實例再讀，在行情載入結果與時鐘相同時，新欄位相同。
- **TB-2**（B1、B2）：SQL trace 顯示新路徑只有一句 SELECT，在 `commit_evaluation` 的 COMMIT 之後；engine 零 diff、schema 不變；`settlement` 既有斷言除三個結算句與新增欄位外不改。
- **TB-3**（B4、B5）：成交與 MISSED、買與賣各至少一筆，逐欄比對；指令股數大於實際動帳股數時，仍顯示指令股數並標明。
- **TB-4**（B6），每項都用固定時鐘：
  - (a) 日線完整：判定日之後第 20 個交易日仍列、第 21 個不列；
  - (b) 期間含長假，今天落在最後一根日線之後的休市平日：不得提早移出；
  - (c) 只缺最近一日、缺中間數日、指數載入失敗：起點都不晚於日線完整時的起點；
  - (d) 有日線的日子不足 20 個、完全沒有日線：起點為今天減 60 天，`window_degraded` 為 true；
  - (e) 日線稀疏但滿 20 個、第 20 個早於 60 天前：起點為今天減 60 天；
  - (f) 台北 00:00～08:00：UTC 與台北不同日時，剛判定的列仍列出；
  - (g) 延後多日才判定的列仍列出；SQL 不含 `settled_at` 下界；
  - (h) 性質測試：對隨機移除日線的行事曆，起點永遠不晚於完整行事曆的起點；
  - (i) 任何情形的字面都沒有交易日數。
- **TB-5**（B6、B14）：`settled_at` 空值與無法解析的已判定列都進 `undated_rows`，並有 `undated_note`；順延、跳過列不會混入；只有這類列時 `state` 為 `listed`，且說明期間內沒有紀錄；開盤價空值與無法解析的列照列並有替代字，其他列不受影響。
- **TB-6**（B7、B9）：EMERGENCY 賣出、順延、跳過、`REBALANCE`、未結算列都不出現；有出清戳記的買單照列。
- **TB-7**（B8）：規則集未確認時，有列、沒有列、讀取失敗三種各一例，都有目前不會執行結算的說明；期間含長假時，起點不晚於日線完整時的起點；沒有任何寫入或結算。
- **TB-8**（B10）：RC-2475 每個代號至少一例，逐字比對；全文沒有 `None`、欄位名或內部代號。
- **TB-9**（B14）：兩種清單都空為 `empty`；對新讀取注入例外、其他必填欄壞值時為 `unavailable`，其餘 `/today` 欄位正常；對結算或 commit 注入例外時照舊拋出。
- **TB-10**（B10、B12）：字面逐字等於風控定稿；26 條禁用寫法為 0；前端不自行組句。
- **TB-11**（要素 13、15、B11）：實機驗收區塊展開且不截斷；「本次結算」每一筆都有結果標示，含 EMERGENCY。
- **TB-12**（B5、B13、RC-2481）：Decision 8a 的 15 個分支各至少一例，並驗證判斷順序與各自的字面，另包括：
  - 批次為 planned 且同批有兩筆 executed 買單；
  - 同批兩筆 executed 買單，另一筆在期間外；
  - S2 動帳紀錄 0 筆、一筆 0 股、多批多筆三種，且多批時只輸出一列；
  - 有批次號的 S2、沒有批次號的 S1 與 P 系列都是 `unclassified`。
- **TB-13**（B13）：有批次號的賣單在正常動帳、已無持股、claim 後未動帳三種情形的 `kind` 相同，字面只寫「可能已減少」；S2 動帳股數小於指令股數時，字面不表示已全數減少。
- **TB-14**（B7）：列舉全部 `RuleId`，每一個都明確歸為有專屬 `kind`、排除或不產生買賣單；新增代號而未歸類時測試失敗，執行時則歸 `unclassified`。
- **TB-15**（B2、B11）：同一列在 `result_text` 與新區塊的判定結果一致；`/today` 與 `POST /settle` 都有 `result_text`。
- **TB-16**（B16）：三個結算句內的區塊名稱等於區塊標題；新區塊為 `unavailable` 時，指向句仍成立。

## 失效條件（任一成立即重審）

- 結算判定方式改變（例如不再只用開盤價，或改由券商回報寫入帳冊）。
- 結算的交易邊界改變（例如 N-198 解凍並實作 ADR-0042 的 `claim_and_settle`），或任何改動使 `settled`、`status`、`settled_at`、批次狀態或 `playbook_fill_moves` 的語意改變。N-198 上線後 Decision 8a 要重審；部署前留下的列仍適用。
- ADR-0039 群組 B 上線或改版：兩個區塊的範圍、起算日口徑要一起重審。
- 新增 `DirectiveStatus`、新增會下單的 `action` 或 `rule_id`。
- 量測顯示新讀取的成本不可接受。
- 暫停加碼解除：買單各狀態的字面與區塊常駐句第 6 點要一起重審（RC-2465）。

## 與既有 ADR 的關係

- **ADR-0035**：補充，不取代。`directives` 讀日誌（Decision 4）不變；本案只新增已判定結果的唯讀揭露。
- **ADR-0039**：劃界，不取代。
  - 群組 B 處理 EMERGENCY 賣出的近期已結算，本案排除 EMERGENCY。
  - 群組 B 的起算日是 `settled_at` 的 **UTC** 日期（Decision 10、補充一 S-7），本案依 RC-2455 用**台北**日期。兩者口徑不同。
  - 補充一 S-5 判定：authored 路徑的 calendar 可能稀疏，日曆日常數下界無法證明涵蓋 20 個交易日，群組 B 的 SQL 因此不設 `settled_at` 下界。本案的保留期有同樣的前提，實作時須處理。
  - 群組 B 尚未實作，沒有同頁並列，日期口徑不同目前可接受（RC-2472）。群組 B 上線時必須改用台北日期，或退回風控裁定；補註附在 ADR-0039 檔尾。
- **ADR-0042**：決策不變，前提更正附在該檔檔尾。它**尚未實作**：N-198 依 CEO #144 凍結，因此沒有實作預估日；檢查點與提前觸發條件見該檔補註二（RC-2479）。它維持獨立案，不是 PR-B 的合併前置；解除暫停加碼時若仍未上線，由風控個別判定（RC-2467）。本案以 `kind` 避免把判定說成已動帳。
- **ADR-0049**：不改。(ii′) 違反其 C49-8；PR-B 排在其 PR-1 之後。

## 上線順序與前置

1. **順序 PR-1（ADR-0049）→ PR-A → PR-B**（RC-2457）。[TA] 認為 PR-A 不依賴 PR-1、也可以先合，風控不採：PR-A 要等 CEO 回報 PR-1 更新完成後才推送。
2. **RC-2253 不給例外**（RC-2457）：從送出啟動步驟到 CEO 回報之前，不推送動到 `apps/stock-desk/` 的 commit 到 `product/stock-desk`。feature 分支可先做 ADR、字面、程式與審查。
3. **檢查點**：2027-01-04 CEO 仍未回報首次啟動，退回風控重新判定 PR-B 是否需要例外。
4. PR-A、PR-B 建議分開審、連續合併，CEO 只更新一次（RC-2457，suggested）。
5. **解除暫停加碼的新增前置**：PR-B 上線，且 CEO 電腦已更新並看得到該區塊。這不取代兩階段上線與風控書面解除 RC-1907。要讓 CEO 重新使用 B-2 第 3 點，另發通知並先送風控審。沒有 PR-B 就通知解除，視為 VETO。
6. **期限**：2027-01-22（和 ADR-0049 階段二同時）。2027-01-15 預估做不完就通知風控。
7. [風控] 定稿 1（給 CEO 的說明）寫明 2027-01-08 21:00（台北時間）前告知預估日期。
8. 驗收：屬資料日期與狀態標示、警示範圍，依 CLAUDE.md §2 走完整驗收（qa-reviewer＋qa-e2e）。
9. PR-B 可以開始起草字面；未經風控逐字定稿就寫進程式並合併，視為 VETO。
10. 字面對照表的觸發條件與行號由 dev-lead 核對；判斷條件的可行性與日線口徑已查明（[DL-D63]）。
11. CEO 核可用 RC-2480 定稿 4，最遲 2027-01-08 前問。發問條件：本 ADR 修訂經風控確認、RC-2477 定稿 3 已送達、一次只問這一題。CEO 沒有回覆視為「先不決定」，不得當作核可。
12. 要素 10c 的占用額度字面只在 ADR-0049 PR-1 合入後成立。PR-B 不得先於 PR-1 合入；PR-1 若撤回，這句要一起撤下並回風控。

## 未確認事項

來自 [TA]「未確認」與 [風控]「沒有驗證到」：
- production build 沒有實跑；CEO 電腦的實際版本不明。
- [TA] 沒有找到直接涵蓋第二次回應 `SHRINK_TO_ZERO_NOTE` 的測試。之後 qa-automation 已實機補跑（`work/reviews/2026-12-27-ADR0049PR1實機補跑縮到0情境-qa-automation.md`）：可用額度第二次仍大於 0 時該句仍在；剛好為 0 時改顯示停買原因句。
- 全部賣出後成本欄是否清空：[TA] 未讀到，[風控] RC-2454 讀碼判定不清空。
- [TA] 以關鍵字查 ADR，沒有逐篇通讀是否有其他處理過本缺口的決策。
- [風控] 沒有跑測試、沒有看截圖；遠端 commit 與 CI 狀態、CEO 電腦版本、RC-2252 是否送達都沒有查證。定稿 1 是否已送出，本檔沒有查證。

**已裁定或已查明（2026-12-28）**

| 項目 | 結論 |
|---|---|
| 1 claim 與動帳分屬兩個交易 | ADR-0042 尚未實作；認得出的列逐筆寫，認不出的靠字面說明（RC-2467、RC-2479、RC-2481） |
| 2 判成交但已無持股；要素 5 | 改用「可能已減少」；P 系列成交與 MISSED 都要寫（RC-2467、RC-2469） |
| 3 G1 拒絕的買單 | 由「尚未判定的指令」說明（RC-2474 第 4 點、Decision 8c） |
| 4 `settled_at` 空值 | 一律列出，和期間內的列分開（RC-2470、Decision 8） |
| 5 日期與行事曆 | 台北今天；只數有日線的日子，加 60 天上限（RC-2482、Decision 7） |
| 6 規則集未確認 | 仍要顯示（RC-2470、Decision 8b） |
| 7 「本次結算」清單 | 逐筆標示（RC-2471、Decision 11） |
| MISSED 後同批再開單 | 必須揭露，不得放寬「下過單就不再買」；買單判定成交也要寫後果（RC-2465、RC-2478） |
| 與群組 B 的日期口徑 | 過渡期可接受（RC-2472） |
| 各狀態的判斷條件 | 可在一句 SELECT 內判斷，不改資料表（[DL-D63] 第 1 節，讀碼，未執行） |
| 日線開盤價的口徑 | 未還原的原始價，限價帶用的收盤價同口徑（[DL-D63] 第 3 節，讀碼；來源端性質為推論，未連網確認）。RC-2473 第 23 條仍適用：不得請讀者拿它和券商成交價比對，零股成交價與整股開盤價也未必相同 |
| 占用買進額度的依據 | 見 [DL-D63] 第 2 節與 Consequences「殘留」 |

除權息對限價帶與停損的影響是另一個既有缺口，已另立追蹤列，不屬本 ADR。

**仍待辦**
1. 群組 B 的負責人與預估日（2027-01-22 前交風控）。
2. 各狀態字面的起草與風控逐字定稿。
