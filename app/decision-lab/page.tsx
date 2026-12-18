"use client";

import { useCallback, useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { FlaskConical, Play, ShieldCheck } from "lucide-react";

const DigitalTwinR3F = dynamic(
  () =>
    import("@/components/three/digital-twin-r3f").then(
      (mod) => mod.DigitalTwinR3F,
    ),
  { ssr: false },
);
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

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
import { formatDateTime, formatINR } from "@/lib/utils";
import type { Product, SimulationResponse } from "@/types/api";

export default function DecisionLabPage() {
  const { activeShop, dashboard, language } = useShop();
  const copy = UI_COPY[language];

  const [products, setProducts] = useState<Product[]>([]);
  const [history, setHistory] = useState<SimulationResponse[]>([]);
  const [result, setResult] = useState<SimulationResponse | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [scenarioName, setScenarioName] = useState("Cash-Safe Restock What-If");
  const [totalBudget, setTotalBudget] = useState(5000);
  const [cashReserve, setCashReserve] = useState(500);
  const [demandMultiplier, setDemandMultiplier] = useState(1.0);
  const [horizonDays, setHorizonDays] = useState(14);
  const [priorities, setPriorities] = useState<Record<string, number>>({});
  const [discounts, setDiscounts] = useState<Record<string, string>>({});

  const loadLab = useCallback(async () => {
    if (!activeShop) return;
    try {
      const [prods, sims] = await Promise.all([
        shopPilotApi.listProducts(activeShop.id),
        shopPilotApi.listSimulations(activeShop.id),
      ]);
      setProducts(prods);
      setHistory(sims);
      if (sims[0] && !result) {
        setResult(sims[0]);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load Decision Lab.",
      );
    }
  }, [activeShop, result]);

  useEffect(() => {
    void loadLab();
  }, [loadLab]);

  useEffect(() => {
    if (dashboard?.finance_summary.budget_configured) {
      setTotalBudget(Number(dashboard.finance_summary.total_budget));
      setCashReserve(Number(dashboard.finance_summary.minimum_cash_reserve));
    }
  }, [dashboard]);

  async function handleSimulate(e: React.FormEvent) {
    e.preventDefault();
    if (!activeShop) return;
    setRunning(true);
    setError(null);
    try {
      const sim = await shopPilotApi.runSimulation(activeShop.id, {
        name: scenarioName.trim() || "What-If Scenario",
        total_budget: totalBudget.toFixed(2),
        minimum_cash_reserve: cashReserve.toFixed(2),
        demand_multiplier: demandMultiplier.toFixed(2),
        horizon_days: horizonDays,
        product_priorities: priorities,
        discount_percentages: discounts,
      });
      setResult(sim);
      await loadLab();
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to run simulation.",
      );
    } finally {
      setRunning(false);
    }
  }

  const comparisonChart = result
    ? [
        {
          name: "Procurement Spend",
          Baseline: Number(result.spending_comparison.baseline_spend),
          Simulated: Number(result.spending_comparison.simulated_spend),
        },
        {
          name: "Remaining Budget",
          Baseline: Number(
            result.spending_comparison.baseline_remaining_budget,
          ),
          Simulated: Number(
            result.spending_comparison.simulated_remaining_budget,
          ),
        },
        {
          name: "Remaining Total Cash",
          Baseline: Number(result.baseline_plan.remaining_total_cash),
          Simulated: Number(
            result.spending_comparison.simulated_remaining_total_cash,
          ),
        },
      ]
    : [];

  return (
    <AppShell
      title="Business Decision Lab"
      subtitle="Interactive what-if simulator powered by Google OR-Tools"
    >
      <div className="space-y-6">
        {/* Strict Non-Mutation Banner */}
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-[#D9D7CC] border-l-2 border-l-[#B58B64] bg-[#FFFEFA] px-4 py-3 text-xs font-medium text-[#222923] dark:border-[#2C3B32] dark:bg-[#19251F] dark:text-[#F4F1E9]">
          <div className="flex items-center gap-2">
            <ShieldCheck className="h-4 w-4 text-[#527464]" />
            <span>{copy.simulationBanner}</span>
          </div>
          <Badge variant="copper">Read-Only Sandbox</Badge>
        </div>

        {error && <ErrorBanner message={error} />}

        <div className="grid gap-6 lg:grid-cols-12">
          {/* Controls Panel */}
          <Card className="lg:col-span-5">
            <CardHeader>
              <div className="flex items-center gap-2">
                <FlaskConical className="h-4 w-4 text-[#527464]" />
                <h2 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                  Scenario Parameters
                </h2>
              </div>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleSimulate} className="space-y-4 text-xs">
                <div>
                  <label className="font-medium text-[#222923] dark:text-[#D9D7CC]">
                    Scenario Name
                  </label>
                  <input
                    value={scenarioName}
                    onChange={(e) => setScenarioName(e.target.value)}
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-[#222923] focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16] dark:text-[#F4F1E9]"
                  />
                </div>

                <div>
                  <div className="flex justify-between font-medium">
                    <span>Available Purchasing Budget</span>
                    <span className="font-semibold text-[#527464] tabular-nums">
                      {formatINR(totalBudget)}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={500}
                    max={15000}
                    step={250}
                    value={totalBudget}
                    onChange={(e) => setTotalBudget(Number(e.target.value))}
                    className="mt-1.5 w-full accent-[#527464]"
                  />
                </div>

                <div>
                  <div className="flex justify-between font-medium">
                    <span>Required Cash Reserve</span>
                    <span className="font-semibold text-[#A87835] tabular-nums">
                      {formatINR(cashReserve)}
                    </span>
                  </div>
                  <input
                    type="range"
                    min={0}
                    max={5000}
                    step={100}
                    value={cashReserve}
                    onChange={(e) => setCashReserve(Number(e.target.value))}
                    className="mt-1.5 w-full accent-[#B58B64]"
                  />
                </div>

                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <div className="flex justify-between font-medium">
                      <span>Demand Multiplier</span>
                      <span className="tabular-nums">
                        {demandMultiplier.toFixed(2)}x
                      </span>
                    </div>
                    <input
                      type="range"
                      min={0.5}
                      max={2.5}
                      step={0.1}
                      value={demandMultiplier}
                      onChange={(e) =>
                        setDemandMultiplier(Number(e.target.value))
                      }
                      className="mt-1.5 w-full accent-[#527464]"
                    />
                  </div>
                  <div>
                    <div className="flex justify-between font-medium">
                      <span>Horizon</span>
                      <span className="tabular-nums">{horizonDays} days</span>
                    </div>
                    <input
                      type="range"
                      min={7}
                      max={30}
                      step={1}
                      value={horizonDays}
                      onChange={(e) => setHorizonDays(Number(e.target.value))}
                      className="mt-1.5 w-full accent-[#527464]"
                    />
                  </div>
                </div>

                {products.length > 0 && (
                  <div className="space-y-2 rounded-md border border-[#D9D7CC] bg-[#F4F1E9]/60 p-3 dark:border-[#2C3B32] dark:bg-[#121A16]">
                    <div className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                      Product Priority Boost &amp; Promo Discount (%)
                    </div>
                    {products.map((p) => (
                      <div
                        key={p.id}
                        className="grid grid-cols-12 items-center gap-2"
                      >
                        <span className="col-span-5 truncate font-medium">
                          {p.name}
                        </span>
                        <input
                          type="number"
                          min={1}
                          max={50}
                          placeholder="Priority"
                          value={priorities[p.id] ?? ""}
                          onChange={(e) => {
                            const val = Number(e.target.value);
                            setPriorities((prev) => {
                              const next = { ...prev };
                              if (val > 0) next[p.id] = val;
                              else delete next[p.id];
                              return next;
                            });
                          }}
                          className="col-span-4 h-8 rounded border border-[#D9D7CC] bg-[#FFFEFA] px-2 dark:border-[#2C3B32] dark:bg-[#19251F]"
                        />
                        <input
                          type="number"
                          min={0}
                          max={50}
                          placeholder="Disc %"
                          value={discounts[p.id] ?? ""}
                          onChange={(e) => {
                            const val = e.target.value;
                            setDiscounts((prev) => {
                              const next = { ...prev };
                              if (val) next[p.id] = val;
                              else delete next[p.id];
                              return next;
                            });
                          }}
                          className="col-span-3 h-8 rounded border border-[#D9D7CC] bg-[#FFFEFA] px-2 dark:border-[#2C3B32] dark:bg-[#19251F]"
                        />
                      </div>
                    ))}
                  </div>
                )}

                <Button
                  type="submit"
                  variant="emerald"
                  className="w-full"
                  disabled={running || !activeShop}
                >
                  <Play className="h-4 w-4" />
                  {running ? "Solving Scenario..." : "Run What-If Simulation"}
                </Button>
              </form>
            </CardContent>
          </Card>

          {/* Results Panel */}
          <div className="space-y-6 lg:col-span-7">
            {!result ? (
              <EmptyState
                title="Adjust sliders and run a simulation"
                description="Compare baseline vs. simulated spending, stock coverage days, and stockout risks without changing real shop records."
              />
            ) : (
              <>
                <DigitalTwinR3F
                  items={result.product_projections.map((p) => ({
                    productId: p.product_id,
                    name: p.product_name,
                    currentStock: p.current_stock,
                    purchaseQty: p.recommended_purchase_qty,
                    risk: p.stockout_risk,
                  }))}
                />

                <Card>
                  <CardHeader>
                    <div>
                      <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                        {result.name}
                      </h3>
                      <p className="text-xs text-[#68736B] tabular-nums">
                        Spend delta:{" "}
                        {formatINR(result.spending_comparison.spend_delta)}
                      </p>
                    </div>
                    <Badge
                      variant={
                        result.simulated_plan.feasible ? "emerald" : "red"
                      }
                    >
                      {result.simulated_plan.status}
                    </Badge>
                  </CardHeader>
                  <CardContent className="h-60">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={comparisonChart}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#D9D7CC" />
                        <XAxis
                          dataKey="name"
                          tick={{ fontSize: 11, fill: "#68736B" }}
                        />
                        <YAxis tick={{ fontSize: 11, fill: "#68736B" }} />
                        <Tooltip
                          formatter={(v: number) => formatINR(v)}
                          contentStyle={{
                            borderRadius: 6,
                            borderColor: "#D9D7CC",
                            backgroundColor: "#FFFEFA",
                            color: "#222923",
                            fontSize: 12,
                          }}
                        />
                        <Legend wrapperStyle={{ fontSize: 12 }} />
                        <Bar
                          dataKey="Baseline"
                          fill="#19251F"
                          radius={[4, 4, 0, 0]}
                        />
                        <Bar
                          dataKey="Simulated"
                          fill="#527464"
                          radius={[4, 4, 0, 0]}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  </CardContent>
                </Card>

                <Card>
                  <CardHeader>
                    <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                      Simulated Purchase Plan &amp; Stock Coverage
                    </h3>
                    <Badge variant="copper" className="tabular-nums">
                      {formatINR(result.simulated_plan.total_spend)} Spend
                    </Badge>
                  </CardHeader>
                  <CardContent className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead>
                        <tr className="border-b border-[#D9D7CC] text-[11px] uppercase tracking-[0.04em] text-[#68736B] dark:border-[#2C3B32]">
                          <th className="pb-2.5 font-semibold">Product</th>
                          <th className="pb-2.5 text-right font-semibold">
                            Current
                          </th>
                          <th className="pb-2.5 text-right font-semibold">
                            Sim Buy
                          </th>
                          <th className="pb-2.5 text-right font-semibold">
                            Post-Order
                          </th>
                          <th className="pb-2.5 text-right font-semibold">
                            Cover
                          </th>
                          <th className="pb-2.5 text-right font-semibold">
                            Risk
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#D9D7CC] dark:divide-[#2C3B32]">
                        {result.product_projections.map((proj) => (
                          <tr key={proj.product_id}>
                            <td className="py-2.5 font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                              {proj.product_name}
                              {Number(proj.applied_discount_pct) > 0 && (
                                <span className="ml-1.5 text-[11px] font-normal text-[#B58B64]">
                                  (-{proj.applied_discount_pct}%)
                                </span>
                              )}
                            </td>
                            <td className="py-2.5 text-right tabular-nums">
                              {proj.current_stock}
                            </td>
                            <td className="py-2.5 text-right font-semibold text-[#347A58] tabular-nums">
                              +{proj.recommended_purchase_qty}
                            </td>
                            <td className="py-2.5 text-right tabular-nums">
                              {proj.projected_post_order_stock}
                            </td>
                            <td className="py-2.5 text-right tabular-nums">
                              {proj.estimated_stock_coverage_days !== null
                                ? `${proj.estimated_stock_coverage_days}d`
                                : "—"}
                            </td>
                            <td className="py-2.5 text-right">
                              <Badge
                                variant={
                                  proj.stockout_risk === "high"
                                    ? "red"
                                    : proj.stockout_risk === "medium"
                                      ? "amber"
                                      : "emerald"
                                }
                              >
                                {proj.stockout_risk}
                              </Badge>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>

                    <div className="mt-4 space-y-1.5 rounded-md border border-[#D9D7CC] bg-[#F4F1E9]/60 p-3 text-xs dark:border-[#2C3B32] dark:bg-[#121A16]">
                      <div className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                        Explicit Assumptions
                      </div>
                      {result.assumptions.map((a, i) => (
                        <p key={i} className="text-[#68736B] dark:text-[#A6B2A9]">
                          • {a}
                        </p>
                      ))}
                    </div>
                  </CardContent>
                </Card>

                {history.length > 0 && (
                  <Card>
                    <CardHeader>
                      <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                        Saved Simulation Runs
                      </h3>
                    </CardHeader>
                    <CardContent className="divide-y divide-[#D9D7CC] text-xs dark:divide-[#2C3B32]">
                      {history.slice(0, 5).map((sim) => (
                        <button
                          key={sim.id}
                          type="button"
                          onClick={() => setResult(sim)}
                          className="flex w-full items-center justify-between py-2.5 text-left hover:text-[#527464] first:pt-0 last:pb-0"
                        >
                          <span className="font-medium text-[#19251F] dark:text-[#F4F1E9]">
                            {sim.name}
                          </span>
                          <span className="text-[#68736B] tabular-nums">
                            {formatINR(sim.simulated_plan.total_spend)} ·{" "}
                            {formatDateTime(sim.created_at)}
                          </span>
                        </button>
                      ))}
                    </CardContent>
                  </Card>
                )}
              </>
            )}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
