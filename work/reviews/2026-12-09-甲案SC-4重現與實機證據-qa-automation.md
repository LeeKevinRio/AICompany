# 甲案 SC-4 獨立重現與實機證據（e2e-fallback）

- 審查者：qa-automation
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
我兩項都做完了，只交事實，不下 PASS／NEEDS_CHANGES。

**一、SC-4 雜湊獨立重現**
- 在 `e46f8a5b` 上產生的 45 個雜湊值，和 PR 快照逐格比對，**45 格全數相符**。不符 0 格，無法重現 0 格。
- 舊碼沒有的符號只有 `isNoPriceResponse`。我在獨立測試檔內寫了一份函式本體相同的 `status === "insufficient_data" || advice === null`，其餘符號舊碼都有。
- `adviceInsufficient` 傳給 `KeyLevelsPanel` 和 `buildKeyLevelsFooterItems`，舊碼把它們當多餘參數忽略。

**二、甲案實機證據**
- 6 情境 × 375／1280，共 12 次，`error` 全為 null，stderr 為空，exit 0。
- 受測 worktree 的 HEAD 前後都是 `a036470abbae1bd4260a9ca19b2db1b638afd749`，`git status --short` 前後都是 0 行。
- 我沒改任何產品碼或既有測試檔，沒 commit，沒 push。沒讀 `.env*`，沒碰 `backend/data/`，沒對 `apps/` 遞迴搜尋，只執行了 `npm ci`（在 sc4-base 內）。
- 我沒用 Read 看任何截圖，截圖交 qa-e2e 看圖。

## 各部門回報

### 一、SC-4 比對表
`$S` = `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad`

**做法**
- 用 `git worktree add --detach $S/sc4-base e46f8a5b` 建 worktree，並在其 `apps/stock-desk/frontend` 跑 `npm ci`。
- 獨立測試檔放在 sc4-base 的 `__tests__/sc4Repro.test.ts`，沒動任何產品碼。
- 跑法：`cd .../sc4-base/apps/stock-desk/frontend && SC4_OUT=$S/sc4-base-hashes.json npx vitest run sc4Repro`，13 個測試通過。
- 用 `$S/sc4-cmp.js` 把輸出和 PR 的 `.snap` 逐格比。
- 測試檔副本：`$S/sc4-repro.test.ts.copy`。
- 舊碼雜湊：`$S/sc4-base-hashes.json`。
- worktree 已用 `git worktree remove $S/sc4-base --force` 移除，`git worktree list` 已無 sc4。

**相符（45 格）**
- 雜湊前 12 碼，只列有代表性的。
  - 面板 `cost`：2c385ca031a4
  - 面板 `close-unknown`：92865163951f
  - 面板 `holding-unknown`：258e96dedcf7
  - 頁尾：全部 116da0f0716e
- 12 組 anchor × 情境各比 `panel`／`card`／`footer`，共 36 格，全部相符。

| anchor | 情境 | card 雜湊 |
|---|---|---|
| cost | no_action | 61ec7ba5b12d |
| cost | no_price | 1dbfecd1e9ed |
| cost | ordinary held card | 88ea603bdd4b |
| cost | ordinary candidate card | 0184ebf11f9f |
| close-unknown | no_action | 1c30b7d27367 |
| close-unknown | no_price | 1dbfecd1e9ed |
| close-unknown | ordinary held card | 7be978a9fb5e |
| close-unknown | ordinary candidate card | 0184ebf11f9f |
| holding-unknown | no_action | 1c30b7d27367 |
| holding-unknown | no_price | 1dbfecd1e9ed |
| holding-unknown | ordinary held card | 7be978a9fb5e |
| holding-unknown | ordinary candidate card | 0184ebf11f9f |

- 其餘 9 格：
  - `held=null + cost` 候選卡 card：0184ebf11f9f，相符。
  - `held=null + cost` `no_action(false)` card：61ec7ba5b12d，相符。
  - 「`close-not-held` + `heldAdd` card」：7be978a9fb5e，相符。
  - 「flag false」`cost`、`close-unknown`、`holding-unknown` 各 panel 與 footer，共 6 格，全部相符。
