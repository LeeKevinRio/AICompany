# D60：ADR-0051 複核與 ADR-0042 實作狀態

- 審查者／交件者：tech-architect
- 日期：2026-12-28
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

# D60：ADR-0051 複核與 ADR-0042 實作狀態（tech-architect，2026-12-28）

只讀檔，沒有執行程式或測試，沒有讀 DB。行號取自 `product/stock-desk` 現況。

## 評估摘要

- **ADR-0051：方向採用，須套用第 7 節修訂後才送風控。** 四處分歧已依風控寫入，確認無誤。B9～B12 成立；失效條件與回歸測試成立，另有增修。
- **ADR-0042 未實作。這是已知並由 CEO 凍結的待辦，不是遺漏。** 凍結依據是 CEO #144（追蹤清單 :492）。12-15 第四題 CEO 又選了「暫停工作維持暫停」（:1277）。缺口是 ADR-0042 檔頭沒寫實作狀態，本報告附補註。
- **N-198 不併入 PR-B，也不併入 PR-1。** 建議維持 P1 獨立案，兩段修正上線後再請 CEO 決定是否解凍。
- **PR-B 不得把「判定成交」寫成「帳冊已處理」。** 後端新增 `booking_state`，只在有證據時才說帳冊有記入或沒有記入。逐批賣單查不出來，標為「無法確認」。
- **「本次結算」清單採逐筆標示**，由後端加欄位；否決「只保留新區塊」。
- **ADR-0039 群組 B 沒有實作，「留在群組 B 追蹤」目前沒有畫面承接。** ADR 要照實寫，並登記負責人與期限。
- **新發現，請風控裁定（第 4.4 節）**：MISSED 後同批再開單，和 B-2 第 1 點合起來，可能讓帳冊記成持有、實際沒買。

---

## 1. ADR-0051 複核

| 項目 | 判定 |
|---|---|
| B9 | 成立。「已判定」要寫成 `status IN ('executed','missed')`，不能只看 `settled=1` |
| B10 | 成立，但要素 5、6 的字面前提要修（第 2 節第 1、2 題） |
| B11 | 成立，並定案為逐筆標示 |
| B12 | 成立，範圍要加上「本次結算」逐筆標示的字面，含 EMERGENCY 列 |
| 失效條件 1、3、4、5 | 成立 |
| 失效條件 2 | 成立；補「N-198 解凍」與「動帳稽核表語意改變」 |
| TA-1～TA-3 | 成立 |
| TB-2、4、5、7、9、11 | 修正 |
| TB-1 | 補「行事曆相同」的前提：資料載入結果不同時，期間起點可能不同 |
| TB-12～TB-15 | 新增 |
| TA／風控四處分歧 | 確認無誤。第 4 處（B2 與 RC-2460）以「既有欄位零變動，只准加欄位」解決 |

---

## 2. tech-writer 的 8 題

**(1) claim 成功而動帳失敗的列**

照列，判定結果仍是「帳冊判定成交」，另給 `booking_state`。只用現有資料判斷，不推算股數：

| 列 | 條件（依序判斷） | `booking_state` |
|---|---|---|
| MISSED | — | `not_applicable` |
| 買單 | 沒有批次號、批次不存在，或批次為 planned／skipped | `not_recorded` |
| 買單 | 同一批有兩筆以上 executed 買單（不限期間） | `unconfirmed` |
| 買單 | 其他（批次 open／closed） | `recorded` |
| S2 | `playbook_fill_moves` 沒有該列的紀錄 | `not_recorded` |
| S2 | 有紀錄，合計 0 股 | `nothing_moved` |
| S2 | 有紀錄，合計大於 0 | `recorded` |
| S1、P1～P3 | 一律 | `unconfirmed` |

- 買單可以確定沒記入，是因為成交動帳必把批次改成 open，而且批次不會回到 planned（`store.py:1744-1745`、`:1868-1885`）。條件與 N-199 的 N199-A 相同，另加沒有批次號與批次不存在兩種。
- 狀態是讀取當下的判斷。讀取剛好落在 claim 與動帳之間時，會短暫顯示 `not_recorded`，下次讀取就更正。

