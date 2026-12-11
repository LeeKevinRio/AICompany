/**
 * 「一眼一句」新字面（dev-lead 收斂稿 §5，`work/stock-desk-一眼一句-實作規格.md`）—
 * 個股頁六區塊統一的「標題列→主視覺／主數字→一句結論→詳細」模板所需的
 * `<details>` 入口字與新一句結論。字面（含標點）待風控逐字審，落地時一字不改；
 * 任何變更視為漂移須重送風控。`componentWordingScan.test.ts` 逐字釘住。
 *
 * 個股頁常數（本檔）由 frontend-engineer A 建立；首頁（風險儀表／警示狀態列）
 * 常數由 frontend-engineer B 以 Edit 追加於本檔尾端（分工見實作規格 §6）。
 */

/** 個股頁六區塊通用的 `<details>` 入口字（未特化的備援，目前各區塊皆用專屬字面）。 */
export const DETAILS_SUMMARY_GENERIC = "詳細說明與依據";

export const DETAILS_SUMMARY_OPERATION = "詳細：反面論點、失效條件與假設";

export const DETAILS_SUMMARY_KEY_LEVELS = "查看計算依據";

export const DETAILS_SUMMARY_ENTRY = "詳細：六條逐項明細";

export const DETAILS_SUMMARY_TECHNICAL = "詳細：七張指標卡與風險量測";

/** 技術分析主視圖一句結論：「近 {n} 根日線，收盤 {x}。」 */
export function buildTechOneLiner(n: number, x: string): string {
  return `近 ${n} 根日線，收盤 ${x}。`;
}

/** 關鍵價位參考主視圖一句結論：「收盤 {x}，位於近 {n} 根區間{zone}。」 */
export function buildKeyLevelsOneLiner(
  x: string,
  n: number,
  zone: string,
): string {
  return `收盤 ${x}，位於近 ${n} 根區間${zone}。`;
}

/** 建議卡 summary 列「命中 {n} 條」（既有 Section 標題字面拆用）。 */
export function buildAdviceHitCount(n: number): string {
  return `命中 ${n} 條`;
}

/**
 * wave3（`work/stock-desk-一眼一句簡化-派工單.md` §4.3 第 5 點）：取代逐字的
 * 「資料來源：…」主視圖前綴（原為「資料時間：…｜來源：…」，L-10 已拿掉時間）（該前綴已於上一批移進「詳細」）——同一
 * 年份只印月-日，跨年份才印完整西元年，兩者共用同一句式「資料截至 {日期}」。
 * `lastBarDate` 為 `null`（尚無日線）時不渲染任何徽章。
 */
export function buildDataAsOfBadge(lastBarDate: string | null): string | null {
  // An empty string carries no date either; render nothing rather than a bare prefix.
  if (lastBarDate === null || lastBarDate === "") return null;
  const year = lastBarDate.slice(0, 4);
  const currentYear = String(new Date().getFullYear());
  const monthDay = lastBarDate.slice(5);
  return year === currentYear ? `資料截至 ${monthDay}` : `資料截至 ${lastBarDate}`;
}

/* ============================================================================
 * 首頁常數（frontend-engineer B，實作規格 §3、§6）：風險儀表「詳細」入口字、
 * 警示狀態列三態。字面同樣待風控逐字審，落地時一字不改。
 * ==========================================================================*/

/** 首頁風險儀表「詳細」summary 入口字（`RiskGauge.tsx`，視覺規範 B.3）。 */
export const DETAILS_SUMMARY_RISK_GAUGE = "詳細：各項判定依據、假設與資料來源";

/** 警示狀態列狀態 A（沒有任何規則，`AlertStatusStrip.tsx`，視覺規範 B.4）。 */
export const ALERTS_NO_RULES = "尚未設定警示規則";
export const ALERTS_NO_RULES_LINK = "去設定";

/**
 * 警示狀態列狀態 B（有規則、沒觸發）——`n` 為規則**總數**（不分 enabled/
 * disabled）。字面用「已設定」而非「啟用中」，指的正是「有沒有設定過規則」
 * 這件事實；若改用 enabled 數，規則全部停用時會印出「0 條規則已設定」，
 * 讀者會誤以為根本沒設定過規則（qa 2026-09-19 追加 low 修正）。
 */
export function buildAlertsRulesNoEvents(n: number): string {
  // RC-760 to RC-772: verbatim wording approved by risk-compliance. The second
  // clause blocks the "nothing listed means checked and fine" inference. The
  // single ASCII space between `{n}` and 條 is intentional; all other
  // punctuation is full-width. The old right-side "queried at" timestamp was
  // removed on purpose (RC-760), so do not reintroduce it.
  return `${n} 條規則已設定。這裡沒有列出待處理警示，不代表警示檢查已完成。`;
}

