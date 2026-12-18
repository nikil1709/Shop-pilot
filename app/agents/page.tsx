"use client";

import { useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { motion, useReducedMotion } from "framer-motion";
import {
  ArrowRight,
  Bot,
  Boxes,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  IndianRupee,
  Megaphone,
  PackageCheck,
  Sparkles,
  TrendingUp,
} from "lucide-react";

import { AppShell } from "@/components/layout/app-shell";
import { useShop } from "@/components/providers/shop-provider";
import type {
  NetworkNodeId,
  NetworkNodeMeta,
} from "@/components/three/agent-network-r3f";
import {
  Badge,
  Button,
  ButtonLink,
  Card,
  CardContent,
  CardHeader,
  EmptyState,
  ErrorBanner,
  Skeleton,
} from "@/components/ui/primitives";
import { UI_COPY } from "@/lib/i18n";
import { formatDateTime, formatINR } from "@/lib/utils";
import type { AgentFinding } from "@/types/api";

const AgentNetworkR3F = dynamic(
  () =>
    import("@/components/three/agent-network-r3f").then(
      (mod) => mod.AgentNetworkR3F,
    ),
  {
    ssr: false,
    loading: () => (
      <div className="flex h-[380px] items-center justify-center rounded-lg border border-[#2C3B32] bg-[#19251F] text-xs text-[#A6B2A9]">
        Loading Interactive Coordination Network...
      </div>
    ),
  },
);

const AGENT_META: Record<
  AgentFinding["agent_name"],
  {
    title: string;
    subtitle: string;
    icon: typeof Boxes;
  }
> = {
  inventory: {
    title: "Inventory Agent",
    subtitle: "Shortages, overstock & expiry risk",
    icon: Boxes,
  },
  finance: {
    title: "Finance Agent",
    subtitle: "Budget cap & cash reserve guard",
    icon: IndianRupee,
  },
  demand: {
    title: "Demand Agent",
    subtitle: "Velocity ranking & no-history fallback",
    icon: TrendingUp,
  },
  procurement: {
    title: "Procurement Agent",
    subtitle: "Supplier offers, MOQs & pack sizes",
    icon: PackageCheck,
  },
  marketing: {
    title: "Marketing Agent",
    subtitle: "Expiry clearance & overstock promos",
    icon: Megaphone,
  },
  central_manager: {
    title: "Central AI Manager",
    subtitle: "Conflict synthesis & OR-Tools handoff",
    icon: Bot,
  },
};

export default function AgentsCommandCenterPage() {
  const {
    activeShop,
    dashboard,
    analyses,
    latestRun,
    loading,
    runningAnalysis,
    error,
    language,
    refreshWorkspace,
    triggerAnalysis,
  } = useShop();

  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [selectedNodeId, setSelectedNodeId] =
    useState<NetworkNodeId>("central_manager");
  const reduceMotion = useReducedMotion();
  const copy = UI_COPY[language];

  const findingsByName = new Map(
    (latestRun?.findings ?? []).map((f) => [f.agent_name, f]),
  );
  const centralFinding = findingsByName.get("central_manager");
  const specialistOrder: Array<AgentFinding["agent_name"]> = [
    "inventory",
    "demand",
    "procurement",
    "finance",
    "marketing",
  ];

  /* Cohesive Olive Atelier agent palette (sage, olive, stone, slate-teal, copper) */
  const networkNodes: NetworkNodeMeta[] = [
    {
      id: "central_manager",
      label: "Central AI Manager",
      status: latestRun?.status ?? "ready",
      metric: latestRun?.action_plan
        ? formatINR(latestRun.action_plan.feasible_spend)
        : "Coordinator",
      color: "#B58B64",
      pos: [0, 0.35, 0],
    },
    {
      id: "inventory",
      label: "Inventory Agent",
      status: findingsByName.get("inventory")?.status ?? "ready",
      metric:
        findingsByName.get("inventory")?.status === "ok"
          ? `${dashboard?.inventory_kpis.low_stock_products_count ?? 0} low · ${dashboard?.inventory_kpis.expiring_soon_products_count ?? 0} expiring`
          : "Awaiting run",
      color: "#527464",
      pos: [-3.1, 0.25, 1.1],
    },
    {
      id: "demand",
      label: "Demand Agent",
      status: findingsByName.get("demand")?.status ?? "ready",
      metric: findingsByName.get("demand")?.status ?? "Ready",
      color: "#567C8B",
      pos: [-2.0, 0.45, -2.5],
    },
    {
      id: "procurement",
      label: "Procurement Agent",
      status: findingsByName.get("procurement")?.status ?? "ready",
      metric: latestRun?.action_plan
        ? formatINR(latestRun.action_plan.feasible_spend)
        : "OR-Tools ready",
      color: "#6C8B7C",
      pos: [2.0, 0.45, -2.5],
    },
    {
      id: "finance",
      label: "Finance Agent",
      status: findingsByName.get("finance")?.status ?? "ready",
      metric: dashboard
        ? `Reserve ${formatINR(dashboard.finance_summary.minimum_cash_reserve)}`
        : "Cash guard",
      color: "#B58B64",
      pos: [3.1, 0.25, 1.1],
    },
    {
      id: "marketing",
      label: "Marketing Agent",
      status: findingsByName.get("marketing")?.status ?? "ready",
      metric: `${(latestRun?.recommendations ?? []).filter((r) => r.agent_name === "marketing").length} promo(s)`,
      color: "#A87835",
      pos: [0, 0.55, 3.0],
    },
  ];
  const selectedFinding = findingsByName.get(selectedNodeId);

  return (
    <AppShell
      title="AI Workforce Command Center"
      subtitle="Live 6-agent LangGraph orchestration validated by deterministic OR-Tools"
      actions={
        <>
          <ButtonLink href="/decision-war-room" variant="secondary" size="sm">
            Open Decision War Room
            <ArrowRight className="h-3.5 w-3.5" />
          </ButtonLink>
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
        {error && (
          <ErrorBanner message={error} onRetry={() => void refreshWorkspace()} />
        )}

        {/* Interactive 3D Coordination Graph */}
        <AgentNetworkR3F
          nodes={networkNodes}
          selectedId={selectedNodeId}
          onSelect={(id) => {
            setSelectedNodeId(id);
            setExpanded((prev) => ({ ...prev, [id]: true }));
          }}
        />

        {/* Selected Node Inspection Panel */}
        <Card className="border-l-2 border-l-[#527464]">
          <CardHeader>
            <div className="flex items-center gap-2.5">
              <Bot className="h-4 w-4 text-[#527464]" />
              <h3 className="text-sm font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                Inspected Node:{" "}
                {AGENT_META[selectedNodeId]?.title ?? "Central AI Manager"}
              </h3>
            </div>
            <Badge variant={selectedFinding?.status === "ok" ? "emerald" : "copper"}>
              {selectedFinding?.status ?? "Ready"}
            </Badge>
          </CardHeader>
          <CardContent className="text-xs leading-relaxed text-[#68736B] dark:text-[#A6B2A9] sm:text-sm">
            {selectedFinding?.summary ??
              "Click 'Run AI Analysis' above to populate live database findings for this agent."}
          </CardContent>
        </Card>

        {/* Central AI Manager Coordinating Anchor */}
        <div className="rounded-lg border border-[#2C3B32] bg-[#19251F] p-6 text-[#F4F1E9]">
          <div className="flex flex-col justify-between gap-5 lg:flex-row lg:items-center">
            <div className="flex items-start gap-4">
              <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-md border border-[#B58B64]/40 bg-[#2C3B32] text-[#B58B64]">
                <Bot className="h-5 w-5" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <h2 className="font-editorial text-2xl text-[#FFFEFA]">
                    Central AI Manager
                  </h2>
                  {latestRun ? (
                    <Badge
                      variant={
                        latestRun.status === "completed"
                          ? "emerald"
                          : latestRun.status === "partial_failure"
                            ? "amber"
                            : "red"
                      }
                    >
                      Run: {latestRun.status}
                    </Badge>
                  ) : (
                    <Badge variant="neutral">Awaiting First Run</Badge>
                  )}
                  {latestRun?.action_plan && (
                    <Badge variant="copper">
                      Plan Status: {latestRun.action_plan.status}
                    </Badge>
                  )}
                </div>
                <p className="mt-2 max-w-3xl text-sm leading-relaxed text-[#C2CCC5]">
                  {latestRun?.action_plan?.narrative_summary ||
                    centralFinding?.summary ||
                    "Run an analysis to coordinate Inventory, Demand, Procurement, Finance, and Marketing on a single consistent store snapshot."}
                </p>
              </div>
            </div>

            {latestRun?.action_plan && (
              <div className="flex shrink-0 flex-wrap gap-4 rounded-md border border-[#2C3B32] bg-[#121A16] px-4 py-3 text-xs tabular-nums">
                <div>
                  <div className="text-[#A6B2A9]">Proposed</div>
                  <div className="mt-0.5 text-base font-semibold text-[#E59E9B]">
                    {formatINR(latestRun.action_plan.total_proposed_spend)}
                  </div>
                </div>
                <div className="border-l border-[#2C3B32] pl-4">
                  <div className="text-[#A6B2A9]">Safe Feasible</div>
                  <div className="mt-0.5 text-base font-semibold text-[#9CC1AE]">
                    {formatINR(latestRun.action_plan.feasible_spend)}
                  </div>
                </div>
                <div className="border-l border-[#2C3B32] pl-4">
                  <div className="text-[#A6B2A9]">Cash Left</div>
                  <div className="mt-0.5 text-base font-semibold text-[#FFFEFA]">
                    {formatINR(latestRun.action_plan.remaining_cash)}
                  </div>
                </div>
              </div>
            )}
          </div>

          <div className="mt-5 border-t border-[#2C3B32] pt-4">
            <div className="mb-2.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-[#A6B2A9]">
              Coordinated Information Flow
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              {[
                "Inventory (Shortages)",
                "Demand (Urgency)",
                "Procurement (Offers)",
                "Finance (Reserve Cap)",
                "Central Manager + OR-Tools",
                "Owner Sign-Off",
              ].map((stage, i, arr) => (
                <div key={stage} className="flex items-center gap-2">
                  <span className="rounded border border-[#2C3B32] bg-[#2C3B32]/70 px-2.5 py-1 font-medium text-[#F4F1E9]">
                    {stage}
                  </span>
                  {i < arr.length - 1 && (
                    <ArrowRight className="h-3.5 w-3.5 text-[#B58B64]" />
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>

        {/* Five Specialist Agent Panels */}
        {loading && !latestRun ? (
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-56" />
            ))}
          </div>
        ) : !latestRun ? (
          <EmptyState
            title="No AI analysis run yet"
            description="Launch your 6-agent workforce to analyze real stock shortages, expiry risks, demand, and cash constraints."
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
          <div className="grid gap-5 md:grid-cols-2 xl:grid-cols-3">
            {specialistOrder.map((agentName, idx) => {
              const meta = AGENT_META[agentName];
              const finding = findingsByName.get(agentName);
              const Icon = meta.icon;
              const isOpen = !!expanded[agentName];
              const signals = finding?.structured_payload?.signals ?? [];

              return (
                <motion.div
                  key={agentName}
                  initial={reduceMotion ? false : { opacity: 0, y: 8 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.2, delay: idx * 0.03 }}
                >
                  <Card
                    className={`flex h-full flex-col justify-between ${
                      agentName === "finance" ? "border-l-2 border-l-[#B58B64]" : ""
                    }`}
                  >
                    <div>
                      <CardHeader>
                        <div className="flex items-center gap-3">
                          <span className="inline-flex h-9 w-9 items-center justify-center rounded-md border border-[#D9D7CC] bg-[#F4F1E9] text-[#527464] dark:border-[#2C3B32] dark:bg-[#2C3B32]">
                            <Icon className="h-4 w-4" />
                          </span>
                          <div>
                            <h3 className="text-sm font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                              {meta.title}
                            </h3>
                            <p className="text-xs text-[#68736B]">
                              {meta.subtitle}
                            </p>
                          </div>
                        </div>
                        <Badge
                          variant={
                            finding?.status === "ok"
                              ? "emerald"
                              : finding?.status === "partial"
                                ? "amber"
                                : "red"
                          }
                        >
                          {finding?.status ?? "missing"}
                        </Badge>
                      </CardHeader>

                      <CardContent className="space-y-3">
                        <p className="text-xs leading-relaxed text-[#222923] dark:text-[#D9D7CC] sm:text-sm">
                          {finding?.summary ?? "No finding recorded."}
                        </p>

                        {finding && (
                          <div className="flex flex-wrap items-center gap-2 text-[11px]">
                            <Badge variant="copper">
                              Confidence:{" "}
                              {Math.round(Number(finding.confidence) * 100)}%
                            </Badge>
                            {finding.evidence.length > 0 && (
                              <Badge variant="neutral">
                                {finding.evidence.length} verified fact(s)
                              </Badge>
                            )}
                            {finding.missing_data.length > 0 && (
                              <Badge variant="amber">
                                {finding.missing_data.length} missing note(s)
                              </Badge>
                            )}
                          </div>
                        )}

                        {signals.length > 0 && (
                          <div className="space-y-1.5">
                            {signals.slice(0, 2).map((sig, i) => (
                              <div
                                key={i}
                                className="rounded border border-[#D9D7CC] bg-[#F4F1E9]/60 px-3 py-2 text-xs dark:border-[#2C3B32] dark:bg-[#121A16]/60"
                              >
                                <span className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                                  {sig.metric_name}: {sig.metric_value}
                                </span>
                                <p className="mt-0.5 text-[#68736B]">
                                  {sig.detail}
                                </p>
                              </div>
                            ))}
                          </div>
                        )}

                        {isOpen && finding && (
                          <div className="space-y-2 rounded border border-[#D9D7CC] bg-[#F4F1E9] p-3 text-xs dark:border-[#2C3B32] dark:bg-[#121A16]">
                            <div className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                              Supporting Database Evidence
                            </div>
                            {finding.evidence.length === 0 ? (
                              <p className="text-[#68736B]">
                                No direct row citations attached.
                              </p>
                            ) : (
                              <ul className="space-y-1 text-[#68736B] dark:text-[#A6B2A9]">
                                {finding.evidence.map((ev, idxEv) => (
                                  <li key={idxEv}>
                                    • [{ev.entity_type}] {ev.fact}
                                  </li>
                                ))}
                              </ul>
                            )}
                            {finding.uncertainty_notes.length > 0 && (
                              <div className="pt-1 text-[#A87835]">
                                Uncertainty:{" "}
                                {finding.uncertainty_notes.join(" ")}
                              </div>
                            )}
                          </div>
                        )}
                      </CardContent>
                    </div>

                    <div className="border-t border-[#D9D7CC] px-5 py-3 dark:border-[#2C3B32]">
                      <button
                        type="button"
                        onClick={() =>
                          setExpanded((prev) => ({
                            ...prev,
                            [agentName]: !prev[agentName],
                          }))
                        }
                        className="inline-flex items-center gap-1.5 text-xs font-medium text-[#527464] hover:text-[#3D5D4E]"
                      >
                        {isOpen ? (
                          <>
                            Hide Supporting Figures
                            <ChevronUp className="h-3.5 w-3.5" />
                          </>
                        ) : (
                          <>
                            Inspect Evidence & Figures
                            <ChevronDown className="h-3.5 w-3.5" />
                          </>
                        )}
                      </button>
                    </div>
                  </Card>
                </motion.div>
              );
            })}
          </div>
        )}

        {/* Analysis Execution Timeline */}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Clock className="h-4 w-4 text-[#68736B]" />
              <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                Analysis Execution Timeline
              </h3>
            </div>
            <Badge variant="neutral">{analyses.length} recorded run(s)</Badge>
          </CardHeader>
          <CardContent className="divide-y divide-[#D9D7CC] dark:divide-[#2C3B32]">
            {analyses.length === 0 ? (
              <p className="text-xs text-[#68736B]">No runs recorded yet.</p>
            ) : (
              analyses.slice(0, 6).map((run) => (
                <div
                  key={run.id}
                  className="flex flex-wrap items-center justify-between gap-2 py-3 text-xs first:pt-0 last:pb-0"
                >
                  <div className="flex items-center gap-2.5">
                    <CheckCircle2 className="h-4 w-4 text-[#347A58]" />
                    <div>
                      <span className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                        Snapshot {run.snapshot_hash?.slice(0, 10) ?? "—"}
                      </span>
                      <span className="ml-2 text-[#68736B]">
                        {formatDateTime(run.created_at)}
                      </span>
                    </div>
                  </div>
                  <div className="flex items-center gap-2">
                    <Badge
                      variant={
                        run.status === "completed" ? "emerald" : "amber"
                      }
                    >
                      {run.status}
                    </Badge>
                    {run.action_plan && (
                      <Badge variant="copper" className="tabular-nums">
                        Feasible {formatINR(run.action_plan.feasible_spend)}
                      </Badge>
                    )}
                    <Link
                      href="/decision-war-room"
                      className="font-medium text-[#527464] hover:text-[#3D5D4E] hover:underline"
                    >
                      Review →
                    </Link>
                  </div>
                </div>
              ))
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