**(2) 判成交但帳冊已無持股，與要素 5**
- 事實：動帳是 `min(剩餘, 指令股數)`，剩餘為 0 時減 0 股（`store.py:1888-1915`）。現行 N2 只涵蓋 EMERGENCY（`service.py:1837-1842`）。
- S2 可由 `nothing_moved` 分辨。S1、P1～P3 沒有逐筆動帳紀錄，分辨不出來。
- 重放歷來賣單可以估算，但那等於推算動帳股數，違反 B5；遇到中斷列時結果也不可信。不採。
- 因此要素 5「帳冊已減少股數」不能當成必然事實，只能寫「可能已減少」，或寫成區塊常駐句。字面歸風控。
- P1～P3 同樣可能券商沒成交而帳冊已減少，事實前提與停損賣單相同。

**(3) `settled_at` 空值**
- 同意選項 A：一律列出，標明沒有判定日期紀錄，排在最後。無法解析的值同樣處理。
- 必須先用 `status` 與 `action` 篩選，否則順延、跳過列會全部跑進來。

**(4)「今天」與行事曆**
- 「今天」用**台北今天**，不用 `as_of`。
- 行事曆用 `evaluate_today` 在 `service.py:2360-2363` 建好的同一份，不另建。
- 起始日 `window_start = calendar.shift(台北今天, -20)`，條件是 `判定日 >= window_start`。這和 ADR-0039 的 `today <= shift(判定日, 20)` 等價，而且可以直接印出起始日。
- 判定日當天算第 0 天。不設上限，時鐘誤差才不會漏列。

**(5) 稀疏日曆**
- 做法相同：SQL 不設 `settled_at` 下界，由 Python 判定。
- 理由略有不同：PR-B 讀取時行事曆已建好，理論上可算出精確下界。但字串比較容易出錯，空值也要例外處理，不值得。
- 稀疏時保留期變長，方向安全。
- 最後一根日線之後只看週一到週五，長假期間可能提早移出，補到日線後又出現。字面宜用「約」，並印出實際起始日。

**(6) B8 未確認規則集**
- 照讀照列，用同一個函式，行事曆用 `TradingCalendar(())`，與群組 B 做法一致。只有 SELECT，不結算、不寫入。
- 正常情況結果是「確認為空」。ADR-0039 S-6 已論證此狀態下不會有 R 系列買單。

**(7)「本次結算」清單**

| 選項 | 與 B2 | 與 EMERGENCY 排除 | 判定 |
|---|---|---|---|
| 逐筆標示 | 既有欄位、筆數、順序不變，只在 `SettledLineResponse` 加 `result_text` | EMERGENCY 留在本次清單並標示；新區塊照舊排除 | **採用** |
| 只保留新區塊 | `settled` 仍回傳但畫面不顯示 | EMERGENCY 會失去唯一的逐筆顯示處，或要前端自行篩規則 | 否決 |

- 剛判定的列第一次會同時出現在兩處。兩處都有標示，符合 RC-2460，用同一個函式產生即可一致。

**(8) G1 拒絕的買單**
- 不進新區塊，因為它沒有判定結果。
- 它每次開頁都會留在 `settlement.unsettled`，並附原因，所以沒有消失問題。
- 區塊要有一句常駐說明：尚未判定的單不在這裡（含缺開盤價、G1、未到期）。

---

## 3. ADR-0042 的實作狀態

**未實作**
- `app/playbook/` 內搜尋不到 `claim_and_settle`、`_settle_on`、`ClaimInvariantError`、`SettleOutcome`。
- 現行仍是 `service.py:1819` claim（自己 commit），再到 `:1843` 動帳（另一個交易）。

**已知待辦**

