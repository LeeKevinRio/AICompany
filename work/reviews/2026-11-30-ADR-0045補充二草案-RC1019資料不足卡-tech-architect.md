# ADR-0045 補充二草案（資料不足卡交叉引用句，RC-1014、RC-1019）

- 審查者：tech-architect
- 日期：2026-11-30
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

- **事實大致確認，RC-1014 與 RC-1019 都成立。** 只要卡片 `action === "insufficient_data"`，不論持有或候選，`buildOperationSummary` 都會在分持有／候選之前先回 `kind: "no_action"`（`operationSummary.ts:411-419`，不是 411-416）。這個分支不渲染免責句。`page.tsx:576` 只看 `status === "ok" && advice` 就渲染建議卡展開內容，所以第 589 行的 `ADVICE_CARD_XREF_TO_SUMMARY` 會出現在資料不足卡上。在**所有判定狀態**下，這句話點名的五樣東西，上方操作摘要一樣都沒有。
- **另外查出兩個問題，影響 F-3 任務單：**
  1. **RC-1016 第 9 項的斷言前提不成立，錯在我起草的補充一。** 操作摘要裡的免責句，是後端 `card.disclaimer` 原樣傳過來的（`operationSummary.ts:334、415`）。操作摘要的程式碼路徑裡從頭到尾沒有引用 `OPERATION_REFERENCE_DISCLAIMER`。補 2.2 W-19 第 2 點寫「三種分支都有 `OPERATION_REFERENCE_DISCLAIMER`（5.1 最後一列）」，把 5.1 對主視圖的要求，誤當成操作摘要裡的內容。所以：
     - `model.required.disclaimer === OPERATION_REFERENCE_DISCLAIMER` 在 held／candidate 只是在測 fixture 怎麼寫，證明不了 production；
     - 在 `no_action`，`model.required` 根本不存在（`NoActionSummary` 只有頂層的 `disclaimer`），這個斷言會在型別或執行階段直接出錯。
  2. **5.2 的分支分類沒有涵蓋 `no_action`。** 照 5.2 的字面，持有的資料不足卡算「持有非防禦型」，不可用時要換成 W-4 並加 W-6。但 F-1 的 `resolveUnusableBarsBranch` 對 `no_action` 回 `null`（`operationSummary.ts:224`），所以標題不換，也沒有 W-6。RC-1016 第 10 項如果把資料不足卡也算進去，會亮紅燈。
- **建議採 (c)，並修正 K-19、K-20 的適用範圍：**
  - 新增 W-21，專門給資料不足卡用，不分判定狀態都用同一句，不再指向操作摘要；
  - 選句分兩層：先看是不是資料不足卡，不是的話再照判定狀態選；
  - 比照 W-20 開獨立小 PR，F-3 不得比它早合併；
  - 寫成「ADR-0045 補充二」，不改補充一的條文，只在補 2.2 第 2 點加一行指向補充二的更正註記。
- **建議方案不需要 CEO 裁定**，因為沒有推翻 2026-09-19 的裁定。但要**知會 CEO** 這是線上的現行缺陷。只有風控否決 W-21 單案、堅持操作摘要裡要有免責句時，才請 CEO 選擇（選項見文末）。

## 各部門回報

### tech-architect

#### 一、事實確認與補查

**1. `no_action` 分支到底渲染了什麼**（`OperationSummaryPanel.tsx:180-195`）
- 主視圖有三樣：
  - 大字標題 `model.reason`，也就是 `HELD_ACTION_LABELS.insufficient_data`；
  - 同一列的小字 `INSUFFICIENT_DATA_NO_EVALUATION`；
  - `StaleDataAlert`，有過期資料時才出現。
- 「詳細」（`DetailsDataMetaOnly`）只有兩行：資料來源那一行（`DataMetaPrefixLine`），以及 `HELD_ACTION_LABELS_LEGACY.insufficient_data`。
- **沒有**這些東西：免責句、反面論點、失效條件、數量區間或缺席說明、依據行、`UnvalidatedNotice`、W-4、W-5、W-6。
- `model.disclaimer` 有算出來，但從來沒有被渲染。
- `buildSummaryFooterItems` 對 `no_action` 回 `[]`（`operationSummary.ts:489`），所以截至日期句和規則版本句也不會進頁尾。
- 持有和候選的資料不足卡都走這個分支，因為 `operationSummary.ts:411` 排在 `!response.held` 之前。

