# RC-1653 / RC-1654 合併起草：狀態標籤表與 playbook 警示句

- 起草：creative-lead
- 日期：2026-12-11
- 狀態：待 risk-compliance-officer 逐字審（本檔所有「新句」皆為草稿，未定稿）
- 依據：`work/reviews/2026-12-11-RC1636-2其他來源顯示裁定-RC1650至RC1658-風控.md` 的 RC-1653、RC-1654、RC-1655、RC-1656
- 範圍：只有字面起草；不改程式碼、不改後端邏輯、不動來源代號本身

---

## 1. 狀態中文標籤表（前後端共用同一張）

| 內部值 | 標籤 | 來源 | 說明 |
|---|---|---|---|
| `fresh` | **主要源** | 新寫 | 對應 `備援源`，同一組「來源層級」用語 |
| `backup` | **備援源** | 沿用已核可（`DataMetaStatusBadge`） | 不改 |
| `cached_stale` | **快取資料** | 沿用已核可（`DataMetaStatusBadge` compact 與完整句開頭） | 不改 |
| `unavailable` | **資料不足** | 沿用已核可（`DataMetaStatusBadge`） | 不改 |
| `insufficient_data` | **資料不足** | 沿用 `unavailable` 的已核可字面 | 見下方「insufficient_data 的處理」 |
| 其他任何值 | 照印原值 | 規則（RC-1655 第 3 點），不起草 | 保留絆線 |

### fresh 標籤「主要源」：選擇與理由

- 只說「資料從哪一層來」，不說「資料多新」，所以不含「即時」「最新」「今日」「已更新」，也不暗示即時。
- 和 `NON_REALTIME_NOTICE`（「非即時報價系統」「以系統手上……一份資料計算」）不衝突：標籤沒有任何時間宣稱。
- 和帳冊同列的「依據資料日」不衝突：時間資訊只由「依據資料日」負責，狀態標籤不重複談時間。
- 和「備援源」成對，讀者能理解降級階梯：主要源 → 備援源 → 快取資料 → 資料不足。

備選（供風控比較）：

| 備選 | 優點 | 不選的原因 |
|---|---|---|
| B「日線資料」 | 呼應 `NON_REALTIME_NOTICE` 的「日線」；不做來源層級宣稱 | 快取資料也是日線，與「快取資料」並列時分不出差別 |
| C「資料可用」 | 最白話 | 讀起來像放行或保證，不選 |

**已知限制（請風控判斷）**：`fresh` 也會用在多來源拼接的序列（ADR-0009 D-7）。此時「主要源」是否過度宣稱，取決於同列的 `data_reason`：帳冊現況已把 `reason` 緊貼徽章顯示，所以拼接事實仍會被說出。若風控認為仍有疑慮，改用備選 B。

### insufficient_data 的處理

- 出現位置：只有 `engine.py:284`（指數已可用，但 `monthly_line` 為 None）。這不是資料層的狀態值，是引擎自己寫的字面。
- 做法：進同一張表，標籤與 `unavailable` 同為「資料不足」。使用者要知道的是「資料不夠用，M1 今日未評估」，兩者後果句相同，不必讓使用者分辨內部差異。
- 此處來源是真實的 `index.source`，要保留（見第 3 節）。
- 前端：帳冊依 RC-1658 不會出現此值；表內放著無害。若風控想讓前端表只收四個已知值，後端表多一列即可，不影響一致性（請風控裁示，下方「待風控裁示」第 2 點）。
- 另一個選項（不建議）：寫成「月線資料不足」。它更精確，但需要另外確認「不足」的真正門檻，我沒讀到該門檻，不敢寫進字面。

---

## 2. 帳冊列改寫（`DirectiveLedger.tsx:88`）

只改「資料狀態」後的值；`・來源 {directive.source}` 一字不動；徽章 props、`data_reason`、`limit_note` 不動。

改寫形式：`資料狀態 {標籤}・來源 {directive.source}`

