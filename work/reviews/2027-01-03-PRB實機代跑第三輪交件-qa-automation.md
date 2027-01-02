# PR-B 實機代跑第三輪交件（2027-01-03 D13；dev 模式、390px、字級顏色；只取證、不判定）

- 審查者／交件者：qa-automation
- 日期：2027-01-03
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

**PR-B 第三輪補驗（`90099a6f`；只取證、不判定）**
- `next dev`（加後端 `--reload`）下，每次開頁與重新整理都只送 1 次 `GET /today`。首次開頁的逐筆標示與 R1 句等 networkidle 再加 3.5 秒後仍在（一般 6 列；全部出清 4 列，含 3 筆出清賣出）。
- 重新整理後兩者都是 0 列並改顯示 R3，和 production 相同。
- 390px 整頁無水平溢出。新區塊沒有互動元素。字級顏色量測值見第 3 項。

證據目錄（3.2M，未 commit）：`/home/user/AICompany/work/reviews/2027-01-03-PRB實機證據-第三輪/`，索引是 `00-證據索引.md`，未改寫 stdout 是 `stdout-第三輪-原文.txt`。

## 1. dev 模式開頁（375 與 1280 相同）
| 情境 | 動作 | `/today` 次數 | 請求時點 | 列數／result_text（idle → +3.5s） |
|---|---|---|---|---|
| 一般清單 | 首次開頁 | 1 | 約 0.84s（第一次冷編譯 6.3s） | 6/6 → 6/6 |
| 一般清單 | 重新整理 | 1 | 約 0.73s | 0/0 → 0/0 |
| 全部出清 | 首次開頁 | 1 | 約 0.84s | 4/4 → 4/4（出清賣出 3 筆） |
| 全部出清 | 重新整理 | 1 | 約 0.8s | 0/0 → 0/0 |

- console 只有兩種訊息：React DevTools 的 `console.info` 與 `[HMR] connected`。沒有 warning、error、pageerror、requestfailed 或 4xx/5xx。
- 後端 log 沒有 traceback，量測期間沒有發生 reload。

## 2. 390px 與 Tab 走查（dev 模式）
- **溢出**：`documentElement` 與 `body` 的 scrollWidth 都是 390。唯一的橫向捲動容器是部位快照表（640／356）。
- **焦點順序**（natural、ledger、exitpending 三個情境相同）：

| # | 角色 | 名稱 | 焦點樣式（computed outline） |
|---|---|---|---|
| 1 | link | stock-desk | `auto 1px` |
| 2–6 | link | 總覽、排程台、庫存、回測、設定 | `solid 2px` 藍色 |
| 7 | combobox | 代號或公司名稱，如 2330 / 台積電 | `auto 1px` |
| 8 | button | 查詢 | `auto 1px` |
| 9 | button | 全部出清 | `auto 1px` |
| 10 | 無 role 的 div | 部位快照表的橫向捲動容器（沒有 `tabindex`） | `auto 1px` |
| 11 | `nextjs-portal` | next dev 指示器，production 沒有 | 未量到樣式變化 |
| 12 | — | 焦點離開頁面 | — |

- 第 1–10 項都符合 `:focus-visible`，聚焦前後 outline 有變化。
- `auto` 的 computed 顏色回報 `rgb(16,16,16)`，但截圖上看到的是白色外框。我目視了第 1、7、8、9、10 項，以及第 3 項的藍框。
- 第 10 項能被 Tab 到，是 Chromium 讓捲動容器可聚焦；其他瀏覽器沒有驗。
- **新區塊**：互動元素 0 個，Tab 不會停在裡面。焦點截圖落在最靠近的第 10 項（元素頂端 y=1908，新區塊頂端 y=3225），畫面裡看不到新區塊。

## 3. 字級與顏色（375、390、1280 數值相同）
有效背景的取法：先鋪白，再由 `html` 往下疊各層非透明背景色。除徽章外都是 `rgb(10,10,10)`。沒有祖先 opacity 小於 1。

| 元素 | font-size／weight | 文字色（sRGB） | 有效背景 | 對比 |
|---|---|---|---|---|
| 結算 `line` | 12px／400 | `161`（oklch 0.708，neutral-400） | 10 | 7.66 |
| 結算 `result_text` | 14px／400 | `229`（oklch 0.922，neutral-200） | 10 | 15.72 |
| 結算 warnings（含 R1 句） | 14px／400 | `212`（oklch 0.87，neutral-300） | 10 | 13.36 |
| 新區塊標題 | 18px／600 | `245` | 10 | 18.16 |
| 新區塊 notes | 14px／400 | `229` | 10 | 15.72 |
| 新區塊列文字 | 14px／500 | `245` | 10 | 18.16 |
| 新區塊列內 note | 14px／400 | `229` | 10 | 15.72 |
| 帳冊列徽章 | 12px／400 | `212` | 38（自身背景 oklch 0.269） | 10.21 |

對照第 5 節第 2、3 點的數字（不作判定）：
- `result_text` 與新區塊內文是 14px，亮度為 neutral-200 或更亮。
- `result_text` 的字級和亮度都高於同列 `line`。
- `line` 是 12px neutral-400，warnings 是 neutral-300，徽章是 12px。這三項是否受下限約束，請 qa-e2e 判讀。

## 做不到或沒有驗證
- 不是 Windows 的 `dev-up.bat`。沒有啟動 scheduler、沒有載入 `.env`。後端掛的是薄啟動模組（固定時鐘、假日線）。
- 390px 與 Tab 走查只在 dev 模式做，沒有用 production build 重做。沒有走 Shift+Tab，也沒有用 Enter 或 Space 操作元素。
- 真實切分頁本輪沒有做。這台機器有預裝 `/usr/bin/Xvfb` 與 `xvfb-run`，若要用有頭瀏覽器補試，可以另派。
- 第二輪的原始 stdout 沒有存成檔案，沒有補存，也沒有事後重建。
- 第 8 項的結算截圖重拍過一次：第一版用元素截圖，sticky 模式列蓋住區塊中段。重拍的輸出在 `stdout-第三輪-截圖重拍-原文.txt`。

## 收尾
- worktree `git status --short` 為空，HEAD 仍是 `90099a6f`。未 commit、未 push。
- 我啟動並已結束的程序：
  - 前端：PID 8738、8753、8754、8767
  - 後端：PID 8739、8748、8761、8762
  - 結束後 3000 與 8000 埠無回應。8739、8761 在查詢時顯示 `<defunct>`（已結束、尚待系統回收）。
  - 瀏覽器由腳本自行關閉。