**2. 資料不足卡的建議卡展開內容**
- `page.tsx:576-622` 能確認的部分：
  - summary 列有「命中 N 條」，不可用時改成 W-7；
  - 展開內容第一行是 `ADVICE_CARD_XREF_TO_SUMMARY`；
  - 第二行是持倉或候選的說明；
  - `context_notes` 清單，有資料時才出現；
  - `AdviceCardView`，傳入 `barsUnusable`、cap1 遷移提示、設定退回提示。
- 頁尾的建議卡那一組也照常放 `buildAdviceFooterItems(advice)`（`page.tsx:204`）。
- `AdviceCardView` 內部：依任務限制我沒有讀 `AdviceCardView.tsx`。依 ADR 5.1 和補充一引用的行號，裡面有：
  - 評估那一行（:254-259）；
  - 「命中規則（N 條）」或「目前沒有規則命中。」（:172-175）；
  - 方向權重區，含 `has_conflict` 那一句和 `hasOpposingDirections` 那一句（:237-257）；
  - 跳過清單（:263）；
  - `LimitsCheckList`、blocked 和降級區塊；
  - 不可用時的 W-13。
  
  這些在 `action = insufficient_data` 時各自會不會渲染，**我沒有查證**，交 dev-lead。
- **有一處說法互相矛盾，要先釐清：**
  - coordinator 說引擎「在完整度 < 0.5 而且沒有命中時」才給 `insufficient_data`；
  - ADR 補 1 第 4 點記錄了 dev-lead 讀 `engine.py` 的結果：建設方向較重、完整度又不足時，也會給 `insufficient_data`，這時有命中；
  - F-T15 第 3 組 fixture 就是建立在後者上。
  
  如果有命中，資料不足卡上的命中清單就可能被讀成結論。W-21 因此必須保留「規則明細不是結論」這層揭露。就算命中 0 條，上限清單也一樣需要這層揭露。

**3. 免責句的來源**
- 操作摘要：held 和 candidate 是 `InlineDisclaimer text={model.required.disclaimer}`（:259、:372）。這個值來自 `card.disclaimer`（`operationSummary.ts:334`），是後端字串。
- 我讀的四支檔都沒有引用 `OPERATION_REFERENCE_DISCLAIMER`。依 ADR 2.10 第 3 點 (a) 和 5.1 最後一列，它是放在主視圖的元素，很可能在 `DecisionCard.tsx`。我沒有查證這一點。

#### 二、方案比較

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| (a) `no_action` 的「詳細」補回免責句 | 一行就能做完（`model.disclaimer` 已經有值）；和 held／candidate「收進詳細」的處理一致；W-19 的「免責事項」在資料不足卡上就成立 | **只修好五項裡的一項**：在 usable 下，原句的結論、反面論點、失效條件、數量區間照樣落空，RC-1019 沒解決。部分推翻 CEO 2026-09-19 的裁定，要 CEO 同意 | 單獨採用等於假修好；仍然要另外處理原句 |
| (b) 交叉引用句改成依摘要 kind 分流 | 選句和操作摘要實際渲染的內容對得上 | **它只是選句機制，不是解法**：分流之後，資料不足卡要顯示什麼句子還是沒有答案。原句不成立；沒有 (a) 時 W-19 也不成立；拿掉又會失去揭露。牴觸 K-20 | 如果讀的是三種分支（防禦或非防禦），會重新打開 K-20 原本要防的分支漂移 |
| **(c) 新增 W-21 給資料不足卡，獨立小 PR（建議）** | 所有判定狀態下都說實話；不碰 CEO 裁定；分流維度只有一個固定的列舉值（`action === "insufficient_data"`），不讀方向、不讀分支；不可用時 W-19 也不會落到資料不足卡上，RC-1014 自然消失 | 多一輪 creative 起草加風控逐字審；K-19、K-20 的適用範圍要改；5.1 usable「不變」要多一個只限這一句的例外；F-3 的合併順序要等它 | 判斷條件和 `operationSummary.ts:411` 各寫一份，日後可能漂移。解法是抽成單一判斷函式（見約束 C-2） |
| (d1) W-19 也用在資料不足卡，加上 (a) | 不用新字面（W-19 已經定稿） | 需要 CEO；usable 下沒有 W-13 可以補充脈絡，W-19 又刻意拿掉了「規則明細不是結論」，在有命中的資料不足卡上會損失揭露 | 等於把 W-19 拿去它沒被審過的情境（usable）使用 |
| (d2) 資料不足卡不顯示交叉引用句 | 最簡單 | 失去「規則明細不是結論」的揭露；違反 RC-995「不得以直接拿掉代替」的精神 | 命中清單可能被誤讀成結論 |
| (d3) 後端對 `insufficient_data` 回 `advice=None` | 從根本上消掉這種卡 | 改後端契約；命中清單和上限清單都會消失，和 S1 同樣的代價會擴大到 usable；5.5 規定後端零差異 | 範圍和成本都太大，否決 |