/** 警示狀態列狀態 C（有待處理事件）標題句。 */
export function buildAlertsPendingCount(n: number): string {
  return `${n} 條待處理警示`;
}

/** 既有字面沿用（原 `PendingAlertsPanel.tsx` 的管理連結文字）。 */
export const ALERTS_MANAGE_LINK = "管理警示規則";

/**
 * 警示狀態列狀態 D（排程總開關關閉，`AppSettings.alerts.enabled === false`）
 * ——風控 2026-09-19 required：總開關關閉時排程整個 tick 跳過，此時狀態 B
 * 狀態 B（N 條規則已設定）會被誤讀成「剛查過、沒事」，須另立
 * 一態。字面為 creative-lead 文案稿 B4 狀態三候選 1，僅陳述排程未啟用這件
 * 事實，不下任何安心／無事的判斷語，已核可。
 */
export const ALERTS_SCHEDULER_DISABLED = "排程目前未啟用，警示評估暫不會更新";

/** 警示狀態列查詢失敗前綴（`AlertStatusStrip.tsx`）。 */
export const ALERTS_LOAD_ERROR_PREFIX = "無法載入警示狀態：";

/**
 * 第二波（派工單 §4.3，風控逐字審核可）：standing badge beside the FX contribution
 * card title. Shown when any ok (valued) position's `fx` or `fx_open` is
 * backup-sourced (rule in `hasBackupFx`, `app/lib/fxBackupBadge.ts`); no
 * threshold, never hover-only. Styling reuses the backup colors of
 * `DataStatusBadge` / `FxStatusBadge` (`bg-amber-900/40 text-amber-300`);
 * consumed by `SummaryCards.tsx`.
 */
export const FX_BACKUP_BADGE = "備援匯率";

/**
 * Home page totals banner (`SummaryCards.tsx` `StatusBanner`, `role="status"`,
 * amber styling), shown when `totals.status === "partial"`.
 *
 * "無法估值" is this product's umbrella term for "a position has no valuation
 * that can be counted in the totals". It does not name a cause: the cause may
 * be a price or FX outage, or a currency that does not match the market (the
 * per-row cause is in the positions table). Counts positions, not symbols.
 *
 * 風控核可文案,修改須重新送審(2026-10-08)
 * `work/reviews/2026-10-08-X-3c-第三段-首頁橫幅與關鍵價位錨點-風控裁定.md`
 * `work/dispatch/2026-10-07-任務單-X-3-持倉幣別與市場不符的legacy列.md` (section "XC-N2 字面核可")
 */
export const SUMMARY_BANNER_PARTIAL = "部分部位無法估值，總計僅含可估值部位。";
/**
 * Home page totals banner, shown when `totals.status === "no_data"`. Same
 * banner, umbrella term and counting unit as {@link SUMMARY_BANNER_PARTIAL}:
 * no cause is named, and it counts positions, not symbols.
 *
 * 風控核可文案,修改須重新送審(2026-10-08)
 * `work/reviews/2026-10-08-X-3c-第三段-首頁橫幅與關鍵價位錨點-風控裁定.md`
 * `work/dispatch/2026-10-07-任務單-X-3-持倉幣別與市場不符的legacy列.md` (section "XC-N2 字面核可")
 */
export const SUMMARY_BANNER_NO_DATA = "所有部位皆無法估值，總計無法計算。";

/**
 * ADR-delta F-1 W-7 (risk-final, RC-924): advice card summary, replaces
 * `buildAdviceHitCount(n)` when the shared daily-bar verdict is "unusable".
 * Verbatim; pinned by `componentWordingScan.test.ts`.
 */
export const ADVICE_HIT_COUNT_UNUSABLE_BARS = "命中數不顯示：目前沒有可用的日線資料";

/**
 * ADR-0045 F-3 W-7 (gap, RC-1490): advice card summary, replaces `buildAdviceHitCount(n)` when the shared
 * daily-bar verdict is "gap". Verbatim; pinned by `gapWordingConstants.test.ts`.
 */
export const ADVICE_HIT_COUNT_GAP = "命中數不顯示：日線疑似跳空";

/**
 * ADR-0045 F-3 W-1 (RC-1490, RC-1492): shown once in the technical section's main view when the verdict is
 * "gap". `date` and `change` are the latest suspect of the ONE suspect list (`summarizeSuspectedGaps`), the
 * same pair W-2 and RC-763 line 1 print (X-14); `change` is `fmtPct`'s output. It deliberately carries no
 * false-negative sentence (that one appears once on the page, under W-2).
 */
export function buildTechnicalSectionGapStatement(date: string, change: string): string {
  return `本區的指標不顯示：日線疑似跳空，最近一處是 ${date}，該日收盤價與前一根日線的收盤價相比變動 ${change}。`;
}
