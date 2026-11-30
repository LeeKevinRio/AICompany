# ADR-0045 補充一草案（RC-975、RC-976）

- 審查者：tech-architect
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

「ADR-0045 補充一」草案已完成，全文在下方，可以直接附在檔尾，正文不動。結論如下：

- **RC-975（交叉引用句）**：補一列。`unusable`／`gap` 時，不顯示 `ADVICE_CARD_XREF_TO_SUMMARY`，同一位置改顯示新的 **W-19**。W-19 是三種分支共用的一句，不依分支切換。放 **F-3**，不得放 F-2。
- **RC-976（blocked／降級提示）**：照風控暫判，明文寫入「保留」，所有欄位都不變，不配 W。鎖定 `unusable` 的測試放 **F-2**，`gap` 的部分隨 F-3。
- **新發現 1（範圍比 RC-975 大）**：持有防禦型分支同樣有落空問題。依 5.1「數量區間：一律不顯示，不論方向」，這個分支的上方摘要也沒有數量區間，所以交叉引用句裡「建議數量區間已完整列於上方」一樣不成立。因此 W-19 涵蓋三種分支，不只 RC-975 點名的兩種。這點要送風控確認。
- **新發現 2（同類問題，不在兩列之內）**：`AdviceCardView.tsx:253-257` 的「上方操作摘要的結論只代表權重較高的一方。」在持有非防禦型和候選卡時，指涉一樣落空，因為上方沒有結論。我沒有自己擴大矩陣，列為未決事項送風控裁示。

## 各部門回報

### tech-architect

#### 評估摘要
- RC-975 採方案 A2：三種分支共用一句替代句，選擇只依判定狀態。否決 A1（直接拿掉，會失去 R9 指向免責事項的功能），也否決 A3（依分支各用一句，`page.tsx` 要拿到分支資訊，會在頁面上多一套判斷，違反 RC-767 的方向）。
- RC-976 採方案 B1，保留不變。否決 B2（比照 RC-970 隱藏，會把降級提示裡的 `BUDGET_FROM_DEFAULT_NOTICE` 這類揭露一起拿掉）和 B3（另外加說明句，要多一個 W，但不會多保護任何東西）。

#### 方案比較

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| A1 不可用時直接拿掉交叉引用句 | 不用新字面 | R9 指向免責事項的功能消失 | 弱化已核可的揭露 |
| **A2（採用）一句共用替代句 W-19，只依判定狀態選擇** | `page.tsx` 現在已經只拿 `barsUnusable`（`:155`），不必把分支接進頁面；只要審一句 | 句子必須在三種分支都成立，資訊量比較少（持有防禦型讀者看不出上方其實有結論） | 低；字面難寫，由 creative 負責 |
| A3 依分支各一句（W-19a/b/c） | 指涉最精確 | `page.tsx` 要取得分支，又不能自己推（5.2、RC-767），要拉線到決策卡和操作摘要共用的分支來源 | 頁面多一套判斷、耦合變高 |
| **B1（採用）blocked／降級區塊保留不變，明文寫進 5.1** | 方向偏防禦，保留比隱藏保守（RC-976）；零程式改動 | 決策卡隱藏、建議卡保留，兩邊不對稱 | 紅色 `role="alert"` 比 W-13 醒目，見未決事項 |
| B2 比照 RC-970 在持有非防禦型和候選卡隱藏 | 和決策卡一致 | 降級區塊裡的 `BUDGET_FROM_DEFAULT_NOTICE` 屬於揭露，隱藏等於弱化；追溯也會斷掉（RC-971 的邏輯） | 違反「揭露不得弱化」的方向 |
| B3 保留，另外加一句說明 | 語境更清楚 | 要多一個 W；W-13 已經寫明這一區只供追溯 | 低，但多一輪審查 |

#### 決策（ADR 草案）

以下是要附在 ADR-0045 檔尾的全文，請 tech-writer 照原文寫入。

---

## 補充一：建議卡交叉引用句與 blocked／降級提示（RC-975、RC-976）

