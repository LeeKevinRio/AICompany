# RC-1907 修正 ADR 草案（在途買單預留）

- 審查者：tech-architect
- 日期：2026-12-15
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論

ADR-0049 的完整草案已寫好，放在檔尾的 markdown 區塊。狀態填 proposed，請 coordinator 落檔為 `docs/adr/0049-stock-desk-排程台鐵律1現金底線預留在途買單.md`。用 Glob 查過，`docs/adr/` 目前最大號是 0048；在 `docs/` 和追蹤清單 Grep「ADR-0049」也沒有結果，這個編號可以用。

預留算式照 quant 的設計：`B0 = C − f(C+H) − Σ n·u`，在 `commit_evaluation` 的寫鎖內計算。讀碼時找到 4 個和 quant 設計衝突的地方，以下依序說明草案改了什麼。

**1. claim 時間窗（C4-3）：甲案不在本 ADR 重新決定，述詞 (b) 由「涵蓋舊列」改為唯一機制。**
- 「claim 和動帳併成單一交易」已經是 **ADR-0042 的決策（accepted，CEO #111）**，實作單 N-198 還沒開工：程式碼裡沒有 `claim_and_settle`。
- 追蹤清單 :492 和 :496 記載，CEO #144 凍結了 N-198 和它的前置單 N-177b；N-199 是否也在凍結中，我沒查到。
- 依我讀碼推論，(b) 本身已經能讓預留在 claim 和動帳之間的時間窗裡維持正確，所以本 ADR 不依賴 N-198。
- N-198 要不要解凍，列為 CEO 選項 Q-5，我的建議是不列為前提。

**2. 作廢預留不採 `status='void'`，改用只增不改的新表 `playbook_directive_voids`。**
- `status='void'` 等於新增 `DirectiveStatus`，違反 ADR-0035 補充六和 ADR-0042 的不變式。
- 它也等於用 UPDATE 改既有指令列，違反 N172-C11。

**3. K3 只能在作廢核可之後採用，而且必須以 (symbol, batch_no) 為鍵。**
- ADR-0036 只是保留的號碼，沒有內容。K3 的規定寫在 ADR-0035 Decision 8：在途單沒有終點之前，K3 不得上線。
- 所以 K3（Q-4）以作廢（Q-3）核可為前提，兩者同一批上線。
- 鍵值必須是 (symbol, batch_no)。原定的「標的層」K3 會讓被 G1 拒絕的列（C 類）永久擋住同一檔之後的所有批次。

**4. 鎖內結果直接取代鎖外結果，不採 quant 的「取兩者較小值」。**
- 鎖外預覽會讓已被 K1／K2 去重的列也扣到預算。取較小值時，這個錯誤會帶進最終股數，和 C4-2 衝突。這正是 dev-lead 指出 2330 那 34 股的機制，只是方向反過來。
- 改法：engine 另外交出縮批前的買進列（`buy_candidates`，不回傳給 API、不寫入資料庫），鎖內先依 K1／K2 去重，再分配預算；最終股數以鎖內結果為準。

**我另外加的三點，都是比較保守的方向：**
- 買單的 `limit_high` 只要是 NULL，就視為沒有上界，當次不開新買單。依據是 `settle_directive` 遇到沒有價格帶的列一律判成交（engine.py:1383-1384）。
- 新買單如果算不出最壞價格，給 0 股。現行程式在參考價缺值時會直接跳過底線（engine.py:1064）。
- (b) 由「批次仍是 planned」放寬為「批次不是 open 也不是 closed，或批次列不存在」，用來涵蓋 quant 沒追完的 R3 跳過情境。

**送 CEO 的選項共 6 題（Q-1～Q-6），我的建議：**
- Q-1 滑價帶：甲，新單也以最壞價格扣預算。
- Q-2 總資產漏算：甲，缺價格的持股改用最近最高收盤計值，沒有就用成本，兩者都沒有就當次不開新買單。
- Q-3 作廢：核可，限技術人員用離線工具代執行，頁面只顯示。
- Q-4 K3：以 Q-3 核可為前提才採用。
- Q-5：本修正列為 CEO #144 凍結的例外；N-198 維持凍結，不列為 RC-1907 的前提。
- Q-6 期限：全案 2027-01-22，可分兩階段，到期退回 CEO。

本草案（12-15）比 quant 提的 12-22 期限早送出。

## 各部門回報

### tech-architect

**評估摘要**
- 採用：
  - quant 的預留集合 P 與最壞價格 u；
  - 鎖內的權威計算（E-β）；
  - 述詞 (b) 永久保留；
  - 作廢改用新表（V-2，待 CEO 核可）；
  - K3′ 以 (symbol, batch_no) 為鍵（待 CEO 核可，以作廢為前提）；
  - 兩階段上線。
- 否決：
  - E-α（取兩者較小值）；
  - E-γ（engine 完全不套底線）；
  - V-1（`status='void'`）；
  - V-3（依時間自動到期）；
  - 標的層 K3；
  - 「N-198 是 RC-1907 的前提」。

**方案比較**：在 ADR 的 Options 節，共四張表：
- 鎖內計算的形式；
- claim 時間窗；
- 作廢的資料表示；
- K3 的鍵值。

**決策**：見下方 ADR 全文 D1～D13。

**對實作的約束**：C49-1～C49-20，qa 可逐條檢查。

**測試**：T-1～T-23。其中 T-1～T-12 是 quant 的，T-13～T-23 是我加的。另附既有測試期望值的變動清單和允許變動的類別。

## 驗證

- **工具**：只用 Read、Glob、Grep。沒有寫入或修改任何檔案，沒有讀 `.env*`，沒有遞迴搜尋 `apps/`；`apps/` 只讀了點名的 `engine.py`、`store.py`、`service.py`、`models.py`。
- **ADR 編號**：
  - Glob 查 `docs/adr/*.md`，最大號是 0048；
  - Grep「ADR-0049|0049-」對 `docs/`，沒有結果；
  - Grep「ADR-0049」對追蹤清單，沒有結果。
- **讀過的文件**：
  - quant 設計全檔；
  - 風控 RC-1910～1918 全檔、RC-1940～1944 全檔、RC-1924 段落；
  - dev-lead 重現全檔；
  - 企劃檔尾 CEO 裁定；
  - ADR-0001 全檔；
  - ADR-0035 :1-230；
  - ADR-0041 :100-119；
  - ADR-0042 全檔；
  - ADR-0034 補充四 :11-26；
  - ADR-0043 的 C-B11 段落（Grep）；
  - 追蹤清單 N-198、#144 的列（Grep）。
