"use client";

import { useState } from "react";
import { ALERT_RULES_ANCHOR_ID } from "../lib/alertRulesAnchor";
import { ApiError } from "../lib/api";
import {
  ALERT_TYPE_OPTIONS,
  MARKET_OPTIONS,
  alertTypeLabel,
  comparisonOpLabel,
  formatDateTime,
  limitSelectorLabel,
  signalFieldLabel,
} from "../lib/format";
import { ALERT_RULE_UNEVALUABLE_NOTICE, ruleUsesUnevaluableField } from "../lib/alertFields";
import { EMPTY_ALERT_PARAM_FORM, buildAlertParams } from "../lib/alertRuleForm";
import { useAlerts, useCreateAlert, useDeleteAlert, useEvaluateAlertsNow } from "../lib/queries";
import type { AlertEvaluationOutcome, AlertRule, AlertRuleInput, AlertType, ComparisonOp, LimitSelector, Market } from "../lib/types";
import { SkeletonBlock } from "../components/SkeletonBlock";
import { AlertParamFields } from "./AlertParamFields";
import { EditAlertRuleModal } from "./EditAlertRuleModal";

interface FormState {
  type: AlertType;
  symbol: string;
  market: Market;
  threshold: string; // price_above / price_below
  field: string; // signal_condition
  op: ComparisonOp; // signal_condition
  value: string; // signal_condition
  // Always `null` here — the create form has no UI for authoring a `ref`
  // (field-vs-field) condition; kept only so `FormState` structurally
  // matches `AlertParamFormValues` for `buildAlertParams` (see
  // `EditAlertRuleModal`'s read-only branch for where `ref` *is* handled).
  conditionRef: string | null;
  limitId: LimitSelector; // risk_limit_breach
  note: string;
}

const EMPTY_FORM: FormState = {
  ...EMPTY_ALERT_PARAM_FORM,
  symbol: "",
  market: "TW",
  note: "",
};

/**
 * Renders the rule's `params` as a compact, type-appropriate description.
 * Exported for unit testing (順手 fix, 2026-08-09 e2e finding).
 */
export function ruleDescription(rule: AlertRule): string {
  switch (rule.type) {
    case "price_above":
      return `價格 > ${(rule.params as { threshold: number }).threshold}`;
    case "price_below":
      return `價格 < ${(rule.params as { threshold: number }).threshold}`;
    case "signal_condition": {
      const condition = (
        rule.params as {
          condition: { field: string; op: ComparisonOp; value?: number | null; ref?: string | null };
        }
      ).condition;
      // A `ref` condition (field-vs-field, e.g. "MA5 > MA20") has no numeric
      // `value` — reading only `condition.value` used to render "close 大於
      // —" for it, silently dropping which field it was compared against.
      // Reuses `signalFieldLabel`, the same field-name lookup
      // `EditAlertRuleModal`'s read-only block uses, rather than a second
      // ad-hoc table.
      const rhs = condition.ref != null ? signalFieldLabel(condition.ref) : (condition.value ?? "—");
      // The field side also goes through `signalFieldLabel` (S6-1) so the list
      // matches the labels used everywhere else; unknown keys fall back to the
      // raw key inside that function, never an empty string.
      return `${signalFieldLabel(condition.field)} ${comparisonOpLabel(condition.op)} ${rhs}`;
    }
    case "risk_limit_breach":
      return `${limitSelectorLabel((rule.params as { limit_id: LimitSelector }).limit_id)} 被觸發`;
    default:
      return "—";
  }
}

/**
 * The rule-list table. A pure view (props in, markup out) so the W-3 notice
 * and the status column can be rendered in tests without react-query.
 */
