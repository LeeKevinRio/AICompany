# F-2 實機證據（e2e-fallback）

- 審查者：qa-automation
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
F-2（分支 `feat/f2-bars-verdict-mechanism`，HEAD `ac552bdb`）的實機證據已產出。以下全是事實，我沒有下 PASS／NEEDS_CHANGES，判讀交 qa-e2e。

- 情境數：你要求的 7 類，我展開成 12 個 fixture（V-4 分 null 與欄位缺失、null 分 HTTP 500 與連線中斷、資料不足卡加 3 個）。
- 載入次數：F-2 與 base 各 12 個 fixture × 375／1280 兩種寬度，共 48 次載入。
- 例外：base 的 V-5（同日重複）情境頁面整個崩潰，沒有 base 的頁面內容可比（見「重點事實」第 2 點）。
- 固定寬度比較：每個情境的 375 與 1280 寬度，關鍵欄位逐項相同（F-2 與 base 各自比對，差異清單皆為空）。橫向溢位全為 false。
- 工作區：F-2 worktree HEAD 前後都是 `ac552bdb`，`git status --short` 為 0 行。沒有改任何產品碼或測試，沒有 commit 或 push，沒有安裝東西。

## 各部門回報（事實表，375 與 1280 相同）
Fixture 說明：台股一律 symbol 9705、持有、一般卡（action hold）。非台股是 symbol SYNU、market US、USD。「資料不足卡」是 advice 的 action 為 `insufficient_data`。全部合成資料。

Bars 用自己重產的資料：open 100、high 110、low 95、close 100～106、volume 1000、日期逐日遞增。前例 fixture 的 high 是 105，但 close 最高 106，在 F-2 下本身就違反 V-3，所以不能沿用。

欄位縮寫：
- 技術區：statement 次數是 `TECHNICAL_SECTION_NO_DATA_STATEMENT` 在技術分析區出現幾次。
- 決策卡：L1、L2 是決策卡內含「兩格不顯示數字」那行，以及緊接其後的 `<p>`。
- 關鍵價位：關鍵價位面板主視圖有無數字。
- 進場觀察：進場觀察被閘門控制的三條，即 RSI(14)、成交量 z、防禦型規則。
- 第 4 條：風險上限清單第 4 條的徽章。

| 情境 | 技術區（F-2） | 決策卡 L1／L2（F-2） | 關鍵價位（F-2） | 進場觀察三條（F-2） | 第 4 條（F-2） | console error |
|---|---|---|---|---|---|---|
| s1a 台股 usable | 展開，statement 0，一句結論「近 80 根日線，收盤 102.00。」，canvas 7 | 無／無 | 有數字（如 122.40、95.00） | 成立／成立／成立 | 通過 | 0 |
| s1b 美股 usable | 同上 | 無／無 | 同上 | 同上 | 通過 | 0 |
| s2 V-3（bar40 open=120，超出 [95,110]） | 收起，statement 1，canvas 0 | L1：「最新收盤」與「停損參考」兩格不顯示數字：目前沒有可用的日線資料。 L2：本卡依規則得出的結論與「股數參考」也不顯示：它們用到同一批日線資料。 | 無數字，面板印「目前沒有可用的日線資料，本面板無法計算任何關鍵價位。」 | 全部「—，無法判定」 | 無法評估 | 0 |
| s3a V-4（volume=null） | 同 s2 | 同 s2 | 同 s2 | 同 s2 | 無法評估 | 0 |
| s3b V-4（volume 欄位缺失） | 同 s2 | 同 s2 | 同 s2 | 同 s2 | 無法評估 | 0 |
| s4 V-5（bar41 日期等於 bar40） | 同 s2 | 同 s2 | 同 s2 | 同 s2 | 無法評估 | 0 |
| s5 empty（ok 加 `[]`） | 收起，statement 1，無一句結論，canvas 0 | 無／無 | 無數字（同 NO_DATA 句） | 全部「—，無法判定」 | 通過 | 0 |
| s6a null（bars HTTP 500） | 不收起，statement 0，面板印「無法載入日K線：synthetic bars failure」 | 無／無 | 面板不存在 | 全部「—，無法判定」 | 通過 | 2（500 Failed to load resource 兩筆，因 retry:1） |
| s6b null（bars 連線中斷） | 不收起，statement 0，面板印「無法載入日K線：無法連線到後端服務」 | 無／無 | 面板不存在 | 全部「—，無法判定」 | 通過 | 2（net::ERR_FAILED 兩筆） |
| s7a 資料不足卡加 V-3 | 收起，statement 1 | L1 同上；L2 為 null（沒有第二行） | 無數字 | 全部「—，無法判定」 | 無法評估 | 0 |
| s7b 資料不足卡加 close=0 | 同 s7a | 同 s7a | 同 s7a | 同 s7a | 無法評估 | 0 |
| s7c 資料不足卡加 usable（對照） | 展開，statement 0 | 無／無 | 有數字 | 成立／成立／未成立（防禦型規則：命中 1 條） | 通過 | 0 |