**取捨：** 只有 (c) 能同時解決 RC-1019 和 RC-1014，又不必推翻 CEO 裁定。代價是多一句字面要審，加上選句分兩層。(a) 可以另外做，不衝突，但不能取代 (c)。

#### 三、建議與各項判斷

1. **要不要另立補充：** 要，寫成**補充二**。理由有四：
   - 要改補充一的三處（補 2.1 第一列和 K-19 的適用範圍、K-20、補 2.2 W-19 第 2 點的更正）；
   - 要新增一個 W；
   - 要明文規定 `no_action` 在 5.2 的定位；
   - 補充一剛走完 RC-993 到 RC-997 的核對，直接改它的條文會讓已經結案的範圍重新打開。
   
   作法：補充二寫明「與補充一衝突時以補充二為準」。tech-writer 只在補 2.2 第 2 點後面加一行「（前提已由補充二 補 2.6 更正）」，這一行也送風控核對。
2. **放在哪支 PR：** **W-21 小 PR**，名稱由 coordinator 定。
   - 不綁 F-2、F-3；W-21 定稿就單獨送審。
   - **F-3 不得比它早合併**，否則不可用時 W-19 會落到資料不足卡上，正好是 RC-1018 第 1 種要停下來的情況。W-21 小 PR 也可以併進 F-3。
   - 和 W-20 小 PR 沒有重疊的檔案（`AdviceCardView.tsx` 對 `page.tsx`），彼此獨立。
3. **對 W-19 和 RC-1016 第 9 項的影響：**
   - W-19 的字面不受影響。W-19 的適用範圍縮成非資料不足卡，F-T13 的 fixture 本來就沒有資料不足卡，不受影響。
   - **`model.required.disclaimer === OPERATION_REFERENCE_DISCLAIMER` 這個前提不成立**，改法見補 2.6 和約束 C-7：
     - 斷言改成「操作摘要渲染出 `response.advice.disclaimer` 的逐字內容，而且 trim 之後不是空字串」，再加上「`model.required.disclaimer === response.advice.disclaimer`」，鎖住原樣傳遞；
     - production 端「不是空字串，而且是固定字串」屬於後端契約，前端測試證明不了。由 dev-lead 唯讀查證後端的來源，寫進 F-3 的 PR 說明。
   - RC-1016 第 9 項裡「持有和候選各一組 `insufficient_data`」的 fixture，移到 F-T16，改成斷言 W-21 出現、W-19 不出現。**不是把它刪掉讓測試變綠**，風控要確認這樣的移動。
   - RC-1016 第 10 項的範圍明文限定為三種分支，資料不足卡不在內（補 2.4）。
4. **CEO 裁定：** 建議方案不需要。要知會 CEO：建議卡第一行那句話在資料不足卡上，現在線上版本就是不實的，不緊急下架，改用小 PR 修正。題目文字交風控起草，以下是**條件式**選項，只在風控否決 W-21 單案時才問：
   - 甲（建議）：維持 9/19 裁定，「資料不足」的操作摘要不放免責句。建議卡改用一句不指向操作摘要的新句（W-21）。全站頁尾的常駐免責照舊。
   - 乙：在「資料不足」操作摘要的「詳細」裡補回免責句，收合方式和持有、候選卡一樣，主視圖不變。這會部分推翻 9/19 的裁定；建議卡仍然要用 W-21，因為其他四項照樣不在上方。
   - 丙：維持現狀，接受這句話在資料不足卡上不實。不建議；依 RC-995 的先例，風控很可能否決。

#### 四、ADR 草案：ADR-0045 補充二（行為層，不定字面）

**補充二：資料不足卡的交叉引用句，以及 W-19 免責前提的更正（RC-1014、RC-1016 第 9 項、RC-1019）**
- 狀態：proposed（隨本 ADR）。決策者：tech-architect 草案；risk-compliance-officer 審查，有否決權；CEO 隨本 ADR 核可。
- 本補充不改正文和補充一的任何一句。衝突時以本補充為準。

