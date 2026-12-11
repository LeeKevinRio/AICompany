# RC-1630 實機證據（e2e-fallback）

- 審查者：qa-automation
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
RC-1634 第 7 點的 e2e-fallback 實機證據已產出。以下全是事實，我沒有下 PASS／NEEDS_CHANGES，判讀交 qa-e2e。

- 規模：10 個 fixture × 375／1280 × (被測 / 基準) = 40 次載入，全部載入成功（0 ERROR）。每次載入都先量展開前、再把所有 `<details>` 展開後量一次。
- 被測：worktree `none-source`，HEAD `49e5fad2`，開跑與收尾都是這個 HEAD，`git status --short` 0 行。
- 基準：`e0a42156`，`git worktree add --detach` 建在 scratchpad。兩邊 `package-lock.json` md5 相同（`4a1b7bf9664b583bc51ea346339ea465`），用 `cp -a` 複製 node_modules，沒有 install。
- 儀器：provenance 在兩份 raw-output，playwright 為 `/opt/node-tools/node_modules/playwright/index.js`，chromium 為 `/opt/pw-browsers/chromium-1243/chrome-linux64/chrome`，trustedPrefix 為 `/opt/`。runner 開頭有 assertTrusted。請 qa-e2e 以外部前綴 `/opt/` 自行比對。
- 未做的事：沒有改產品碼或測試，沒有 commit／push，沒有讀 `.env*`，沒有碰 `*.db`，沒有跑 `.bat`，沒有對 `apps/` 遞迴搜尋，沒有 playwright install。後端只讀了 `gate_wording.py` 一個檔。

## 各部門回報（事實表）
### fixture 與假設
全部是合成資料。路由用 `page.route` 攔 `localhost:8000`，沒有外網。

| fixture | 代號 / 市場 | reason |
|---|---|---|
| `wa_us_*` | `VOD.L` / US | `gate_wording.py` 的 W-a US 全文 |
| `wb_tw_*` | `2330K` / TW | W-b TW 全文 |
| `we_tw_*` | `^TWII` / TW | W-e 全文 |
| `fail_null` | `9705` / TW | envelope 與 DataMeta 的 reason 都是 null |
| `fail_cool` | `9705` / TW | 冷卻句，envelope 與 DataMeta 都放 |
| `fail_cool_r0` | `9705` / TW | 冷卻句只放 envelope，DataMeta.reason 為 null |
| `normal_twse` | `9705` / TW | source=`twse`、status=`fresh`，三個 envelope 都是 |

- 拒絕頁與失敗頁的三個 envelope（bars、signals、advice）都是 HTTP 200，envelope status=`insufficient_data`，`data` 為 `{status:"unavailable", source:"none", bar_count:0, 日期 null, staleness_minutes null, is_within_ttl null, trading_days_behind null}`。bars 為 `[]`，signals 與 advice 為 null。這個形狀沿用 F-2、F-3 的 fixture。
- 最大假設：真實後端拒絕時，原因句除了放 envelope 的 `reason`，是否也放 `data.reason`，我不能讀 backend，不確定。所以 W-a、W-b、W-e 各做兩版：
  - `_r0`：`data.reason` 為 null。
  - `_rS`：`data.reason` 也等於原因句。
  兩版結果的「資料來源：」與整詞 `none` 次數相同，只有原因句出現次數不同。
- 冷卻句取自被測 worktree 的前端測試 `dataSourcePrefixRc1630.test.ts`，該檔註明它是 backend `service.py` 的 `COOLDOWN_NO_CACHE_REASON` 以 minutes=30、cooldown_hours=4 格式化後的字串。我沒有對照 `service.py` 驗證。
- W-a、W-b、W-e 原因句取自 `gate_wording.py`，與前端測試的拷貝一致。
- 失敗頁的 reason 欄位形狀（例如真實失敗是否回 200、envelope status 值）是我的假設。

### 事實表
欄位說明：
- 資料來源 = 展開後「資料來源：」出現次數。
- none = 展開後可見文字（`innerText`）的整詞 `none` 次數，不分大小寫。
- 資料不足 = 展開後「資料不足」出現次數。
- 原因句 = 原因句全文出現次數（括號內為 `_r0`／`_rS`）。
- RC-1633（文字）= 清單 16 項在展開後可見文字的合計命中數，整詞、不分大小寫。
- RC-1633（屬性）= 同清單在 `aria-*`、`data-*`、`title`、`alt`、`placeholder`、`label`、`name`、`value` 屬性值的命中數，與可見文字分開。
- console error、非 200 請求、橫向溢位（展開前／後）：所有 40 次載入都是 0、0、false／false，表中不再重複。
- `<details>` 數量：拒絕頁與失敗頁 4 個，正常頁 10 個，被測與基準相同。