補充事實：
- 所有情境第 5 條徽章皆為「無法評估」，F-2 與 base 相同。
- 建議卡 summary，unusable 情境（s2、s3a、s3b、s4、s7a、s7b）是「▸建議卡命中數不顯示：目前沒有可用的日線資料」。empty、null、usable 情境是「▸建議卡命中 1 條」，資料不足卡 usable（s7c）為「▸建議卡命中 2 條」。
- 禁用字樣掃描：
  - 範圍：頁面所有 textContent（含收合的 details，不含 script／style），以及 `aria-*`、`data-*`、`title`、`alt`、`placeholder`、`label`、`name`、`value` 這些屬性的值。
  - 結果：`V-1`～`V-5` 命中 0；英文 open／high／low／close／volume／date（整字、不分大小寫）命中 0。每個情境、每種寬度、F-2 與 base 都是 0。
  - 限制：掃描不含 class、style 等其他屬性，也不含 `<script>` 內的 Next flight data。

## 重點事實：F-2 與 base 的差異
1. 與 base 相同的情境：
   - s1a、s1b：usable，F-2 與 base 所有記錄項目逐項相同（`diffKeys` 為空）。
   - s6a、s6b：null，兩邊相同。
   - s7b：close=0。兩邊本來就判 unusable，且相同。
   - s7c：兩邊相同。
2. 與 base 不同的情境：
   - s2、s3a、s3b（V-3／V-4 觸發）：
     - base 把它們當 usable。技術區展開，一句結論為「近 80 根日線，收盤 102.00。」，關鍵價位有數字，進場觀察三條為「成立／成立／成立」，第 4 條「通過」，決策卡主列是「價格單位：新台幣」「續抱參考」。
     - F-2 判 unusable，欄位如上表。決策卡第二行是「本次不提供操作評估：目前沒有可用的日線資料」。
   - s4（V-5 觸發）：
     - base 頁面整個崩潰。
     - 原始輸出：`[pageerror] Assertion failed: data must be asc ordered by time, index=41, time=1791676800, prev time=1791676800`。
     - base 頁面全文是「This page couldn’t load / Reload to try again, or go back. / Reload / Back」，沒有任何區塊（技術分析、決策卡、建議卡等）。
     - F-2 同樣資料正常載入，判 unusable，console error 為 0。
   - s5（empty）：
     - base：技術區不收起，一句結論為「近 0 根日線，收盤 —。」，statement 0。
     - F-2：收起，statement 1。
     - 其餘（決策卡無 L1／L2、關鍵價位 NO_DATA、進場觀察三條無法判定、第 4 條通過、summary 命中 1 條）兩邊相同。
   - s7a（資料不足卡加 V-3）：
     - base：技術區展開，關鍵價位有數字，進場觀察是「成立／成立／未成立」，第 4 條「通過」，summary「命中 2 條」，無 L1。
     - F-2：收起，無數字，三條「無法判定」，第 4 條「無法評估」，summary 為「命中數不顯示：目前沒有可用的日線資料」，有 L1、無 L2。

## 驗證
- 啟動：
  - F-2 dev server：`next dev --webpack --port 3193`，在 F-2 worktree 的 `apps/stock-desk/frontend` 內執行，PID 26107。
  - base dev server：port 3194，PID 26109。
  - 結束時我只對這兩個 PID 下 `kill`，並確認 `/proc` 已不存在、port 連線被拒，沒有用 pkill。
- base 工作區：
  - 用 `git worktree add --detach` 建在 scratchpad，commit 為 `92891cb82bf61960ef50a52b8ff1eef7b7c1e995`（origin/product/stock-desk）。F-2 分支的 merge-base 也是這個 commit。
  - `package-lock.json` 與 F-2 的 md5 相同，所以我用 `cp -a` 複製 F-2 的 `node_modules`，沒有跑 install。
  - 事後已用 `git worktree remove --force` 移除，倉庫 worktree 清單中已無 base-wt。
