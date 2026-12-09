# RC-1390 實機證據（e2e-fallback）

- 審查者：qa-automation
- 日期：2026-12-09
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 1. 路徑與指令
12 次頁面載入（3 情境 × 2 頁 × 2 視口）全部跑完，無例外。以下全是事實，不下 PASS／NEEDS_CHANGES。

- 輸出目錄 `$S/e2e-rc1390/`，其中 `$S` = `/tmp/claude-0/-home-user-AICompany/3f76d891-50d3-55e1-b39d-925b8a90241a/scratchpad`。
- 檔案（均為絕對路徑）：
  - genfix：`$S/e2e-rc1390/rc1390-genfix.js`
  - runner：`$S/e2e-rc1390/rc1390-runner.js`
  - fixture：`$S/e2e-rc1390/rc1390-fixtures.json`
  - 原始輸出：`$S/e2e-rc1390/rc1390-raw-output.json`
  - 摘要事實：`$S/e2e-rc1390/facts.txt`
  - dev log：`$S/e2e-rc1390/next-dev.log`
- genfix 取前例 `$S/e2e-notheld/notheld-fixtures.json` 的 `h1_held_normal`（symbol 9705，持有、一般建議卡）。genfix 覆寫 `advice.advice.limits_check`，另加首頁用的 `portfolio_limits`。
- 指令：
  - `node rc1390-genfix.js <notheld-fixtures.json> <rc1390-fixtures.json>`
  - 在 worktree 的 `apps/stock-desk/frontend` 內執行 `./node_modules/.bin/next dev --webpack --port 3191`。
  - `PW_MODULE=/opt/node-tools/node_modules/playwright/index.js PW_CHROME=/opt/pw-browsers/chromium-1243/chrome-linux64/chrome OUT_DIR=… BASE_URL=http://localhost:3191 /opt/node22/bin/node rc1390-runner.js`
- 儀器只用 `/opt/` 前綴，runner 內有 `assertTrusted`，provenance 已寫入 raw-output。
- 讀過的檔：`RiskGauge.tsx`、首頁 `page.tsx`，另讀了 `cap1SunsetWording.ts`、`position/[symbol]/LimitsCheckList.tsx`，以及 `lib/types.ts`、`lib/api.ts`、`lib/queries.ts` 的少數行（為了確認 API 路徑與欄位名）。
- RiskGauge 讀 `GET /api/portfolio/limits`（`api.ts:252`）。回應欄位：`limits[]`（`limit_id`）、`notes`、`sources`、`cap1_migration_notice`、`settings_fallback_notice`、`as_of`。
- 個股頁的 `LimitCheck` 用 `id`，不是 `limit_id`。

## 2. Fixture 表
所有情境的第 1～4 條都是 `passed`，observed 0.05／threshold 0.2。detail 為 `synthetic cap N <status> detail`。

| 情境 | 第 5 條 status | observed／threshold | 第 5 條 detail |
|---|---|---|---|
| cap5_passed | passed | 0.05／0.2 | `synthetic cap 5 passed detail` |
| cap5_violated | violated | 0.35／0.3 | `synthetic cap 5 violated detail` |
| cap5_not_evaluable | not_evaluable | null／null | `synthetic cap 5 not_evaluable detail` |

- 路由：`localhost:8000/**` 全由 `page.route` 回應。有 fixture 的路徑：`/health`、`/api/portfolio/limits`、bars、signals、advice、leverage、positions、directory/resolve。
- 其餘路徑回 404：首頁的 `/api/alerts`、`/api/alerts/events`、`/api/settings`、`/api/sectors/momentum`、`/api/portfolio/summary`。

## 3. 截圖（共 18 張，目錄 `$S/e2e-rc1390/shots/`）
檔名規則如下，情境 = `cap5_passed`、`cap5_violated`、`cap5_not_evaluable`，寬度 = 375、1280。
- 個股頁建議卡展開：`$S/e2e-rc1390/shots/stock-<寬度>-<情境>-advice-open.png`
- 首頁量表主列：`$S/e2e-rc1390/shots/home-<寬度>-<情境>-gauge-main.png`
- 首頁量表「詳細」展開：`$S/e2e-rc1390/shots/home-<寬度>-<情境>-gauge-details-open.png`

我沒有逐張看圖，只確認 18 個檔案都產生、沒有截圖錯誤。

## 4. 逐字文字
375 與 1280 的文字完全一致，只有版面不同。

### 個股頁 `LimitsCheckList`（建議卡外層 `<details>` 原本收合，summary「▸建議卡命中 1 條」，我把它設為展開）
第 5 條那一列的 `innerText`：