| 例 | 舊 | 新 | 徽章（不動） |
|---|---|---|---|
| 1. fresh，來源 twse | 資料狀態 fresh・來源 twse | 資料狀態 主要源・來源 twse | 無（fresh 不畫徽章） |
| 2. backup，來源 yahoo | 資料狀態 backup・來源 yahoo | 資料狀態 備援源・來源 yahoo | 備援源 |
| 3. cached_stale，來源 twse | 資料狀態 cached_stale・來源 twse | 資料狀態 快取資料・來源 twse | 快取資料（取得時間不明，可能未含最近交易日） |
| 附：未知值 foo | 資料狀態 foo・來源 twse | 資料狀態 foo・來源 twse（照印原值） | foo |

（來源代號 twse、yahoo 為舉例用，實際以資料為準。帳冊現況 `stalenessMinutes`、`isWithinTtl`、`lastBarDate` 都不帶，所以徽章走「取得時間不明」那一句；我是依 `cachedStaleLabel` 原始碼推得，未跑畫面。）

### 重複呈現（依 RC-1655 第 6 點：只指出，不自行刪減）

1. **cached_stale**：同一列出現兩次「快取資料」，一次在狀態標籤，一次在徽章開頭。
2. **backup 也重複（RC-1655 未點名的新發現）**：狀態標籤「備援源」和徽章「備援源」完全相同。
3. **unavailable**：同理會是「資料不足」兩次，但帳冊依現行邏輯不會出現（RC-1658 觸發條件）。
4. fresh 沒有重複（無徽章）。

若要合併或拿掉其中之一，另案交 art-lead 與 creative 提案後再送風控；本檔不提改動。frontend 不得自行刪減。

---

## 3. 後端警示句逐句改寫

### 共同規則

- 狀態：`{status}` 改成 `「{status_label}」`，`status_label` 來自單一函式（第 1 節的表，未知值照印原值）。加上「」是為了讓「資料狀態為「資料不足」」讀起來不像重複。
- 來源：`（來源 {source}）` 改成 `{source_clause}` 單一佔位符。
  - 真實 snapshot（或真實 index）：`source_clause` = `（來源 {真實來源代號}）`，例如 `（來源 twse）`、`（來源 demo_synthetic）`。
  - snapshot（或 index）為 None：`source_clause` = 空字串，整段省略。**不新增「無來源」或任何替代字面**。
- 為什麼用一個佔位符，不拆成兩個模板常數：後果句在兩份常數裡各抄一遍，日後改一邊漏一邊就會有版本弱化後果句。單一模板只有一份後果句。
- 空字串的判斷依據請用「snapshot 或 index 是否為 None」，不要用「來源字串是否等於 none」。這樣若真實 snapshot 將來帶出 `"none"`，仍會照印出來，絆線保留（和 RC-1658 的觸發條件一致）。
- 狀態對應函式與 `source_clause` 函式請各一個，所有模板共用。

### 3.1 `DATA_GAP_NOTE`（wording.py:251）

- 舊：`{symbol} 資料狀態為 {status}（來源 {source}），依鐵律⑤當日不產生指令。`
- 新：`{symbol} 資料狀態為「{status_label}」{source_clause}，依鐵律⑤當日不產生指令。`
- 後果句保留：「依鐵律⑤當日不產生指令」逐字保留。
- 渲染舉例：
  - snapshot 為 None：`2330 資料狀態為「資料不足」，依鐵律⑤當日不產生指令。`
  - 真實 snapshot、cached_stale 超出 TTL：`2330 資料狀態為「快取資料」（來源 twse），依鐵律⑤當日不產生指令。`

### 3.2 `DATA_GAP_HOLDING_NOTE`（wording.py:273）

