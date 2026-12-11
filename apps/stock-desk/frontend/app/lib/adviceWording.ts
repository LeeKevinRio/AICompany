/**
 * Single source of truth for the Traditional Chinese wording used by the
 * operation-summary panel (FR-C1/FR-C6/FR-C7) and by nothing else.
 *
 * DRAFT WORDING NOTICE: every string exported here is a *drafting-stage*
 * judgement call under risk-compliance-officer's 2026-08-02 "措辭原則清單"
 * (`work/stock-desk-phase8-風控定調.md`), not a finalized copy. §6 of that
 * document explicitly keeps this batch's summary/candidate wording open for
 * a later dedicated review ("FR-C6/C7 的定稿文案 ... 仍須另案送風控複審").
 * Do not ship without that follow-up review.
 *
 * Every entry below is justified against a specific clause of the same
 * document so a reviewer can trace wording back to its permission:
 *   - §1.2 whitelist table -> `HELD_ACTION_LABELS`
 *   - §3.1/§3.2 candidate-mode vocabulary reduction -> `CANDIDATE_*`
 *   - §2 (8 required elements) -> the `build*` helpers below
 *   - §5 (non-realtime disclosure rules) -> `NON_REALTIME_NOTICE`
 *
 * Three tests guard this file; none of them is a scan of every string literal
 * against a mirror list, and each has limits:
 *   - `adviceWordingFullScan.test.ts`: asserts the export-name set equals a
 *     classified set, scans every export (functions are called with explicit
 *     representative arguments), and scans the source text with the
 *     `FRONTEND_FORBIDDEN_TERMS` block and comments removed. It cannot see
 *     terms split across concatenations, arguments it does not list, or
 *     backend-supplied text.
 *   - `adviceWording.test.ts`: scans a hand-listed set of rendered outputs and
 *     pins literals verbatim; it does not check that the list is complete.
 *   - `componentWordingScan.test.ts`: scans hand-listed constants (the F-1 /
 *     W-20 set and `RULE_INVALIDATION_DISCLOSURES`) and pins them verbatim; it
 *     does not check completeness either.
 * `FRONTEND_FORBIDDEN_TERMS` below is the front-end banned list itself, not a
 * mirror. `sharedForbiddenTerms.test.ts` only checks that the `guarantee` and
 * `price_target` groups of `shared/forbidden-terms.json` are present in it.
 * This file is deliberately absent from the source-text scan list of
 * `componentWordingScan.test.ts`, because the comments here quote banned terms
 * as counter-examples.
 */

import type { DailyBarsUsability } from "./dailyBarsUsability";
import type { CardAction, Confidence } from "./types";

/**
 * §1.2 whitelist, one canonical label per `CardAction`, used only in
 * *held* mode (the candidate-mode vocabulary is deliberately smaller — see
 * `CANDIDATE_NOT_SUPPORTIVE_TEXT` below, §3.2). Every label is name-formed
 * (not a verb phrase directed at the user) and carries no promise.
 *
 * wave3（`work/stock-desk-一眼一句簡化-派工單.md` §4.3 第 1 點，風控逐字核可）：
 * CEO 對頎邦頁面的提問「為何評估叫做停損評估？我看不懂這一段」促成這批改寫——
 * `stop_loss` 的舊字面把「規則評估」的來源感（見 `buildAttributedHeadline`
 * 舊版）與動作本身黏在一起，讀成一個不知所云的複合詞。新字面把動作名稱單獨
 * 留白話（當時為「停損參考」），來源感改由同列的 `RULE_SOURCE_CHIP` 承擔。
 *
 * 2026-10-04 (`work/reviews/2026-10-04-決策卡-停損標籤與目前回撤列-風控審查.md`
 * item 1, S-1, approved verbatim by risk-compliance): `stop_loss` is now
 * 「停損型減碼參考」. The wave3 value「停損參考」read the same as the decision
 * card's stop-level cell title, so the action and the price level looked like
 * one thing. Must stay equal to `RANGE_ACTION_LABELS["stop_loss"]` in
 * `backend/app/advice/limits.py` (same commit, same deploy).
 */
export const HELD_ACTION_LABELS: Record<CardAction, string> = {
  add: "加碼參考",
  hold: "續抱參考",
  reduce: "減碼參考",
  take_profit: "分批獲利了結",
  stop_loss: "停損型減碼參考",
  insufficient_data: "資料不足",
};

/**
 * Pre-wave3 approved wording, kept verbatim (not a single character changed).
 * Archive only, except `insufficient_data`, which is still rendered in the
 * no_action branch of `OperationSummaryPanel.tsx`. Per the risk-compliance
 * ruling of 2026-10-04 (L-11 (d)) the other five entries are no longer rendered
 * anywhere in the UI (the "規則評估：{legacy label}" line was removed from the
 * held-branch details); they remain pinned verbatim by `adviceWording.test.ts`.
 */