- 舊碼上「`panelHtml("cost", true)` 與 `panelHtml("cost", false)` 雜湊相等」也成立。

**不符：無。無法重現：無。**

**覆蓋上的事實**
- 舊碼的 footer 不讀 anchor 與 flag，所以 footer 的 12 格加 flag-false 的 3 格都是同一個值 116da0f0716e。
- 面板雜湊在同一 anchor 內不隨情境變動。
- card 雜湊會隨情境變動。
- 以上是舊碼行為，不是比對缺口。

### 二、甲案實機證據

**路徑**
- 輸出目錄：`$S/e2e-notheld/`
- 儀器：`$S/e2e-notheld/e2e-runner.js`（由 rc1078 runner 改寫 `runCase`）
- fixture 產生器：`$S/e2e-notheld/notheld-genfix.js`
- fixture：`$S/e2e-notheld/notheld-fixtures.json`
- 原始輸出：`$S/e2e-notheld/notheld-raw-output.json`（`notheld-stdout.txt` 同內容）
- stderr：`$S/e2e-notheld/notheld-stderr.txt`（0 byte）
- dev log：`$S/e2e-notheld/next-dev.log`
- 事實整理：`$S/e2e-notheld/facts.txt`

**儀器來源**
- `playwrightModule`：`/opt/node-tools/node_modules/playwright/index.js`
- `chromiumExecutable`：`/opt/pw-browsers/chromium-1243/chrome-linux64/chrome`
- `trustedPrefix`：`/opt/`
- fail-closed 斷言通過，沒有 ABORT。

**指令**
```
cd $S/e2e-notheld/.../frontend && ./node_modules/.bin/next dev --webpack --port 3190   (在受測 worktree 的 apps/stock-desk/frontend)
cd $S/e2e-notheld && GROUP=notheld PW_CHROME=/opt/pw-browsers/chromium-1243/chrome-linux64/chrome OUT_DIR=$S/e2e-notheld BASE_URL=http://localhost:3190 NODE_PATH=/opt/node22/lib/node_modules:/opt/node-tools/node_modules PW_MODULE=/opt/node-tools/node_modules/playwright/index.js node $S/e2e-notheld/e2e-runner.js > notheld-stdout.txt 2> notheld-stderr.txt
```

**dev server PID**
- 18825（node）與 18837（next-server）。
- 收尾已 `kill 18837 18825`，`ps` 確認都已不在。
- 沒有用 pkill。

**HEAD**
- 開跑前後都是 `a036470abbae1bd4260a9ca19b2db1b638afd749`。
- `git status --short` 前後都是 0 行。

**Fixture 表**
- 日線都是 80 根合成資料，最新收盤 102.00。
- `badLast` 是最新一根 `close="0"`，也就是日線不可用。
- 持倉：未持有 `positions: []`；持有 1 筆（avg_cost 100）。
- `limits_check` 全 `passed`。

| 代號 | symbol | 持倉 | advice 狀態與 action | 日線 | 備註 |
|---|---|---|---|---|---|
| n1_notheld_normal | 9701 | 無，`held=false` | `ok`，`add` | good | 對應情境 1 |
| n2_notheld_insufficient | 9702 | 無，`held=false` | `ok`，`insufficient_data`（命中 add 0.6、reduce 0.4，`has_conflict=true`） | good | 對應情境 2 |
| n3_notheld_noprice | 9703 | 無，`held=false` | `status: insufficient_data`，`advice: null` | good | 對應情境 3 |
| n4_notheld_insufficient_levelsnull | 9704 | 無，`held=false` | 同 n2，`insufficient_data` 卡 | badLast | 對應情境 4：`levels === null` 以日線不可用達成 |
| h1_held_normal | 9705 | 有，`held=true` | `ok`，`hold` | good | 對應情境 5 一般卡 |
| h2_held_insufficient | 9706 | 有，`held=true` | `ok`，`insufficient_data` | good | 對應情境 5 資料不足卡 |