| 日期 | 紀錄 |
|---|---|
| 11-08 | CEO #111 核可，期限第三包（清單 :427） |
| 11-14 | CEO #144 凍結 N-198 與前置單 N-177b（:492） |
| 12-15 | N-198 仍在凍結名單；N-199 已於 11-08 合入（:1271、:1273）。同日 CEO 第四題選「維持暫停」（:1277） |

- 風控 RC-1993 與 ADR-0049 D5、Q-5 都已把這個時間窗當作已知前提。
- 原 ADR 要求延期須 CEO 書面同意。我認為 #144 加 12-15 的回答已涵蓋，請 coordinator 確認並登記。

**發生條件**：claim 已 commit、動帳還沒 commit 之間，發生下列任一項：
- 後端視窗被關、電腦關機或當機；
- 後端以 `--reload` 啟動（`dev-up.bat:150`），更新程式檔時工作程序重啟【推】；
- 寫鎖等待逾時（`database is locked`），兩個 `/today` 或出清並行時較可能；
- 動帳程式丟例外。

時間窗很短，實際頻率沒有量測。丟例外時那次 `/today` 會失敗，但下次開頁看起來正常。

**後果**

| 中斷的列 | 帳冊 | 對使用者 |
|---|---|---|
| 買單 executed | 批次仍 planned，現金沒扣 | 券商若已買到，停損停利與全部出清都不涵蓋；同一批之後可能再開買單 |
| 賣單 executed | 股數沒減，現金沒加 | 條件仍成立時會再出賣單，照做可能賣超過 |
| MISSED | 少算一次未成交次數 | 影響小；最多多重試一次 |

- 定稿 1 已請 CEO 下賣單前先核對券商剩餘股數，方向涵蓋賣單這一項。
- ADR-0049 PR-1 之後，中斷的買單歸 D 類，持續預留現金；階段二的 K3′ 會擋同批重開。但帳冊少記持股仍在。
- **偵測缺口**：N-199 的三組 SQL 都只查買單。逐批賣單的中斷列，在我讀到的部分沒有對應檢查（沒有通讀整支工具）。

**處置建議**
1. 優先度維持 P1，獨立案。
2. **不併入 PR-1**：任務單 :60 要求 `claim_directive` 零 diff，:125 明列 N-198 不在範圍。
3. **不併入 PR-B**：PR-B 是唯讀揭露，N-198 會讓確定性失敗變成今日頁面持續停擺，風險性質不同，也會拖累 01-22 期限。
4. 解凍時點建議在兩段修正與 PR-B 上線後（01-22 之後），由 CEO 決定。
5. 解凍時 TA 要先出補充，內容三項：
   - 作廢列的 SQL 文字基準（ADR-0049 :508）；
   - 若 N-177b 仍凍結，走 N198-C9 路線；
   - `booking_state` 的重審。
6. RC-2253 期間同樣不得推送 N-198。
7. 提前觸發：出現任何一筆 `not_recorded` 買單，或 CEO 回報符合此型態，當天送風控與 TA 重議優先度。

---

## 4. 事實表中的架構事項

**4.1 SELECT 位置與三態**
- 放在 `commit_evaluation`（`service.py:2418`）返回之後，用獨立連線。
- 指令列、批次狀態、動帳紀錄用**同一句 SELECT**（子查詢或 JOIN）讀完，取得單一快照。
- 三態為 `listed`／`empty`／`unavailable`。讀取或解析失敗時整個區塊是 `unavailable`，寫伺服器 log，不讓 `/today` 失敗。
- 只接這個新讀取的例外，不得包住結算、評估或 commit。

**4.2 台北日期換算**
- `datetime.fromisoformat(settled_at)`；沒有時區的視為 UTC；再 `.astimezone(ZoneInfo("Asia/Taipei")).date()`。
- 台北今天＝`datetime.now(UTC)` 用同一個函式換算，時鐘要可注入。
- 不得在 SQL 用 `date(settled_at)`。

**4.3 篩選條件**

