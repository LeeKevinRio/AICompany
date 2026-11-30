# ADR-0046：stock-desk 候選卡字面由後端依持有狀態產生

- 狀態：proposed
- 日期：2026-11-30
- 決策者：tech-architect（草案）；risk-compliance-officer（方案裁定：RC-1100～RC-1106、RC-1160～RC-1172、RC-1190～RC-1197、RC-1210～RC-1216）；CEO（依 ADR-0001，轉 accepted 時核可）

## Context（背景）

1. 依據是 2026-10-15 風控護欄重訂（`work/reviews/2026-10-15-新定位風控護欄重訂-PV1至PV52-風控.md`，隨 ADR-0025 生效）修訂後的 phase8 §3-2：未持股不得使用預設已有部位的說法，理由是事實正確性（無倉可抱、可加、可減）；適用範圍含建議卡（phase8 `:17`）。PV-15 的未持股行動集合是「可考慮／等待／避免／證據不足」，不含加碼、停損、停利。候選模式依 ADR-0025 Phase 4 切換到 PV-15 三態之前，候選字面沿用現行已核可的候選用語（`CANDIDATE_HEADING_LABEL`「進場評估」、`CANDIDATE_NOT_SUPPORTIVE_TEXT`「本次未支持進場」、「可建倉股數參考區間」），不得提前使用三態（RC-1210、RC-1211）。
2. 風控 RC-1100～RC-1103 要求：
   - 候選卡（未持有）上的持倉語彙改寫成候選版；
   - 不得拿掉資訊；
   - 持有卡零差異；
   - 前端不得比對字串；
   - 判斷不了是否持有時，一律當候選卡（fail-closed）。
3. 建議引擎從頭到尾不看持有狀態（`engine.py:325-333`、`api/advice.py:260-268`），候選卡和持有卡共用同一套字面。
4. API 欄位不夠讓前端自己判斷：
   - `downgrade_notices` 是沒有型別的字串陣列（`engine.py:385-387`）；
   - `AdviceResponse` 沒有 `budget_from_default`；
   - 上限 detail 的候選版要用到 `atr_stop_multiple` 和 f* 區間旗標，API 都沒有給。
   - 因此依 RC-1103 第 2 點，降級句和預算句只能由後端產生。
5. 讀碼時另外發現四件事：
   - F1：候選卡建倉股數區間的依據句寫著「加碼參考，區間為再買進…」；
   - F2：候選卡上會出現設定退回預設值的 N-1、N-3；
   - F3：第 5 條在 f*>0 時，候選卡上結構性「通過」；
   - F4：第 4 條「無法評估」的分支含「停損」。
   - 風控已在 RC-1164～RC-1166 裁定。
6. 所有候選字面都由 creative 起草，經風控逐字審（RC-1100～RC-1106、RC-1160～RC-1172），定稿前不得合併。
7. 規則集 1.1.0 還掛著 R2（CEO 書面知悉兩項代價）的不得發版閘門（`work/reviews/2026-10-04-回撤規則-1.1.0-字面-風控審查.md:95`）。coordinator 2026-11-30 查證：沒有完成紀錄。

## Options（選項比較）

**路線**

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| 甲：後端 `build_advice` 加必填 `held`，依 `held` 產生候選字面（採用） | 只有一套機制；持有卡零差異能用回歸測試鎖住；前端不做任何字串運算 | 後端字面數量增加；所有既有測試的呼叫處都要補 `held=True` | 低 |
| 乙：前端自己組降級句、預算句 | 不動後端 | 缺欄位，只能比對字串，或自己重做引擎的閘門判斷 | 改了不會報錯，直接失效；否決 |
| 丙：API 層後處理 | `build_advice` 不用動 | `counterarguments` 沒有規則 id，只能靠字串相等去對 | 同乙；否決 |
| 丁：改寫持有版，讓兩邊共用 | 最簡單 | 違反持有卡零差異（RC-1103 第 4 點） | 否決 |