- 舊：`【停損今日無法評估】{symbol} 資料狀態為 {status}（來源 {source}），依鐵律⑤當日不產生指令；本檔目前持有部位，停損/停利（S/P 系列）今日無法依規則評估。`
- 新：`【停損今日無法評估】{symbol} 資料狀態為「{status_label}」{source_clause}，依鐵律⑤當日不產生指令；本檔目前持有部位，停損/停利（S/P 系列）今日無法依規則評估。`
- 後果句保留（三處皆逐字）：「【停損今日無法評估】」「依鐵律⑤當日不產生指令」「停損/停利（S/P 系列）今日無法依規則評估」。

### 3.3 `INDEX_DATA_GAP_NOTE`（wording.py:281）

- 舊：`加權指數資料狀態為 {status}（來源 {source}），M1 今日未評估、沿用前一狀態；當日不新開倉。`
- 新：`加權指數資料狀態為「{status_label}」{source_clause}，M1 今日未評估、沿用前一狀態；當日不新開倉。`
- 後果句保留：「M1 今日未評估、沿用前一狀態」「當日不新開倉」逐字保留。
- 渲染舉例：
  - index 為 None：`加權指數資料狀態為「資料不足」，M1 今日未評估、沿用前一狀態；當日不新開倉。`
  - `engine.py:284`（`insufficient_data`，真實來源）：`加權指數資料狀態為「資料不足」（來源 twse），M1 今日未評估、沿用前一狀態；當日不新開倉。`

### 3.4 `SAME_DAY_EARLIER_LINES_DATA_GAP_NOTE`（wording.py:357）

- 舊：`{symbol} 本次資料狀態為 {status}，本次未重新評估這檔；指令帳冊中這檔的 {line_count} 筆買賣指令，是同一預定執行日稍早這檔資料可用時的評估已產生的指令，未因本次資料狀態而取消或修改，仍會照常以預定執行日開盤價在帳冊判定。`
- 新：`{symbol} 本次資料狀態為「{status_label}」，本次未重新評估這檔；指令帳冊中這檔的 {line_count} 筆買賣指令，是同一預定執行日稍早這檔資料可用時的評估已產生的指令，未因本次資料狀態而取消或修改，仍會照常以預定執行日開盤價在帳冊判定。`
- 這句本來就沒有來源，**不新增** `source_clause`（代入點 `service.py:784` 也只傳 `status`）。
- 後果句保留：「本次未重新評估這檔」「未因本次資料狀態而取消或修改」「仍會照常以預定執行日開盤價在帳冊判定」整段逐字保留。

### 3.5 `SAME_DAY_EARLIER_SP_EVALUATED_NOTE`（wording.py:965）

這句有 `{status}` 和 `{source}`（回答你的查核問題：有，兩者都有），要一併改。

- 舊：`{symbol} 本次資料狀態為 {status}（來源 {source}），本次未重新評估這檔；同一預定執行日稍早已有一次評估用資料日 {data_date} 的可用資料評估過這檔持有部位的停損/停利（S/P 系列），指令帳冊中同一預定執行日沒有這檔的停損/停利賣出指令，稍早的評估結果未因本次資料狀態而取消或修改。該次評估依據資料日 {data_date} 的收盤價，不反映之後的價格變動。`
- 新：`{symbol} 本次資料狀態為「{status_label}」{source_clause}，本次未重新評估這檔；同一預定執行日稍早已有一次評估用資料日 {data_date} 的可用資料評估過這檔持有部位的停損/停利（S/P 系列），指令帳冊中同一預定執行日沒有這檔的停損/停利賣出指令，稍早的評估結果未因本次資料狀態而取消或修改。該次評估依據資料日 {data_date} 的收盤價，不反映之後的價格變動。`
- 依 docstring 的觸發條件（cached_stale、不在 TTL、非 demo），此句一定是真實 snapshot，所以 `source_clause` 實際一律是有來源版；仍用同一佔位符，是為了全部模板規則一致。**此條件是我從註解讀到的，沒讀呼叫處，請 dev-lead 確認。**
- 後果句保留：「本次未重新評估這檔」「停損/停利（S/P 系列）」「指令帳冊中同一預定執行日沒有這檔的停損/停利賣出指令」「稍早的評估結果未因本次資料狀態而取消或修改」「該次評估依據資料日 {data_date} 的收盤價，不反映之後的價格變動」全部逐字保留。