- **讀碼範圍**：
  - `engine.py`：:80-119、:1030-1099、:1329-1387；
  - `store.py`：:1178-1292、:1530-1929，另以 Grep 定位 :305-309、:536-544、:588、:683；
  - `service.py`：:1653-1777、:2040-2089、:2223-2392；
  - `models.py`：Grep 定位 :44、:47、:85、:128、:656。
- **手算複核 quant 的數值**：T-1 甲 20 股、乙 34 股；T-2（150,000）甲 363 股、乙 370 股；T-4 週五 B0 = 565,468；T-5 69,972 ≤ 70,000；案例 2 最後現金 300,056。全部吻合。都是手算，沒有跑程式。
- **沒有驗證到的事項**：
  - `ADR-0036` 檔案不存在。指令要我讀 `docs/adr/0036-*.md`，但 Glob 沒有結果；K3 的規定改依 ADR-0035 Decision 8。
  - N-198 和 N-177b 在 CEO #144 之後是否解凍：只看到 :492、:496，沒找到解凍紀錄；N-199 的凍結狀態沒查到。
  - 排程日曆模組沒讀，不在授權範圍，所以 C49-15 只規定「以排程日計數」。
  - R3 只會跳過 planned 批次：這是推論，用 T-14 釘住。
  - `evaluate()` 在 `service.py` 之外是否還有呼叫者：沒查，不在授權範圍。
  - quant 列的既有測試行號：沒讀測試檔。
  - wording.py 現有 IRON1／SHRINK 字面的實際文字：沒讀。

## 下一步

1. **coordinator**：
   - 把 ADR 全文落檔為 proposed；
   - 向追蹤清單確認 N-198、N-177b、N-199 現在是否凍結，結果回寫 ADR「待決」第 1 點；
   - 把 ADR 和「送 CEO 決定」一節交風控，請風控審 ADR 並起草 Q-1～Q-6 的問句。
2. **risk-compliance-officer**：
   - 依 RC-1915 審查本 ADR；
   - 起草 CEO 問句；
   - 判定「待決」第 3 點：階段一沿用現行 IRON1／SHRINK 字面是否可接受；
   - 定稿 D7 列出的字面識別名，以及 RC-1944 的改句。
3. **CEO（經 coordinator）**：回答 Q-1～Q-6，並知悉 D10 列的告知事項。
4. **dev-lead**：
   - CEO 核可後，做 D9 的唯讀盤點；
   - 在實作 PR 列出既有測試期望值的實際變動，只限 C49-20 允許的三類。
5. **creative-lead／art-lead**：在 CEO 核可之後，起草 D7、D8 的字面與版面，送風控逐字審。
6. **tech-writer**：ADR-0049 accepted 之後，在 ADR-0041、0035、0042 檔頭加上 ADR 中「與其他 ADR 的關係」節列的指向註記；生效前不加。

相關檔案：
- /home/user/AICompany/work/reviews/2026-12-15-RC1907預留算式設計-quant-researcher.md
- /home/user/AICompany/work/reviews/2026-12-14-ADR0048補充第二版確認與RC1907定級-RC1910至RC1918-風控.md
- /home/user/AICompany/work/reviews/2026-12-14-RC1921字樣更正-RC1940至RC1944-風控.md
- /home/user/AICompany/work/reviews/2026-12-14-RC1916第二題改寫-RC1920至RC1924-風控.md
- /home/user/AICompany/work/reviews/2026-12-11-RC1907現金底線重現-dev-lead.md
- /home/user/AICompany/work/stock-desk-快市排程-企劃.md
- /home/user/AICompany/docs/adr/0035-stock-desk-排程台同一預定執行日重複評估的決策冪等.md
- /home/user/AICompany/docs/adr/0041-stock-desk-排程台S2成交動帳-成交移動稽核表與結算動帳的鎖內讀改寫.md
- /home/user/AICompany/docs/adr/0042-stock-desk-排程台結算的claim與動帳併入同一寫鎖交易.md
- /home/user/AICompany/docs/adr/0034-stock-desk-出清時待結算R買單的處置.md
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/engine.py
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/store.py
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/service.py
- /home/user/AICompany/apps/stock-desk/backend/app/playbook/models.py

---

