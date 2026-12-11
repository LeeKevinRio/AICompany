# ADR-0047：stock-desk 個股日線路徑拒絕 `^` 開頭代號（部分修訂 ADR-0024 D-4）

- 狀態：accepted
- 日期：2026-12-09（CEO 核可 2026-12-11）
- 決策者：tech-architect（草案）；risk-compliance-officer 對 W-e 有否決權（逐字審；含 US 的 `^` 代號改用 W-e 的知悉；RC-1540 照准，沒有 VETO）；CEO 2026-12-11 核可（本 ADR 部分修訂 accepted 的 ADR-0024 D-4，依 ADR-0001，轉 accepted 時核可；CEO 選「核可，照這個方向修改」，出處：`work/reviews/2026-12-09-CEO題目ADR-0047核可-RC1530至RC1536-風控.md`）
- RC-1532 保留（required）：CEO 核可只涵蓋處置方向，不涵蓋 W-e 字面。字面以風控 RC-1540 逐字審定稿為準（見 D-3），任何修改都要重新送審。

## Context（背景）

1. TW 個股准入只擋「數字加 K」（`apps/stock-desk/backend/app/data/admission.py:125-136`）。`^TWII` 會被放行。
2. 個股和指數兩條路徑共用 `_default_cache()`，cache 和 attempt 的鍵相同（[DL-TWII] 第 1 題）。因此：
   - `/api/bars`、`/api/signals`、`/api/advice` 會把 yfinance 的指數 bars 當個股回 `ok`；
   - advice 會出候選建議卡；
   - 個股路徑寫入的 attempt，可能讓指數路徑延後更新最長 1 小時。
3. 前端個股頁可以用 `/position/%5ETWII?market=TW` 開啟（[FE-TWII]），ADR-0045 補 5.2 第 6 點的 G-5 在前端收不到代號。
4. US 已經會因 `canonical_us_symbol` raise 而拒絕 `^`（`apps/stock-desk/backend/app/data/providers/us_symbols.py:84-88`），原因句是 W-a。只有 TW 是漏口。
5. 依據：
   - ADR-0005 ticker 決策第 5 點「`^` 前綴專屬指數路徑」（accepted），TW 個股路徑放行 ^TWII 違反這一點；
   - `admit_symbol` 的 docstring 已經寫明 index series 不得走這裡（`admission.py:148-151`）；
   - 持倉這一關已經用同樣的前提擋 `^`（`apps/stock-desk/backend/app/positions/models.py:37-49`）。
6. ADR-0024 D-4 和 C-16 要求 TW 樣式和 W-b「數字後接英文字母 K」逐字對應。W-b 用在 ^TWII 上不是實話，所以不能直接把 `^` 加進 `TW_SYMBOL_RULE`，一定要有新的原因碼和新的原因句。

## Options（選項比較）

| 方案 | 優點 | 缺點 | 風險 |
|---|---|---|---|
| A3：個股准入前置檢查，新原因碼加 W-e（採用） | 一個地方涵蓋 `get_daily_bars`、`get_cached_bars` 兩個入口和三支 endpoint；不寫 attempt，干擾消除；API schema 和前端零改動；恢復 ADR-0005 的不變式 | `SymbolAdmission` 要改成回傳帶原因碼的結果（部分修訂 ADR-0024 D-4）；要一句新字面 | 後端 PR 的合併受 W-e 逐字審牽制 |
| A1：把 `^` 加進 `TW_SYMBOL_RULE` | 改動最少 | 違反 C-16，W-b 用在 ^TWII 上不實 | 對使用者陳述錯誤原因；否決 |
| A2：在三支 route 各自檢查 | 不動 D-4 | 三份重複；`get_cached_bars` 和日後的新呼叫端會漏掉；繞過 D-4「准入只在服務層」 | 日後新增 endpoint 就重開漏口；否決 |
| B：回應加指數標記，前端讓 G-5 生效 | 前端能顯示 ^TWII 的 K 線 | 繼續用個股路徑供應指數 bars；advice 繼續對買不到的指數出卡；attempt 干擾還在；F-3 簽名、W-22、RC-803 和 RC-860 改寫都要另開 ^TWII 分支，還要新字面 | 風控閘門議題擴大；違反 ADR-0005；否決 |
| C：前端路由擋 `^` | 後端不動 | 後端照樣供應；目錄候選、直接打 API 都能繞過；前端成了第二份准入規則；要新的前端字面 | 只是表面修補，干擾和建議卡都還在；否決 |
| D：把 `^` 代號轉到指數路徑 | 個股頁能看到指數 | 違反 ADR-0024 TA5 R-59 和 C-6（不得從 `^` 推斷）；advice 照樣會出卡 | 同 B；否決 |