**規則文字**

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| B1：規則檔每條規則加選填的 `candidate:` 區塊（採用，RC-1167） | 規則文字只有一個來源；`extra="forbid"` 和 `BANNED_PHRASES` 自動涵蓋 | 要升 `rules_version`；持有卡上的版本字樣會變 | 沒有候選區塊時沿用原文（fail-open），由 CI 測試補成 fail-closed |
| B2：Python 表，以規則 id 為鍵 | 不升版 | 規則文字分成兩個來源；規則 id 改名時會無聲失效；和只改字也升版的先例不一致 | 否決 |
| B3：API 層後處理 | — | 同路線丙 | 否決 |
| B4：改寫持有版 | — | 違反 RC-1103 第 4 點 | 否決 |

**誠實度（候選卡第 1、4、5 條結構性通過）**

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| H1：狀態維持 passed，候選 detail 註明「以 0 股計算，不代表進場後的狀況」（採用，RC-1166） | 不動任何狀態契約 | 晶片仍然寫「通過」 | 低；有退場條件 |
| H2：改成新狀態，或改成 not_evaluable | 晶片不寫「通過」 | 牽動 `LimitStatus`、2-O 計數、alerts；not_evaluable 不符事實 | 否決 |
| H3：前端依 `limit.id`、`status`、`held` 換晶片字樣 | 只用結構化欄位 | 晶片詞彙會和 `limitStatusLabel` 分岔 | H1 的備案 |

## Decision（決策）

- **D-1：`held` 參數。** `build_advice(..., held: bool)` 是 keyword-only，沒有預設值。
  - 唯一來源是 `book.held`。
  - `api/advice.py` 傳給引擎的值，必須和 `AdviceResponse.held` 是同一個變數。

- **D-2：哪些欄位會隨 `held` 變。** `advice` 的輸出鍵集合不變，符合 ADR-0018 K-4 和 ADR-0025 AV-4：既有測試只在呼叫處補 `held=True`，斷言不修改。
  - 依 `held` 改變值的欄位，只有下列這些：
    - `downgrade_notices`
    - `blocked_notices`
    - `limits_check[].detail`（只限 D-4 列出的分支）
    - `quantity_range.basis`（RC-1164）
    - `matched_rules[].explanation`
    - `counterarguments`
    - `invalidation_conditions`
  - 機器值完全不受 `held` 影響：`action`、`aggregated_action`、`blocked_action`、`status`、`observed`、`threshold`、`direction_weights`、`rules_version`，以及 `quantity_range` 除了 `basis` 以外的所有欄位。

- **D-3：** 任何輸入下，held=True 的輸出都和改動前逐位元組相同；唯一的例外是 PR-B 依 ADR-0004 升版造成的 rules_version 值，以及直接帶入這個值的字樣（RC-1167）。

- **D-4：上限 detail 的候選版（含 F3、F4）。**
  - `evaluate_limits` 和 `_CHECKS` 的簽名不變。
  - `held is False` 時，在 `build_advice` 裡、`evaluate_limits` 之後，呼叫 `limits.py` 新增的後處理 `candidate_limit_checks(checks, budget, ctx)`，而且只換 `detail`。
  - 分支要取自持有版用的同一組判斷式：D-5 用 `_kelly_allowance_is_zero`；第 4 條把 guard 抽成共用的 `_per_trade_loss_branch`。不得解析 `detail` 字串。
  - 納入的分支：
    - 第 5 條 D-5 違反；
    - 第 5 條 f*>0 通過（F3）；
    - 第 4 條通過；
    - 第 4 條缺 ATR（`limits.py:1355`）、ATR 為 0（`:1363`）（F4）。候選版不用「停損」，原因照常列出；
    - 第 1 條通過。
  - 不改的分支：第 5 條無法評估；第 4 條缺總資產。判定 `unusable` 時，第 4 條改印的 W-14a、W-14c 也不受影響。
  - Kelly 的候選句放在 `kelly_wording.py`，並登記在 `RISK_CONFIRMED_WORDING`。
  - **誠實度採 H1。** 條件：
    1. 「以 0 股計算，不代表進場後的狀況」的意思，要寫在該列的 detail 裡，和狀態晶片在同一個 `<li>`；
    2. 實機驗收時，這句話和「通過」晶片不用展開就同時看得到；
    3. 實機或使用回饋如果顯示讀者仍然把「通過」讀成進場後也合規，就改採 H3，並先回報風控。