兩種寬度（375 與 1280）的數字逐格相同，下表不分寬度。

| 情境 | 版本 | 資料來源 | none | 資料不足 | 原因句 | RC-1633（文字） | RC-1633（屬性） |
|---|---|---|---|---|---|---|---|
| W-a US `_r0` / `_rS` | 被測 | 0 | 0 | 7 | 4 / 7 | 0 | 0 |
| W-a US `_r0` / `_rS` | 基準 | 3 | 3 | 7 | 4 / 7 | 3（全是 `none`） | 0 |
| W-b TW `_r0` / `_rS` | 被測 | 0 | 0 | 7 | 4 / 7 | 0 | 0 |
| W-b TW `_r0` / `_rS` | 基準 | 3 | 3 | 7 | 4 / 7 | 3（全是 `none`） | 0 |
| W-e `_r0` / `_rS` | 被測 | 0 | 0 | 7 | 4 / 7 | 0 | 0 |
| W-e `_r0` / `_rS` | 基準 | 3 | 3 | 7 | 4 / 7 | 3（全是 `none`） | 0 |
| 失敗 reason 為 null | 被測 | 0 | 0 | 11 | 不適用 | 0 | 0 |
| 失敗 reason 為 null | 基準 | 3 | 3 | 11 | 不適用 | 3（全是 `none`） | 0 |
| 失敗冷卻句，envelope 與 DataMeta 都放 | 被測 | 0 | 0 | 7 | 7 | 0 | 0 |
| 失敗冷卻句，envelope 與 DataMeta 都放 | 基準 | 3 | 3 | 7 | 7 | 3（全是 `none`） | 0 |
| 失敗冷卻句，只放 envelope | 被測 | 0 | 0 | 7 | 4 | 0 | 0 |
| 失敗冷卻句，只放 envelope | 基準 | 3 | 3 | 7 | 4 | 3（全是 `none`） | 0 |
| 正常頁 twse / fresh | 被測 | 3 | 0 | 1 | 不適用 | 0 | 0 |
| 正常頁 twse / fresh | 基準 | 3 | 0 | 1 | 不適用 | 0 | 0 |

- RC-1633 清單中 `none` 以外的 15 項（`fresh`、`backup`、`cached_stale`、`unavailable`、`symbol_not_admitted`、`unit_mismatch`、`unit_missing`、`cache_unit_rejected`、`equity_path_index_symbol`、`EQUITY_PATH_INDEX_SYMBOL`、`insufficient_data`、`null`、`undefined`、`NaN`、`[object Object]`）：所有 40 次載入，可見文字與屬性值都是 0 次。
- 拒絕頁與失敗頁展開前（`<details>` 收合時）也量了一次，原始數字在 raw-output 的 `beforeOpen`。
- 基準的 `資料來源：none` 3 處，位置在「詳細：七張指標卡與風險量測」、「詳細：反面論點、失效條件與假設」兩個 `<details>` 內，加上主視圖一處（以 W-e `_rS` 375 為例）。
- 「資料不足」被測與基準次數相同，沒有因拿掉前綴而少。

### 正常頁逐字比對
「資料來源：」行，被測與基準、375 與 1280 都是同樣三行，逐字相同：
- `資料來源：twse`
- `資料來源：twse`
- `資料來源：twse`

### 其他量測
- 近照的 `<p>` 來源：被測拒絕頁沒有「資料來源：」，近照改拍含「資料不足」的 `<p>`，檔名一樣是 `*-source.png`。`how` 欄位在 raw-output 的 `closeupHow` 有標註。
- 被測 W-e `_rS` 375 的近照 `<p>` 文字為「資料不足此代號以「^」開頭，…」，基準為「資料來源：none資料不足此代號以「^」開頭，…」。