- 儀器：
  - playwright 為 `/opt/node-tools/node_modules/playwright/index.js`，chromium 為 `/opt/pw-browsers/chromium-1243/chrome-linux64/chrome`，前綴都是 `/opt/`。
  - runner 開頭有 `assertTrusted`，provenance 已寫入 raw-output（`trustedPrefix` 是 `/opt/`）。
  - node 用 `/opt/node22/bin/node`。
- 路由：`page.route` 攔 `localhost:8000/**`，只回 fixture。沒有 fixture 的路徑回 404，但個股頁沒有請求到這類路徑（network 全為 200，null 情境的 bars 除外）。
- 腳本版本：
  - `f2-runner-v1-as-run.js` 是第一次跑 48 次時的原文。
  - `f2-runner.js` 是之後的版本，兩處改動：加了 `ONLY` 與 `H2_TIMEOUT` 環境變數，並把等「建議卡」標題的 wait 包 try/catch（頁面崩潰時仍能記錄）。
  - base 的 V-5 兩次載入原本因 `waitFor` 逾時 90 秒而 `data=null`（`error` 欄有逾時訊息）。我用新版對該情境單獨重跑（label `basecrash`），補出崩潰頁的事實。新版也加了 `bodyInnerText`。
  - `f2-facts.js` 合併時，以 basecrash 結果取代 base 的 null 結果。
- 沒有讀 `.env*`，沒有碰 `apps/stock-desk/backend/data/`，沒有對 `apps/` 遞迴搜尋。只讀了前端具體檔：`page.tsx`、`DecisionCard.tsx`、`KeyLevelsPanel.tsx`、`EntryObservationPanel.tsx`、`LimitsCheckList.tsx`、`dailyBarsUsability.ts`、`entryObservation.ts`、`decisionCardWording.ts`、`queries.ts`、`keyLevelsAnchor.ts`、`sectionTitles.ts` 的相關行。
- 截圖：我只逐張看了一張（s5 F-2 375 全頁，畫面與上述文字一致）。其餘只確認檔案有產生。

輸出檔（目錄 `$S` = `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-f2`）：
- 事實摘要（每情境、每寬度，F-2 與 base 並列加 DIFF keys）：`$S/facts.txt`
- 結構化事實：`$S/f2-facts.json`
- 原始輸出：
  - F-2：`$S/f2-raw-output-f2.json`
  - base：`$S/f2-raw-output-base.json`
  - base V-5 崩潰補跑：`$S/f2-raw-output-basecrash.json`
- 腳本：
  - 生成 fixture：`$S/f2-genfix.js`
  - runner（目前版）：`$S/f2-runner.js`
  - runner（第一次跑的原文）：`$S/f2-runner-v1-as-run.js`
  - 整理事實：`$S/f2-facts.js`
- fixture：`$S/f2-fixtures.json`
- stdout／stderr：`$S/stdout-f2.txt`、`$S/stdout-base.txt`、`$S/stderr-f2.txt`、`$S/stderr-base.txt`
- dev server log：`$S/next-dev-f2.log`、`$S/next-dev-base.log`
- PID 檔：`$S/devserver-f2.pid`、`$S/devserver-base.pid`
- 截圖（共 48 張，檔名 `<情境>-<寬度>-full.png` 與 `<情境>-<寬度>-advice-open.png`；base 的 V-5 因頁面崩潰沒有 advice-open 圖）：
  - F-2：`$S/shots/f2/`
  - base：`$S/shots/base/`
  - base V-5 崩潰頁（2 張全頁圖）：`$S/shots/basecrash/`

## 下一步
1. 交 qa-e2e 判讀：請先依 e2e-fallback 做儀器來源查核。provenance 前綴 `/opt/` 與兩個路徑都在其內，並在驗收摘要註明「以 e2e-fallback 代跑，代跑者：qa-automation」。
2. 需要 qa-e2e 或 coordinator 知悉、由判讀端定性的觀察：
   - base 遇到同日重複 bar 時整頁崩潰，F-2 不崩潰。
   - V-3／V-4 觸發的批次，base 判 usable、F-2 判 unusable，使用者看到的畫面差異如表所列。
   - empty 時 F-2 收起技術分析區，這正是任務單合併條件第 5 點要風控知悉的兩件事之一。
3. 截圖不要搬離 scratchpad，驗收結束後可刪。
4. 本次沒有跑任務單未要求的情境，例如非持有、候選卡、首頁。需要的話請另開單。