### 3.6 `SAME_DAY_EARLIER_M1_EVALUATED_NOTE`（wording.py:979）

- 舊：`加權指數本次資料狀態為 {status}（來源 {source}），本次未重新評估 M1；M1 與快市判定維持同一預定執行日稍早一次以資料日 {data_date} 的可用資料評估的結果，本次評估不產生新的 R 系列進場指令，同一預定執行日稍早已產生的指令不因此取消或修改。`
- 新：`加權指數本次資料狀態為「{status_label}」{source_clause}，本次未重新評估 M1；M1 與快市判定維持同一預定執行日稍早一次以資料日 {data_date} 的可用資料評估的結果，本次評估不產生新的 R 系列進場指令，同一預定執行日稍早已產生的指令不因此取消或修改。`
- 同 3.5：註解寫明走 `INDEX_DATA_GAP_NOTE` 的 status 分支同條件，應為真實 index，`source_clause` 實際會是有來源版。
- 後果句保留：「本次未重新評估 M1」「本次評估不產生新的 R 系列進場指令」「同一預定執行日稍早已產生的指令不因此取消或修改」逐字保留。

---

## 4. 一致性對照與佔位符變化（給 dev-lead / frontend）

### 4.1 前後端同一張表

| 內部值 | 前端（新純函式，`app/lib/`，名稱由 frontend 定） | 後端（單一函式，名稱由 backend 定） |
|---|---|---|
| fresh | 主要源 | 主要源 |
| backup | 備援源 | 備援源 |
| cached_stale | 快取資料 | 快取資料 |
| unavailable | 資料不足 | 資料不足 |
| insufficient_data | 資料不足（前端可選收，見待裁示 2） | 資料不足 |
| 未知值 | 原值 | 原值 |

兩邊的測試都應斷言相同的字面字串（RC-1656 第 3 點）。

### 4.2 佔位符變化

| 模板 | 舊佔位符 | 新佔位符 | 代入點與備註 |
|---|---|---|---|
| `DATA_GAP_NOTE` | `{symbol} {status} {source}` | `{symbol} {status_label} {source_clause}` | `engine.py:1229-1230`、`service.py:777-780` |
| `DATA_GAP_HOLDING_NOTE` | 同上 | 同上 | 同上 |
| `INDEX_DATA_GAP_NOTE` | `{status} {source}` | `{status_label} {source_clause}` | `engine.py:278-280`（None 時省略來源）、`:284`（真實來源，status 改走標籤函式） |
| `SAME_DAY_EARLIER_LINES_DATA_GAP_NOTE` | `{symbol} {status} {line_count}` | `{symbol} {status_label} {line_count}` | `service.py:784`，不新增來源 |
| `SAME_DAY_EARLIER_SP_EVALUATED_NOTE` | `{symbol} {status} {source} {data_date}` | `{symbol} {status_label} {source_clause} {data_date}` | 呼叫處我沒讀 |
| `SAME_DAY_EARLIER_M1_EVALUATED_NOTE` | `{status} {source} {data_date}` | `{status_label} {source_clause} {data_date}` | 呼叫處我沒讀 |

### 4.3 實作注意（dev-lead）

1. **錨點比對**：`service.py:780` 的 `anchor = gap.format(...)` 用整句字串在 warnings 列表中找位置，A、B 句接在它後面。新舊格式化參數必須一致（同一個 `status_label`、同一個 `source_clause`），否則 anchor 對不上，A、B 句會掉到列表尾端。
2. **None 的傳法**：`engine.py:278-280`、`:1221-1222`、`service.py:775-776` 目前把 None 轉成 `"unavailable"` 與 `"none"`。新做法是由標籤函式把 `"unavailable"` 轉成「資料不足」，而 `source_clause` 對 None 回空字串；`"none"` 這個值不應再出現在任何代入。
3. **測試斷言**（對照 RC-1656 第 5 點）：
   - snapshot 或 index 為 None：渲染結果不含整詞 `none`、`unavailable`、`insufficient_data`，也不含「無來源」；
   - 真實但不可用（例如 cached_stale 不在 TTL）：含「快取資料」，且含真實來源代號；
   - 每句的後果句（第 3 節列出的片段）全文仍在。