## Decision（決策）

- **D-1：** 個股准入在市場規則之前、US 正規化之前，判斷去除前後空白後的第一個字元是不是半形 `^`。是的話就拒絕，回新的原因碼（暫名 `AdmissionReason.EQUITY_PATH_INDEX_SYMBOL`）。TW 和 US 都適用。
- **D-2：** `SymbolAdmission` 改成回傳帶原因碼的結果（沿用既有的 `AdmissionResult`）。`MarketDataService._refuse_unadmitted` 依原因碼選句：新原因碼用 W-e，其餘照舊用 W-a 或 W-b。`rejection` 維持 `symbol_not_admitted`。`Rejection` Literal、`LoadedBars`、API schema 都不變（C-18）。
- **D-3：** W-e 是新的使用者面字面，由 creative-lead 起草、風控逐字審，放在 `app/data/gate_wording.py`，`GateWording` 新增一個欄位。W-e 也只能由服務層准入發出（比照 F9W-7）。指數路徑照舊是 `wording=None`。
  - **W-e 字面（定稿，逐字）**：「此代號以「^」開頭，本系統的個股日線不處理這種形式，未向任何來源查詢。這種寫法通常是指數，系統無法逐一分辨。」其中「^」為半形 U+005E，其餘標點全形。
    - 出處：`work/reviews/2026-12-09-W-e原因句逐字審-RC1540至RC1550-風控.md`（RC-1540，風控 2026-12-09 主案照准、一字不改；備選不採，RC-1541）。
    - 字數不鎖：測試不得鎖字數（RC-1544）。
  - 起草時的行為要求（已由 RC-1540 核對）：
    1. 說明「以 ^ 開頭的代號」這頁不處理、未向任何來源查詢；
    2. 不得斷定所有 `^` 代號都是指數（可以寫「這種寫法通常是指數」）；
    3. 不得引導操作，也不得暗示指數的走勢；
    4. 不寫數字門檻；
    5. 和 `INDEX_SYMBOL_REJECTED_MESSAGE` 不同情境，不得照抄「請改填實際持有的股票或 ETF 代號」。