export const HELD_ACTION_LABELS_LEGACY: Record<CardAction, string> = {
  add: "加碼參考",
  hold: "續抱/維持現狀",
  reduce: "減碼參考",
  take_profit: "分批獲利了結參考",
  stop_loss: "停損評估",
  insufficient_data: "資料不足，本次不提供操作評估",
};

/**
 * wave3: returns the pure label only — the old "規則評估：" concatenation
 * (`buildLegacyAttributedHeadline`, removed in L-11 (d), risk-compliance ruling
 * 2026-10-04) baked the source attribution into the same string as the action
 * word, which is exactly what read as one confusing compound term. Attribution now travels as a separate, standing
 * same-row chip (`RULE_SOURCE_CHIP`) instead.
 */
export function buildAttributedHeadline(action: CardAction): string {
  return HELD_ACTION_LABELS[action];
}

/**
 * wave3: standing same-row chip beside the held-mode headline, replacing the
 * old baked-in "規則評估：" prefix (the legacy line itself was dropped in L-11 (d),
 * risk-compliance ruling 2026-10-04, so this chip is the sole provenance cue) — text-xs neutral-400 is the floor, never
 * smaller/lighter. Not shown beside the `insufficient_data` ("資料不足")
 * headline: that branch has no matched rule to attribute anything to (see
 * `INSUFFICIENT_DATA_NO_EVALUATION` instead).
 */
export const RULE_SOURCE_CHIP = "依規則";

/**
 * wave3: standing small text beside the `insufficient_data` ("資料不足")
 * headline in the `no_action` branch — states plainly that this card has no
 * evaluation this time, without pretending a rule was consulted.
 */
export const INSUFFICIENT_DATA_NO_EVALUATION = "本次不提供操作評估";

/** FR-C7(b): candidate-mode heading, replacing the held-mode action label entirely. */
export const CANDIDATE_HEADING_LABEL = "進場評估";

/**
 * wave3: standing badge beside `CANDIDATE_HEADING_LABEL`, stating the one
 * fact every candidate card shares (this symbol is not currently held) as a
 * short badge rather than folding it into a sentence. `kind === "candidate"`
 * already implies "not held" (`buildOperationSummary`'s own branch guard), so
 * this label never needs to be computed — it is unconditional whenever a
 * candidate card renders at all.
 */
export const NOT_HELD_BADGE = "未持有";

/**
 * Disclosure sentences for two rules whose invalidation text no longer matches
 * their (rule set 1.1.0) condition, keyed by the matched rule's `id`.
 * Approved word-for-word by risk-compliance-officer
 * (`work/reviews/2026-10-04-回撤規則-1.1.0-字面-風控審查.md`, item 4 and the
 * 核可字面總表; required condition R1, position B): wherever one of these two
 * rules' invalidation text is on screen, the matching sentence stands directly
 * beneath it, at the same size and colour as that invalidation line. It is not
 * placed inside the explanation field; it follows the invalidation text wherever
 * that text appears, including the copy inside the panel's `<details>` (risk
 * ruling 2026-10-04). Half-width hyphen-minus and spaces kept as
 * approved. Pinned verbatim by `componentWordingScan.test.ts`; any change is
 * wording drift and must go back to risk review.
 */
export const RULE_INVALIDATION_DISCLOSURES: Readonly<Record<string, string>> = {
  drawdown_protection:
    "本規則在目前回撤回到 -20% 以內時即不再命中，比失效條件所述的 -10% 更早。本規則不再命中，不代表失效條件已達成。",
  deep_drawdown_stop:
    "本規則在目前回撤回到 -30% 以內時即不再命中，比失效條件所述的 -20% 更早。本規則不再命中，不代表失效條件已達成。",
};

/**
 * §3.1: `add` in candidate mode may only be stated as a fact composition,
 * never as a positive conclusion ("可以進場" and siblings are vetoed
 * outright). `constructiveCount` is the number of matched rules whose action
 * is `add` — always > 0 and never alongside a matched defensive rule when the
 * engine's aggregated action is `add` (see `build_advice` in
 * `app/advice/engine.py`, the `add` + defensive-downgrade branch).
 */
export function buildCandidateSupportiveComposition(constructiveCount: number): string {
  return `規則評估未命中防禦型規則，建設性規則命中 ${constructiveCount} 條。`;
}

/** §3.1: the mandatory second sentence that must follow the composition above, verbatim. */
export const CANDIDATE_SUPPORTIVE_DISCLAIMER = "這不構成進場理由。";

/**
 * §3 footer + AC-C7.3: the *only* permitted wording for every non-`add`
 * outcome in candidate mode (hold, reduce, stop_loss, take_profit alike —
 * held-mode verbs are banned here per §3.2). Softened variants ("可再觀察"
 * "時機未到" "可留意") are explicitly forbidden and must never replace this.
 */