---

## 5. 採用理由（寫給風控）

1. **沿用已核可標籤**：backup、cached_stale、unavailable 三個不新寫，只有 fresh 一個新字面，需要審的面積最小。
2. **fresh 只說來源層級，不說時間**：直接避開「即時」「最新」「今日」「已更新」四個禁詞，也不與 `NON_REALTIME_NOTICE`、「依據資料日」互相打架。
3. **來源省略而不改寫**：依 RC-1630 精神，None 時整段省略「（來源 …）」，沒有新增「無來源」之類字面，避免被讀成「本來就沒有來源」。真實來源一律保留代號，可追查。
4. **後果句零改動**：六句的後果句都逐字保留（見各小節），只動「狀態」與「來源」兩個佔位符。
5. **單一模板加單一函式**：避免兩份模板日後分岔、避免前後端兩張表不一致；未知值照印原值，絆線不被藏起來。
6. **語氣**：新增字面只有四個標籤與一對「」，沒有保證、安撫、建議語氣；本檔面向使用者的字面不含「沒有風險」「不影響」「已解決」「安全」「推薦」「最佳」「不用擔心」「很快」。

---

## 待風控裁示

1. fresh 用 A「主要源」還是 B「日線資料」（拼接序列的疑慮見第 1 節）。
2. 前端的對應表要不要收 `insufficient_data`（建議收；理由是共用同一張表，且帳冊不會出現，無副作用）。
3. 空來源的判斷依據是否同意用「snapshot 或 index 是否為 None」，不看字串 `"none"`。
4. 帳冊的重複呈現（cached_stale 與 backup）要不要另案交 art-lead 提案。
5. 「」引號是否可接受（只是排版，不影響意義）。

## 範圍外發現（未起草，請風控決定要不要併入）

同檔還有幾句也會印出 `{status}`（或 `{source}`），我只在 Grep 輸出和 :880-895 看到，沒有逐句審視語境：

- `INDEX_GAP_DEFER_NOTE`（:289）：`M1 今日未評估（加權指數資料 {status}），本批順延第 {count} 次。`
- `FAST_MARKET_CARRIED_NOTE`（:292）與 `FAST_MARKET_NO_HISTORY_NOTE`（:298）：都有 `加權指數資料狀態為 {status}`。
- `SETTLEMENT_NO_OPEN_PRICE`（:889）：`資料狀態 {status}／來源 {source}`。

這些會把同一批英文列舉值印到畫面上，且 `SETTLEMENT_NO_OPEN_PRICE` 的來源也可能是 `none`。建議套用同一張表與同一個 `source_clause`，另案審。

## 範圍揭露

- 讀過：RC-1636(2) 裁定檔；`DirectiveLedger.tsx` 全檔前 120 行；`DataMetaStatusBadge.tsx` 全檔；`wording.py` 的 :240-309、:345-380、:880-994；`engine.py` 的 :56-80、:262-298、:1210-1240；`service.py` 的 :760-790；`adviceWording.ts` 的 `NON_REALTIME_NOTICE`（Grep 輸出）。
- 沒有遞迴搜尋 `apps/`，沒有讀任何 `.env*`，沒有改任何程式碼。
- 沒有看畫面、沒有跑測試、沒有讀 `SAME_DAY_EARLIER_SP_EVALUATED_NOTE` 與 `SAME_DAY_EARLIER_M1_EVALUATED_NOTE` 的呼叫處。