- **D-4：** 指數路徑的 `admit_any_shape`、`admit_symbol`、`TW_SYMBOL_RULE`、`US_SYMBOL_RULE` 判斷邏輯都不變。
- **D-5：** 不得把 `^` 代號轉到指數路徑。D-1 是個股准入的形狀拒絕，不是由 `^` 推斷要用哪條路徑或哪組設定，和 TA5 R-59、C-6 不衝突。
- **D-6：** 前端零改動。個股頁對 `^` 代號一律拿到 `insufficient_data`。
- **資料流：** 拒絕後，三支 endpoint 走既有的 `symbol_not_admitted` 路徑：200 加 `insufficient_data`、`bars=[]`，reason 是 W-e 全文（`apps/stock-desk/backend/app/services/market.py:173-187` 原樣傳遞）。前端用既有的 `InsufficientPanel`，資料不足卡用既有的「本次不提供操作評估」，沒有新的前端字面。被拒的代號不讀 cache、不問來源、不寫 attempt（ADR-0024 D-4 C-4，`apps/stock-desk/backend/app/data/service.py:488-508`）。
- **PR 順序：** 獨立的後端小 PR（暫定代號 P-IDX），開在 `product/stock-desk` 上，先於 F-3 合併；commit 例如 `fix: 個股日線路徑拒絕指數代號`。理由：這是現存缺陷，和 F-3 無關；F-3 是大型前端 PR，風控合併前提很多，後端修補不該跟著等；跨層混在同一支 PR，審查和 revert 都比較難。F-3 可以立刻開工，但合併前提要加上 P-IDX 已合併（ADR-0045 補充五 X-7 (e)）。
- **與其他 ADR 的關係：** 部分修訂 accepted 的 ADR-0024 D-4（原文「reason 為 W-a 或 W-b」改成三選一），要 CEO 核可（已於 2026-12-11 核可，見檔頭決策者欄）。ADR-0045 補充五只改 5.2 第 6 點、失效條件和相關的交叉引用（見該補充）。ADR-0045 仍是 proposed，後端修補不綁在它的核可時程上，所以另立本 ADR。

## Consequences（後果）

- **好處**
  - ^TWII 在個股頁上不再有日線，G-5 在個股頁上沒有適用對象；
  - advice 不再對指數出卡；
  - 指數路徑不再受個股路徑的 attempt 干擾；
  - ADR-0005 的不變式在 TW 恢復成立；
  - API 和前端都不用改。
- **壞處與代價**
  - 有人想在個股頁看 ^TWII K 線，就看不到了。這原本就是錯誤路徑，市場展望、排程台這些地方照樣用 ^TWII；
  - `SymbolAdmission` 的介面變了，ADR-0024 D-4 原文「reason 為 W-a 或 W-b」要改成三選一；
  - US 的 `^` 代號原因句從 W-a 改成 W-e：風控已知悉並同意（RC-1547，出處同 RC-1540 審查檔）。W-a 第二句講的是「帶其他字尾的代號」，對 `^GSPC` 這種前綴形式不貼切，改用 W-e 更接近實情；行為不變，照樣不讀 cache、不問來源，差別只在攔截時間點從 `canonical_us_symbol` raise 提前到 D-1。W-a 對其他 US 非准入形式照舊適用，由測試 T-7 第 6 點鎖住；
  - 後端 PR 要照 RC-1545 的落地條件和 RC-1546 的測試寫法（B-9、T-7）；W-e 字面已經逐字審定稿，不再牽制合併；
  - 全形「＾」不處理，列為殘留。現行來源和目錄都不會出現全形「＾」（TA 判斷，見來源 [TA-0047] 驗證段）。
- **對既有使用的影響**（[TA-0047]）
  - 書籤或手打網址：改成看到 W-e 和資料不足卡，原本那張無效的建議卡消失；
  - 持倉：模型和 CSV 原本就擋 `^`（`apps/stock-desk/backend/app/positions/models.py:42-49`，[DL-TWII] 引 `csv_io.py:161-167`），不會有既有持倉受影響；
  - 觀察清單：TA 在 `backend/app/` 和 `frontend/app/` 都 Grep 不到 watchlist 或觀察清單功能；
  - 目錄候選：依程式判斷目錄不會收錄 `^` 代號，資料內容沒有驗證；就算收錄了，點進去也是同樣的拒絕頁；
  - 指數消費端（beta、排程台、市場展望、槓桿 ETF、族群看板參考）：走 `admit_any_shape`，不受影響，反而不再被干擾；
  - 不做資料遷移。
- **失效條件**（任一項發生，本 ADR 和 ADR-0045 補 5.2 第 6 點都要重審）
  - 個股路徑新增任何不經 `MarketDataService` 准入就取得日線的 endpoint；
  - 准入改成路由（把 `^` 轉去指數路徑）；
  - 出現不以 `^` 開頭、卻是指數序列的代號被送進個股路徑。