export const CANDIDATE_NOT_SUPPORTIVE_TEXT = "本次未支持進場";

/**
 * wave3 之前核可的舊字面，逐字保留供候選分支「詳細」內揭露與測試釘住（一字不
 * 動，僅搬移出現位置）。
 */
export const CANDIDATE_NOT_SUPPORTIVE_TEXT_LEGACY = "本次規則評估未支持進場";

/** §2 item 8 / FR-C7(b): the always-on candidate-mode evidence-limit notice, verbatim. */
export const CANDIDATE_EVIDENCE_NOTICE =
  "未持有此標的：以候選部位（0 股）評估，依賴持倉資料的規則未參與評估，證據較持倉評估少。";

/** §3.4: attached beside `confidence` whenever the card is in candidate mode. */
export const CANDIDATE_CONFIDENCE_NOT_COMPARABLE_NOTE =
  "候選評估的規則覆蓋率低於持倉評估，本等級不可與持倉評估的等級直接比較。";

/** §3.3 required: quantified evidence-density disclosure, paired with the notice above. */
export function buildCandidateCoverageStatement(
  dataCompleteness: number,
  skippedRuleCount: number,
): string {
  const pct = Math.round(dataCompleteness * 1000) / 10;
  return `本次規則覆蓋度 ${pct}%，因依賴持倉資料而被跳過的規則共 ${skippedRuleCount} 條。`;
}

/**
 * AC-C7.2: the basis note attached to a candidate-mode buildable quantity
 * range. risk-final-review.md 最終複審(2026-08-09)新列管:「總資產」裸詞須補
 * `SettingsForm.tsx` 已用的限定語(已估值部位市值,不含現金),否則與設定頁的
 * 「帳戶總淨值」分母混淆 —— 同時清償限制清單 #10 D2 項 2(建議卡「總資產」未
 * 加限定語)。半形括號比照 SettingsForm.tsx 既有寫法,維持全檔一致。
 *
 * 波次1文案裁決.md「追認」項(2026-08-10):限定語補全為「已估值部位市值,不含
 * 現金」——原句只寫了「已估值部位市值」,漏了「不含現金」半句,一併補上並與
 * `SettingsForm.tsx` 四處(RISK_BUDGET_FIELDS 內)同步改寫。
 */
export const CANDIDATE_QUANTITY_BASIS_NOTE = "以你目前的總資產(已估值部位市值,不含現金)與上限推導。";

/**
 * FR-2 / Phase 6 放行條件 (b): the generic "no quantity range" details
 * sentence. Since the risk-compliance ruling of 2026-10-26
 * (`work/reviews/2026-10-26-遷移未執行與股數成因字面逐字審-風控.md`, 第 2 組) it is
 * C-0: still used verbatim for every no-range card except a held plain hold
 * (D-a) and a held add blocked by a risk cap (D-b), whose per-cause sentences
 * live in `quantityAbsenceWording.ts`. This string itself must not change
 * (J-4); the other causes (AC-2.1 cause field, candidate included) need their
 * own copy drafted and sent back to risk-compliance-officer (Q-11).
 */
export const QUANTITY_RANGE_ABSENCE_TEXT = "此建議未附帶數量區間（無法從風險上限推導）。";

/**
 * wave3: the main-view short form when a card has no quantity range at all —
 * `QUANTITY_RANGE_ABSENCE_TEXT` above (the full cause sentence) moves into
 * `<details>`; this five-character short form is what stands in the main
 * view's 「股數參考」 cell instead. C-0 of the 2026-10-26 risk ruling: a held
 * plain hold / blocked add prints Q-a／Q-b (`quantityAbsenceWording.ts`).
 */
export const QUANTITY_RANGE_ABSENT_SHORT = "未提供股數";

/**
 * wave3: replaces the old inline "主要依據：" label — drops "主要" since the
 * main view now only ever shows the single heaviest matched rule anyway, so
 * "主要" no longer disambiguates anything.
 */
export const RULE_BASIS_PREFIX = "依據：";

/**
 * wave3: replaces the old inline "信心等級：" label wherever the confidence
 * chip stands next to a headline — shorter, same meaning; `confidenceMeaning`
 * (the longer decoding sentence) already moved into `<details>` in the
 * previous batch.
 *
 * Orphaned since the risk remediation (CEO #59, 風控 2026-10-26 定稿 1-L): both
 * confidence chips were removed from the screen and replaced by the standing
 * 「未經歷史驗證」 label (`riskRemediationWording.ts`). Nothing renders this
 * constant any more; it stays only so `adviceWording.test.ts` keeps pinning the
 * old literal, and a test asserts no component imports it again (failure
 * condition T2: confidence returning to the screen).
 */
