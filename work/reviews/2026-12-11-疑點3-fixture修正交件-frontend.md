# 疑點 3 fixture 修正交件

- 審查者：frontend-engineer
- 日期：2026-12-11
- 轉存：coordinator，逐字轉存 subagent 最終回報

---

## 本次結論
三支測試的 fixture 已修成通過 V／G 規則，並改傳 `evaluateDailyBarsUsability(bars, "TW")`。**三支的既有斷言預期完全不變，沒有任何一條斷言需要改**，所以沒有停下的項目。另新增 US vol 0.6 的錨點性質測試（補 5.10 第 11 點 (a) 的建議）。全部只動測試檔，未動 production、package.json、tsconfig、next.config、lockfile，未執行 `vitest -u`，快照沒有變紅。

## 各部門回報
### Commits（分支 `test/f2-fixture-bars-usability`，未 push）
- `ebe65769` test: 修正 quantityAbsenceCause 日線 fixture 使其通過 V／G 規則
- `ff46a11c` test: 修正 ruleInvalidationDisclosure 日線 fixture 使其通過 V／G 規則
- `a067b587` test: 修正 limitNotices 日線 fixture 使其通過 V／G 規則
- `c1538b0e` test: 新增 US 市場高波動（0.6）的關鍵價位錨點性質測試

### 三支測試修改前後
三支的 `makeBars(80)` 改法相同，都在 `apps/stock-desk/frontend/app/lib/__tests__/` 底下：
- fixture：`high` 由 `"105"` 改成 `"110"`，其他欄位不動。收盤是 100 到 106，原本 106 > high 105 違反 V-3（i%7==6 的棒）。改後 open、close 都在 [95, 110] 內，V-1 到 V-5 全過。
- G：單日最大變動約 6%（100 到 106），低於 11% 門檻。日期遞增，沒有 V-5 問題。所以判定是 `usable`。
- 傳入判定：原本寫死 `barsUsability: null`，現在先取 `const bars = makeBars(80)`，再傳 `barsUsability: evaluateDailyBarsUsability(bars, "TW")`。
- `quantityAbsenceCause.test.ts` 另有一處 `bars: null` 加 `barsUsability: null`，是「沒有日線」的合法組合，沒改。
- 預期是否改變：**完全不變**。三支共 81 個測試全綠，原斷言一字未動。
- 揭露類文案：我沒有動任何文案字面或斷言預期，所以依你的約束不必送風控。

### 變異驗證（把 high 改回 105，暫改後還原，`git status` 確認乾淨）
- `quantityAbsenceCause`：5 條變紅，都是「股數參考」格預期。包括 2330 shape Q-b、blocked add 但 action 非 hold 的 C-0、candidate 的 C-0、defensive downgrade 的 Q-a、plain hold 的 Q-a。原因是判定變 `unusable`，決策卡走替代呈現。
- `ruleInvalidationDisclosure`：6 條變紅。包括同頁兩處各一次、deep_drawdown_stop 只出深度版一次、drawdown_protection 揭露句恰一次且緊接失效條件行、同字級同色、不在 `<details>` 內、id 不同的失效條件不出揭露句。
- `limitNotices`：1 條變紅，是「held 加碼被擋」的順序測試（2-M → 被擋句 → 2-R → 2-O 且在數字格之後、失效條件行之前）。
- 新增的 US 測試：把 `"US"` 改成 `"TW"`，`expected 'gap' to be 'usable'` 變紅。

### 新增 US 錨點性質測試（`app/lib/__tests__/keyLevels.test.ts`）
`market` 為 `"US"`、vol 0.6，同樣 400 組種子與同一組不等式。另加 `status === "usable"` 斷言，確認 G 規則不適用。原 TW vol 0.2 那組沒改。

### 盤點清單（只列不改）
我檢查了全部有 `barsUsability: null`、手寫判定物件（`{ status: ... }`），或把 verdict 當參數傳入、且日線非 null 的測試。結論：**除上面三支外，沒有發現「日線違反 V 或 G，卻被手寫判定或 null 蓋掉」的 fixture。**