`settled=1 AND status IN ('executed','missed')`，再加下列其一：
- `action='buy'`；
- `action='sell'` 且 `rule_id` 在 `SETTLED_SINCE_RULE_IDS`（`store.py:288`，唯一定義，不得另抄）。

**4.4 MISSED 之後同批再開單（供風控裁定）**
- 既有設計：批次仍 planned；K2 只擋同一標的、同一預定執行日（`store.py:565-573`）；G1 只擋已離開 planned 的批次。所以三者都不會擋。
- 階段二的 K3′ 也不擋：MISSED 不在預留集合（ADR-0049 :135）。
- 和 **B-2 第 1 點**「同一批下過單就不再買」合起來有兩種情形：
  - 券商已成交、帳冊 MISSED：不再買是對的，可避免重複買進。
  - 券商也沒成交：CEO 照規則不買新單，但新單若被判成交，**帳冊會記成持有，之後會出現實際沒有的持股的賣出指示**。定稿 1 第 3 點已有一般提醒，但沒連到這個成因。
- 請風控裁定：MISSED 買單列是否加寫「同一批可能再出現買單」，以及第 1 點在第二種情形是否需要補充。程式不改。

**4.5 S2 的歷史差異**
- 不寫日期分支。舊版程式判定的 S2 沒有動帳紀錄，當時帳冊也確實沒動，自然落在 `not_recorded`。

**4.6 群組 B 未實作**
- ADR-0039 是 accepted，但群組 B 另有閘門，程式不存在。它也不在 #144 逐項列出的凍結名單上。
- ADR-0051 應寫「設計已核可、尚未實作、目前沒有畫面承接」，並要求登記追蹤列。
- 日期口徑：台北 00:00～08:00 判定時，UTC 與台北差一天。建議群組 B 開工時由 TA 出補充改用台北，現在不動 ADR-0039。是否接受過渡差異由風控定；群組 B 未上線前，同頁不會出現兩種口徑。

---

## 5. PR-B 工作拆分與介面約定

**介面（由本 ADR 定；改動要回 TA）**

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
    open_price: str | None
    settled_on: str | None         # Asia/Taipei date
    booking_state: Literal[
        "recorded", "not_recorded", "nothing_moved", "unconfirmed", "not_applicable"
    ]
    text: str
    notes: list[str]

class RecentSettlementsBlock(BaseModel):
    state: Literal["listed", "empty", "unavailable"]
    window_start: str | None
    heading: str
    notes: list[str]
    rows: list[RecentSettlementRow]

# TodayResponse.recent_settlements: RecentSettlementsBlock   (never None)
# SettledLineResponse.result_text: str                       (additive)
```

前端只渲染 `heading`、`notes`、`text` 與 `result_text`，其餘欄位供測試與 key 使用，不得拿來組句。

**PR-A 的界線**
- 只動 `PendingExitBlock` 的訂閱方式與其測試。
- 不新增欄位，不改 `types.ts`、`SettlementPanel.tsx`、`providers.tsx`，也不預留 PR-B 的欄位。

**任務單大綱**

| # | 工作 | 承辦 | 前置 |
|---|---|---|---|
| 1 | 字面：區塊標題與常駐句、各狀態列、三態句、`result_text`（含 EMERGENCY）、三個結算句 | creative-lead → 風控逐字定稿 | 本 ADR 修訂經風控審 |
| 2 | store 唯讀查詢、`booking_state` 純函式、台北日期函式 | dev-lead | CEO 核可 ADR |
| 3 | service 兩條路徑接線、三態、API 欄位 | dev-lead | 2 |
| 4 | 定稿字面寫入 `wording.py` | dev-lead | 1 |
| 5 | 新區塊與 `SettlementPanel` 逐筆標示 | frontend-engineer | 3 的型別、4 |
| 6 | TB-1～TB-15 | dev-lead、frontend-engineer | 隨 2～5 |
| 7 | 審查 → 實機驗收 → 風控終核 | qa-reviewer、qa-e2e、風控 | 全部 |

- 以 PR-1 合入後的基底開發或 rebase；PR-A 先合。
- seam golden 不得重錄。新欄位依 `approved/<owner>.json` 機制登記；含牆鐘日期的值要用固定時鐘。能否直接登記，請 dev-lead 開工時先確認。

---

## 6. 需要 CEO 核可或知悉的事項（問句由風控定稿）

**核可**
1. ADR-0051：排程台新增常駐區塊，列出約 20 個交易日內判定過的買單與停損停利賣單；「本次結算」逐筆標示結果。
2. 全部出清的賣出結果不在這次範圍，仍然會消失；是否接受，以及群組 B 的期限。

**知悉，可併在同一題的代價說明**

3. 逐批賣單只能說「帳冊判定成交」，無法逐筆確認帳冊真的減了股數。
4. 只揭露不更正帳冊；超過期間仍會消失。

**之後另問，不和本案綁在一起**

5. N-198（連同 N-177b）是否解凍及期限，建議 01-22 之後。

---

## 7. ADR-0051 修訂文字（可機械套用）

**R-1　取代 Context 第 6 點第三個子項（「EMERGENCY 賣出的…」整行）**
```markdown
   - EMERGENCY 賣出的「近期已結算」屬 ADR-0039 群組 B。該設計已核可，但另有風控閘門，**尚未實作**（`app/` 內搜尋 `SETTLED_EXIT`、`settled_exit` 沒有結果），目前沒有任何畫面承接。