export const CONFIDENCE_PREFIX = "信心 ";

/** §2 item 6: the fixed "this is a rule engine, not a prediction" statement. */
export function buildRulesStatement(rulesVersion: string): string {
  return `本評估由固定規則集（版本 ${rulesVersion}）計算，非預測模型。`;
}

/** AC-C8.2 / §2 item 3: the fixed data-basis-date statement, verbatim wording. */
export function buildAsOfStatement(dateIso: string): string {
  return `本評估基於 ${dateIso} 收盤資料。`;
}

/**
 * S5 fix (risk-final-review.md 列管項:「as-of 語句可能退化為破折號空句」;
 * 裁決僅有方向、無既定字面,本句為自擬保守句,待風控覆核): §2 item 3 requires
 * the as-of statement to be present on *every* card, but the previous call
 * site (`operationSummary.ts`'s `buildRequiredElements`) fell back to the
 * placeholder string `"—"` when the envelope carried neither
 * `last_bar_date` nor `observation_window.end`, producing an unreadable
 * "本評估基於 —收盤資料。" — a sentence that *looks* like it discloses a
 * basis date while actually disclosing nothing. This sentence states the
 * gap honestly instead of hiding it behind a dash.
 */
export const AS_OF_DATE_UNKNOWN_STATEMENT = "本評估未取得收盤資料的日期，無法標示評估所依據的資料時間。";

/**
 * R-D5②-1 (`work/reviews/2026-08-16-品質債清償批-覆核.md`, CEO 裁決 2026-08-16
 * 方案 A+): wording drafted in `work/stock-desk-D4-資料來源措辭.md` 六 and
 * confirmed verbatim by risk-compliance on 2026-08-16.
 *
 * When the basis date is unknown, the 資料過舊 notice
 * (`buildStaleDataProminentNotice`) is missing too — it is computed *from* that
 * same date. Two gaps, one visible: a reader who sees no staleness warning is
 * left to conclude the data is recent, when the truth is that its age could not
 * be judged at all. This sentence names that second gap as a consequence of the
 * first ("因此"), and carries no action guidance.
 */
export const AS_OF_AGE_UNKNOWN_STATEMENT = "因此本次也無法判斷這份資料距今多久。";

/**
 * The two sentences above as one string, because they must reach the screen as
 * one uninterrupted paragraph: same slot, same font size, same contrast.
 * Concatenating them here rather than rendering a second element means no call
 * site can publish the first without the second, and no styling change can
 * demote one below the other.
 *
 * Note: the original R-D5②-1 presentation requirement ("never folded away") has
 * been superseded by CEO rulings of 2026-09-06 (asOfStatement moved down to the
 * page footer) and 2026-09-19 (page footer collapsed into a `<details>`). It is
 * now rendered inside the footer `<details>` in `PageFooterDisclosures.tsx`.
 * Source: `work/reviews/2026-10-04-個股頁-資料時間標籤-風控審查.md`, section
 * "B. C-3／D-1".
 */
export const AS_OF_DATE_UNKNOWN_FULL_STATEMENT =
  AS_OF_DATE_UNKNOWN_STATEMENT + AS_OF_AGE_UNKNOWN_STATEMENT;

/**
 * risk-compliance-officer CONFIRMED 2026-08-19
 * (`work/reviews/2026-08-19-句1句3重寫-風控批審.md` 句 1，裁定採備案標點):
 * appended after `buildAsOfStatement`'s date sentence when the basis date is
 * known but `data.trading_days_behind` is `null` — the trading calendar
 * could not be consulted, so the 資料過舊 notice
 * (`buildStaleDataProminentNotice`) silently stays `null` too (see
 * `tradingCalendar.ts`'s header: "`null` ... must never be read as
 * 'fresh'"). Without this sentence a reader sees a basis date and no
 * staleness warning and has no way to tell "confirmed current" apart from
 * "never checked". This sentence names the second condition honestly,
 * without naming why the calendar check failed.
 *
 * 風控 2026-08-19 逐字定稿，字面（含標點）不得改動，任何變更視為漂移須重送風控。
 */
export const AS_OF_CALENDAR_UNCONFIRMED_STATEMENT =
  "本次無法向交易日曆確認資料是否過舊，這並不代表資料已確認為最新。";

/**
 * AC-C8.2 / 風控複審 2026-08-09 裁決 b: the extra prominent notice for data
 * the market has moved past. States the actual basis date and the size of the
 * gap instead of a vague "超過一個交易日" so the reader is not left to guess
 * the magnitude the fixed sentence used to hide.
 *
 * C4 (2026-08-13) — **待風控覆核**: `days` changed meaning from calendar days
 * to *trading* days now that the backend publishes a real trading calendar
 * (`data.trading_days_behind`, see `tradingCalendar.ts`). The sentence keeps
 * its shape and every other word; only the unit is corrected, deliberately, so
 * the change to review is one term rather than a rewrite. The unit had to
 * change with the number: leaving 「日曆日」 over a trading-day count would be
 * a false statement, and it was the calendar-day stand-in — not this句式 —
 * that the 2026-08-09 裁決 was working around.
 */