逐項核對：
- `position/[symbol]/__tests__/unusableBarsFixtures.ts` 的 `goodBars()`：close 900 到 916、range [890, 930]，通過 V 和 G，單日變動最多約 1.8%。以下測試用它搭配 `{status:"usable"}`，沒問題：
  - `adviceXrefInsufficientW21.test.ts:185`
  - `adviceUnusableBarsF1.test.ts:166`
  - `twoOCap4Unusable.test.ts:64`
  - `decisionCardSnapshot.test.ts:48`
  - `notHeldHideLevels.test.ts:110`
  - `lib/__tests__/limitNoticesInsufficientCard.test.ts:190`（用同形的本地 `goodBars`）
- `badBars()`（close "0"，V-2）搭配 `{status:"unusable"}`：一致，沒問題。
- `gapPageMatrix.test.ts:498,512`：`BARS_K1` 是 gap fixture，搭配 `{status:"unusable"}`，是刻意比較，沒問題。
- `decisionCardUnusableBars.test.ts:268`：`badBars()` 搭配 `{status:"usable"}`，是刻意的矛盾組合，用來證明決策卡只信傳入的判定，沒問題。
- `twoOCap4Unusable.test.ts:64`：`verdict === "null"` 時日線是 `goodBars()`、判定是 `null`。日線本身合法，只是「有日線卻沒有判定」，與頁面不會出現的組合同型。我認為這是該測試刻意覆蓋 null 分支，建議不動，除非 tech-architect 另有裁定。
- `entryObservation.test.ts`、`entryObservationPending.test.ts` 的 `USABLE`：不吃日線（直接給 levels），沒問題。
- `dailyBarsVerdict.test.ts:236`：用 golden fixture `mk`，且測的就是手寫判定的行為，沒問題。
- `verdictEmptyStructure.test.ts`：日線是空陣列，且用 mock 強制判定，沒問題。

**一處可疑，建議處置如下：**
- `app/lib/__tests__/keyLevelsNonPositivePanel.test.ts:16`：`bars(80)` 同樣是 `high: "105"` 搭配 close 最高 106，基準日線違反 V-3。它傳的判定是 `evaluateDailyBarsUsability`，所以不是 null 或手寫。
- 該測試各案例本來就會把某根改成 0 或負值，結果都是 `unusable`，所以斷言目前成立。但基準 fixture 在變異前就已 `unusable`，這支測試就分不出是 V-2 擋下，還是基準的 V-3 擋下。
- 建議處置：同樣把 `high` 改 110。這屬於「預期完全不變」的 fixture 修正，但它不在你指定的三支內，所以我沒改，請你決定是否納入。

## 驗證（在 `apps/stock-desk/frontend/`）
- `npm ci` 通過（exit 0）。
- `npm run typecheck`（`tsc --noEmit`）通過，無輸出錯誤。
- `npm test`：**141 個檔、4272 個測試全綠**，無 obsolete 或快照差異。
- `npm run build`：成功，頁面清單正常輸出。
- repo 根目錄 `python scripts/validate_agents.py`：`validate_agents: OK（15 個 agents 全數通過）`。
- 最後 `git status --short` 為空，工作樹乾淨。

## 下一步
1. 請你決定 `keyLevelsNonPositivePanel.test.ts:16` 是否納入本 PR，或另開 commit。預期不變，改 `high` 即可。
2. 請 tech-architect 確認 `twoOCap4Unusable` 的「null 判定配合合法日線」要保留，還是改成其他組合。
3. 本 PR 可交 qa-reviewer。這次沒有 UI 變更，也沒有改文案，所以不需要 qa-e2e 或風控。
4. 尚未 push，等你指示。

相關路徑（皆在 `/home/user/AICompany/.claude/worktrees/fixture-v3/apps/stock-desk/frontend/app/lib/__tests__/`）：
- `quantityAbsenceCause.test.ts`
- `ruleInvalidationDisclosure.test.ts`
- `limitNotices.test.ts`
- `keyLevels.test.ts`
- `keyLevelsNonPositivePanel.test.ts`（未改，盤點項）