```markdown
# ADR-0049：stock-desk 排程台鐵律①現金底線預留在途買單（RC-1907 修正；補充 ADR-0035、ADR-0041、ADR-0042，不取代；依 ADR-0034 J-6 承載 engine 改動）

- 狀態：proposed
- 日期：2026-12-15
- 決策者：
  - quant-researcher：算式與規則本意（[Q]）；
  - tech-architect：草案；
  - CEO：待核可，包含本檔「送 CEO 決定」一節的 Q-1～Q-6；
  - risk-compliance-officer：待審，依 RC-1915 程序，有否決權；
  - qa-reviewer：實作審查。
- 依據：
  - CEO 2026-12-15 書面裁定（[企劃]「鐵律① 現金三成的計算」）：「現金三成不可破」應先預留已發出、尚未成交入帳的買單；修正方式連同修正一起送 CEO 核可。
  - 過渡操作依 CEO 同日裁定，採 RC-1941 選項 1。
- 來源簡稱（除另註明外，都在 `work/reviews/` 下）：
  - [Q]：`2026-12-15-RC1907預留算式設計-quant-researcher.md`（第 1～10 項）
  - [DL]：`2026-12-11-RC1907現金底線重現-dev-lead.md`
  - [風控-1910]：`2026-12-14-ADR0048補充第二版確認與RC1907定級-RC1910至RC1918-風控.md`（RC-1913～RC-1915）
  - [風控-1920]：`2026-12-14-RC1916第二題改寫-RC1920至RC1924-風控.md`（RC-1924）
  - [風控-1940]：`2026-12-14-RC1921字樣更正-RC1940至RC1944-風控.md`（RC-1942、RC-1944）
  - [企劃]：`work/stock-desk-快市排程-企劃.md` 檔尾「CEO 補充裁決（2026-12-14、2026-12-15）」
  - [追蹤]：`work/dispatch/2026-10-17-後續追蹤清單.md`
- 適用範圍：只有 product/stock-desk。程式路徑相對於 `apps/stock-desk/backend/`。
- 行號：都是 2026-12-15 主 checkout 的快照，以內容定位。
- 標註約定：
  - 本檔的程式事實都是 TA 讀碼判定，沒有執行。
  - 數值例是 [Q] 手算、TA 手算複核，都沒有經測試重現。
- 字面規則：
  - 本檔不寫任何面向使用者的實際文字，只寫識別名。
  - 逐字由 creative-lead 起草、風控定稿，只放在 `wording.py`，store 不 import wording（N172-C7）。
  - 這些字面都屬於 CLAUDE.md 最高原則 5 的風險閘門範圍。

## Context（背景）

1. **RC-1907（風控列入否決紀錄，[風控-1910] RC-1913、RC-1914）**
   - `_apply_cash_floor`（engine.py:1035-1098）的預算是 `cash − f × (cash + open 批次市值)`，只取 `portfolio.cash`，沒有扣除已發出、尚未結算的買單。
   - 帳上的 cash 只在結算動帳時才扣（store.py:1886 `_add_cash`）。
   - 結果：兩次評估可以各自用同一筆現金開買單，最後兩筆都成交。
   - [DL] 實跑重現（6 passed），以 100 成交時：
     - 起始 cash 100,000 → 結算後 −33,200（−33.20%）；
     - 起始 cash 150,000 → 16,800（11.20%）；
     - 對照組（單次評估就看到兩個標的）剛好 30.00%。
   - 最常見的路徑：同一個排程日重新整理 `/today`。
2. **附帶缺口（[風控-1910] RC-1913，讀碼推論）**
   - ±2% 滑價帶：預算以參考價計，成交以開盤價計，最多高 2%。
   - 總資產漏算：open 批次當天沒有 snapshot 時不計入總資產（engine.py:1054-1056），底線因此被低估。
   - 同一批會被重發（[DL] 測試 3）。被 G1 拒絕的列會永久留在 `settled=0`。系統不知道使用者有沒有下單（R10），實際帳戶的重複買進沒有上限。
3. **讀碼事實（TA）**
   - `commit_evaluation`（store.py:1541-1595）在單一 `BEGIN IMMEDIATE` 內依序執行：K1／K2 去重（`_new_decisions`）→ 套用綁定的 effects → INSERT → schedule → 讀回 logged → marks。
   - engine 在鎖外執行。`evaluate_today` 以兩個連線分別讀批次與現金（service.py:2299-2300），這正是 ADR-0041 R-4′ 描述的情況。
   - claim 和動帳目前分屬兩個交易：
     - claim：`claim_directive`，store.py:1751-1758，service.py:1732；
     - 動帳：`settle` → `_settle_batch_line`，store.py:1862-1922，service.py:1756。
   - ADR-0042（accepted，CEO #111）已決定把兩者併入 `claim_and_settle`（N-198），但程式內沒有 `claim_and_settle`。依 [追蹤] :492、:496，N-198 和它的前置單 N-177b 在 CEO #144（2026-11-14）的排程台凍結名單內，11-15 時仍維持凍結；之後是否解凍，本草案沒有查到紀錄（見待決）。
   - `settle_directive`（engine.py:1383-1386）：
     - `limit_low ≤ 開盤 ≤ limit_high` 才成交，所以成交價 ≤ `limit_high`；
     - 但 `limit_low` 或 `limit_high` 任一為 NULL 時，一律判成交，沒有價格上界。
   - 買進列的價格帶由 `_make_directive` 依 `slippage_band_pct`（models.py:128，預設 2）產生（engine.py:97-117）。`slippage_band_pct` 是使用者可確認的參數。
   - `_apply_cash_floor` 遇到 `reference_price is None` 的買進列，直接放行、不受底線限制（engine.py:1064）。
   - `DirectiveStatus = Literal["pending", "executed", "missed"]`（models.py:47）；`BatchStatus = Literal["planned", "open", "closed", "skipped"]`（models.py:44）。
   - 「寫鎖內呼叫純函式決策」已有先例：`commit_emergency_exit(plan)`（store.py:1597-1655，ADR-0033 C-3）。
4. **限制**
   - **ADR-0041 R-4′** 的自失效條款：「若 budget 公式改變……本判定失效，須改用單一讀交易並回風控審」。本 ADR 改的正是 budget 公式，所以 R-4′ 失效。
   - **ADR-0034 補充四 J-5、J-6**（隨 ADR-0043 生效）：
     - 改動 R 系列股數計算，或在 engine 之外以後處理改變股數，都要有自己的 ADR，並經風控審查、CEO 核可；
     - I-4：engine 不得有任何 I/O。
   - **ADR-0035 補充六、ADR-0042「限制」中仍然有效的不變式**：
     - 不新增 `DirectiveStatus`；
     - 不做批次層級 claim；
     - G1 的 SQL（`BATCH_LEFT_PLANNED_SQL`）零 diff；
     - 帳冊只在 claim 成功之後才動。
   - **其他既有規定**：
     - N172-C2：持鎖期間零 I/O；
     - N172-C11：評估不得 DELETE 或 UPDATE 既有指令列；
     - ADR-0039 E-3／QB-10：「批次是否 planned」的 SQL 只在 `BATCH_LEFT_PLANNED_SQL`；
     - ADR-0041「被約束」：新的股數或 cash 寫入，只能放在 settle 的私有 helper 內。
   - **ADR-0035 Decision 8**：K3 不得早於在途單有終點（N-176）落地。ADR-0036 只是保留的號碼，沒有內容。
   - **風控 RC-1914**：RC-1907 關閉前，買進預算、現金底線、在途買單處理（含 K3）、G1 的改動，只有「RC-1907 的修正本身，並依 RC-1915 程序」可以放行。凡是宣稱或暗示三成底線一定守得住的字面，一律不放行。
   - **風控 RC-1915 的 required 1～9**：預留價格不得比參考價 × 1.02 寬鬆、並發、不會結算的單、實際帳戶層、附帶問題、舊單計入、現金為負時的頁面、回歸測試、期限。
   - **R10**：系統無從得知使用者是否已在券商下單。

## Options（選項比較）

### 一、鎖內計算的形式

| 方案 | 內容 | 優點 | 缺點 | 風險 | 判定 |
|---|---|---|---|---|---|
| E-α（[Q] C4-1） | engine 在鎖外套用含預留的底線；鎖內以同一純函式重算；最終股數取 min(鎖外, 鎖內) | diff 小；只會縮、不會放大 | 鎖外那一輪會讓被 K1／K2 去重的列也扣到預算（[DL]「2330 的 34 股」機制反過來）。去重列排序在新標的之前時，新列被少給，min 把這個錯誤帶進結果，違反 C4-2 | 低（方向保守，但結果不等於任何循序結果） | 否決 |
| **E-β** | engine 照常在鎖外套用含預留的底線，作為預覽，讓 `evaluate()` 單獨呼叫時也守底線；另外交出縮批前的買進列 `buy_candidates`（不回傳 API、不落檔）。鎖內以 `buy_candidates` 取代對應的買進列，先做 K1／K2 去重，再以同一純函式分配預算；最終股數以鎖內結果為準 | 精確滿足 C4-1、C4-2、C4-4；每次 commit 的結果，就等於依取得寫鎖先後的那個循序結果 | PlaybookEvaluation 多一個不序列化的欄位；鎖內多一次 CPU 計算 | 低 | **採用** |
| E-γ | engine 不再套底線，只在鎖內套 | 權威來源只有一個 | `evaluate()` 單獨呼叫時不守鐵律①；既有 engine 測試（T6）大量改寫 | 中 | 否決 |

### 二、claim 與動帳之間的時間窗（[Q] C4-3）

| 方案 | 內容 | 判定 |
|---|---|---|
| 甲：claim 與動帳併入同一交易 | 已是 ADR-0042（accepted）的決策，N-198 在 CEO #144 凍結中，前置單 N-177b 也在凍結中，N-199 狀態未查到（見待決）。本 ADR 不重新決定 | 不在本 ADR 範圍；要不要列為前提，見 Q-5 |
| 乙：P 納入「已 claim、未動帳」的述詞 (b) | 兩交易之間，列已是 `settled=1/executed`，但批次尚未 open → (b) 命中，列仍在預留中；動帳 commit 之後批次 open、現金扣款 → 預留釋放，扣款已反映在 C。依讀碼推論，每個時點都一致 | **採用，永久保留**。不依賴 N-198，也涵蓋 N-198 部署前已存在的殘留列 |

### 三、作廢預留的資料表示（Q-3 核可後才實作）

| 方案 | 優點 | 缺點 | 判定 |
|---|---|---|---|
| V-1：`settled=1, status='void'`（[Q] 原案） | 不必新增資料表 | 新增 `DirectiveStatus`，違反 ADR-0035 補充六與 ADR-0042「限制」；以 UPDATE 改既有指令列，違反 N172-C11；前端 union 與 label 都要改 | **否決** |
| **V-2：只增不改的表 `playbook_directive_voids`，加上 P 與 claim 的排除條件** | 不改指令列；稽核軌跡完整；比照 ADR-0035 的 `playbook_adjustments` | 要改 claim 的 SQL 文字（不含 G1 子句） | **採用（若 Q-3 核可）** |
| V-3：依時間自動到期 | 不需要人工 | 系統不知道實際帳戶，自動到期就是推定釋放，違反 RC-1915 第 3 點 | 否決 |

### 四、K3 的鍵值（Q-4 核可後才實作）

| 方案 | 內容 | 判定 |
|---|---|---|
| 標的層 K3（ADR-0035 D8 原定） | 同一標的有在途 R1 買單，R 系列就不再開單 | **否決**：被 G1 拒絕的 C 類列永遠不會結算，會永久擋住同一檔之後的所有批次 |
| **K3′：(symbol, batch_no)，對照整個 P（A～D 類）** | 同一批前一張買單在預留中，就不再開這一批 | **採用（若 Q-4 核可，且以 Q-3 核可為前提）** |
| 不採 K3，只在列上標示 | 照 RC-1915 第 4 點，列上標示 | Q-4 不核可時的做法 |

## Decision（決策）

**D1　預留集合 P**
- 候選列：`action='buy' AND (settled=0 OR status='executed')`。Q-3 核可後，再排除 `playbook_directive_voids` 裡的列。
- 分類在 Python 端，依同一次讀取到的批次狀態欄位決定，不新增任何比較批次狀態的 SQL（QB-10）：
  - **D 類（已 claim、未動帳）**：`settled=1`、executed，而且批次狀態不是 `open` 也不是 `closed`（包括 `planned`、`skipped`、批次列不存在）。
    - 這是 TA 自加的放寬：[Q] 原本只看 `planned`；放寬到 `skipped` 與批次列不存在，屬悲觀方向。
    - 依據：成功動帳的 buy，一定會把批次改為 open（store.py:1868-1886）。
  - **C 類（G1 拒絕）**：`settled=0`，而且批次狀態是 `open`、`closed` 或 `skipped`。
  - **A 類（未到期）**：`settled=0`，預定執行日晚於今天，而且不屬於 C 類。
  - **B 類（到期但缺開盤價）**：其餘 `settled=0` 的列。
  - 不納入：`settled=1` 的 missed；`settled=1`、executed 而且批次是 open 或 closed 的列（已入帳，已反映在 C）。
- 在途賣單不抵減預留，也不計入現金。
- 述詞不帶任何建立時間、id 水位、`rules_version`、rule_id 或執行日範圍的條件：上線之前已存在的列，在上線後第一次評估就一律計入（RC-1915 第 6 點）。

**D2　最壞價格 u**
- `u(x) = max(x.limit_high, x.reference_price × 1.02)`。
- 1.02 是模組常數 `RESERVE_PRICE_FLOOR_RATIO = Decimal("1.02")`，**不是** `RuleParams` 欄位：使用者調低 `slippage_band_pct`，也不會讓 u 變寬鬆（RC-1915 第 1 點）。
- 任何更寬鬆的價格，都需要 CEO 書面同意。
- P 中任何一列的 `limit_high` 是 NULL，u 就沒有上界：當次 B = 0，並揭露。
  - 這是 TA 自加：[Q] 原本只在兩者都是 NULL 時才這樣處理。
  - 依據：`settle_directive` 對沒有價格帶的列一律判成交（engine.py:1383-1384）。

**D3　預算式（[Q] 第 1 項）**
- `C` 是帳冊現金。
- `H = Σ open 批次 remaining_shares × 計值價`，計值價依 Q-2。
- `T = C + H`；`R = Σ_P shares × u`；`B0 = C − f × T − R`。
- 新買單依代號順序處理：`x_i = min(planned_i, floor(B / u_i))`；B > 0 才可以買；之後 `B −= x_i × u_i`。新單的 u_i 依 Q-1。
- T ≤ 0、C < 0、u 沒有上界、Q-2 判定無法計值，這四種情況下 B = 0。
- 新買單如果算不出 u_i（例如參考價缺值），給 0 股，不再像 engine.py:1064 那樣放行。這是 TA 自加。
- f = `evaluation.params.cash_floor_ratio`，與 engine 同一個值。

**D4　鎖內權威計算（E-β；C4-1、C4-2、C4-4、C4-5）**
- store 新增 `_read_cash_floor_inputs(conn, as_of)`。它是 C、P（已分類）、open 批次的**唯一**讀取 helper。
  - 鎖外：由 `read_cash_floor_inputs(as_of)` 呼叫，一個連線、一個 DEFERRED `BEGIN`，比照 `read_rebalance_inputs`，滿足 R-4′ 失效後要求的「單一讀交易」。
  - 鎖內：由 `commit_evaluation` 在同一個 `BEGIN IMMEDIATE` 內呼叫。
- engine 新增純函式 `allocate_cash_floor(...)`，engine 內唯一的底線分配實作：
  - `_apply_cash_floor` 改為呼叫它，作為預覽；
  - 鎖內也呼叫同一個函式。
- `commit_evaluation(evaluation, *, marks, plan)` 在鎖內的順序：
  1. `BEGIN IMMEDIATE`；
  2. K1／K2 去重，輸入是「evaluation.directives 去掉 R1 買進列，加上 `buy_candidates`」；
  3. `_read_cash_floor_inputs`；
  4. `plan(inputs, written)`：純函式，由 service 傳入，不得有 I/O、不得呼叫 store，比照 `commit_emergency_exit`；
  5. K3′（若 Q-4 核可）；
  6. 只對實際要 INSERT 的列套用綁定的 effects；
  7. INSERT、schedule、讀回 logged、marks；
  8. `COMMIT`。
- 0 股的買單不 INSERT。這和現行 engine 縮成 0 股時的行為相同：之後的評估仍可重新決策。
- 被 K1／K2 去重的列不扣預算（C4-2），因為它已經在 R 裡面。
- 回應中的 SHRINK／SHRINK_TO_ZERO 句、`rule_summary`、`rules_fully_evaluated`、`same_day_warnings` 都以鎖內結果為準；engine 預覽產生的買進縮批句不得出現在回應中（C4-4）。
- `set_capital`、`set_cash`、`confirm_rules` 由 SQLite 寫鎖排序在 commit 之前或之後，結果仍然等於某一個循序結果，不另外處理（C4-5）。
- `EvaluationCommit` 以加法欄位新增 `cash_floor`：鎖內讀到的 C、R、H、T、B0、`ratio_after_reserve`（T ≤ 0 時為 None）、`buys_paused`、計值揭露旗標，以及已分類的 P 列。

**D5　claim 時間窗**
- 述詞 (b)，也就是 D1 的 D 類，永久保留。
- 本 ADR 不依賴 N-198。ADR-0042 原文不改，維持 accepted；實作時程依 CEO #144 與 Q-5。

**D6　同批重發**
- 每一張各自預留，不依 (symbol, batch_no) 去重（[Q] 第 3 項）。
- 不論 Q-4 結果如何，只要有 R1 買進列和 P 中另一列的 (symbol, batch_no) 相同，該列就**必須**在列上標示（識別名 `SAME_BATCH_PENDING_NOTE`）。適用範圍包括 logged 列與 D8 區塊中的列。
- 標示的方向依 RC-1915 第 4 點。

**D7　每日頁面的現金狀態行（RC-1915 第 7 點；[Q] 第 7 項）**
- 已確認規則集的路徑，一律顯示一行狀態，固定可見、不可收合。
- 內容：
  - 帳上現金（含負號）；
  - 在途預留 R；
  - 預留後現金 C − R；
  - 預留後比例 (C − R) / T。T ≤ 0 時顯示「無法計算」的識別名，不得顯示成看起來正常的比例。
- C < 0 或 C − R < f × T 時：
  - 以一句 `BUYS_PAUSED_NOTE` 取代逐檔堆疊的 SHRINK_TO_ZERO 句；
  - 同一處寫明賣出建議照常（`SELLS_UNAFFECTED_NOTE`）；
  - 不得出現「底線照常把關」這類句子（RC-1914 第 2 點）。
- C < 0 本身表示過去已經跌破底線，屬於異常，由 coordinator 告知 CEO。RC-1906 的 REBALANCE 拒算不變。
- 版面規範由 art-lead 訂；字面由 creative 起草、風控逐字定稿。
- 資料只取自 `EvaluationCommit.cash_floor`。

**D8　已發出、未入帳買單區塊（RC-1924）與上報（[Q] 第 2 項）**
- 固定可見的區塊，逐列列出 P 的全部列，包括前幾天的、預定執行日未到的。
- 每列內容：代號、第幾批、預定執行日、股數、佔用金額（shares × u）、A／B／C／D 類別；同一批的前一張與後一張在列上對照。
- 區塊各列金額加總必須等於狀態行的 R。
- 帳冊徽章的三種狀態，以色彩或圖示區分，不只靠文字。
- **上報**：B、C、D 類的列，從預定執行日之後經過的**排程日**數 > 3，仍在預留中時：
  - 在區塊內以上報樣式列出佔用金額（`RESERVATION_ESCALATED_NOTE`）；
  - coordinator 告知 CEO；
  - 不釋放預留。
- **RC-1944**：`wording.settlement_no_open_price` 新增 `batch_no` 參數，原因句補上「第 N 批」；S2 的 `batch_no` 是 NULL，不顯示批次。這句是定稿句（RC-1700-S1），改句要送風控逐字審。

**D9　上線前唯讀盤點（[Q] 第 6 項）**
- dev-lead 比照 ADR-0035 D9 的方式執行：停服務、備份、對複本執行、唯讀、不 import app、不連網。
- 列出：
  - A、B、C、D 類各自的筆數與 R 合計；
  - `limit_high` 是 NULL 的買單列數；
  - 依快取收盤估算的第一次評估 B0（標明是估算）。
- coordinator 在部署之前告知 CEO：上線之後買進可能立刻縮減或停止，這是預期中的變化。告知全文由風控定稿。

**D10　只告知、不發問的事項**（隨 Q 題一起送）
- 盤點結果；
- 保證範圍（見 Consequences）；
- C < 0 時的異常通報；
- 過渡操作規則持續到 RC-1907 關閉。

**D11　作廢預留（只有 Q-3 核可後才實作；核可前只由結算結果釋放）**
- 資料表示依 V-2：
  - `playbook_directive_voids`，欄位：`directive_id UNIQUE`、`voided_at`、`source`、`reason`、`basis_ref`（CEO 書面依據的位置）、`tool_version`；
  - 只能 INSERT。
- 執行方式依 Q-3。
- 前提：
  - 該列在 P 中，而且是 B、C 或 D 類；
  - 預定執行日 ≤ 今天；
  - CEO 逐筆確認是「未下單」或「券商未成交、委託已失效」；
  - 券商其實已成交的，**不得作廢**，改走帳冊更正（另案）。
- 作廢是終局狀態。claim 的 UPDATE 和 G1 原因 SELECT 都加上 `NOT EXISTS (SELECT 1 FROM playbook_directive_voids …)`；`BATCH_LEFT_PLANNED_SQL` 零 diff。作廢之後，補到日線也不結算；`pending_directives` 也排除作廢列。
- 作廢紀錄在頁面上以唯讀方式列出。

**D12　K3′（只有 Q-4 核可後才實作，以 Q-3 核可為前提，不得早於 D11 上線）**
- 鎖內的新 R1 買單，若 (symbol, batch_no) 和 P 中任何一列相同，就不寫入，改附揭露句 `SAME_BATCH_HELD_NOTE`。
- 若 Q-4 核可，本 ADR 承載 N-172b（K3）；ADR-0036 保留號碼的其餘範圍（N-176 對賣出列、EMERGENCY 的處置）不受影響。
- 在 ADR-0035 D8 的意義上，作廢就是本 ADR 為買進列提供的「終點」。

**D13　不做的事**
- 不改 TOTAL_DEPLOY 推導（`planned_batch_shares`）、G1、REBALANCE、`_add_cash`、結算的成交判定。
- 不設依時間自動到期。
- 不在結算端加底線或非負守門。

## 送 CEO 決定的選項（供風控起草問句；風控定稿前不得原樣發問）

| 題號 | 主題 | 選項 | TA 建議與理由 |
|---|---|---|---|
| Q-1 | 新單的滑價帶（[Q] 5 甲／乙） | 甲：新單也以 u 扣預算。乙：新單以參考價扣，照實揭露「可能低於三成，幅度約 0.47 個百分點以內」 | **甲**。單次評估也不會跌破，在途單與新單只有一條價格函式（D2），也不必設「可能小幅跌破」的揭露句。代價：底線卡住時，股數約少 2%；既有測試期望值會變（見測試節）。 |
| Q-2 | open 批次當天沒有 snapshot（[Q] 5） | 甲：以 `peak_close` 計值，沒有就用 `cost`，兩者都沒有就當次 B = 0，並揭露（`TOTAL_ASSETS_ESTIMATED_NOTE`）。乙：任一 open 批次缺 snapshot，當天就不開新買單。丙：只揭露 | **甲**。高估總資產屬於保守方向，而且不會因為資料缺漏就停很多天。限制：當天實際收盤若創新高，仍會低估，要照實揭露。snapshot 存在但資料過期時，沿用該收盤，列為已知限制。 |
| Q-3 | 作廢預留 | (a) 核可，由技術人員以離線工具代執行（比照 CEO #85 的 R-3：dry-run → CEO 確認 token → apply），頁面只顯示。(b) 核可，由 CEO 在頁面操作（新的寫入端點與字面，另送風控）。(c) 不核可：只由結算結果釋放 | **(a)**。不新增頁面寫入路徑，沿用已核可的模式。若選 (c)：C 類會隨重發累積，一直壓低預算，最壞情況是完全停止加碼；而且依 ADR-0035 D8，Q-4 不得採用。 |
| Q-4 | K3′（同一批有在途買單就不再開） | (a) 採 K3′，與 Q-3 同一批上線。(b) 不採，只在列上標示（D6） | **(a)，但以 Q-3 核可為前提**。從源頭阻止實際帳戶重複買進，與過渡規則「同批已下過不再買」一致。代價：缺日線的批次會停住，直到結算或作廢（以 D8 的上報控制）。此外，K3 原定由 ADR-0036 承載，是 coordinator 的定案，選 (a) 等於 CEO 推翻這項定案。 |
| Q-5 | 開發排程與 N-198 | (a) 本修正列為 CEO #144 排程台凍結的例外，N-198 維持凍結，不列為 RC-1907 的前提。(b) 一併解凍 N-198 和它的前置單 N-177b、N-199，作為 RC-1907 的前提 | **(a)**。述詞 (b) 已讓預留正確（D5）；採 K3′ 時，D 類也會擋住重發，可涵蓋 R-6′ 的重發後果。代價：R-6′ 的帳冊落差（帳冊少記一批）仍在，以 N-199 事後檢查。 |
| Q-6 | 期限與分階段 | (a) 全案 2027-01-22；可分兩階段（見「先後、分階段與期限」）；到期退回 CEO，不自動續延。(b) 不分階段，2027-01-22 一次上線 | **(a)**。階段一只會讓買進比現在更保守，可以提早降低帳冊層的風險；實際帳戶層的風險在 RC-1907 關閉前，由過渡規則控制。 |

## 對實作的約束（qa-reviewer 逐條檢查，全部 BLOCKING）

- **C49-1 單一定義**：
  - P 的候選 SQL、分類函式、`_read_cash_floor_inputs` 在 store.py 各只有一份；鎖外與鎖內共用。
  - `app/` 內沒有其他地方計算預留，以 AST 或 Grep 判定。
- **C49-2 述詞**：
  - 依 D1。
  - 不得含 `created_at`、id 水位、`rules_version`、`rule_id` 或執行日範圍條件。
  - 不新增任何比較批次狀態的 SQL 文字。
  - `BATCH_LEFT_PLANNED_SQL` 零 diff。
- **C49-3 價格**：
  - `worst_fill_price` 在 engine 只有一份，常數 1.02 不讀 `slippage_band_pct`。
  - `limit_high` 是 NULL 時回傳 None，代表沒有上界。
- **C49-4 鎖內順序**：
  - 依 D4，以 SQL trace 驗證：從 `BEGIN IMMEDIATE` 到 `COMMIT` 之間，只有本連線的語句；持鎖期間不另開連線、沒有網路。
  - `plan` 不呼叫任何 `self._store` 方法。
- **C49-5 去重列**：被 K1／K2 去重的列不扣預算（C4-2）。
- **C49-6 B = 0 的條件**：依 D3。
- **C49-7 不放行**：新買單算不出 u 時給 0 股；engine.py:1064 對買進列的放行要移除。
- **C49-8 回應一致**：
  - 回應的買進縮批句、`rules_fully_evaluated`、`same_day_warnings` 的輸入，只來自鎖內結果。
  - `directives` 仍等於 logged（ADR-0035 Decision 4）。
- **C49-9 engine 純度**：
  - I-4 照舊。
  - engine 不 import store。
  - `allocate_cash_floor` 是純函式。
- **C49-10 `buy_candidates`**：不出現在 API JSON，也不落檔。
- **C49-11 不新增寫入**：
  - 不新增 `DirectiveStatus`。
  - 本 ADR 的程式路徑不 UPDATE、不 DELETE 指令列；既有的 claim 除外。
  - 不新增股數或 cash 的寫入路徑；`_add_cash` 零 diff。
- **C49-12 結算段**：
  - `_settle_pending` 取開盤價的程式段，只允許 RC-1944 新增 `batch_no=` 參數這一個 hunk（ADR-0040 D14 第 3 點的實質要求不變）。
  - 只有在 Q-3 核可後，才允許 claim 與 G1 原因 SQL 加上作廢排除子句。
- **C49-13 字面**：
  - D7、D8、D11、D12 與 Q-2 的識別名都只放在 `wording.py`，逐字等於風控定稿。
  - 新字面不得含 RC-1914 第 2 點列出的禁用句型；以測試掃描定稿字面中「照常把關」「不會低於三成」等字串。
- **C49-14 一致性**：
  - 狀態行與 D8 區塊只取自 `EvaluationCommit.cash_floor`。
  - 區塊金額加總等於 R。
- **C49-15 上報計數**：以既有的排程日曆計算排程日，不得用自然日。
- **C49-16 作廢**（只在 Q-3 核可後適用）：
  - 依 D11。
  - 表只能 INSERT；同一 `directive_id` 第二次作廢要被拒絕。
  - 作廢 A 類或已入帳的列也要被拒絕。
- **C49-17 K3′**（只在 Q-4 核可後適用）：
  - 鍵值是 (symbol, batch_no)，在鎖內判定，涵蓋 P 的全部類別。
  - 合入時，D11 必須已經合入，或與 D11 同一次合入。
- **C49-18 計值**：H 的計值函式只有一份，狀態行與預算共用；內容依 Q-2。
- **C49-19 diff 範圍**：
  - 允許改動：engine.py、store.py、service.py、models.py、wording.py、`app/api/playbook.py`（加法欄位）、前端（只限階段二）、tests、`scripts/`（盤點工具；Q-3 (a) 的作廢工具）。
  - 必須零 diff：`planned_batch_shares`、G1、REBALANCE 路徑、`settle_directive`。
- **C49-20 既有測試的修改**：只限以下三類，逐條列在交件紀錄：
  - (i) 因 Q-1 甲、u 而改變的股數或金額期望值；
  - (ii) `commit_evaluation` 的 SQL trace 多了鎖內的 SELECT；
  - (iii) 回應的加法欄位。
  - 其他任何修改都判 BLOCKING。

## 回歸測試（全部 BLOCKING；用真實 `PlaybookStore`、檔案型 DB；f = 0.30，TD 1,000,000，每批 666 股，參考價 100）

**quant 的測試（[Q] 第 8 項）**
- **T-1～T-4**：照 [Q] 第 8 項的表格，分甲、乙兩欄，以 CEO 對 Q-1 的選擇為準。
  - 這組測試取代 [DL] 的三個重現情境，原斷言 `cash < floor` 要反轉。
  - 數值：
    - T-1 甲：2330 = 20；乙：34。
    - T-2（150,000）甲：363；乙：370。
    - T-4 週五 B0 = 565,468。
- **T-5 並發**：
  - 兩個評估從同一個鎖外狀態算出，依序 commit，後到者在鎖內縮成 20；
  - 另以 threading 加 barrier 做真實的寫鎖競爭；
  - 斷言 Σ n·u ≤ C − f·T（69,972 ≤ 70,000），而且結果等於兩種循序之一。
- **T-6 claim 時間窗**：
  - 在現行兩交易之間注入一次 commit，斷言該列在 P 中，而且是 D 類。
  - 若 N-198 先上線，改為斷言時間窗不存在。
- **T-7 舊列**：直接寫入上線前形式的 pending 列和 G1 拒絕列，斷言兩者都計入 P。
- **T-8 不自動釋放**：
  - 連續多個排程日沒有日線，預留不變。
  - 若 Q-3 核可：作廢之後才釋放；作廢之後補到日線也不結算。
- **T-9 現金為負**：
  - 所有新買單都是 0 股；
  - 狀態行與 `BUYS_PAUSED_NOTE` 存在；
  - 沒有逐檔堆疊的 SHRINK_TO_ZERO；
  - 沒有禁用句型。
- **T-10**：被 K2 去重的列不扣預算。
- **T-11 等價性**：沒有在途單、而且採 Q-1 乙時，結果和現行逐字相同（採 Q-1 甲時，改為只斷言縮批差異來自 u）。
- **T-12 性質測試**：
  - 至少 300 組固定 seed，隨機產生評估、結算、補線、資料缺漏的序列；
  - 不變式：`C − Σ_P n·u ≥ f·(C+H) − 行情漂移`；
  - 另斷言：所有 P 中的單（包括 C 類）都以 u 成交後，現金 ≥ f × 決策當時的 T。

**TA 加的測試**
- **T-13**：P 中某列 `limit_high` 是 NULL，當次 B = 0 並有揭露；新買單參考價缺值時給 0 股。
- **T-14**：已 executed 的 buy，批次是 `skipped` 或批次列不存在時，屬 D 類並計入；批次已 open 時不計入。
- **T-15**：SQL trace 依 C49-4；以 connection factory 計數，確認持鎖期間沒有開第二個連線。
- **T-16**：狀態行各值等於鎖內讀值；區塊加總等於 R；T ≤ 0 時比例為 None。
- **T-17**：RC-1944 的原因句含批次號；S2 不含。
- **T-18**（只在 Q-3 核可後適用）：作廢表只 INSERT；重複作廢被拒；作廢列不被 claim；`pending_directives` 不含作廢列。
- **T-19**（只在 Q-4 核可後適用）：同一批有 A、B、D 類列時不開新 R1；C 類列不擋同一檔的下一批。
- **T-20**：B、C、D 類列在第 4 個排程日進入上報樣式；第 3 個排程日不進入；A 類不上報。
- **T-21**：去重的標的代號排序在新標的之前時，新列拿到鎖內的完整分配（E-β 對 E-α 的差異）。
- **T-22**：`buy_candidates` 不出現在 API 回應中。
- **T-23**：`slippage_band_pct` 調為 1 時，u 仍是參考價 × 1.02。

**既有測試期望值的變動**
- 採 Q-1 甲時，[Q] 讀碼預估以下四處會變，行號是快照，以 dev-lead 實跑為準：
  - `tests/test_playbook_same_day_flip.py:503-511`（350 → 343）；
  - `tests/test_playbook_same_day_anchors.py:168-235`；
  - `tests/test_playbook_acceptance.py:338`；
  - `tests/test_playbook_page_summary.py:267`。
- 斷言 `commit_evaluation` 語句序列的測試，可能因鎖內新增的 SELECT 而改變，只限 C49-20 (ii)。
- 其他變動都要回 TA。

## Consequences（後果）

**好處**
- 帳冊層：所有在途單和新單都以 u 成交後，帳冊現金 ≥ f × 決策當時的總資產。同一排程日重整、跨排程日、並發 `/today`，都涵蓋在內（依取得寫鎖的循序等價）。[DL] 的三個情境，改為 31.40%（以 100 成交）和 30.03%（以 102 成交）。
- 實際帳戶層：重發單本身也預留，使用者照單全買時，現金仍 ≥ f × T，重發次數 N 由底線封頂。採 K3′ 時，重發從源頭消除。
- 現金為負、預留卡住時，頁面照實顯示，不再只有逐檔的「取消」堆疊。
- R-4′ 的殘留消除：權威計算在單一寫鎖交易內完成。

**代價與壞處**
- 買進會比現在少，或延到之後的排程日。上線後第一次評估，可能因為舊列一次計入而立刻停止加碼（D9 事先告知）。
- 不會結算的單（B、C、D 類）沒有時間到期：
  - Q-3 不核可時，C 類會隨重發累積，壓低預算，最壞情況是完全停止加碼；
  - Q-3 核可時，也要靠 CEO 逐筆處理。
- 採 K3′ 時，缺日線的批次會停住，直到結算或作廢。
- 部署 N-198 之前已存在的 D 類殘留列（如果有）會一直預留，直到作廢或批次由另一列成交。
- 保證的範圍有限：
  - 只以決策當時的價格與成本計值；
  - 不涵蓋決策之後的行情變動；
  - 不涵蓋外部寫入現金（`set_capital`、`set_cash`、`confirm_rules`）；
  - 不涵蓋 Q-2 估值本身的誤差。
- 實際帳戶層的保證有前提：使用者只買系統開出的單、成交價 ≤ `limit_high`、起始時實際現金等於帳上現金。
- 預留只限制現金，不擋同一檔過度集中；沒有 K3′ 時，只能靠列上標示。
- 持鎖時間多一次 CPU 分配計算（沒有 I/O）；`commit_evaluation` 的複雜度上升；PlaybookEvaluation 多一個不序列化的欄位。
- R-6′ 的帳冊落差（帳冊少記一批）不在本 ADR 範圍，仍歸 ADR-0042／N-198。
- 現行 IRON1／SHRINK 字面在修正之後是否準確，要由風控重新判定（待決第 3 點）。

**被約束**
- 日後改動 P、u、預算式、鎖內順序，都要另立 ADR，並經風控審查、CEO 核可（J-6）。
- 預留價格放寬，要 CEO 書面同意。
- 新增依時間自動釋放預留的路徑，要另題發問並經風控審查。

## 與其他 ADR 的關係

- **ADR-0041**（proposed，原文不改）：
  - R-4′ 依它自己的條款失效，由本 ADR D4 取代（單一讀交易，權威計算在寫鎖內）。
  - 本 ADR 生效之後，tech-writer 在 ADR-0041 檔頭加一行指向本 ADR D4 的註記；生效前不加。
- **ADR-0042**（accepted，原文不改）：
  - 不重新決定，也不依賴。
  - N-198 若在本 ADR D11 上線之後才重新開工：N198-C2 所說「N-198 之前的 SQL 文字」，讀為包含作廢排除子句的版本，由 TA 在重新開工時出補充。
- **ADR-0035**（accepted，原文不改）：
  - 補充六與 Decision 6′ 的不變式全部遵守（V-2、C49-11、C49-2）。
  - Q-4 核可時，本 ADR 承載 K3（以 K3′ 的形式），D8 的前提由 D11 滿足；不核可時，D8 不變。
  - `work/repro/test_n176_repro.py` 的 expected 斷言不得為本 ADR 而弱化。
- **ADR-0034**：
  - 本 ADR 是 J-6 要求的「自己的 ADR」。
  - I-1～I-5 照舊遵守；C-B6 不涉及。
- **ADR-0043**：`planned_batch_shares` 零 diff。
- **ADR-0048**：REBALANCE 與 RC-1906 拒算不變；RC-1911、RC-1862 的閘門不受影響。
- **ADR-0040**：Decision 14 第 3 點的實質要求維持（C49-12）。
- 本 ADR 不取代任何 ADR。

## 先後、分階段與期限（Q-6）

1. **階段一（計算面）**
   - 內容：D1～D6、D9、D13；Q-1、Q-2 的計算部分與 Q-2 的揭露句（風控定稿後才可合入）。
   - 測試：T-1～T-8、T-10～T-15、T-21～T-23。
   - 目標日期 2027-01-08（TA 建議）。
2. **階段二（頁面與生命週期）**
   - 內容：D7、D8（含 RC-1924、RC-1944、上報）、D6 的列上標示、D11（若 Q-3 核可）、D12（若 Q-4 核可）。
   - 測試：T-9、T-16～T-20。
3. **時程**
   - ADR 草案：2026-12-15 已交（[Q] 提的期限是 12-22）。
   - CEO 核可與風控審查：目標 2026-12-22。
   - 全案上線（CEO 核可、風控複核、qa 通過、兩階段都部署）：**2027-01-22**。
   - 到期未完成，退回 CEO，不得自動續延；階段一延誤，也不構成全案延期的理由。
4. **與其他工作的競合**
   - 2026-12-31 的季末重算，以及 RC-1911 的硬上限 2027-01-15，會和本案爭用 dev-lead 的時間。排序由 coordinator 報 CEO。
5. **過渡規則**
   - 12-15 的過渡操作規則（RC-1941 選項 1）持續到 RC-1907 關閉，不因階段一上線而解除。

## RC-1914 範圍與 RC-1907 關閉條件

- 本 ADR 是 RC-1907 的修正本身，依 RC-1915 程序進行：quant → TA → CEO → 風控 → qa。
- K3′、作廢、結算 SQL 的作廢排除子句，都屬於 RC-1914 第 1 點的例外範圍，只限本 ADR 所寫的內容。超出部分仍不放行。
- **RC-1907 的關閉條件**：以下全部成立，由風控判定。
  1. CEO 已書面回答 Q-1～Q-6；
  2. 風控複核本 ADR，以及 D7、D8、D11、D12、Q-2 與 RC-1944 的全部字面；
  3. qa-reviewer 判定兩階段都沒有 `BLOCKING_ISSUES`，並由 qa-e2e 驗收 UI；
  4. 兩階段都已部署；
  5. D9 的盤點已完成，並已告知 CEO；
  6. Q-3 不核可時：D6 的列上標示已上線，K3′ 沒有實作。
- 關閉之後，由 coordinator 告知 CEO，過渡規則才解除。

## 待決

1. **coordinator**：確認 N-198、N-177b、N-199 在 CEO #144 之後的凍結狀態（[追蹤] :492、:496 之後是否有解凍紀錄）。若已解凍，Q-5 的題目要改寫。
2. **CEO**：Q-1～Q-6。
3. **風控**：
   - 階段一沿用現行 IRON1／SHRINK 字面（RC-1914 指出它們承諾「進場後」不跌破三成）是否可以接受，或必須在階段一同步改寫；
   - D10 告知事項的全文；
   - Q 題問句的起草。
4. **dev-lead**：
   - D9 的盤點；
   - 實跑後列出既有測試的實際變動；
   - 確認 `evaluate()` 在 `service.py` 之外沒有其他呼叫者（TA 只查過 `service.py`，只有 :2301 一處）。
5. **art-lead／creative-lead**：D7、D8 的版面與字面，送風控逐字審。
6. 落檔之後由 coordinator 處理：commit、ADR 索引同步。
```