- **D-5：規則文字採 B1（RC-1167）。**
  - `Rule` 新增選填的 `candidate` 子模型，欄位是 `explanation?`、`counterargument?`、`invalidation?`。內部也是 `extra="forbid"`，同樣跑 `BANNED_PHRASES` 掃描。
  - `held=False` 時，有候選字面就用候選字面，沒有就用原文。
  - fail-closed 由 CI 測試補上。測試範圍：每條規則在候選模式下實際使用的文字（有候選區塊用候選區塊，沒有就用原文），掃描下列各項：
    - D-8 的共用清單；
    - 反誘導清單（只掃反面論點）；
    - 後端 `test_advice_wording.py` 的 `FORBIDDEN_TERMS` 和 `FORBIDDEN_ADVICE_TERMS`。
  - 白名單只能放 `concentration_watch`，而且要另外有測試斷言它在候選 ctx 下不可能命中。新增的規則如果沒有候選區塊，原文又含清單裡的字，就判失敗。
  - `rules_version` 依 ADR-0004 升版，預定 1.1.1。要由 quant-researcher 書面確認：
    - 條件、權重、action、id 零差異；
    - 候選版描述的是同一條規則的同一個侷限，沒有新增主張；
    - 為什麼不用 1.2.0。
  - 持有卡唯一允許的差異，是 `rules_version` 的值，以及直接帶入它的字樣（例如「規則版本 X」、規則式聲明裡的版本號）。風控核可這是 RC-1103 第 4 點唯一的例外。
  - 這一條是擴充 ADR-0004 的「規則結構」一節，不是取代。

- **D-6：前端照原文渲染。**
  - D-2 列的欄位，前端照原文渲染，不做任何字串運算。
  - 前端自己擁有的字面只有被擋下的標題，依 `held !== true` 選候選版；`held` 來自 L-8 傳入的 prop。
  - 後端在 `advice` 輸出裡的每一個候選常數或模板，都在前端新檔 `app/lib/candidateCardWording.ts` 逐字鏡像，兩邊各有一致性測試。
  - **例外：規則檔的候選文字不做前端鏡像**（RC-1169）。條件是 D-5 的 CI 掃描成立。

- **D-7：F1 納入，放在 PR-A2（RC-1164）。**
  - `suggest_quantity_range` 加必填的 `held`。
  - 候選版使用現行候選用語「可建倉股數參考區間」（過渡期用語，見 Context 1），不得使用「加碼」「再買進」（RC-1212）；區間數值和計算依據都保留，不得拿掉。
  - 要和既有的 `CANDIDATE_QUANTITY_BASIS_NOTE` 並讀不矛盾，逐字審時一併檢查。
  - `RANGE_ACTION_LABELS` 和它的一致性測試零差異。