- **W-e 自己的失效條件**（RC-1549，required；以下任一項發生，W-e 都要送回風控重審）
  - D-1 的判斷改變，例如也擋全形「＾」或其他前綴：「以「^」開頭」要重審；
  - 個股頁開始處理 `^` 代號，或把 `^` 代號轉到指數路徑：「不處理這種形式」變成不實；
  - 拒絕路徑開始讀 cache、查目錄，或問任何來源：「未向任何來源查詢」變成不實；
  - 系統開始依目錄或其他資料逐一判定代號是不是指數，並據此分流：「系統無法逐一分辨」要重審；
  - W-e 被用在個股日線以外的情境，例如持倉、報價、盤中：「個股日線」的範圍要重審；
  - W-e 被併進其他原因句，或前端替它加前綴、後綴。
- **未驗證事項**（[TA-0047] 驗證段）
  - `alerts/snapshot.py` 有沒有用個股路徑讀非持倉代號，TA 沒讀；依 [DL-TWII]，只有三支 endpoint 會把 ^TWII 當個股處理；
  - 既有 W-b 拒絕頁在個股頁上整頁的實際渲染，TA 沒有親自核對 e2e 紀錄；
  - `csv_io.py:161-167` 引自 [DL-TWII]，TA 沒有讀。

## 與既有 ADR 的關係

- 部分修訂 ADR-0024 D-4（`SymbolAdmission` 回傳型別與拒絕原因句的選擇）；C-16、TA5 R-59、C-6 照舊適用，D-1 與之不衝突（D-5）。
- 恢復 ADR-0005 ticker 決策第 5 點「`^` 前綴專屬指數路徑」在 TW 個股路徑上的不變式。
- 配合 ADR-0045 補充五：補 5.2 第 6 點、X-7 (e)(f)、X-8、X-15、補五 5 失效條件、補五 6、補五 7 已隨本 ADR 補修。

## 對實作的約束（qa-reviewer 逐條核對；後端 PR 代號暫定 P-IDX）

- B-1：`^` 檢查只出現在 `app/data/admission.py` 的個股准入函式，位置在 US 正規化和市場規則之前。`app/data/service.py` 不得出現 `^` 判斷，只能依原因碼選句。
- B-2：`admit_symbol`、`TW_SYMBOL_RULE`、`US_SYMBOL_RULE`、`admit_any_shape` 的判斷邏輯零差異。C-16 的 TW 正反例測試照樣全綠。
- B-3：`app/data` 不得 import `app.positions`（KX-A1），不得引用 `INDEX_SYMBOL_PREFIX`，要在 `admission.py` 自己定義常數。
- B-4：`rejection` 的值、`Rejection` Literal、`LoadedBars`、`BarsResponse`、`SignalsResponse`、`AdviceResponse` 零差異。`bars.py`、`signals.py`、`advice.py` 零差異。
- B-5：W-e 常數加「風控核可文案，修改須重新送審」的註記和出處。W-a、W-b 和其他閘門字面逐字不變。`_default_index_resolver` 照舊傳 `admit_any_shape` 和 `wording=None`。
- B-6：不得新增任何把 `^` 代號轉到指數路徑的程式。
- B-7：不動 `apps/stock-desk/backend/data/`，不做資料遷移。既有的 `(^TWII, TW)` cache 列和 attempt 列不刪；舊 attempt 最多 1 個 TW 冷卻期（1 小時）後就不再影響。
- B-8：`apps/stock-desk/frontend/` 零差異。
- B-9：落地條件（RC-1545，required；出處：`work/reviews/2026-12-09-W-e原因句逐字審-RC1540至RC1550-風控.md`）。
  1. 以下五項放在 P-IDX 的**同一個 commit**，revert 時一起回去：D-1 的 `^` 檢查、新的原因碼、W-e 常數、`GateWording` 新欄位、`_refuse_unadmitted` 依原因碼選句。理由（RC-1545）：D-1 如果先落地、W-e 還沒接上，^TWII 會被配上 W-b，W-b 對 ^TWII 不是實話。
  2. `GateWording` 新欄位只放單一 `str`，比照 `cache_unit_rejected`，不得用依市場分的 Mapping，這樣 TW 和 US 才會由結構保證是同一句。
  3. W-e 常數旁的註記，格式照既有寫法逐字，方便 Grep（補強 B-5；TA 的 B-5 寫成全形「，」，以既有檔案的格式為準）：`#: 風控核可文案,修改須重新送審(2026-12-09)`（半形逗號、半形括號）；下一行寫審查檔路徑 `work/reviews/2026-12-09-W-e原因句逐字審-RC1540至RC1550-風控.md`，再加上 `(RC-1540, RC-1545, RC-1546)`。
  4. W-a、W-b、W-c、W-c′、T-15 逐字不變，`gate_wording.py` 的 diff 只能是新增；只有 docstring 和註解可以修改。
  5. W-e 只能由服務層准入說出（比照 F9W-7）。指數路徑照舊 `wording=None`。前端零改動，`InsufficientPanel` 不得加前綴或後綴。