**補二 1. Context**
1. 「資料不足卡」的定義：`/api/advice` 的 `status` 是 ok，`advice` 不是 null，`advice.action === "insufficient_data"`。操作摘要對這種卡，不論持有或候選，一律產生 `kind === "no_action"`。這個分支只渲染：
   - 標題；
   - 「未評估」小字；
   - `StaleDataAlert`；
   - 只有資料來源的「詳細」。
   
   不渲染免責句（CEO 2026-09-19），也沒有反面論點、失效條件、數量區間、W-4、W-5、W-6。
2. 建議卡展開內容第一行的 `ADVICE_CARD_XREF_TO_SUMMARY`，在資料不足卡上，所有判定狀態下都不成立（RC-1019）。這是現行缺陷，不是日線判定造成的，和 RC-995 同類。
3. 補充一的 K-19 要求「三種分支」都顯示 W-19。照 5.2 的字面，持有的資料不足卡算持有非防禦型，所以 W-19 會出現在資料不足卡上，指向一句不存在的免責句（RC-1014）。
4. 補充一 補 2.2 W-19 第 2 點把操作摘要裡的免責句寫成 `OPERATION_REFERENCE_DISCLAIMER`。實際上那句的來源是該卡的 `disclaimer` 欄位，原樣傳遞過來。`OPERATION_REFERENCE_DISCLAIMER` 是 5.1 最後一列要求出現在別處主視圖的元素。這是起草錯誤。

**補二 2. Decision**
- **補 2.1 判斷條件只有一個來源：** 「是不是資料不足卡」由一個判斷函式定義，操作摘要的分支和建議卡的選句都呼叫它。判斷條件的寫法不得在任何地方再出現第二份。
- **補 2.2 選句順序：** 建議卡展開內容第一行，先看判斷函式：
  - 是資料不足卡：顯示 W-21，不論判定狀態（`usable`、`unusable`、`gap`、`empty`、null、未知值）；
  - 不是：照補充一 補 2.1 第一列和 K-12 的窮舉 switch 處理（`usable`、`empty`、null 顯示原句；`unusable`、未知值顯示 W-19 unusable 版；`gap` 顯示 W-19 gap 版）。
  
  選句的輸入只有判斷函式的結果和判定狀態。不讀 `direction_weights`、`held`，也不讀 5.2 的分支。
- **補 2.3 修改補充一的適用範圍：** 補 2.1 第一列和 K-19 說的「三種分支」，限定為非資料不足卡。K-20「W-19 的選擇只依判定狀態」改成：W-19 只用在非資料不足卡，在這個範圍內選哪一版只依判定狀態。
  - 這是 5.1「`usable` 逐字不變」和 F-T7「`usable` 時逐字和現況相同」的例外，只限資料不足卡的這一行。
- **補 2.4 `no_action` 在 5.2 的定位：** 資料不足卡不屬於 5.2 的三種分支。它的操作摘要在所有判定狀態下都照現行（也就是 F-1 已合併的行為）：不換 W-4，不加 W-6、W-5。理由是這種卡沒有可以替換的結論，也沒有需要加註的反面論點和失效條件。RC-1013 的前提和 RC-1016 第 10 項，都只適用三種分支。**本點要風控確認**：不可用時，`no_action` 的標題要不要另外配一個 W。
- **補 2.5 W-21 的行為要求**（creative-lead 起草，風控逐字審）：
  1. 下列情形都要成立：持有、候選；所有判定狀態；命中 0 條或有命中；`hasOpposingDirections` 為真或為假；有沒有 W-13 都一樣。
  2. 不得說上方操作摘要有結論、免責事項、反面論點、失效條件或數量區間，也不得引導讀者去上方找這五項。
  3. 要保留揭露：本卡以下的規則明細（命中規則、方向分布、風險上限檢查、資料完整度）不是結論，也不是操作建議。
  4. 可以說本次沒有產生結論，但不得和操作摘要的資料不足標題、「未評估」小字矛盾；不得暗示之後會恢復、什麼時候恢復，或會自動補上。
  5. 不暗示任何方向；不用「完整」「全部」「所有」；要通過現行的禁用詞掃描。
  6. 不提原因，沒有 gap 版，只有一個版本。不可用時和 W-13 並存，不得互相矛盾，也不重述 W-13。
  7. 常數新增在 `app/lib/adviceWording.ts`，用字串字面定義。`ADVICE_CARD_XREF_TO_SUMMARY` 和 `sectionTaglines.ts` 零差異。
  8. 位置、元素、樣式照現行第一行：展開容器的第一個子元素，`<p className="text-xs text-neutral-400">`，不另外包 `<details>`。