## 被測與基準的可見文字 diff
- 方法：兩邊各自存展開後整頁 `innerText`，逐案比對。
- 每個拒絕頁與失敗頁都是：基準把字串「資料來源：none」整串拿掉（每頁 3 處）之後，與被測**逐字完全相同**。
- 正常頁（兩種寬度）：diff 為空，兩邊逐字相同。
- 各案 diff 的行數：拒絕頁與失敗頁各有 3 行差異（基準為「資料來源：none資料不足…」，被測為「資料不足…」），沒有其他行不同。
- `_r0` 版差異行為「資料來源：none資料不足」→「資料不足」。`_rS` 版與冷卻句版，原因句緊接在「資料不足」後，被測與基準後半一致。
- 完整逐案 diff 檔見下方輸出檔，原樣未經整理。

## 驗證
- 啟動：被測 port 3393，基準 port 3394，皆 `next dev --webpack`。
  - 實際 PID：被測 16121 與子程序 16152；基準 16124 與子程序 16146。
  - 我先前寫的 `devserver-*.pid` 檔記錄的是 Bash 工具的外層 shell（16120、16123），不是 server，因此以 `ps` 的實際 PID 結束，沒有用 pkill。
  - 對這 4 個 PID 下 kill，`ps -p` 已無程序，兩個 port 連線被拒。
- 基準 worktree 已 `git worktree remove --force`，清單中無 rc1630。
- 螢幕檢視：我只看了 2 張近照（被測與基準各一張，W-e `_rS` 375），與文字事實一致。其餘截圖只確認檔案產生，每個目錄 40 張，被測與基準各 20 張 full 加 20 張 source。
- 截圖注意：畫面左下角有 Next dev 的「N」指示圖示，是 dev server 指示器，不是產品內容；近照裡它蓋在最左邊字上。
- 照實記錄的限制：
  - 掃描對象是 `document.body.innerText`（展開後）與屬性值，沒有掃 class、style，也沒有掃 `<script>` 內的 Next flight data。
  - `<details>` 用 `details.open = true` 展開，不是滑鼠點擊。
  - `none` 的整詞定義是前後不是英數字或底線，所以 `symbol_not_admitted` 這類名稱內含的 `none` 不會被誤算。
  - 沒有測 W-e 的 US 版（`^GSPC`），只做 TW 版。
  - 沒有測 `none` 配非 unavailable（那是單元測試鎖的行為）。
  - 沒有測真實後端，所有回應都是 fixture。

## 下一步
1. 交 qa-e2e：先做儀器來源查核（provenance 前綴 `/opt/`，兩個路徑都在其內），並在驗收摘要註明「以 e2e-fallback 代跑，代跑者：qa-automation」，再對照 RC-1634 第 7 點三條判讀。
2. 需要判讀端確認的假設：
   - 真實後端拒絕時 `data.reason` 是否帶原因句（`_r0`／`_rS` 兩版結果在「資料來源：」與 `none` 上相同）。
   - 失敗情境的 envelope 形狀。這兩項如要定論，需 dev-lead 或有權限讀 backend 的人提供。
3. 截圖維持在 scratchpad，驗收結束後可刪。

## 輸出檔
目錄 `$S` = `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-rc1630`
- 事實表：`$S/facts.txt`（每案每寬度，被測與基準並列）
- 逐案可見文字 diff：`$S/text-diff-base-vs-tested.txt`
- 展開後整頁可見文字：`$S/text/tested-<案>-<寬度>.txt`、`$S/text/base-<案>-<寬度>.txt`
- 原始輸出（含 provenance、展開前後全部量測、console 與 network 原文）：
  - `$S/raw-output-tested.json`
  - `$S/raw-output-base.json`
- stdout／stderr：
  - `$S/stdout-tested.txt`、`$S/stdout-base.txt`
  - `$S/stderr-tested.txt`、`$S/stderr-base.txt`（皆空）
- 腳本：
  - fixture 產生：`$S/genfix.js`
  - runner：`$S/runner.js`
  - 整理事實：`$S/facts.py`
- fixture：`$S/fixtures.json`（正常頁衍生自 `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad/e2e-f3/f3-fixtures.json` 的 `e1_usable_tw_held`）
- dev server log：`$S/next-dev-tested.log`、`$S/next-dev-base.log`
- 截圖，檔名 `<案>-<寬度>-{full,source}.png`：
  - 被測：`$S/shots/tested/`（40 張）
  - 基準：`$S/shots/base/`（40 張）
- 案名對照：`wa_us_r0`／`wa_us_rS`、`wb_tw_r0`／`wb_tw_rS`、`we_tw_r0`／`we_tw_rS`、`fail_null`、`fail_cool`、`fail_cool_r0`、`normal_twse`。