**截圖**
- 路徑：`$S/e2e-notheld/shots/notheld-{375|1280}-{代號}-{類型}.png`，共 72 張。
- 6 情境 × 2 寬度 × 6 種：
  - `main-decision`：決策摘要卡主視圖。
  - `main-keylevels`：關鍵價位面板主視圖。
  - `fullpage-collapsed`：全頁，全部收合。
  - `advice-open`：建議卡外層 `<details>` 展開。
  - `keylevels-detail-open`：面板「查看計算依據」展開。
  - `fullpage-all-open`：全頁，另加頁尾「本頁揭露與計算依據」展開。
- 例：`$S/e2e-notheld/shots/notheld-1280-n2_notheld_insufficient-main-keylevels.png`。
- 要看 n3 時注意：沒有建議卡外層 `<details>`，`advice-open` 截的是該區塊原樣。

**逐字文字（375 與 1280 在決策摘要格、面板主視圖、面板展開、頁尾上完全相同）**

情境 1 `n1`
- 決策摘要三格：`最新收盤 102.00`；`停損參考 93.84 距最新收盤 -8.0%`；`股數參考 未提供股數`。
- 未持有句：「未持有此標的，以最新收盤 102.00 試算；此數字不是任何進場暗示。」
- 面板主視圖停損位置：標題「停損參考」，停損大字 `93.84`。
- 階梯各列標籤（主視圖，由上而下）：
  - `MA20`／拉回觀察參考／`MA20 ±3%`
  - `MA60`／拉回觀察參考／`MA20 ±3%`
  - `基準價（最新收盤，試算）`／`MA20 ±3%`
  - `近 60 日低點`／拉回觀察參考
  - `−8% 固定停損`／停損參考／大字所示
  - `2×ATR(14)`／停損參考
- `+20%`、`2R`、`固定停利` 在面板主視圖、展開後、決策摘要的 `contains` 都是 false。
- 頁尾「關鍵價位參考」組沒有 2R、固定停利組句，只剩 3 條停利／距離句：
  - 「以下數字僅為固定算式的計算結果，不代表價格未來會到達此水位。」
  - 「停利參考：移動停利觀察=MA20「移動停利觀察」顯示的是 MA20 的同一數字，系統並未另行計算移動停利水位，僅以跌破 MA20 作為觀察條件。」
  - 「距最新收盤：停損距離=(停損參考-最新收盤)/最新收盤×100%最新收盤低於停損參考時，距離改為：距離=(最新收盤-停損參考)/停損參考×100%停損參考由基準價推得；此處距離之分母依上列條件為最新收盤或停損參考本身，不是持倉平均成本，距離亦非持倉損益；距離為算式結果，不代表價格會依此幅度到達任一價位。」
  - 另有「停損參考：ATR(14)可得→大字=「基準價-2×ATR(14)」與「基準價×0.92」中較緊(虧損較小)者ATR(14)不可得→大字=基準價×0.92本面板固定採 −8% 作為固定停損比例，……」。
  - 頁尾共 19 條。完整逐字見 `notheld-raw-output.json` 的 `footer.groupItems`。

情境 2 `n2`
- 決策摘要三格：`最新收盤 102.00`；`停損參考 —`（無距離行，只有空白佔位）；`股數參考 —`。
- 未持有句（新變體）：「未持有此標的；最新收盤為 102.00，此數字不是任何進場暗示。」
- 面板主視圖停損位置：標題「停損參考」，下一行「因資料不足，不提供停損參考。」`panelMainBigStopFigure` 為空陣列，沒有停損大字。
- 階梯各列標籤：`MA20`、`MA60`、`基準價（最新收盤，試算）`、`近 60 日低點`（各自的拉回觀察參考與 `MA20 ±3%` 標籤），沒有「−8% 固定停損」、「2×ATR(14)」、停損參考列。
- `+20%`、`2R`、`固定停利` 都是 false。
- 面板展開：未持有句同上，停損卡、停損說明段都沒有。
- 頁尾：19 條減去 2 條。比情境 1 少了「停損參考：ATR(14)可得→…」與「距最新收盤：…」，沒有新增的條目，共 17 條。