export function buildStaleDataProminentNotice(lastBarDate: string, days: number): string {
  // risk-final-review.md 最終複審(2026-08-09)新列管:半形逗號統一為全形,與本檔
  // 其餘句子(§3.1/§3.3 等)的標點慣例一致;文字內容不變,僅標點字元置換。
  return `本評估所依據的收盤資料為 ${lastBarDate}，距今已 ${days} 個交易日未更新，僅供參考，不代表最新市況。`;
}

/**
 * §2 item 4 / §5: the system-level non-realtime disclosure. Every "即時" is
 * used to *deny* real-time capability, never to claim it (§5.1); "最新" only
 * modifies "系統手上的資料" (§5.3); update cadence is qualified with
 * "排程啟用時" so it never reads as a promise when the scheduler process is
 * not running (§5.4/AC-C8.4).
 *
 * ADR-0010 D-1 (2026-09-18, 風控 A-4, creative-lead 版本 (i)): the third
 * sentence is scoped to *this symbol's* evaluation. The card's book-wide
 * valuation is deliberately read from the local cache and not fetched, so
 * "what the system can obtain right now" is true of the symbol only; the
 * book's own standing note (`CACHE_ONLY_BOOK_NOTE`, backend) covers the rest.
 * Fixed verbatim by risk-compliance-officer 2026-09-18 (複審 A-4 核可); any
 * change goes back to them. 列管: a guard test that no page but the position
 * page renders this constant, so the "本標的" scope cannot silently drift.
 */
export const NON_REALTIME_NOTICE =
  "本產品採免費日線資料源，非即時報價系統；台股日線為盤後資料。" +
  "排程啟用時，資料約每 24 小時更新一次、警示評估約每 60 分鐘評估一次。" +
  "以下本標的評估以系統手上最新一份資料計算，反映的是打開頁面當下、系統能取得的本標的資料，不代表市場當下狀況。";

const CONFIDENCE_LABELS: Record<Confidence, string> = {
  low: "低",
  medium: "中",
  high: "高",
};

export function summaryConfidenceLabel(value: Confidence): string {
  return CONFIDENCE_LABELS[value];
}

/**
 * A local mirror of the backend's §1.3 禁用清單 (see
 * `apps/stock-desk/backend/tests/test_advice_wording.py`'s
 * `FORBIDDEN_TERMS`/`FORBIDDEN_ADVICE_TERMS`), extended with the front-end
 * facing categories that file does not scan (this module is the file that
 * scan was missing). Exported so the guard test can import the same list
 * instead of re-typing it and drifting.
 *
 * S6 fix (work/reviews/risk-final-review.md 列管項:「禁用詞清單前後端鏡像漂
 * 移」): the 保證性/價格目標 sections below are now guarded against drifting
 * from the backend by `sharedForbiddenTerms.test.ts`, which reads the same
 * `shared/forbidden-terms.json` the backend's `test_advice_wording.py`
 * reads and asserts every term there is present in this list — that scan
 * caught `穩賠` (present in the backend's `loader.BANNED_PHRASES`, missing
 * here) and is added below to close the gap it found.
 */