export function AlertRulesTable({
  rules,
  onEdit,
  onDelete,
  deleting,
}: {
  rules: AlertRule[];
  onEdit: (rule: AlertRule) => void;
  onDelete: (id: number) => void;
  deleting: boolean;
}) {
  return (
    <div className="overflow-x-auto rounded-md border border-neutral-800">
      <table className="min-w-[620px] text-left text-sm">
        <thead className="bg-neutral-900 text-neutral-400">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">
              代號
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              類型
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              條件
            </th>
            <th scope="col" className="hidden whitespace-nowrap px-2 py-2 font-medium sm:table-cell">
              狀態
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              建立時間
            </th>
            <th scope="col" className="px-3 py-2 font-medium">
              操作
            </th>
          </tr>
        </thead>
        <tbody>
          {rules.map((rule) => {
            // Single source for both the status cell (>= sm) and the first-column subtitle (< sm).
            const statusText = rule.enabled ? "啟用中" : "已停用";
            return (
              <tr key={rule.id} className="border-t border-neutral-800">
                <td className="px-3 py-2 text-neutral-100">
                  <div>
                    {rule.symbol}（{rule.market}）
                  </div>
                  {/* ADR-0021 W-3: text (not colour alone), decided only by UNEVALUABLE_ALERT_FIELDS.
                      Kept in the first column so it stays inside the initial viewport at 375/390px. */}
                  {ruleUsesUnevaluableField(rule) && (
                    <div className="mt-0.5 max-w-[9rem] border-l-2 border-amber-400 pl-1.5 text-xs leading-snug text-amber-400 text-balance">
                      {ALERT_RULE_UNEVALUABLE_NOTICE}
                    </div>
                  )}
                  {/* D-12 (b): below sm the status column is hidden, so the status stays visible here. */}
                  <div className="mt-1 text-xs text-neutral-300 sm:hidden">{statusText}</div>
                </td>
                <td className="px-3 py-2 text-neutral-300">{alertTypeLabel(rule.type)}</td>
                <td className="px-3 py-2 text-neutral-300">{ruleDescription(rule)}</td>
                <td className="hidden whitespace-nowrap px-2 py-2 text-neutral-300 sm:table-cell">{statusText}</td>
                <td className="px-3 py-2 text-xs text-neutral-500">
                  {formatDateTime(rule.created_at)}
                </td>
                <td className="px-3 py-2">
                  <div className="flex gap-3">
                    <button
                      type="button"
                      onClick={() => onEdit(rule)}
                      className="text-xs text-sky-400 underline hover:text-sky-300"
                    >
                      編輯
                    </button>
                    <button
                      type="button"
                      onClick={() => onDelete(rule.id)}
                      disabled={deleting}
                      className="text-xs text-red-400 underline hover:text-red-300 disabled:opacity-50"
                    >
                      刪除
                    </button>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

/** Counts derived only from `outcomes` (F-4 risk review): E + S always equals `outcomes.length`. */
export interface EvaluationCounts {
  evaluated: number; // {E}: status fired / quiet / suppressed
  skipped: number; // {S}: skipped plus any unknown status (conservative)
  fired: number; // {F}
  suppressed: number; // {P}: condition met but inside cooldown
}

const EVALUATED_STATUSES: readonly string[] = ["fired", "quiet", "suppressed"];

export function countEvaluationOutcomes(outcomes: readonly AlertEvaluationOutcome[]): EvaluationCounts {
  const evaluated = outcomes.filter((o) => EVALUATED_STATUSES.includes(o.status)).length;
  return {
    evaluated,
    skipped: outcomes.length - evaluated,
    fired: outcomes.filter((o) => o.status === "fired").length,
    suppressed: outcomes.filter((o) => o.status === "suppressed").length,
  };
}

/** Approved wording T1 / T2 / T3 (work/reviews/2026-10-07-F-4-*.md); do not reword. */
export function evaluationSummaryLine(counts: EvaluationCounts): string {
  return `已評估 ${counts.evaluated} 條規則、略過 ${counts.skipped} 條，本次觸發 ${counts.fired} 筆事件。`;
}

export function evaluationCooldownLine(suppressed: number): string {
  return `已評估的規則中，${suppressed} 條符合條件但在冷卻中，本次未觸發事件。`;
}

export const EVALUATION_NO_RULES_LINE = "目前沒有啟用中的規則，本次未評估任何規則。";

export function AlertEvaluationFeedback({ outcomes }: { outcomes: readonly AlertEvaluationOutcome[] }) {
  const counts = countEvaluationOutcomes(outcomes);
  return (
    <div role="status" className="mt-2 space-y-1 text-sm leading-relaxed text-neutral-300 break-words">
      {outcomes.length === 0 ? (
        <p>{EVALUATION_NO_RULES_LINE}</p>
      ) : (
        <>
          <p>{evaluationSummaryLine(counts)}</p>
          {counts.suppressed > 0 && <p>{evaluationCooldownLine(counts.suppressed)}</p>}
        </>
      )}
    </div>
  );
}

export function AlertRulesSection() {
  const alerts = useAlerts(true);
  const createMutation = useCreateAlert();
  const deleteMutation = useDeleteAlert();
  const evaluateMutation = useEvaluateAlertsNow();
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [editingRule, setEditingRule] = useState<AlertRule | null>(null);
  const fieldErrors = createMutation.error instanceof ApiError ? createMutation.error.fieldErrors : {};

  function updateField<K extends keyof FormState>(key: K, value: FormState[K]) {
    setForm((prev) => ({ ...prev, [key]: value }));
  }

  function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const params = buildAlertParams(form);
    if (params === null) return;
    const payload: AlertRuleInput = {
      type: form.type,
      symbol: form.symbol.trim(),
      market: form.market,
      params,
      enabled: true,
      note: form.note.trim() === "" ? null : form.note.trim(),
    };
    createMutation.mutate(payload, { onSuccess: () => setForm(EMPTY_FORM) });
  }

  return (
    <section id={ALERT_RULES_ANCHOR_ID} className="scroll-mt-4 rounded-lg border border-neutral-800 p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-neutral-100">警示規則</h2>
        <button
          type="button"
          onClick={() => evaluateMutation.mutate()}
          disabled={evaluateMutation.isPending}
          className="rounded-md border border-neutral-700 px-3 py-1 text-xs text-neutral-300 hover:bg-neutral-800 disabled:opacity-50"
        >
          {evaluateMutation.isPending ? "檢查中…" : "手動檢查一次"}
        </button>
      </div>
      {evaluateMutation.isSuccess && <AlertEvaluationFeedback outcomes={evaluateMutation.data.outcomes} />}

      <form onSubmit={handleSubmit} className="mt-4 space-y-3">
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
          <div>
            <label htmlFor="alert-type" className="block text-sm text-neutral-400">
              類型
            </label>
            <select
              id="alert-type"
              value={form.type}
              onChange={(e) => updateField("type", e.target.value as AlertType)}
              className="mt-1 w-full rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm text-neutral-100"
            >
              {ALERT_TYPE_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="alert-symbol" className="block text-sm text-neutral-400">
              代號
            </label>
            <input
              id="alert-symbol"
              required
              value={form.symbol}
              onChange={(e) => updateField("symbol", e.target.value)}
              placeholder="2330"
              className="mt-1 w-full rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm text-neutral-100"
            />
            {fieldErrors.symbol && <p className="mt-1 text-xs text-red-400">{fieldErrors.symbol}</p>}
          </div>

          <div>
            <label htmlFor="alert-market" className="block text-sm text-neutral-400">
              市場
            </label>
            <select
              id="alert-market"
              value={form.market}
              onChange={(e) => updateField("market", e.target.value as Market)}
              className="mt-1 w-full rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm text-neutral-100"
            >
              {MARKET_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.value}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label htmlFor="alert-note" className="block text-sm text-neutral-400">
              備註（選填）
            </label>
            <input
              id="alert-note"
              value={form.note}
              onChange={(e) => updateField("note", e.target.value)}
              className="mt-1 w-full rounded-md border border-neutral-700 bg-neutral-900 px-3 py-2 text-sm text-neutral-100"
            />
          </div>
        </div>

        <AlertParamFields
          idPrefix="alert"
          values={form}
          onChange={(patch) => setForm((prev) => ({ ...prev, ...patch }))}
          thresholdError={fieldErrors.threshold}
        />

        <button
          type="submit"
          disabled={createMutation.isPending}
          className="rounded-md bg-neutral-100 px-4 py-2 text-sm font-medium text-neutral-900 hover:bg-white disabled:cursor-not-allowed disabled:opacity-50"
        >
          {createMutation.isPending ? "新增中…" : "新增警示規則"}
        </button>
      </form>

      {createMutation.isError && Object.keys(fieldErrors).length === 0 && (
        <p role="alert" className="mt-3 rounded-md border border-red-900 bg-red-950/40 px-4 py-3 text-sm text-red-300">
          新增失敗：{createMutation.error instanceof ApiError ? createMutation.error.message : "未知錯誤"}
        </p>
      )}

      <div className="mt-5">
        {alerts.isPending && <SkeletonBlock className="h-24 w-full" />}
        {alerts.isError && (
          <p role="alert" className="rounded-md border border-red-900 bg-red-950/40 px-4 py-3 text-sm text-red-300">
            無法載入警示規則：
            {alerts.error instanceof ApiError ? alerts.error.message : "未知錯誤"}
          </p>
        )}
        {alerts.isSuccess && alerts.data.items.length === 0 && (
          <p className="text-sm text-neutral-500">目前尚無警示規則。</p>
        )}
        {alerts.isSuccess && alerts.data.items.length > 0 && (
          <AlertRulesTable
            rules={alerts.data.items}
            onEdit={setEditingRule}
            onDelete={(id) => deleteMutation.mutate(id)}
            deleting={deleteMutation.isPending}
          />
        )}
      </div>

      {editingRule && <EditAlertRuleModal rule={editingRule} onClose={() => setEditingRule(null)} />}
    </section>
  );
}