**測試（P-IDX 的合併條件）**
- T-1：准入單元測試。
  - 拒絕：`^TWII`/TW、`^GSPC`/US、` ^TWII`（前導空白）/TW、`^`/TW，都回新原因碼。
  - 放行：`00679B`、`00631L`、`00632R`、`00635U`、`0050`、`2330`、`AAPL`、`BRK.B`。
  - `00700K` 類照舊回 `TW_FOREIGN_CURRENCY_UNIT`。
- T-2：服務層測試。TW 個股服務的 cache 先放入以指數路徑形態寫入的 `^TWII` 列，再呼叫 `get_daily_bars` 和 `get_cached_bars`，驗證：
  - `bars=[]`、`UNAVAILABLE`、`rejection="symbol_not_admitted"`；
  - reason 和 W-e 全文相等；
  - provider spy 呼叫 0 次；
  - 沒有讀 cache；
  - `(^TWII, TW)` 的 attempt 筆數不變。
- T-3：干擾回歸測試，對應 [DL-TWII] 的附帶發現。個股路徑對 `^TWII` 呼叫之後，指數服務的 layer 0 不會因為新的 attempt 改回 `RECENT_ATTEMPT_FAILED_REASON` 或 `COOLDOWN_NO_CACHE_REASON`。
- T-4：API 測試。`/api/bars/%5ETWII?market=TW`、`/api/signals/%5ETWII?market=TW`、`/api/advice/%5ETWII?market=TW`，以及 US 的 `%5EGSPC`，都驗證：
  - 回 200 加 `insufficient_data`；
  - bars 是空的，signals、benchmark、advice 是 null；
  - reason 等於 W-e，不含 `NO_BARS_REASON`、W-a、W-b 全文。