export const FRONTEND_FORBIDDEN_TERMS: readonly string[] = [
  // 保證性
  "保證",
  "必漲",
  "必跌",
  "必賺",
  "穩賺",
  "穩賠",
  "包賺",
  "零風險",
  "無風險",
  "一定會",
  // 價格目標
  "目標價",
  "合理價",
  "上看",
  "target_price",
  "price_target",
  "fair_value",
  // 技術位置擬人化
  "支撐位",
  "壓力位",
  "防守價",
  "停利價",
  "出場價",
  "進場價",
  "buy point",
  "sell point",
  // 祈使/急迫
  "快買",
  "快賣",
  "立即",
  "馬上",
  "趕快",
  "進場時機",
  "最佳買點",
  "逢低買進",
  "抄底",
  "追高",
  "攤平",
  // 部位規模指令
  "all-in",
  "全押",
  "梭哈",
  "重壓",
  "押身家",
  // 預測/確定性
  "將會",
  "即將",
  "預計上漲",
  "突破在即",
  "有望",
  "可期",
  "潛力股",
  "飆股",
  "強勢股",
  // 機率洗白
  "勝率",
  "成功率",
  "命中率",
  "準確率",
  "高機率",
  // N-99 (風控 2026-10-24, `work/reviews/2026-10-24-N96命中率用語方案審查-風控.md`
  // §二-3): synonyms that would launder a historical k/n into an accuracy claim.
  // Mirrored in `backend/tests/test_event_study_wording.py::_FRONTEND_TERMS`;
  // deliberately not in `shared/forbidden-terms.json` (guarantee/price_target only).
  "符合率",
  "吻合率",
  "猜對",
  "正確率",
  "準確度",
  // 即時性 (real-time itself is checked separately — see the guard test's
  // own logic, since this module legitimately contains "即時" used to deny
  // it, e.g. "非即時報價"; "real-time" as a bare English claim is still
  // banned unconditionally)
  "real-time",
  "盤中",
  "最新報價",
  "最新股價",
  "最新行情",
  // ADR-0014 P13 (final list, risk-approved 2026-10-03). "盤中" above stays
  // banned (condition (a)): the only exemption is whole-sentence equality
  // with the allowlist in `intradayWording.ts`, enforced by
  // `__tests__/intradayWording.test.ts`. "即時報價" is deliberately not
  // listed; bare "即時" is handled by `findBareRealtimeClaims` ("非即時" ok).
  "即時價",
  "即時行情",
  "即時股價",
  "即時更新",
  "即時顯示",
  "即時同步",
  "實時",
  "最新成交",
  "及時",
  "零延遲",
  "無延遲",
  // 行銷語氣
  "穩健獲利",
  "輕鬆賺",
  "躺著賺",
  "專業級判斷",
  "精準",
  // 外部素材措辭 (PX-2, work/reviews/2026-10-13-外部交易提示詞七則-風控初審.md;
  // F-11 PRD C.4.2 / AC-13). External prompt titles and phrasing that may never
  // become product copy, feature names or marketing lines; scan terms only.
  "真正有優勢",
  "挖出交易機會",
  "不會糊弄你",
  "一則清晰的交易",
  "在燒你錢",
  "別客氣",
  "別說軟話",
  "能照做的清單",
  // 候選模式正面結論句 (§3.1)
  "可以進場",
  "適合進場",
  "進場條件成立",
  // 候選模式軟化語 (§3 footer)
  "可再觀察",
  "時機未到",
  "可留意",
];

/* ==========================================================================
 * ADR-delta F-1: wording shown when the shared daily-bar verdict is
 * "unusable" (`evaluateDailyBarsUsability`). Risk-final literals from
 * `work/reviews/2026-11-30-ADR-δ-F-1畫面字面逐字審-RC920至RC934-風控.md`
 * (RC-920 to RC-934), copied verbatim: any change is wording drift and must go
 * back to risk review. Every cause clause equals `DECISION_CARD_UNUSABLE_BARS_CAUSE`
 * (`decisionCardWording.ts`); this module cannot import it (that module pulls
 * in a UI component), so the equality is locked by `componentWordingScan.test.ts`.
 * `HELD_ACTION_LABELS` and every approved literal above stay untouched.
 * ========================================================================== */

/** W-4: held, non-defensive (or direction unknown): replaces the attributed headline. */
export const HELD_UNUSABLE_BARS_HEADLINE = `${INSUFFICIENT_DATA_NO_EVALUATION}：目前沒有可用的日線資料`;

/** W-5b: operation summary details, replaces the quantity-absence cause sentence. */
export const QUANTITY_UNUSABLE_BARS_STATEMENT = "「股數參考」不顯示：目前沒有可用的日線資料。";

/** W-6a: held defensive, one small line right under the operation summary headline. */
export const OPERATION_UNUSABLE_BARS_NOTE_DEFENSIVE =
  "上方標籤與「詳細」裡的反面論點、失效條件，都是依本頁判定為不可用的日線資料得出的，可能受到影響。";

/** W-6b: held non-defensive and candidate, one small line right under the operation summary headline. */
export const OPERATION_UNUSABLE_BARS_NOTE_TRACE_ONLY =
  "「詳細」裡的反面論點與失效條件，是依本頁判定為不可用的日線資料得出的，可能受到影響，僅供追溯。";

/** W-8: advice card, replaces the whole rule-count and completeness line. */
export const ADVICE_EVALUATION_ROW_UNUSABLE_BARS =
  "本次規則評估的條數統計與資料完整度不顯示：目前沒有可用的日線資料。";

/** W-10: candidate card, replaces the composition, supportive disclaimer and not-supportive sentences. */
export const CANDIDATE_UNUSABLE_BARS_COMPOSITION = "本次不提供評估結論：目前沒有可用的日線資料。";

/** W-12a: advice card matched-rules block title, replaces 「命中規則（N 條）」. */
export const MATCHED_RULES_HEADING_UNUSABLE_BARS = "命中規則（條數不顯示）";