- **補 2.6 W-19 第 2 點的前提更正：** 「操作摘要裡有免責事項」指的是 held 和 candidate 的「詳細」裡，渲染出該卡 `disclaimer` 欄位的逐字內容，而且這個內容 trim 之後不是空字串。不再要求它等於 `OPERATION_REFERENCE_DISCLAIMER`。資料不足卡不顯示 W-19，所以不在這個前提的範圍。
  - production 端「後端一定給出不是空字串的固定免責句」由 dev-lead 唯讀查證，寫進 F-3 的 PR 說明。查證不成立時，先停下來回報風控。
- **補 2.7 PR 歸屬：** W-21 小 PR 只動下列範圍：
  - `page.tsx` 第一行的選句和相關註解；
  - `adviceWording.ts` 的 W-21 常數和選句函式；
  - `operationSummary.ts` 抽出判斷函式（純重構，行為零差異）；
  - 對應的測試。
  
  非資料不足卡的 `usable` 輸出要零差異；快照只能對只差在這一行的那幾張 `-u`，並附 diff 送風控。最晚隨 F-3，F-3 不得比它早合併。W-21 沒有定稿前不得合併。
- **補 2.8 測試 F-T16：**
  - fixture：持有和候選資料不足卡，各有命中 0 條、有命中而且 `hasOpposingDirections` 為真（沿用 F-T15 第 3 組）、有 `context_notes` 三種；
  - 判定狀態：所有狀態，`gap` 由 F-3 補；
  - 斷言：
    - 第一個子元素逐字是 W-21；
    - 不含原句，也不含 W-19；
    - W-21 在整頁恰好出現 1 次；
    - `className` 等於 `text-xs text-neutral-400`；
    - 祖先裡只有建議卡外層那一個 `<details>`；
    - 同一筆 advice 在各判定狀態下的 W-21 節點逐字相同；
    - 資料不足卡的操作摘要在各判定狀態下的輸出，都和 `usable` 時相同（補 2.4）；
  - F-T13 的 fixture 不含 W-21；
  - W-21 加入禁用詞掃描，負面子字串清單由風控在逐字審時定。
- **補 2.9 K 條款：**
  - **K-23**：資料不足卡在任何判定狀態下，第一行都是 W-21，而且不含原句和 W-19；非資料不足卡不含 W-21（F-T16）。
  - **K-24**：判斷函式只有一個來源，選句順序照補 2.2（原始碼掃描）。
  - K-16 的保護對象擴及 F-T16、K-23、K-24。

**補二 3. Consequences**
- 好處：
  - 資料不足卡的第一行在所有判定狀態下都說實話；
  - W-19 不會再指向不存在的免責句；
  - CEO 9/19 的裁定原封不動；
  - 判斷函式只有一個來源，選句不會和操作摘要的分支漂移。
- 壞處：
  - 多一句字面要起草、要逐字審；
  - K-20 不再是「只依判定狀態」，選句變成兩層；
  - 5.1 usable 多一個例外；
  - F-3 的合併要等 W-21 小 PR；
  - 資料不足卡的操作摘要裡仍然沒有免責句，最近的免責是主視圖的 `OPERATION_REFERENCE_DISCLAIMER`（它在 `no_action` 時會不會出現，待查證）和全站頁尾；
  - W-21 小 PR 合併之前，原句在線上照樣不實；
  - RC-1016 第 9 項要改寫，F-3 任務單要跟著更新。

