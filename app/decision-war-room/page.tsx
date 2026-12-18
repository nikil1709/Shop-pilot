"use client";

import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Eye,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  XCircle,
} from "lucide-react";

import { AppShell } from "@/components/layout/app-shell";
import { useShop } from "@/components/providers/shop-provider";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  EmptyState,
  ErrorBanner,
} from "@/components/ui/primitives";
import { shopPilotApi } from "@/lib/api";
import { UI_COPY } from "@/lib/i18n";
import { formatDateTime, formatINR, makeIdempotencyKey } from "@/lib/utils";
import type {
  ActionPlan,
  AgentFinding,
  ProcurementOptimizationResult,
} from "@/types/api";

const FINDING_LABELS: Record<AgentFinding["agent_name"], string> = {
  inventory: "Inventory Agent",
  demand: "Demand Agent",
  finance: "Finance Agent",
  procurement: "Procurement Agent",
  marketing: "Marketing Agent",
  central_manager: "Central AI Manager",
};

export default function DecisionWarRoomPage() {
  const {
    activeShop,
    dashboard,
    actionPlans,
    latestRun,
    runningAnalysis,
    language,
    refreshWorkspace,
    triggerAnalysis,
  } = useShop();

  const [selectedPlanId, setSelectedPlanId] = useState<string>("");
  const [selectedItems, setSelectedItems] = useState<Record<string, boolean>>(
    {},
  );
  const [rejectReason, setRejectReason] = useState<string>("");
  const [showRejectBox, setShowRejectBox] = useState<boolean>(false);
  const [showDetails, setShowDetails] = useState<boolean>(false);
  const [submitting, setSubmitting] = useState<boolean>(false);
  const [feedback, setFeedback] = useState<{
    type: "success" | "error";
    text: string;
  } | null>(null);

  const copy = UI_COPY[language];
  const activePlan: ActionPlan | null =
    actionPlans.find((p) => p.id === selectedPlanId) ??
    actionPlans[0] ??
    latestRun?.action_plan ??
    null;

  const optMeta = activePlan?.optimizer_metadata as
    | ProcurementOptimizationResult
    | undefined;
  const fin = dashboard?.finance_summary;
  const recs = latestRun?.recommendations ?? [];
  const findings = (latestRun?.findings ?? []).filter(
    (f) => f.agent_name !== "central_manager",
  );

  const isPending =
    activePlan?.status === "pending_approval" ||
    activePlan?.status === "partially_approved";

  const checkedIds = Object.entries(selectedItems)
    .filter(([, checked]) => checked)
    .map(([id]) => id);

  const totalBudget = Number(fin?.total_budget ?? 5000);
  const reserveCash = Number(fin?.minimum_cash_reserve ?? 500);
  const safeSpend = Number(activePlan?.feasible_spend ?? 0);
  const proposedSpend = Number(activePlan?.total_proposed_spend ?? 0);
  const allocPct =
    totalBudget > 0 ? Math.min(100, Math.round((safeSpend / totalBudget) * 100)) : 0;
  const reservePct =
    totalBudget > 0
      ? Math.min(100 - allocPct, Math.round((reserveCash / totalBudget) * 100))
      : 10;

  async function handleApprove(partialOnly: boolean) {
    if (!activeShop || !activePlan) return;
    setSubmitting(true);
    setFeedback(null);
    try {
      const updated = await shopPilotApi.approveActionPlan(
        activeShop.id,
        activePlan.id,
        {
          item_ids:
            partialOnly && checkedIds.length > 0 ? checkedIds : undefined,
          reason:
            "Owner approved budget-safe purchase plan in Decision War Room",
        },
        makeIdempotencyKey("approve-plan"),
      );
      setSelectedItems({});
      await refreshWorkspace();
      setFeedback({
        type: "success",
        text: `Plan updated to '${updated.status}'. Approved purchase orders were committed to inventory batches and budget allocation.`,
      });
    } catch (err) {
      setFeedback({
        type: "error",
        text:
          err instanceof Error
            ? err.message
            : "Failed to approve action plan.",
      });
    } finally {
      setSubmitting(false);
    }
  }

  async function handleReject() {
    if (!activeShop || !activePlan || !rejectReason.trim()) return;
    setSubmitting(true);
    setFeedback(null);
    try {
      await shopPilotApi.rejectActionPlan(
        activeShop.id,
        activePlan.id,
        { reason: rejectReason.trim() },
        makeIdempotencyKey("reject-plan"),
      );
      setShowRejectBox(false);
      setRejectReason("");
      await refreshWorkspace();
      setFeedback({
        type: "success",
        text: "Action plan rejected and logged to the owner audit trail.",
      });
    } catch (err) {
      setFeedback({
        type: "error",
        text:
          err instanceof Error ? err.message : "Failed to reject action plan.",
      });
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <AppShell
      title="Decision War Room"
      subtitle="Multi-agent purchasing reconciliation & daily working capital protection"
      actions={
        <>
          {actionPlans.length > 1 && (
            <select
              value={activePlan?.id ?? ""}
              onChange={(e) => setSelectedPlanId(e.target.value)}
              className="h-8 rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-2.5 text-xs text-[#222923] dark:border-[#2C3B32] dark:bg-[#19251F] dark:text-[#F4F1E9]"
            >
              {actionPlans.map((p) => (
                <option key={p.id} value={p.id}>
                  Plan {p.id.slice(0, 8)} · {p.status} (
                  {formatINR(p.feasible_spend)})
                </option>
              ))}
            </select>
          )}
          <Button
            variant="emerald"
            size="sm"
            disabled={runningAnalysis || !activeShop}
            onClick={() => void triggerAnalysis()}
          >
            <Sparkles className="h-3.5 w-3.5" />
            {runningAnalysis ? copy.runningAnalysis : copy.runAnalysis}
          </Button>
        </>
      }
    >
      <div className="space-y-6">
        {feedback &&
          (feedback.type === "error" ? (
            <ErrorBanner message={feedback.text} />
          ) : (
            <div className="flex items-center gap-2.5 rounded-lg border border-[#347A58]/35 bg-[#347A58]/10 px-4 py-3 text-sm text-[#265A41] dark:text-[#B9D4C5]">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[#347A58]" />
              <span>{feedback.text}</span>
            </div>
          ))}

        {!activePlan ? (
          <EmptyState
            title="No Action Plan awaiting review"
            description="Run an AI Analysis to inspect agent findings, OR-Tools budget reconciliation, and owner approval controls."
            action={
              <Button
                variant="emerald"
                onClick={() => void triggerAnalysis()}
                disabled={runningAnalysis || !activeShop}
              >
                <Sparkles className="h-4 w-4" />
                {copy.runAnalysis}
              </Button>
            }
          />
        ) : (
          <>
            {/* Editorial Financial Reconciliation Strip */}
            <section
              aria-label="War Room Capital Summary"
              className="overflow-hidden rounded-lg border border-[#D9D7CC] bg-[#FFFEFA] dark:border-[#2C3B32] dark:bg-[#19251F]"
            >
              <div className="grid grid-cols-1 divide-y divide-[#D9D7CC] dark:divide-[#2C3B32] sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-12">
                <div className="p-5 lg:col-span-3">
                  <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#68736B]">
                    Unconstrained Proposal
                  </span>
                  <div className="font-editorial mt-2 text-3xl text-[#B6504C] line-through tabular-nums">
                    {formatINR(activePlan.total_proposed_spend)}
                  </div>
                  <p className="mt-1 text-xs text-[#68736B]">
                    Before cash reserve cap
                  </p>
                </div>

                <div className="p-5 lg:col-span-3">
                  <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#68736B]">
                    Purchasing Budget
                  </span>
                  <div className="font-editorial mt-2 text-3xl text-[#19251F] tabular-nums dark:text-[#F4F1E9]">
                    {formatINR(fin?.total_budget ?? 0)}
                  </div>
                  <p className="mt-1 text-xs text-[#68736B] tabular-nums">
                    {formatINR(fin?.minimum_cash_reserve ?? 0)} reserve
                    mandated
                  </p>
                </div>

                <div className="p-5 lg:col-span-2">
                  <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#68736B]">
                    Plan Status
                  </span>
                  <div className="mt-3">
                    <Badge
                      variant={
                        activePlan.status === "executed"
                          ? "emerald"
                          : activePlan.status === "rejected"
                            ? "red"
                            : "amber"
                      }
                    >
                      {activePlan.status}
                    </Badge>
                  </div>
                  <p className="mt-2 text-xs text-[#68736B] tabular-nums">
                    {activePlan.items.length} line item(s)
                  </p>
                </div>

                <div className="bg-[#F4F1E9]/70 p-5 lg:col-span-4 dark:bg-[#2C3B32]/40">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#347A58]">
                      Budget-Safe Resolution
                    </span>
                    <Badge variant="emerald">OR-Tools Verified</Badge>
                  </div>
                  <div className="mt-2 flex items-baseline gap-2.5 tabular-nums">
                    {proposedSpend > safeSpend && (
                      <>
                        <span className="text-sm text-[#68736B] line-through">
                          {formatINR(proposedSpend)}
                        </span>
                        <span className="text-xs text-[#68736B]">→</span>
                      </>
                    )}
                    <span className="font-editorial text-3xl text-[#347A58]">
                      {formatINR(safeSpend)}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-[#68736B] tabular-nums">
                    Remaining spendable cash:{" "}
                    {formatINR(activePlan.remaining_cash)}
                  </p>
                </div>
              </div>
            </section>

            {/* Editorial Three-Zone Layout: Left Agent Findings · Center Purchasing Plan · Right Manager Explanation & Controls */}
            <section
              aria-label="Three-Zone Decision War Room"
              className="grid grid-cols-1 items-stretch gap-5 lg:grid-cols-12"
            >
              {/* ZONE 01 (LEFT): Agent Findings */}
              <Card className="flex flex-col lg:col-span-4">
                <CardHeader>
                  <div>
                    <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#68736B]">
                      Zone 01
                    </span>
                    <h2 className="font-editorial text-2xl text-[#19251F] dark:text-[#F4F1E9]">
                      Agent Findings
                    </h2>
                  </div>
                  <Badge variant="neutral">{findings.length} reports</Badge>
                </CardHeader>
                <CardContent className="flex-1 divide-y divide-[#D9D7CC] dark:divide-[#2C3B32]">
                  {findings.length === 0 ? (
                    <p className="py-4 text-xs text-[#68736B]">
                      Run AI Analysis to load structured reports from all 5
                      specialist agents.
                    </p>
                  ) : (
                    findings.map((f) => {
                      const isFinance = f.agent_name === "finance";
                      return (
                        <div
                          key={f.id}
                          className={`space-y-1.5 py-3.5 first:pt-0 last:pb-0 ${
                            isFinance
                              ? "border-l-2 border-l-[#B58B64] pl-3"
                              : ""
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-sm font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                              {FINDING_LABELS[f.agent_name] ?? f.agent_name}
                            </span>
                            <Badge
                              variant={
                                f.status === "ok"
                                  ? "emerald"
                                  : isFinance
                                    ? "copper"
                                    : "amber"
                              }
                            >
                              {f.status}
                            </Badge>
                          </div>
                          <p className="text-xs leading-relaxed text-[#68736B] dark:text-[#A6B2A9]">
                            {f.summary}
                          </p>
                        </div>
                      );
                    })
                  )}
                </CardContent>
              </Card>

              {/* ZONE 02 (CENTER): Purchasing Plan & Budget Allocation */}
              <Card className="flex flex-col justify-between lg:col-span-5">
                <div>
                  <CardHeader>
                    <div>
                      <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#68736B]">
                        Zone 02
                      </span>
                      <h2 className="font-editorial text-2xl text-[#19251F] dark:text-[#F4F1E9]">
                        Purchasing Plan &amp; Allocation
                      </h2>
                    </div>
                    <div className="text-right tabular-nums">
                      <span className="block text-[10px] font-semibold uppercase tracking-[0.06em] text-[#68736B]">
                        Proposal vs. Safe
                      </span>
                      {proposedSpend > safeSpend && (
                        <span className="mr-1.5 text-xs text-[#68736B] line-through">
                          {formatINR(proposedSpend)}
                        </span>
                      )}
                      <span className="text-sm font-semibold text-[#347A58]">
                        {formatINR(safeSpend)}
                      </span>
                    </div>
                  </CardHeader>

                  <CardContent className="space-y-4">
                    {activePlan.items.length === 0 ? (
                      <p className="text-xs text-[#68736B]">
                        No feasible purchase items in this plan.
                      </p>
                    ) : (
                      <div className="overflow-x-auto">
                        <table className="w-full border-collapse text-left text-xs">
                          <thead>
                            <tr className="border-b border-[#D9D7CC] text-[11px] uppercase tracking-[0.04em] text-[#68736B] dark:border-[#2C3B32]">
                              <th className="py-2.5 pr-2 font-semibold">
                                Product
                              </th>
                              <th className="py-2.5 text-right font-semibold">
                                Qty
                              </th>
                              <th className="py-2.5 text-right font-semibold">
                                Cost
                              </th>
                              <th className="py-2.5 text-right font-semibold">
                                Status
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-[#D9D7CC] dark:divide-[#2C3B32]">
                            {activePlan.items.map((item) => {
                              const itemPending = item.status === "pending";
                              const matched = optMeta?.recommended_items?.find(
                                (r) => r.product_id === item.product_id,
                              );
                              return (
                                <tr key={item.id}>
                                  <td className="py-3 pr-2">
                                    <div className="flex items-start gap-2.5">
                                      {itemPending && (
                                        <input
                                          type="checkbox"
                                          checked={!!selectedItems[item.id]}
                                          onChange={(e) =>
                                            setSelectedItems((prev) => ({
                                              ...prev,
                                              [item.id]: e.target.checked,
                                            }))
                                          }
                                          aria-label={`Select ${matched?.product_name ?? item.id}`}
                                          className="mt-0.5 h-4 w-4 rounded border-[#D9D7CC] accent-[#527464]"
                                        />
                                      )}
                                      <div>
                                        <div className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                                          {matched?.product_name ??
                                            `Product ${item.product_id?.slice(0, 6)}`}
                                        </div>
                                        <div className="mt-0.5 text-[11px] text-[#68736B]">
                                          {formatINR(item.unit_price)}/unit ·{" "}
                                          {item.priority_reason}
                                        </div>
                                      </div>
                                    </div>
                                  </td>
                                  <td className="py-3 text-right font-medium text-[#222923] tabular-nums dark:text-[#D9D7CC]">
                                    +{item.recommended_qty}
                                  </td>
                                  <td className="py-3 text-right font-semibold text-[#19251F] tabular-nums dark:text-[#F4F1E9]">
                                    {formatINR(item.line_cost)}
                                  </td>
                                  <td className="py-3 text-right">
                                    <Badge
                                      variant={
                                        item.status === "executed"
                                          ? "emerald"
                                          : item.status === "rejected"
                                            ? "red"
                                            : "amber"
                                      }
                                    >
                                      {item.status}
                                    </Badge>
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>
                    )}

                    {/* Deferred / Trimmed Items */}
                    {optMeta?.unresolved_shortages &&
                      optMeta.unresolved_shortages.length > 0 && (
                        <div className="space-y-2 border-t border-[#D9D7CC] pt-3 dark:border-[#2C3B32]">
                          <p className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#A87835]">
                            Deferred / Trimmed Under Budget Guard
                          </p>
                          {optMeta.unresolved_shortages.map((u) => (
                            <div
                              key={u.product_id}
                              className="rounded border border-[#D9D7CC] bg-[#F4F1E9]/70 px-3 py-2 text-xs dark:border-[#2C3B32] dark:bg-[#121A16]/60"
                            >
                              <div className="flex items-center justify-between font-medium text-[#19251F] dark:text-[#F4F1E9]">
                                <span>{u.product_name}</span>
                                <span className="text-[#A87835] tabular-nums">
                                  Allocated {u.allocated_qty}/
                                  {u.requested_shortage} units
                                </span>
                              </div>
                              <p className="mt-0.5 text-[11px] text-[#68736B]">
                                {u.reason}
                              </p>
                            </div>
                          ))}
                        </div>
                      )}
                  </CardContent>
                </div>

                {/* Capital Allocation Meter */}
                <div className="border-t border-[#D9D7CC] p-5 space-y-3 dark:border-[#2C3B32]">
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-[#68736B]">
                      Deployable Restock Spend
                    </span>
                    <span className="font-semibold text-[#19251F] tabular-nums dark:text-[#F4F1E9]">
                      {formatINR(safeSpend)}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-xs">
                    <span className="text-[#68736B]">
                      Daily Cash Reserve Guard
                    </span>
                    <Badge variant="copper" className="tabular-nums">
                      {formatINR(reserveCash)} Protected
                    </Badge>
                  </div>
                  <div className="flex h-2 w-full overflow-hidden rounded-full bg-[#EBE7DC] dark:bg-[#2C3B32]">
                    <div
                      className="h-full bg-[#527464]"
                      style={{ width: `${allocPct}%` }}
                    />
                    <div
                      className="h-full bg-[#B58B64]"
                      style={{ width: `${reservePct}%` }}
                    />
                  </div>
                  <div className="flex justify-between text-[11px] text-[#68736B] tabular-nums">
                    <span>Allocated ({formatINR(safeSpend)})</span>
                    <span>Reserve ({formatINR(reserveCash)})</span>
                  </div>
                </div>
              </Card>

              {/* ZONE 03 (RIGHT): AI Manager Rationale & Owner Controls */}
              <Card className="flex flex-col justify-between lg:col-span-3">
                <div>
                  <CardHeader>
                    <div>
                      <span className="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#68736B]">
                        Zone 03
                      </span>
                      <h2 className="font-editorial text-2xl text-[#19251F] dark:text-[#F4F1E9]">
                        AI Manager Rationale
                      </h2>
                    </div>
                  </CardHeader>

                  <CardContent className="space-y-4">
                    <div className="rounded-md border border-[#D9D7CC] border-l-2 border-l-[#B58B64] bg-[#F4F1E9]/70 p-4 space-y-2.5 dark:border-[#2C3B32] dark:bg-[#121A16]/70">
                      <div className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.06em] text-[#19251F] dark:text-[#F4F1E9]">
                        <ShieldAlert className="h-3.5 w-3.5 text-[#527464]" />
                        <span>Capital Protection Note</span>
                      </div>
                      <p className="text-xs leading-relaxed text-[#222923] dark:text-[#D9D7CC]">
                        {proposedSpend > safeSpend
                          ? `Procurement proposed ${formatINR(proposedSpend)} across shortages, exceeding your ${formatINR(totalBudget)} budget. To protect the mandatory ${formatINR(reserveCash)} reserve, OR-Tools trimmed lower-velocity items and prioritized essential staples within ${formatINR(safeSpend)}.`
                          : activePlan.narrative_summary ||
                            "All proposed quantities fit safely within your spendable cash budget without breaching your minimum reserve."}
                      </p>
                      {activePlan.narrative_summary &&
                        proposedSpend > safeSpend && (
                          <p className="border-t border-[#D9D7CC] pt-2 text-[11px] leading-relaxed text-[#68736B] dark:border-[#2C3B32]">
                            {activePlan.narrative_summary}
                          </p>
                        )}
                    </div>

                    <div className="text-[11px] text-[#68736B]">
                      Approving updates inventory batches and allocates budget
                      explicitly under your authorization—AI recommendations
                      never auto-execute purchases.
                    </div>
                  </CardContent>
                </div>

                {/* Owner Decision Controls */}
                <div className="border-t border-[#D9D7CC] p-5 space-y-2.5 dark:border-[#2C3B32]">
                  {isPending && (
                    <>
                      {checkedIds.length > 0 && (
                        <Button
                          variant="primary"
                          size="md"
                          className="w-full"
                          disabled={submitting}
                          onClick={() => void handleApprove(true)}
                        >
                          Approve Selected ({checkedIds.length})
                        </Button>
                      )}
                      <Button
                        variant="emerald"
                        size="md"
                        className="w-full"
                        disabled={submitting}
                        onClick={() => void handleApprove(false)}
                      >
                        <ShieldCheck className="h-4 w-4" />
                        {copy.approvePlan} ({formatINR(safeSpend)})
                      </Button>
                      <Button
                        variant="secondary"
                        size="md"
                        className="w-full"
                        disabled={submitting}
                        onClick={() => setShowRejectBox((v) => !v)}
                      >
                        <XCircle className="h-4 w-4 text-[#B6504C]" />
                        {copy.rejectPlan}
                      </Button>
                    </>
                  )}

                  <Button
                    variant="ghost"
                    size="sm"
                    className="w-full"
                    onClick={() => setShowDetails((v) => !v)}
                  >
                    <Eye className="h-3.5 w-3.5" />
                    {showDetails ? "Hide Audit Details" : "Review Audit Details"}
                  </Button>

                  {showRejectBox && isPending && (
                    <div className="space-y-2 rounded-md border border-[#B6504C]/40 bg-[#F4F1E9] p-3 dark:bg-[#121A16]">
                      <input
                        type="text"
                        value={rejectReason}
                        onChange={(e) => setRejectReason(e.target.value)}
                        placeholder="Rejection reason for audit trail..."
                        className="h-9 w-full rounded border border-[#D9D7CC] bg-[#FFFEFA] px-2.5 text-xs text-[#222923] focus:border-[#B6504C] focus:outline-none dark:border-[#2C3B32] dark:bg-[#19251F] dark:text-[#F4F1E9]"
                      />
                      <Button
                        variant="danger"
                        size="sm"
                        className="w-full"
                        disabled={submitting || !rejectReason.trim()}
                        onClick={() => void handleReject()}
                      >
                        Confirm Rejection
                      </Button>
                    </div>
                  )}
                </div>
              </Card>
            </section>

            {/* Expandable Explainable Recommendations & Audit Details */}
            {showDetails && (
              <Card>
                <CardHeader>
                  <div className="flex items-center gap-2">
                    <AlertTriangle className="h-4 w-4 text-[#B58B64]" />
                    <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                      Explainable Recommendations &amp; Audit Metadata
                    </h3>
                  </div>
                  <span className="text-xs text-[#68736B]">
                    Created {formatDateTime(activePlan.created_at)}
                  </span>
                </CardHeader>
                <CardContent className="grid gap-3 md:grid-cols-2">
                  {recs.length === 0 ? (
                    <p className="text-xs text-[#68736B]">
                      No individual recommendation records attached to this run.
                    </p>
                  ) : (
                    recs.map((rec) => (
                      <div
                        key={rec.id}
                        className="rounded-md border border-[#D9D7CC] bg-[#F4F1E9]/40 p-3.5 text-xs dark:border-[#2C3B32] dark:bg-[#121A16]/40"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <Badge variant="copper">{rec.agent_name}</Badge>
                          <Badge
                            variant={
                              rec.approval_required ? "amber" : "neutral"
                            }
                          >
                            {rec.approval_required
                              ? "Approval Required"
                              : "Advisory"}
                          </Badge>
                        </div>
                        <h4 className="mt-2 text-sm font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                          {rec.title}
                        </h4>
                        <p className="mt-1 text-[#68736B] dark:text-[#A6B2A9]">
                          {rec.rationale}
                        </p>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            )}
          </>
        )}
      </div>
    </AppShell>
  );
}