| 情境 | 第 5 條那一列逐字 | 徽章 | `role=progressbar` |
|---|---|---|---|
| passed | `第 5 條・分數 Kelly 部位上限\n無法評估\n\nsynthetic cap 5 passed detail\n\n計算方式有誤，算出的數字不可靠。\n\n觀察值：5.00%　上限：20.00%` | 無法評估 | 0 |
| violated | `第 5 條・分數 Kelly 部位上限\n已違反\n\nsynthetic cap 5 violated detail\n\n計算方式有誤，算出的數字不可靠。\n\n觀察值：35.00%　上限：30.00%` | 已違反 | 0 |
| not_evaluable | `第 5 條・分數 Kelly 部位上限\n無法評估\n\nsynthetic cap 5 not_evaluable detail\n\n觀察值：—　上限：—` | 無法評估 | 0 |

- 個股頁整頁 `role="progressbar"` 數量為 0，三情境皆然。這份清單的元件原始碼沒有進度條，所以 violated 也沒有。你預期的「violated 有進度條」在個股頁不成立，在首頁成立（見下）。
- 第 1～4 條：徽章全為「通過」，進度條皆 0。
- 那句「計算方式有誤，算出的數字不可靠。」：passed 與 violated 有，not_evaluable 沒有。

### 首頁 `RiskGauge`
- 主列（`details.group` 起始為收合，summary 文字「詳細：各項判定依據、假設與資料來源」）：

| 情境 | 第 5 條主列 `innerText` | 徽章 | 該列進度條 | 主列進度條總數 |
|---|---|---|---|---|
| passed | `第 5 條・分數 Kelly 部位上限\n無法評估\n5.00%／20.00%` | 無法評估 | 0 | 4 |
| violated | `第 5 條・分數 Kelly 部位上限\n已違反\n35.00%／30.00%` | 已違反 | 1（aria-label「分數 Kelly 部位上限」，aria-valuenow=100） | 5 |
| not_evaluable | `第 5 條・分數 Kelly 部位上限\n無法評估\n—／—` | 無法評估 | 0 | 4 |

- 主列的第 1～4 條：徽章皆「通過」，各 1 個進度條（aria-valuenow=25）。
- 「詳細」展開後，第 5 條的段落如下。展開區內的列沒有徽章與進度條。
  - passed：`第 5 條・分數 Kelly 部位上限`、`synthetic cap 5 passed detail`、`計算方式有誤，算出的數字不可靠。`
  - violated：`第 5 條・分數 Kelly 部位上限`、`synthetic cap 5 violated detail`、`計算方式有誤，算出的數字不可靠。`
  - not_evaluable：`第 5 條・分數 Kelly 部位上限`、`synthetic cap 5 not_evaluable detail`，沒有那句。
- 主列不顯示 detail 與那句，兩者都只在「詳細」內。

### horizontalOverflow
12 次載入全為 false。375 寬時 `documentScrollWidth` = 375，1280 寬時 = 1280。首頁主列與詳細展開後各量一次，個股頁量一次。

## 5. Console／network
- 個股頁：
  - console 只有 2 筆：`[info] React DevTools` 與 `[log] [HMR] connected`。
  - `requestfailed` 為 `[]`。
  - network 為 6 筆 200：signals、bars、advice、positions、directory/resolve、leverage。
- 首頁：
  - `requestfailed` 為 `[]`。
  - network 先是 200 的 `/health` 與 `/api/portfolio/limits`。
  - 之後是我刻意未提供 fixture 的 5 個路徑，各被請求 2 次（共 10 筆），全是 404：`/api/alerts`、`/api/alerts/events?unacknowledged=true`、`/api/settings`、`/api/sectors/momentum?market=TW`、`/api/portfolio/summary`。
  - console 因此多 10 筆 `[error] Failed to load resource: ... 404`。
  - 這是 fixture 缺漏造成的雜訊，與第 5 條無關。

## 6. HEAD 與 PID
- worktree HEAD 前後都是 `7559b067c6aff35b92939d4de332c8b818dcd579`。
- 前後的 `git status --short` 都是空的，沒有改檔，沒有 commit 或 push。
- dev-server PID 14882（`node ./node_modules/.bin/next dev --webpack --port 3191`）。我只對該 PID 下了 `kill`，確認已停止，沒有用 pkill。
- 沒有讀 `.env*`，沒有碰 `apps/stock-desk/backend/data/`，沒有安裝東西。
- 沒有被權限擋下，只有一次 `cd` 到含方括號路徑時被拒（見下）。讀 `LimitsCheckList.tsx` 時，我先用 Bash 對路徑 `.../position/[symbol]/components` 做 `cd`，被判定不合法。該檔實際在 `position/[symbol]/LimitsCheckList.tsx`，改用 Read 讀到，沒有繞過任何限制。