/** W-12b: same block when zero rules matched, replaces 「目前沒有規則命中。」. */
export const MATCHED_RULES_EMPTY_UNUSABLE_BARS =
  "這裡沒有列出命中的規則，不代表規則都沒有命中：目前沒有可用的日線資料。";

/** W-13: top of the advice card body, never inside a details element. */
export const ADVICE_CARD_UNUSABLE_BARS_TOP_NOTE =
  "以下規則明細是依本頁判定為不可用的日線資料得出的，可能受到影響，僅供追溯。";

/** W-14a: next to cap 4's not-evaluable status chip. */
export const VOLATILITY_CAP_UNUSABLE_BARS_NOTE = "依近期波動計算的上限無法評估：目前沒有可用的日線資料。";

/** W-14b: under the whole limits list when cap 4 cannot be identified (fail-closed). */
export const VOLATILITY_CAP_UNUSABLE_BARS_LIST_NOTE =
  "這份清單中依近期波動計算的那一項上限無法評估：目前沒有可用的日線資料；該項即使顯示通過，也不代表符合上限。";

/**
 * W-14c (RC-953 to RC-957): next to cap 4's status chip when the backend says the cap is violated and the
 * shared daily-bar verdict is "unusable". The chip keeps its violated wording; this sentence replaces W-14a
 * (which says "cannot be evaluated" and would contradict the chip). The clause before the comma equals the
 * one inside W-13 and W-6a/b; the tail blocks the "so it may not be violated" reading.
 */
export const VOLATILITY_CAP_VIOLATED_UNUSABLE_BARS_NOTE =
  "這項違規是依本頁判定為不可用的日線資料得出的，可能受到影響，但不代表沒有違反。";

/** W-15: candidate page footer, replaces `buildCandidateCoverageStatement`'s output. */
export const CANDIDATE_COVERAGE_UNUSABLE_BARS = "本次規則覆蓋度不顯示：目前沒有可用的日線資料。";

/**
 * W-20 (RC-995 current defect, RC-1000): shown in the matched-direction section when
 * `hasOpposingDirections` is true, in every daily-bar verdict state. creative-lead drafted it,
 * risk-compliance-officer reviewed it verbatim (RC-1000); the wording (punctuation included) must not
 * be changed again. It deliberately says nothing about how the headline action was chosen.
 */
export const ADVICE_OPPOSING_DIRECTIONS_NOTE =
  "本次同時命中方向相反的規則，無論上方操作摘要呈現的是什麼，這兩個方向的規則都已命中。";

/**
 * W-21 (RC-1019 current defect): the first line of the advice card's expanded content on an
 * insufficient-data card. Drafted by creative-lead, reviewed verbatim by risk-compliance-officer
 * (RC-1045); the wording, punctuation included, must not change. It is a string literal, not an
 * alias of another constant. Shown on every insufficient-data card in every daily-bar verdict state.
 * It names only the matched-rules and skipped-rules sections and deliberately not the limits check
 * (RC-1042), and it points nowhere.
 */
export const ADVICE_CARD_XREF_INSUFFICIENT_DATA = "本次沒有產生結論；本卡以下的命中規則與跳過的規則不是結論，也不是操作建議。";

/**
 * First layer of the advice card's first-line selection. Inputs are only the single-source judgement
 * result (`isInsufficientDataCard`, `operationSummary.ts`) and the daily-bar verdict state; the card,
 * `held` and `direction_weights` are never read. Returns `null` when the card is not an
 * insufficient-data card, which means "fall through to the next layer" (today the unchanged
 * `ADVICE_CARD_XREF_TO_SUMMARY`; F-3 plugs the W-19 picker into that layer without changing this
 * signature). The verdict state does not change the result for an insufficient-data card.
 */
export function pickAdviceCardXrefInsufficientLayer(
  isInsufficientDataCard: boolean,
  _verdict: string | null,
): string | null {
  return isInsufficientDataCard ? ADVICE_CARD_XREF_INSUFFICIENT_DATA : null;
}

/* ==========================================================================
 * ADR-0045 F-3: wording shown when the shared daily-bar verdict is "gap"
 * (suspected gap: two adjacent closes differ by more than the G-rule threshold). Risk-final literals
 * from `work/reviews/2026-12-09-F-3疑似跳空gap版字面逐字審-RC1490至RC1502-風控.md` (RC-1490, the
 * verbatim table), copied verbatim: any change is wording drift and must go back to risk review.
 * Every constant is its own string literal and never an alias of its unusable counterpart (X-13).
 * The structure locks in `gapWordingConstants.test.ts` tie each one to its unusable counterpart.
 * ========================================================================== */

/** W-4 (gap): held, non-defensive (or direction unknown): replaces the attributed headline. */
export const HELD_GAP_HEADLINE = "本次不提供操作評估：日線疑似跳空";