- 狀態：proposed（隨本 ADR；本 ADR 轉 accepted 時一併生效）
- 日期：2026-11-30
- 決策者：tech-architect 草案；risk-compliance-officer 審查，有否決權；CEO 隨本 ADR 核可
- 來源：
  - [RC97x] `work/reviews/2026-11-30-F-1-risk-gate-RC970至RC977-風控.md` 的 RC-975、RC-976、RC-977「列管」
  - F-1 已合併的實作（`product/stock-desk`）：`app/position/[symbol]/page.tsx`、`app/position/[symbol]/AdviceCardView.tsx`
- 本補充不改正文任何一句。正文和本補充衝突時以本補充為準；本補充沒寫到的，照正文。

### 補 1. Context（背景）

1. **RC-975**：建議卡展開內容的第一行是 `ADVICE_CARD_XREF_TO_SUMMARY`。字面說結論、免責事項、反面論點、失效條件和建議數量區間「已完整列於上方操作摘要」。F-1 依 5.1 實作 `unusable` 欄之後，這句的指涉在下列情形不成立：
   - 持有非防禦型、候選卡：上方摘要沒有結論，也沒有數量區間；
   - 持有防禦型：依 5.1「數量區間：一律不顯示，不論方向」，上方摘要同樣沒有數量區間。
   5.1 沒有這一列，所以 F-1 依 5.3 沒有處理。
2. **RC-976**：建議卡本體有兩塊提示：
   - blocked 提示：紅色 `role="alert"` 區塊，標題「加碼建議被風險上限擋下」，下面逐句列出 `blocked_notices`；
   - 降級提示：琥珀色區塊，逐句列出 `downgrade_notices`。
   F-1 在不可用判定下照常顯示這兩塊。風控暫判保留（偏防禦、位在 W-13 之下的追溯區，和 RC-971 同一套邏輯），但 5.1 沒有明文。決策卡依 RC-970 在持有非防禦型和候選卡隱藏 blocked 句，那是決策卡（結論面）的處置，不延伸到建議卡。
3. 後端依 S1 回 `advice=None` 時，頁面走 `insufficient_data` 分支，不渲染建議卡展開內容，所以這兩列不存在。這兩列只在卡片有 advice 物件時才有作用：登記前是過渡期；登記後只在前端判定比後端嚴時（5.7）。

### 補 2. Decision（決策）

**補 2.1 5.1 呈現矩陣新增兩列**（「不變」的定義和 5.1 相同：和現在的 head 逐字、逐結構相同。分支名稱：持有防禦型、持有非防禦型、候選卡，判斷方式照 5.2）

| 呈現面 | `usable` | `unusable` | `gap` | `empty` | null |
|---|---|---|---|---|---|
| 建議卡展開內容第一行的交叉引用句（`page.tsx` 渲染 `ADVICE_CARD_XREF_TO_SUMMARY` 處） | 不變 | 三種分支一律不顯示 `ADVICE_CARD_XREF_TO_SUMMARY`，同一位置改顯示 W-19，不依分支切換。位置（展開內容第一行）、層級（不另外包 `<details>`）、樣式都照現行 | 同左，W-19 gap 版 | 不變 | 不變 |
| 建議卡本體的 blocked 提示區塊（`AdviceCardView.tsx` 中 `hasBlockedNotices` 的渲染處：`role="alert"`、標題、逐句 `blocked_notices`）和降級提示區塊（同檔 `downgrade_notices` 的渲染處） | 不變 | **不變**：三種分支照常顯示。顯示條件、字面、`role`、樣式都和 `usable` 相同，不得隱藏、移位或弱化，不配 W。DOM 順序在 W-13 之後 | 同左 | 不變 | 不變 |

- 第二列是**刻意保留**，依據是 RC-976。它和決策卡依 RC-970 隱藏 blocked 句是兩個不同呈現面的不同處置，不算不一致。日後要改成隱藏或弱化，比照 K-16 附風控核可。
- 這兩列適用於卡片有 advice 物件的情形；`advice=None` 時不存在，不算違反 5.1（同 2.10 第 3 點的邏輯）。

**補 2.2 W 編號表新增**（接在 W-18 之後；W-9、W-18 照舊不重用）

| W | 呈現面 | 出處 | 起草時點 |
|---|---|---|---|
| W-19 | 建議卡交叉引用句在不可用判定下的替代句，取代 `ADVICE_CARD_XREF_TO_SUMMARY`；三種分支共用一句；有 unusable 版和 gap 版 | 補充一 補 2.1 | F-3 |