#### 五、對實作的約束（逐條可檢查）
- C-1：W-21 小 PR 的 numstat 只能出現 `page.tsx`、`adviceWording.ts`、`operationSummary.ts` 和測試檔；`sectionTaglines.ts` 零差異。
- C-2：`operationSummary.ts` 匯出唯一的判斷函式，`buildOperationSummary` 和選句都呼叫它。`page.tsx`、`adviceWording.ts` 的原始碼裡，不得出現 `=== "insufficient_data"` 這種直接比對（用原始碼掃描檢查）。
- C-3：選句函式的簽名只收判斷結果（或 card 本身，只讀 `action`）和判定狀態；不收 `held`、`direction_weights`、分支或摘要 model。
- C-4：W-19 原本的選句函式（RC-1016 第 6 項）簽名不變，只在「不是資料不足卡」那一層被呼叫。
- C-5：`page.tsx` 不得出現 W-21 的字面；W-21 的常數右邊是字串字面。
- C-6：`OperationSummaryPanel.tsx` 的 `no_action` 分支在 W-21 小 PR 和 F-3 都零差異（沒有 CEO 裁定乙之前）。
- C-7：RC-1016 第 9 項的斷言照補 2.6 改寫。不得保留 `model.required.disclaimer === OPERATION_REFERENCE_DISCLAIMER`；不得對 `no_action` 的 model 存取 `required`。
- C-8：F-3 的 PR 說明要附 W-21 小 PR 已合併的 commit，或寫明已經併入。

## 驗證
- 讀過的檔：
  - `/home/user/AICompany/apps/stock-desk/frontend/app/lib/operationSummary.ts`（全文）
  - `/home/user/AICompany/apps/stock-desk/frontend/app/position/[symbol]/OperationSummaryPanel.tsx`（全文）
  - `/home/user/AICompany/apps/stock-desk/frontend/app/lib/sectionTaglines.ts`（全文）
  - `/home/user/AICompany/apps/stock-desk/frontend/app/position/[symbol]/page.tsx`（第 495-639 行，加上 grep）
  - `/home/user/AICompany/work/reviews/2026-11-30-W-19字面逐字審-RC1010至RC1019-風控.md`（全文）
  - `/home/user/AICompany/work/reviews/2026-11-30-方向相反句現行缺陷與W-20範圍裁示-RC994至RC997-風控.md`（全文）
  - `/home/user/AICompany/docs/adr/0045-stock-desk-日線壞值與跳空的判定與處置.md`（2.10、5.1-5.7、補充一全文）
- 已查證：
  - 對應到 `no_action`（:411），而且排在持有／候選分叉之前；
  - `no_action` 不渲染免責句，`model.disclaimer` 是沒被用到的欄位；
  - `resolveUnusableBarsBranch` 對 `no_action` 回 `null`；
  - 頁尾 items 對 `no_action` 回 `[]`；
  - 操作摘要的免責句來源是 `card.disclaimer`；
  - 四支檔都沒有引用 `OPERATION_REFERENCE_DISCLAIMER`；
  - `page.tsx` 用來決定是否渲染建議卡的條件；
  - ADR 裡還沒有 W-21、補充二、F-T16、K-23 這些編號，可以用。
- 沒有查證：
  - `AdviceCardView.tsx` 在資料不足卡上各區塊會不會渲染；
  - `OPERATION_REFERENCE_DISCLAIMER` 的位置，以及它在 `no_action` 時會不會出現；
  - 引擎在什麼條件下給 `insufficient_data`（有沒有命中的說法互相矛盾）；
  - 後端 `disclaimer` 是不是固定而且不是空字串；
  - F-T7 的 fixture 有沒有含資料不足卡。
- 全程唯讀：沒有寫檔，沒有讀 `.env*`，沒有碰 `backend/data/`，沒有對 `apps/` 遞迴搜尋。

## 下一步
1. **coordinator**：
   - 把本草案送 risk-compliance-officer 審，重點是補 2.4、補 2.5、補 2.6，以及 RC-1016 第 9 項 fixture 移到 F-T16 的處理；
   - 更新 F-3 任務單，加上 C-7、C-8；
   - RC-1019 的列管狀態改成「已查證成立，處理方式：W-21 小 PR」。
2. **dev-lead（唯讀查證，結果寫進任務單）**：
   - 引擎在什麼條件下給 `insufficient_data`，有沒有命中，以釐清上面的矛盾；
   - `AdviceCardView` 在資料不足卡上渲染哪些區塊；
   - 後端 `disclaimer` 的來源是不是固定而且不是空字串；
   - `OPERATION_REFERENCE_DISCLAIMER` 在 `no_action` 時，是不是出現在主視圖。
3. **creative-lead**：風控同意範圍之後，照補 2.5 起草 W-21。
4. **tech-writer**：風控核可之後落檔補充二，並在補 2.2 第 2 點加更正註記。
5. **CEO**：只需要知會現行缺陷。風控否決 W-21 單案時，才請 CEO 從甲、乙、丙三個選項裡裁定。