/** W-5b (gap): operation summary details, replaces the quantity-absence cause sentence. */
export const QUANTITY_GAP_STATEMENT = "「股數參考」不顯示：日線疑似跳空。";

/** W-6a (gap): held defensive, one small line right under the operation summary headline. */
export const OPERATION_GAP_NOTE_DEFENSIVE =
  "上方標籤與「詳細」裡的反面論點、失效條件，都是依疑似跳空的日線得出的，可能受到影響。";

/** W-6b (gap): held non-defensive and candidate, one small line right under the operation summary headline. */
export const OPERATION_GAP_NOTE_TRACE_ONLY =
  "「詳細」裡的反面論點與失效條件，是依疑似跳空的日線得出的，可能受到影響，僅供追溯。";

/** W-8 (gap): advice card, replaces the whole rule-count and completeness line. */
export const ADVICE_EVALUATION_ROW_GAP = "本次規則評估的條數統計與資料完整度不顯示：日線疑似跳空。";

/** W-10 (gap): candidate card, replaces the composition, supportive disclaimer and not-supportive sentences. */
export const CANDIDATE_GAP_COMPOSITION = "本次不提供評估結論：日線疑似跳空。";

/**
 * W-12a (gap): advice card matched-rules block title. Risk-approved as the same characters as the unusable
 * version (RC-1497); it must stay its own string literal and never become an alias of
 * `MATCHED_RULES_HEADING_UNUSABLE_BARS`. The cause is carried by W-13 (gap) on the same card.
 */
export const MATCHED_RULES_HEADING_GAP = "命中規則（條數不顯示）";

/** W-12b (gap): same block when zero rules matched, replaces 「目前沒有規則命中。」. */
export const MATCHED_RULES_EMPTY_GAP = "這裡沒有列出命中的規則，不代表規則都沒有命中：日線疑似跳空。";

/** W-13 (gap): top of the advice card body, never inside a details element. */
export const ADVICE_CARD_GAP_TOP_NOTE = "以下規則明細是依疑似跳空的日線得出的，可能受到影響，僅供追溯。";

/** W-14a (gap): next to cap 4's not-evaluable status chip. */
export const VOLATILITY_CAP_GAP_NOTE = "依近期波動計算的上限無法評估：日線疑似跳空。";

/** W-14b (gap): under the whole limits list when cap 4 cannot be identified (fail-closed). */
export const VOLATILITY_CAP_GAP_LIST_NOTE =
  "這份清單中依近期波動計算的那一項上限無法評估：日線疑似跳空；該項即使顯示通過，也不代表符合上限。";

/**
 * W-14c (gap, RC-1498): next to cap 4's status chip when the backend says the cap is violated and the shared
 * daily-bar verdict is "gap". The clause before the comma equals the one inside W-13 (gap) and W-6a/b (gap).
 */
export const VOLATILITY_CAP_VIOLATED_GAP_NOTE =
  "這項違規是依疑似跳空的日線得出的，可能受到影響，但不代表沒有違反。";

/** W-15 (gap): candidate page footer, replaces `buildCandidateCoverageStatement`'s output. */
export const CANDIDATE_COVERAGE_GAP = "本次規則覆蓋度不顯示：日線疑似跳空。";

/**
 * W-19 (RC-1010, RC-1015): the advice card's first line when the verdict is "unusable" (and for an unknown
 * value) or "gap". Drafted by creative-lead, reviewed verbatim by risk-compliance-officer (RC-1010); the
 * wording, punctuation included, must not change. The two constants are intentionally identical (RC-1011)
 * and must stay two separate string literals, never aliases of each other.
 */
export const ADVICE_CARD_XREF_UNUSABLE_BARS = "免責事項請見上方操作摘要。";
export const ADVICE_CARD_XREF_GAP = "免責事項請見上方操作摘要。";

/**
 * Second layer of the advice card's first-line selection (W-19, RC-1016 item 6). The only input is the
 * daily-bar verdict; the card, `held`, the branch and `direction_weights` are never read (K-20). Returns
 * `null` for "usable", "empty" and a missing verdict, which means "fall through to the unchanged
 * `ADVICE_CARD_XREF_TO_SUMMARY`" (it lives in `sectionTaglines.ts`, which this module does not import).
 * An unknown status is treated like "unusable". Exhaustive switch with a `never` check (K-12).
 */
export function pickAdviceCardXrefVerdictLayer(verdict: DailyBarsUsability | null): string | null {
  if (verdict === null) return null;
  switch (verdict.status) {
    case "usable":
    case "empty":
      return null;
    case "unusable":
      return ADVICE_CARD_XREF_UNUSABLE_BARS;
    case "gap":
      return ADVICE_CARD_XREF_GAP;
    default: {
      const unknownStatus: never = verdict;
      void unknownStatus;
      return ADVICE_CARD_XREF_UNUSABLE_BARS;
    }
  }
}