7. **判定不等於動帳**：claim 與動帳仍是兩個交易（`service.py:1819`、`:1843`）。ADR-0042（accepted）已決定合併，但 N-198 尚未實作，依 CEO #144（2026-11-14）凍結，CEO 於 2026-12-15 選擇維持暫停。中途失敗時，列已是 executed 或 missed，帳冊沒有動，之後不會重做。另外，賣出判定成交時若帳冊已無持股，實際減少 0 股。
```

**R-2　取代 Decision 2～8**
```markdown
2. **新欄位**：`TodayResponse.recent_settlements`，永遠不為 null，列出期間內已判定（成交或 MISSED）的買單與 S／P 賣單。欄位：
   - 區塊：`state`（`listed`／`empty`／`unavailable`）、`window_start`、`heading`、`notes`、`rows`；
   - 每列：`directive_id`、`symbol`、`batch_no`、`action`、`rule_id`、`shares`、`execution_date`、`status`、`open_price`、`settled_on`、`booking_state`、`text`、`notes`。
   - 前端只渲染後端字串，不得用其他欄位組句。改名或改形狀要回 tech-architect。
3. **資料來源與讀取位置**：每次由指令日誌讀出，不依賴本次有沒有執行結算。在 `commit_evaluation` 返回之後，以獨立連線用一句 SELECT 讀出指令列、所屬批次狀態與 `playbook_fill_moves`。讀取或解析失敗時 `state = unavailable` 並寫伺服器 log，不讓 `/today` 失敗；只接這個新讀取的例外。
4. **篩選條件**：`settled = 1` 且 `status` 為 executed 或 missed，並且是買單，或是 `rule_id` 屬於 `SETTLED_SINCE_RULE_IDS` 的賣單。不得只看 `settled = 1`：順延、跳過、`REBALANCE` 寫入時就是 `settled=1`、`pending`（`store.py:848`），沒有判定結果。
5. **既有 `settlement` 欄位**維持「本次結算」的語意；既有欄位的值、筆數與順序不變，只在 `SettledLineResponse` 新增 `result_text`（Decision 11）。
6. **EMERGENCY 排除**，區塊內必須寫明全部出清的**賣出**不列在這裡。它的結算結果仍會消失，且目前沒有畫面承接；ADR-0039 群組 B 須在追蹤清單有獨立一列，載明負責人與期限。出清當下未結算的買單仍屬本區塊範圍。
7. **保留期 20 個交易日**，只用一個常數：
   - 起算點是帳冊判定日：`settled_at` 換成台北日期（沒有時區的視為 UTC）；當天算第 0 天。
   - `window_start = calendar.shift(台北今天, -20)`，判定日大於等於 `window_start` 就列出，不設上限。
   - 「台北今天」取自現在時刻，不用 `as_of`（UTC 日期）。
   - 行事曆用 `evaluate_today` 已建好的同一份。
   - SQL 不設 `settled_at` 下界，也不得用 `date(settled_at)`；期間由 Python 判定。
   - 行事曆稀疏時期間會變長；最後一根日線之後只看週一到週五，長假期間可能提早移出。字面用「約」，並印出 `window_start`。