- **D-8：字面限制（RC-1168）。**
  - **共用負面清單**：RC-1100 第 5 點的基本盤，加上「再買進」「目前部位」「帳面」「參與度」「實現虧損」。適用所有候選字面：(a) 三種句子、(b) 規則文字、(c) 上限 detail、F1。
  - 共用清單的依據是事實正確性與過渡期用語一致（Context 1、RC-1211）。其中「停損」：PV-23 允許「停損／失效價」作為價位類型，但本 ADR 範圍內的候選字面都不呈現價位，為避免讀成對既有部位的動作，一律不用；候選卡要呈現價位，須依 PV-23～PV-30 另案送審。
  - **反誘導清單**：「錯過」「錯失」「不進場」「沒進場」「來不及」「放棄」「機會」「空間」「上漲」「起漲」。只用在候選版反面論點，也就是 `downtrend_ma_stack`、`rsi_overbought`、`bollinger_upper_breach`、`drawdown_protection`、`deep_drawdown_stop` 五條規則的 counterargument（逐筆表第 1、2、3、5、7 列）。D-5 的 CI 掃描範圍照 RC-1169，對每條規則在候選模式下實際使用的反面論點都用這份清單掃，不限上述五條；在五條以外的規則命中時，先回報風控，不得縮小掃描範圍或新增白名單。
  - 兩份清單逐字審時可以擴充，不得刪減。
  - **紅線**：RC-1101 的改寫紅線擴大到所有防禦型規則的反面論點。
    - 候選版反面論點只能針對規則本身的侷限，例如訊號落後、只看價格統計、打底時可能反轉；
    - 不得針對使用者進場或不進場。
    - §2 第 5 點照舊適用：每條命中規則都要有反面論點全文。

- **D-9：F2（N-1、N-3）另外立案（RC-1165）。**
  - 本 ADR 不決定 `AdviceResponse.settings_fallback_notice` 的候選字面和排程。
  - 立案的路線必須符合本 ADR D-6（前端不做字串運算）和 ADR-0032 K-6。
  - 風控裁定之後，以本 ADR 的補充寫入。
  - 立案的候選版合併前，PR-W 對 N-1、N-3 用元素定位豁免。豁免要在測試裡寫明，到期條件是「F2 立案的候選版合併」；那支合併的 PR 要同時拿掉豁免。

- **D-10：拆 PR 和先後（RC-1170）。**

  | PR | 內容 | 前置 |
  |---|---|---|
  | PR-0 | `held` 接線，輸出零差異；修正 `api/advice.py:12-16` 的說明；加 G-3 原始碼掃描 | 本 ADR 已落檔（proposed），並經風控依 RC-1163 核對。不必等 L-8 |
  | PR-C | D-4（含 F3、F4、H1） | PR-0；字面定稿 |
  | PR-A2 | D-7（F1） | PR-0；字面定稿 |
  | PR-A | (a) 三種句子，加上前端被擋標題 | PR-0；字面定稿；L-8 已合併 |
  | PR-B | D-5（B1） | PR-0；字面定稿；quant 書面確認；R2 已完成（D-11） |
  | PR-W | 整卡負面斷言 | PR-A、PR-A2、PR-B、PR-C 都已合併 |

  - PR-0 之後，PR-C、PR-A2、PR-A 可以平行開發。合併的優先順序是 PR-C → PR-A2 → PR-A。
  - 只有 PR-A 要等 L-8。RC-1104「這批要等 L-8 合併後才開工」改為只限 PR-A。
  - 每支 PR 的候選字面都由 creative 起草、風控逐字審，定稿前不得合併。PR-0 沒有字面，不受這條限制。
  - 每支 PR 都適用附錄的 G-1～G-5。

- **D-11：R2 閘門（RC-1167 第 2 項）。**
  - coordinator 已查證，1.1.0 的 R2 沒有完成紀錄。
  - 因此 PR-B 繼承不得發版的閘門：CEO 補上書面知悉之前，PR-B 不得合併。
  - RC-1171 給 CEO 的補充告知，要加上那句「規則集上一版有一項需要你書面知悉的事項還沒完成」的結尾句。
  - R2 還沒完成時，任何人提議 PR-B 先合併，都要先回到風控（RC-1172）。
  - PR-0、PR-C、PR-A2、PR-A 不升 `rules_version`，不受這個閘門影響。

## Consequences（後果）

- **好處**
  - 候選卡字面只有一套產生機制，在後端，前端不會無聲失效。
  - 持有卡零差異用 D-3 的回歸測試鎖住，例外只有版本號字樣。
  - 規則文字仍然只有一個來源，新規則漏寫候選區塊時，CI 會判失敗。
