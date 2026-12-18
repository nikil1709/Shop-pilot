"use client";

import { useEffect, useState } from "react";
import { Sparkles, TrendingUp } from "lucide-react";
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
} from "@/components/ui/primitives";
import { shopPilotApi } from "@/lib/api";
import type { InventoryOverview } from "@/types/api";

export default function DemandPage() {
  const { activeShop, latestRun, runningAnalysis, triggerAnalysis } = useShop();
  const [inventory, setInventory] = useState<InventoryOverview | null>(null);

  useEffect(() => {
    if (!activeShop) return;
    void shopPilotApi
      .getInventoryOverview(activeShop.id)
      .then(setInventory)
      .catch(() => {});
  }, [activeShop]);

  const demandFinding = latestRun?.findings.find(
    (f) => f.agent_name === "demand",
  );
  const signals = demandFinding?.structured_payload?.signals ?? [];

  const gapChart =
    inventory?.products.map((p) => ({
      name: p.name,
      Sellable: p.sellable_stock,
      Shortage: p.shortage_to_target,
    })) ?? [];

  return (
    <AppShell
      title="Demand Intelligence"
      subtitle="Sales velocity, stockout coverage, and explicit no-history fallbacks"
      actions={
        <Button
          variant="emerald"
          size="sm"
          disabled={runningAnalysis || !activeShop}
          onClick={() => void triggerAnalysis()}
        >
          <Sparkles className="h-3.5 w-3.5" />
          Refresh Demand Analysis
        </Button>
      }
    >
      <div className="space-y-6">
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <TrendingUp className="h-4 w-4 text-[#A87835]" />
              <h2 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                Demand Agent Assessment
              </h2>
            </div>
            {demandFinding && (
              <Badge variant="emerald">
                Confidence {Math.round(Number(demandFinding.confidence) * 100)}%
              </Badge>
            )}
          </CardHeader>
          <CardContent className="space-y-4">
            {!demandFinding ? (
              <EmptyState
                title="No Demand Agent run yet"
                description="Run AI Analysis to evaluate sales velocity and stockout urgency across your products."
              />
            ) : (
              <>
                <p className="text-sm leading-relaxed text-[#222923] dark:text-[#D9D7CC]">
                  {demandFinding.summary}
                </p>
                {demandFinding.uncertainty_notes.length > 0 && (
                  <div className="rounded-md border border-[#A87835]/35 bg-[#A87835]/10 p-3 text-xs text-[#7A541F] dark:text-[#DFB985]">
                    <strong>Fallback / Missing History Notes:</strong>{" "}
                    {demandFinding.uncertainty_notes.join(" ")}
                  </div>
                )}
                {signals.length > 0 && (
                  <div className="grid gap-3 md:grid-cols-2">
                    {signals.map((sig, i) => (
                      <div
                        key={i}
                        className="rounded-md border border-[#D9D7CC] bg-[#F4F1E9]/45 p-3 text-xs dark:border-[#2C3B32] dark:bg-[#121A16]/45"
                      >
                        <div className="flex items-center justify-between">
                          <span className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                            {sig.metric_name}: {sig.metric_value}
                          </span>
                          <Badge
                            variant={
                              sig.severity === "critical" ? "red" : "amber"
                            }
                          >
                            {sig.severity}
                          </Badge>
                        </div>
                        <p className="mt-1 text-[#68736B] dark:text-[#A6B2A9]">
                          {sig.detail}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
              Current Stock vs. Replenishment Gap
            </h3>
          </CardHeader>
          <CardContent className="h-72">
            {gapChart.length === 0 ? (
              <EmptyState
                title="No products loaded"
                description="Add products to view replenishment gap analytics."
              />
            ) : (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={gapChart}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#D9D7CC" />
                  <XAxis dataKey="name" tick={{ fontSize: 11, fill: "#68736B" }} />
                  <YAxis tick={{ fontSize: 11, fill: "#68736B" }} />
                  <Tooltip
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
                    dataKey="Sellable"
                    stackId="a"
                    fill="#527464"
                    radius={[0, 0, 0, 0]}
                  />
                  <Bar
                    dataKey="Shortage"
                    stackId="a"
                    fill="#B58B64"
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