8. **`settled_at` 空值或無法解析**：一律列出，標明沒有判定日期紀錄，排在最後。其餘依判定時間、id 由新到舊。
   - **8a. 帳冊記入狀態 `booking_state`**：讀取當下的判斷，不推算、不顯示實際動帳股數。依序：
     - missed → `not_applicable`；
     - 買單沒有批次號、批次不存在，或批次為 planned／skipped → `not_recorded`；
     - 同一批有兩筆以上 executed 買單（不限期間）→ `unconfirmed`；
     - 其他買單 → `recorded`；
     - S2：沒有動帳紀錄 → `not_recorded`；合計 0 股 → `nothing_moved`；大於 0 → `recorded`；
     - S1、P1～P3 → 一律 `unconfirmed`，現有資料無法逐筆確認。
   - **8b. 未確認規則集**：用同一個函式照讀照列，行事曆用 `TradingCalendar(())`；只有 SELECT，不結算、不寫入。
   - **8c. 尚未判定的單**（缺開盤價、G1 拒絕、未到期）不進本區塊，維持在 `settlement.unsettled`；區塊須有一句常駐說明。
```

**R-3　取代 Decision 11**
```markdown
11. **既有「本次結算」清單採逐筆標示**：後端在 `SettledLineResponse` 新增 `result_text`，與新區塊用同一個函式產生，前端逐字顯示；EMERGENCY 列也要標示。不採「只保留新區塊」，因為 EMERGENCY 會失去唯一的逐筆顯示處。剛判定的列會同時出現在兩處，兩處都有標示。
```

**R-4　Consequences「殘留」：取代第一點，並在清單末追加兩點**
```markdown
- EMERGENCY 的結算結果仍會消失；ADR-0039 群組 B 尚未實作，目前沒有畫面承接。
```
```markdown
- 逐批賣單（S1、P1～P3）判定成交後，無法逐筆確認帳冊是否真的減少股數。claim 與動帳之間中斷的列，由 ADR-0042（N-198）處理，本 ADR 只揭露。
- MISSED 買單的批次仍是 planned，之後的排程日可能再開同一批買單；K1、K2、G1 與 ADR-0049 的 K3′ 都不擋。本 ADR 不改這個行為，是否揭露由風控裁定。
```

**R-5　取代 B1、B2、B5～B9、B11、B12，並在 B12 之後追加 B13～B15**
```markdown
- **B1**：新讀取只有一句 SELECT，在 `commit_evaluation` 返回之後以獨立連線執行，不在寫鎖交易內。
- **B2**：engine 零 diff；claim、動帳、K1／K2 零行為改動；資料表零改動；`settlement` 既有欄位的值、筆數、順序零變動，只准新增 `result_text`。三個結算句的字面改動依 B11。
- **B5**：不得推算或顯示實際動帳股數；股數要標明是指令股數。
- **B6**：保留期、日期換算、空值處理依 Decision 7、8；保留天數只有一個常數。
- **B7**：篩選依 Decision 4，`SETTLED_SINCE_RULE_IDS` 不得另抄一份；EMERGENCY 不出現，並有測試。
- **B8**：未確認規則集時依 Decision 8b，並有測試。
- **B9**（RC-2455）：只列 `status` 為 executed 或 missed 的買單與賣單；順延、跳過、`REBALANCE` 不列。
- **B11**（RC-2452、RC-2460）：三個結算句重審；「本次結算」清單依 Decision 11 逐筆標示。
- **B12**（RC-2455）：字面經風控逐字定稿後才寫進程式，範圍包括 `result_text`、三態句與 `booking_state` 各狀態的說明。
- **B13**：`booking_state` 依 Decision 8a，寫成純函式。除 `recorded` 外，任何字面不得表示帳冊已記入、已減少股數或已收付現金。
- **B14**：`state` 三態分明；`unavailable` 不得呈現為沒有紀錄，也不得讓 `/today` 失敗；例外處理不得涵蓋結算、評估或 commit。
- **B15**：PR-A 不新增欄位，不改 `types.ts` 與 `SettlementPanel.tsx`；新欄位與型別全部由 PR-B 加入。
```

**R-6　風控要素表：第 5、6 列加註（待風控確認後定案）**
```markdown
| 5 | 判定成交的停損賣單要寫：券商可能因跌停或無量沒有成交，而帳冊已減少股數。**[TA 事實] 帳冊不一定真的減少（已無持股或中斷時沒有動）；P1～P3 也有相同情形。字面待風控修訂** | 字面、B13 |
| 6 | 沒有批次號的買單不得只寫「判定成交」，沿用 RC-2448 的例外說明，不得出現 `None`。**[TA 事實] 批次不存在、批次仍為 planned／skipped 的原因不同，不能共用「沒有批次編號」一句** | 字面＋測試、B13 |
```

**R-7　回歸測試：取代 TB-1、2、4、5、7、9、11，並追加 TB-12～15**
```markdown
- **TB-1**（B3）：結算後連續兩次 `/today`、換新 service 實例再讀，在行情載入結果與時鐘相同時，新欄位相同。
- **TB-2**（B1、B2）：SQL trace 顯示新路徑只有一句 SELECT，在 `commit_evaluation` 的 COMMIT 之後；engine 零 diff、schema 不變；`settlement` 既有測試除三個結算句與新增欄位外，斷言不改。
- **TB-4**（B6）：判定日之後第 20 個交易日仍列、第 21 個不列；遇休市日與長假；UTC 與台北日期不同日（台北 00:00～08:00）；稀疏日曆；延後多日才判定的列仍列出；SQL 不含 `settled_at` 下界。
- **TB-5**（B6）：`settled_at` 空值與無法解析的已判定列都列出，並排在最後。
- **TB-7**（B8）：未確認規則集時照讀照列，沒有任何寫入或結算；沒有紀錄時為 `empty`。
- **TB-9**（B14）：期間內沒有紀錄為 `empty`；對新讀取注入例外時為 `unavailable`，`/today` 其餘欄位正常；對結算或 commit 注入例外時仍照舊拋出。
- **TB-11**（要素 10、B11）：實機驗收區塊展開且不截斷；「本次結算」每一筆都有結果標示，含 EMERGENCY。
- **TB-12**（B13）：`booking_state` 每個分支至少一例，包括 claim 後未動帳的買單與 S2、批次不存在、同批兩筆 executed 買單、S2 合計 0 股。
- **TB-13**（B13）：逐批賣單在正常動帳、已無持股、claim 後未動帳三種情形都是 `unconfirmed`，字面不宣稱帳冊已減少。
- **TB-14**（B7）：列舉全部 `RuleId`，每一個都明確歸為納入或排除；新增代號而未歸類時測試失敗。
- **TB-15**（B2、B11）：同一列在 `result_text` 與新區塊的判定結果一致；`/today` 與 `POST /settle` 都有 `result_text`。
```

**R-8　失效條件第二點取代為**
```markdown
- 結算的交易邊界改變（例如 N-198 解凍並實作 ADR-0042 的 `claim_and_settle`），或任何改動使 `settled`、`status`、`settled_at`、批次狀態或 `playbook_fill_moves` 的語意改變。N-198 上線後，Decision 8a 要重審；部署前留下的列仍適用。
```

**R-9　「與既有 ADR 的關係」：在 ADR-0039 項下追加一點；取代 ADR-0042 一項**
```markdown
  - 群組 B 尚未實作。開工時由 tech-architect 出補充，評估改用台北日期並沿用本案的三態做法；在那之前不改 ADR-0039。