- **壞處與代價**
  - 後端字面數量增加。之後每新增一個判定狀態，都要同時補持有版和候選版。
  - 規則檔升版，持有卡的版本號字樣會變，CEO 看得到。
  - 所有既有 `build_advice` 測試的呼叫處都要補 `held=True`。
  - 第 5 條退場時，D-5 候選句會變成死碼，要一起移除。
  - 候選卡的晶片仍然寫「通過」（H1），要靠實機和使用回饋監測，必要時改 H3。
  - 兩份負面清單只能增不能減，維護成本會累積。
  - **R2 沒完成時，PR-B 不能合併，而 PR-W 以 PR-B 已合併為前置，所以 PR-W 也跟著卡住，整卡負面斷言的上線時間由 CEO 何時補書面知悉決定。** 如果要讓 PR-W 不等 PR-B，必須另外送風控裁定，本 ADR 不放寬。
  - N-1、N-3（F2）在立案合併前，候選卡上仍會出現持倉語彙，PR-W 只能用元素定位豁免。

## 與既有 ADR 的關係

- 不取代任何一則。
- 擴充 ADR-0004 的「規則結構」和「卡片內容」兩節。
- 和 ADR-0045 `:425` 相容：不在 `adviceWording.ts` 新增常數，`HELD_ACTION_LABELS` 不動。
- 和 ADR-0032 E2 相容：預算退回預設值時的降級行為不變，只多一個候選版字面。F2 立案時，適用 ADR-0032 K-6。
- 和 ADR-0018 K-4、ADR-0025 AV-4 相容：輸出鍵集合不變。

## 附錄：對實作的約束（逐條可檢查）

**共通**
- G-1：`build_advice` 的 `held` 是 keyword-only、沒有預設值；呼叫時不傳 `held` 要丟 `TypeError`。
- G-2：`api/advice.py` 傳給引擎的 `held`，和回應裡的 `held` 是同一個變數。
- G-3：前端非測試檔，不得對下列欄位做 `includes`、`indexOf`、`match`、`replace`、`split`、`startsWith`、`RegExp` 或 `===` 比對：`downgrade_notices`、`blocked_notices`、`limits_check[].detail`、`counterarguments`、`invalidation_conditions`、`matched_rules[].explanation`、`quantity_range.basis`、`settings_fallback_notice`。原始碼掃描測試在 PR-0 加上。
- G-4：下列各項零差異：
  - `HELD_ACTION_LABELS`、`RANGE_ACTION_LABELS`、`actionRawLabel`；
  - `format.ts`、`adviceWording.ts`、`limitNotices.ts`、`DecisionCard.tsx`；
  - `fallback_wording.py`（F2 立案之前）；
  - `evaluate_limits` 和 `_CHECKS` 的簽名；
  - 所有機器值（D-2）。
- G-5：新的前端常數只能放在 `app/lib/candidateCardWording.ts`。規則文字不鏡像（D-6 例外）。

**PR-0**
- 0-1：numstat 只能有 `engine.py`、`api/advice.py`、後端測試檔、一個 G-3 前端原始碼掃描測試檔，以及 `scripts/drawdown_rule_diff.py`。`scripts/drawdown_rule_diff.py` 的 diff 只能是兩處 `build_advice` 呼叫各新增一行 `held=False`，以及說明理由的英文註解行，並放在獨立的 commit。理由：這支腳本的 context 是未持有（`PortfolioContext(symbol=symbol, close=close)`，檔頭寫明 candidate），而且只讀 `action`；依 D-2，`action` 是不受 `held` 影響的機器值，所以腳本輸出不變。`tests/test_drawdown_rule_diff.py` 的斷言零修改，全部通過。
- 0-2：`held=True` 和 `held=False` 的輸出，都和改動前逐位元組相同。
- 0-3：`build_advice` 的呼叫端以測試窮舉：`apps/stock-desk/backend/` 底下所有非測試的 `.py` 檔（排除 `tests/`，以及虛擬環境和第三方套件目錄），凡是引用 `build_advice` 的地方，包括直接呼叫、經模組屬性呼叫、import 別名、當成函式物件傳遞，以 AST 判定，不以字串比對；所在檔案的集合必須剛好等於 {`app/api/advice.py`、`scripts/drawdown_rule_diff.py`}。`scripts/drawdown_rule_diff.py` 的呼叫一律傳字面值 `held=False`，不得經 `**kwargs` 傳入。新增呼叫端卻沒有更新這個集合，就判失敗；更新這個集合要送風控核對。面向使用者的路徑，`held` 一律依 D-1 取自 `book.held`；只有不面向使用者、而且 context 不含部位的離線腳本，才可以傳字面值 `held=False`。判斷不了是否持有時，傳 `False`。