情境 3 `n3`
- 決策摘要三格：`最新收盤 —`；`停損參考 —`；`股數參考 —`。
- 未持有句（現行句）：「未持有此標的，以最新收盤 — 試算；此數字不是任何進場暗示。」
- 另有 advice 的 reason 段「synthetic no price reason」。
- 面板主視圖：「停損參考」下方「因資料不足，不提供停損參考。」，無停損大字，階梯與情境 2 相同。
- 面板展開：未持有句為新變體「未持有此標的；最新收盤為 102.00，此數字不是任何進場暗示。」
- 頁尾：與情境 2 相同，17 條。
- 無建議卡外層 `<details>`，`adviceOuterDetails` 為 null。

情境 4 `n4`
- 決策摘要三格：`—`、`—`、`—`。
- 未持有句（現行句）：「未持有此標的，以最新收盤 — 試算；此數字不是任何進場暗示。」
- 另有兩句：「「最新收盤」與「停損參考」兩格不顯示數字：目前沒有可用的日線資料。」與「有 1 條上限無法評估，不代表已通過；見下方建議卡。」
- 面板整塊只有一句：「目前沒有可用的日線資料，本面板無法計算任何關鍵價位。」沒有「查看計算依據」展開、沒有階梯。
- 頁尾沒有「關鍵價位參考」組。頁尾組名為：本頁資料與計算揭露、技術分析、六項觀察條件、建議卡。

情境 5 `h1`（持有一般卡）與 `h2`（持有資料不足卡）
- 兩者決策摘要停損格都是 `93.84 距最新收盤 -8.0%`。
- 兩者面板都有停損大字 `93.84`。
- 兩者階梯都有 `+20% 固定停利`、`2R（賺賠比 2:1）`、`−8% 固定停損`、`2×ATR(14)`。
- 兩者面板 `contains`：`+20%`、`2R`、`固定停利` 都是 true；「因資料不足，不提供停損參考。」都是 false。
- 兩者都沒有未持有句。
- 基準價標籤都是「基準價（最新收盤）」。
- 兩者面板展開後都有 118.32（2R）與 122.40（+20%）。
- 兩者頁尾都有 2R、固定停利組句與停利距離句。
- h1 與 h2 只在決策摘要股數格不同：h1「續抱參考不附交易股數」，h2「—」。

**console／network／requestfailed**
- 12 次 `requestfailed` 全為空。
- console 全部只有兩種：
  - `[info] %cDownload the React DevTools for a better development experience: https://react.dev/link/react-devtools font-weight:bold`
  - `[log] [HMR] connected`
- network 全為 200。
  - 未持有 5 條：signals、bars、advice、positions、directory/resolve。
  - 持有多一條 leverage，共 6 條。
  - 全是 `localhost:8000`，由 `page.route` 回合成 fixture。

**horizontalOverflow**
- 12 次的收合、面板展開、頁尾全開三個時間點，`horizontalOverflow` 全為 false。

**我加的互動**
- 我另外展開頁尾「本頁揭露與計算依據」`<details>` 以讀出關鍵價位組。這是相對你指定項目的額外展開，已記錄在 `footerOpened`。
- 12 次的建議卡外層、面板詳細、頁尾，起始都是收合（`wasOpen` false）。

## 驗證
- 一：`vitest run sc4Repro` 13 個測試通過；比對腳本輸出 `total 45 match 45`。
- 二：12 次 `error` 都是 null；`git status --short` 0 行；兩個 dev server PID 已終止。

## 下一步
- 一：交 qa-reviewer 判讀。45 格相符，可作為「雜湊在修改前產生」的獨立佐證。
- 二：圖與逐字文字交 qa-e2e 判讀；原始 JSON 在 `$S/e2e-notheld/notheld-raw-output.json`。
- 沒有缺口，也沒有發現需退回實作者的 bug。