W-19 的行為要求（只定行為，不定字面；creative-lead 起草，風控逐字審）：
1. 三種分支都要成立：
   - 不得說上方操作摘要有結論（持有非防禦型、候選卡沒有），也不得說沒有結論（持有防禦型有）；
   - 不得說數量區間列在上方（三種分支都不顯示）。
2. 保留交叉引用的功能：要引導讀者到上方操作摘要看免責事項。三種分支都有 `OPERATION_REFERENCE_DISCLAIMER`（5.1 最後一列）。
3. 如果提到反面論點和失效條件，不得用「完整」這類說法，以免和 W-6 的加註（這些內容可能受影響）衝突。
4. 不得暗示任何結論或操作方向；要通過現行的禁用詞掃描。
5. gap 版用在 `gap`。如果和 unusable 版同字，creative-lead 要明示，由風控確認。
6. W-19 常數新增在 `app/lib/adviceWording.ts`（5.4 允許新增 W 常數）；`ADVICE_CARD_XREF_TO_SUMMARY` 的已核可字面和它的定義檔都不改。

**補 2.3 PR 歸屬**（補充 5.3）
- **F-3**：補 2.1 第一列的 `unusable` 欄和 `gap` 欄（W-19 兩個版本），F-T13 全部，以及 F-T14 的 `gap` 案例。
  - F-2 **不得**實作第一列。
  - W-19 沒有定稿前，F-3 不得合併（和 W-1～W-3 一起把關）。
- **F-2**：F-T14 的 `usable`、`unusable` 案例（只加測試，不改產品程式碼）。
  - F-2 已經送審或已經合併時，改隨 F-3，由 coordinator 在 F-3 的任務單註記。
- 理由：
  1. 第一列需要新字面。F-2 是判定機制（V-3～V-5、`empty`、閘門、窮舉 switch），夾帶呈現字面會讓 F-2 卡在逐字審，numstat 也不好逐檔對帳。
  2. F-3 本來就要做 5.1 所有列的 `gap` 欄，會動到同一批呈現面。第一列的兩欄一起做，`page.tsx` 只改一次，W-19 也能和 W-1～W-3 一起審。
  3. 第二列不改程式。F-2 為了 K-12 要把 `page.tsx` 讀判定狀態的地方改成窮舉 switch，這正是最可能意外改到 `barsUnusable` 語意的地方，所以鎖定測試要在 F-2 先進來。
  4. 風控要求最晚隨 F-3，兩列都符合。

**補 2.4 測試**（補充 6.2）
- **F-T13（RC-975）**：
  - fixture 沿用 F-T7 的持有 `reduce`、`take_profit`、`stop_loss`（防禦型），持有 `hold`／0 條命中、持有 `add`、被降級的 `hold`、只有 `concentration_watch` 命中的 `hold`（非防禦型），以及候選 `add`。
  - `usable`、`empty`、null：展開內容第一行逐字等於 `ADVICE_CARD_XREF_TO_SUMMARY`，而且不含 W-19。
  - `unusable`：每一組 fixture 的建議卡展開內容都不含 `ADVICE_CARD_XREF_TO_SUMMARY` 的字串；第一行是 W-19；W-19 不在另外加的 `<details>` 子樹裡。
  - `gap`：同上，用 W-19 gap 版。
  - W-19（兩個版本）加入 `componentWordingScan.test.ts` 逐字釘住的禁用詞掃描清單。
- **F-T14（RC-976）**：
  - fixture：
    - 持有和候選各一組「`add` 因上限被擋、改成 `hold`」（有 `blocked_notices`）；
    - 一組有降級提示（含 `BUDGET_FROM_DEFAULT_NOTICE`）；
    - 一組兩塊都沒有。
  - 同一筆 advice 在 `usable` 和 `unusable`（F-3 起加 `gap`）下：
    - blocked 區塊和降級區塊的顯示與否、`role="alert"`、標題字面、逐句內容、class 都相同；
    - 不可用時，兩塊在 DOM 順序上都位於 W-13 之後。
  - 同一組 fixture 下，決策卡依 RC-970 照樣隱藏 blocked 句（既有 M-2 斷言不改，在這裡並列，鎖住兩邊刻意不同的處置）。