**PR-C**
- C-1：numstat 只能有 `limits.py`、`kelly_wording.py`、`engine.py`、`candidateCardWording.ts`、測試檔。
- C-2：只換 `detail`；同一個 ctx 下，候選版和持有版的 `index`、`id`、`name`、`status`、`observed`、`threshold` 全部相同。
- C-3：分支取自共用判斷式，不解析 `detail`；抽出 guard 之後，持有版輸出不變。
- C-4：Kelly 候選句登記在 `RISK_CONFIRMED_WORDING`。
- C-5：方案 D 的凍結、日落附註、第 5 條的排除規則，零差異。
- C-6：「以 0 股計算」的註記在該列的 detail 裡，和晶片同一個 `<li>`。
- C-7：qa-e2e 在 375／1280 確認，註記和「通過」晶片不用展開就同時看得到。
- C-8：F4 兩個分支的候選版不含「停損」，原因的槽位都在。
- C-9：判定 `unusable` 時，W-14a、W-14c 逐字不變。

**PR-A**
- A-1：numstat 只能有 `engine.py`、`AdviceCardView.tsx`（只限標題那一行）、`candidateCardWording.ts`、測試檔。
- A-2：三種句子仍然互斥，閘門順序不變。
- A-3：被擋下時，每一條違反的上限各一句，條號和名稱的槽位都要有。
- A-4：開工前，L-8 已合併。

**PR-A2**
- A2-1：`suggest_quantity_range` 加必填的 `held`。
- A2-2：`RANGE_ACTION_LABELS` 和它的一致性測試零差異。
- A2-3：候選版含「可建倉股數參考區間」，區間數值和計算依據的槽位都在。
- A2-4：PR 說明附上和 `CANDIDATE_QUANTITY_BASIS_NOTE` 並讀的對照。

**PR-B**
- B-1：條件、權重、action、id 零差異，由 quant 書面確認。
- B-2：`candidate` 區塊內部是 `extra="forbid"`，同樣跑 `BANNED_PHRASES` 掃描。
- B-3：`rules_version` 升到 1.1.1，並在檔頭的變更紀錄寫明。
- B-4：D-5 的 CI 掃描三類清單；白名單只放 `concentration_watch`，另有它在候選 ctx 下碰不到的測試。
- B-5：候選卡有命中規則時，至少要有一條反面論點全文。
- B-6：五條防禦型規則的候選反面論點，不含反誘導清單裡的任何詞。
- B-7：持有卡快照的 diff 只能是 `rules_version` 的值，以及直接帶入它的字樣。
- B-8：合併前，CEO 已補上 R2 書面知悉（D-11）。

**PR-W**
- W-1：PR-A、PR-A2、PR-B、PR-C 都已合併。
- W-2：N-1、N-3 的豁免只能靠元件或屬性定位，不得比對字串；測試裡寫明到期條件「F2 立案的候選版合併」。
- W-3：持有卡整卡零差異（B-7 的例外除外）。

**測試（每支 PR）**
- T-1：對自己負責的元素，候選卡上不含 D-8 共用清單裡的任何字；同一筆輸入用持有卡渲染，逐字不變。
- T-2：資訊槽位都在。
- T-3：fixture 涵蓋各分支；PR-B 另跑反誘導清單。