```
```markdown
- **ADR-0042**：決策不變，前提更正附在該檔檔尾。它尚未實作（N-198 依 CEO #144 凍結），本案不依賴它，也不併入它；本案以 `booking_state` 避免把判定說成已動帳。
```

**R-10　「未確認事項」：刪除「落檔時發現、尚待 tech-architect 或風控回答」起到第 7 點，改為**
```markdown
tech-architect 已於 2026-12-28 回答落檔時的 7 題，結論併入 Decision 2～8、11。尚待風控裁定：
1. 要素 5、6 的修訂，以及 P1～P3 判定成交是否也要提醒券商可能沒有成交。
2. MISSED 買單是否寫明同一批可能再開買單，以及與 B-2 第 1 點的關係。
3. ADR-0039 群組 B 用 UTC 日期、本案用台北日期，過渡期是否接受。
```

**R-11　檔頭狀態取代為**
```markdown
- 狀態：proposed（tech-architect 2026-12-28 複核完成；待風控審修訂與 CEO 核可）
```

### ADR-0042 檔尾追加（上文原文不改）
```markdown
## 補註二（2026-12-28，附加；實作狀態）

- **尚未實作。** 現行 `service.py` 仍先 `claim_directive` 再 `settle`，`app/playbook/` 內沒有 `claim_and_settle`。
- 原因：N-198 與前置單 N-177b 依 CEO #144（2026-11-14）凍結；CEO 於 2026-12-15 選擇暫停工作維持暫停。N-199 已於 2026-11-08 合入。原定「最遲第三包」的期限因凍結暫停，解凍時另訂。
- 在實作之前，Context 第 1～3 點的情形仍可能發生。
- 解凍時，tech-architect 須先出補充：ADR-0049 作廢排除子句對 N198-C2 的影響；N-177b 若仍凍結，依 N198-C9；ADR-0051 `booking_state` 的重審。
```

---

## 8. 下一步
1. coordinator：交 tech-writer 套用第 7 節；登記 N-198 解凍檢查點與第 3 節第 7 點的提前觸發、群組 B 獨立列、逐批賣單偵測缺口。
2. 風控（D61）：審修訂，裁定 R-10 三項，定 CEO 問句。
3. CEO 核可 ADR-0051 後，才開 PR-B 任務單。

## 沒有驗證到
- CEO 帳冊是否已有中斷列；中斷的實際頻率。
- `--reload` 造成中斷是依啟動指令推論。
- seam golden 對新欄位的登記方式沒有細讀。
- N-199 工具只讀了 SQL 與函式清單。
- PR-1 分支的程式沒有讀，D 類與 K3′ 依 ADR-0049 與事實表。
- 追蹤清單只用關鍵字查，沒有通讀。

## 相關檔案
- `/home/user/AICompany/docs/adr/0051-stock-desk-排程台today常駐揭露近期結算結果.md`
- `/home/user/AICompany/docs/adr/0042-stock-desk-排程台結算的claim與動帳併入同一寫鎖交易.md`
- `/home/user/AICompany/docs/adr/0049-stock-desk-排程台鐵律1現金底線預留在途買單.md`
- `/home/user/AICompany/work/dispatch/2026-10-17-後續追蹤清單.md`
- `/home/user/AICompany/apps/stock-desk/backend/app/playbook/service.py`
- `/home/user/AICompany/apps/stock-desk/backend/app/playbook/store.py`
- `/home/user/AICompany/apps/stock-desk/backend/app/api/playbook.py`
- `/home/user/AICompany/apps/stock-desk/frontend/app/playbook/SettlementPanel.tsx`