**補 2.5 K 條款**（接在 K-18 之後）
- **K-19**：判定為 `unusable` 或 `gap`、卡片有 advice 物件時，三種分支的建議卡展開內容都不含 `ADVICE_CARD_XREF_TO_SUMMARY`，同一位置有 W-19（`gap` 時用 gap 版）。`usable`、`empty`、null 時逐字是 `ADVICE_CARD_XREF_TO_SUMMARY`，不含 W-19（F-T13）。
- **K-20**：
  - W-19 的選擇只依共用判定狀態，不依分支，也不讀 `direction_weights`；
  - W-19 常數定義在 `app/lib/adviceWording.ts`；
  - `ADVICE_CARD_XREF_TO_SUMMARY` 的定義檔在 F-2、F-3 零差異。
- **K-21**：任何判定狀態下，建議卡 blocked 區塊和降級區塊的顯示條件、字面、`role`、樣式都和 `usable` 相同；不可用時位於 W-13 之後（F-T14）。
- **K-16 的保護對象擴及** F-T13、F-T14 和 K-19～K-21。要移除或放寬補 2.1 兩列的處置，PR 說明要附風控核可紀錄。

### 補 3. 與 F-1 已合併行為的關係
- **RC-976**：F-1 的現行行為就是補 2.1 第二列的「不變」。本補充只是把它明文寫進去，不改任何產品程式碼，也不影響 RC-977 的核可。
- **RC-975**：要改的是 `page.tsx` 渲染 `ADVICE_CARD_XREF_TO_SUMMARY` 的那一行。
  - 改的範圍：`unusable` 和 `gap` 兩欄，**持有防禦型、持有非防禦型、候選卡三種分支都改**。持有防禦型不在 RC-975 原本點名的範圍，納入的依據是 5.1 的數量區間列。
  - 在哪支 PR 改：F-3。
  - 不改的部分：`usable`、`empty`、null，以及常數本身。
  - F-3 合併前，F-1 的現行輸出（不可用時照樣顯示原句）依 RC-975 列管維持不變，不得另外開 PR 搶先修改。

### 補 4. Consequences（後果）
- 好處：
  - 交叉引用句不再指向畫面上不存在的東西；
  - blocked／降級提示的保留有明文依據和測試鎖定；
  - W-19 只依判定狀態選擇，`page.tsx` 不用多接分支。
- 壞處：
  - F-3 合併前，落空的交叉引用句還會留在畫面上。F-2 的 V-3～V-5 會讓更多批次被判為 `unusable`，所以 F-2 合併到 F-3 合併之間，出現的次數會增加。風控已接受最晚隨 F-3。
  - W-19 是一句共用句，持有防禦型的讀者從這句看不出上方其實有結論。
  - 建議卡保留「加碼建議被風險上限擋下」，決策卡隱藏，兩邊不對稱；而且紅色 `role="alert"` 在視覺上比 W-13 醒目。依 RC-976 接受。
  - 登記後在 S1 下，這兩列只在前端判定比後端嚴時才有作用。

### 補 5. 未決事項
- risk-compliance-officer：
  - W-19 兩個版本的逐字審；
  - 確認 W-19 的範圍擴及持有防禦型；
  - 確認補 2.1 第二列明文保留的寫法，包括 `role="alert"` 和紅色樣式不變；
  - 裁示 `AdviceCardView.tsx` 中 `hasOpposingDirections` 那句「上方操作摘要的結論只代表權重較高的一方。」在持有非防禦型和候選卡時指涉落空，要不要另外補一列。如果要補，取下一個可用的 W 號，隨 F-3。
- creative-lead：等風控確認範圍後，依補 2.2 的行為要求起草 W-19。
- frontend-engineer：F-3 開工前，grep `ADVICE_CARD_XREF_TO_SUMMARY` 的全部使用處，確認只有 `page.tsx` 一處。

---