- T-5：指數服務對 `^TWII`/TW 照常放行（回歸測試）。
- T-6：W-e 常數用 `toBe` 鎖全文。另加一條對應測試：W-e 有提到「^」開頭，和 D-1 的判斷一致（比照 C-16）。
- T-7：測試寫法（RC-1546，required，補充 T-2、T-4、T-5、T-6；出處：`work/reviews/2026-12-09-W-e原因句逐字審-RC1540至RC1550-風控.md`）。
  1. **全文鎖**：後端用 `assert EQUITY_GATE_WORDING.<新欄位> == "<定稿全文字串字面>"`（對應 `toBe`）。右邊一定要寫出字串字面，不得引用常數本身。
  2. **和 D-1 的對應鎖**（比照 C-16）：斷言 W-e 含 `f"以「{前綴常數}」開頭"`，前綴常數是 `admission.py` 裡自己定義的那一個（B-3）；另外斷言前綴常數 `== "^"`；W-e 不含全形「＾」（U+FF3E）。
  3. **市場中立鎖**：W-e 不含「台股」「美股」「新台幣」「美元」。
  4. **不照抄持倉句**：W-e 不含「市場基準」「持倉」「請改」「股票或 ETF」「例如」。這條測試放在 tests 目錄，可以同時 import 兩邊，不違反 B-3。
  5. **禁用詞**：公司禁用詞 8 個；`shared/forbidden-terms.json` 全表；數字只用 `not.toMatch(/[0-9０-９]/)` 的對應寫法，加上不含 `%`、`％`；**不得**把中文數字列為負面字元，否則會誤殺「逐一」（RC-1512）。
  6. **W-a、W-b 逐字不變**：P-IDX 裡要有 W-a、W-b 用字串字面做的全文相等測試，已經有就保留原樣、不得改動或刪除，沒有就補上。服務層或 API 層的回歸測試：US 非 `^` 的被拒代號（例如帶交易所字尾的代號）reason 照舊等於 W-a 全文；TW 的 `00700K` 類照舊等於 W-b 全文。
  7. **T-2 加斷言**：`source == "none"`、`staleness_minutes is None`。拒絕結果不得帶任何會被讀成「查過來源」的中繼資料。
  8. **T-4 加斷言**：TW 的 `^TWII` 和 US 的 `^GSPC` 兩種，reason 字串完全相同，都等於 W-e；reason 不含 W-a 全文、W-b 全文、`NO_BARS_REASON`；三支 endpoint 都要驗。
  9. **T-5 加斷言**：指數服務對 `^TWII` 的任何回應，reason 都不得等於 W-e。
  10. **註記存在**（B-9 第 3 點）：由 qa-reviewer 人工核對。要加原始碼掃描測試也可以，屬 suggested。
  - 測試不得鎖字數（RC-1544）。
  - suggested（不擋合併）：qa-e2e 在 375 寬度開 `/position/%5ETWII?market=TW`，確認兩處 W-e 都完整換行可見（前端沒有改動）。

## 來源

- [TA-0047] `work/reviews/2026-12-09-TWII個股路徑處置裁定與ADR-0047草案-技術架構.md`（tech-architect，2026-12-09；裁定採方案 A3，本 ADR 的決策、後果、約束 B-1～B-8、測試 T-1～T-6 皆轉錄自該檔「決策（ADR 草案，暫定 ADR-0047）」與「對實作的約束」）。
- [DL-TWII] `work/reviews/2026-12-09-TWII後端行為查證-dev-lead.md`（dev-lead，2026-12-09）。
- [FE-TWII] `work/reviews/2026-12-09-TWII與gap面板渲染查證-frontend.md` 第 1 題（frontend-engineer，2026-12-09）。
- [RC154x] `work/reviews/2026-12-09-W-e原因句逐字審-RC1540至RC1550-風控.md`（風控，2026-12-09；W-e 定稿 RC-1540，失效條件 RC-1549，落地條件 RC-1545 → B-9，測試寫法 RC-1546 → T-7，US 改用 W-e 知悉 RC-1547；RC-1550 是對 ADR-0045 補充五的三項 required，已落於該 ADR）。
- [RC153x] `work/reviews/2026-12-09-CEO題目ADR-0047核可-RC1530至RC1536-風控.md`（風控，2026-12-09；CEO 2026-12-11 選「核可，照這個方向修改」；RC-1532 CEO 核可不涵蓋字面）。
- 風控 RC-1491、RC-1517：`work/reviews/2026-12-09-F-3疑似跳空gap版字面逐字審-RC1490至RC1502-風控.md`、`work/reviews/2026-12-09-RC-860改寫逐字審-RC1510至RC1519-風控.md`；^TWII 失效條件改寫須經風控確認（ADR-0045 補充五 X-7 (f)）。
- 相關 ADR：ADR-0005、ADR-0024（D-4、C-4、C-6、C-16、C-18、TA5 R-59）、ADR-0045 補充五。
- 本檔檔內行號為 TA 讀碼時的引用，未由 tech-writer 重讀 code；抽驗時請以原文定位。