#### 對實作的約束（逐條可檢查，交 qa-reviewer）
1. F-2 的 diff 不含 W-19，也不改 `page.tsx` 渲染 `ADVICE_CARD_XREF_TO_SUMMARY` 的那一行（K-20、補 2.3）。
2. F-3 合併前，W-19 已經風控逐字定稿（補 2.3）。
3. `ADVICE_CARD_XREF_TO_SUMMARY` 的定義檔在 F-2、F-3 零差異；W-19 只能新增在 `adviceWording.ts`（K-20）。
4. W-19 的選擇式只讀判定狀態，不讀分支或 `direction_weights`（K-20）。
5. `AdviceCardView.tsx` 中 blocked 區塊和降級區塊的 JSX，在 F-2、F-3 都零差異（K-21）。
6. F-T13、F-T14 都存在，而且涵蓋補 2.4 列的每一組 fixture 和每一種判定狀態（K-19、K-21）。
7. 要刪除或弱化 F-T13、F-T14 時，PR 說明附風控核可紀錄（K-16 擴及）。

## 驗證

- 讀過的檔案：
  - `/home/user/AICompany/docs/adr/0045-stock-desk-日線壞值與跳空的判定與處置.md`：全文 736 行，重點是 5.1、5.3、5.6、2.10、K-1～K-18；
  - `/home/user/AICompany/work/reviews/2026-11-30-F-1-risk-gate-RC970至RC977-風控.md`：全文；
  - `/home/user/AICompany/apps/stock-desk/frontend/app/position/[symbol]/AdviceCardView.tsx`：全文；
  - `/home/user/AICompany/apps/stock-desk/frontend/app/position/[symbol]/page.tsx`：單一檔案 Grep，加上第 130-179、530-639 行。
- 在程式碼裡核對過的事實：
  - `page.tsx:589` 不論判定狀態都渲染 `ADVICE_CARD_XREF_TO_SUMMARY`；
  - `page.tsx:155` 傳給建議卡的只有 `barsUnusable`，沒有分支資訊；
  - `page.tsx:570-575` 在 `insufficient_data` 時不渲染展開內容；
  - `AdviceCardView.tsx:141` 是 W-13，blocked 在 `:159-171`，降級在 `:173-181`，兩塊都在 W-13 之後，而且不看 `barsUnusable`；
  - `AdviceCardView.tsx:253-257` 是新發現 2 的那句。
- 沒有查證的事項：
  - 沒有確認工作目錄就是 `product/stock-desk` 的 HEAD `195a6b28`：沒有 Bash，也不讀點名以外的檔案。行號以目前工作目錄的內容為準。
  - 「持有防禦型也不顯示數量區間」依據的是 5.1 條文和 RC-975 的描述，我沒有讀 `OperationSummaryPanel.tsx` 來核對。
  - 沒有讀 `sectionTaglines.ts`、`adviceWording.ts`、`componentWordingScan.test.ts`；`ADVICE_CARD_XREF_TO_SUMMARY` 的字面以 RC-975 的引述為準。
- 遵守事項：只用了 Read 和單一檔案 Grep。沒有寫檔，沒有讀 `.env*`，沒有碰 `backend/data/`，沒有對 `apps/` 遞迴搜尋。

## 下一步

1. **tech-writer**：把上面「補充一」全文附在 `/home/user/AICompany/docs/adr/0045-stock-desk-日線壞值與跳空的判定與處置.md` 檔尾。標頭、正文和變更紀錄都不動。
2. **risk-compliance-officer**：審補充一，包括補 5 列的四項。持有防禦型的範圍和 `hasOpposingDirections` 那句，裁示結果會影響 W-19 的範圍，要先決定。
3. **creative-lead**：等第 2 步確認範圍後，起草 W-19 的 unusable 版和 gap 版，送風控逐字審。
4. **coordinator**：
   - F-2 任務單加入 F-T14 的 `usable`、`unusable` 案例，以及約束第 1、5 條；
   - F-3 任務單加入補 2.1 第一列、W-19、F-T13、F-T14 的 `gap` 案例，以及約束第 2～4、6 條；
   - 如果 F-2 已經送審，把 F-T14 改到 F-3，並註記。
5. **frontend-engineer**：F-3 開工前 grep `ADVICE_CARD_XREF_TO_SUMMARY` 的使用處。
6. **CEO**：目前沒有需要你決定的事。補充一隨 ADR-0045 轉 accepted 時一併核可。
