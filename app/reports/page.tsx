"use client";

import { Download, FileBarChart2, Printer } from "lucide-react";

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
import { formatDateTime, formatINR } from "@/lib/utils";

export default function ReportsPage() {
  const { activeShop, dashboard, latestRun, actionPlans } = useShop();

  function handleExportJson() {
    if (!activeShop || !dashboard) return;
    const blob = new Blob(
      [
        JSON.stringify(
          {
            shop: activeShop,
            dashboard,
            latest_analysis: latestRun,
            action_plans: actionPlans,
          },
          null,
          2,
        ),
      ],
      { type: "application/json" },
    );
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `shoppilot-report-${activeShop.name.toLowerCase().replace(/\s+/g, "-")}.json`;
    a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <AppShell
      title="Executive Store Reports"
      subtitle="Audit-ready financial, inventory, and AI action plan summary"
      actions={
        <>
          <Button
            variant="secondary"
            size="sm"
            onClick={() => window.print()}
          >
            <Printer className="h-3.5 w-3.5" />
            Print Report
          </Button>
          <Button
            variant="primary"
            size="sm"
            disabled={!dashboard}
            onClick={handleExportJson}
          >
            <Download className="h-3.5 w-3.5" />
            Export JSON
          </Button>
        </>
      }
    >
      {!dashboard ? (
        <EmptyState
          title="No store report available"
          description="Select or seed an active shop to generate financial and AI reports."
        />
      ) : (
        <div className="space-y-6">
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <FileBarChart2 className="h-4 w-4 text-[#527464]" />
                <h2 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                  Financial &amp; Budget Statement ({activeShop?.name})
                </h2>
              </div>
              <Badge variant="neutral">As of {dashboard.as_of_date}</Badge>
            </CardHeader>
            <CardContent className="grid gap-4 text-xs sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <span className="text-[#68736B]">Period Revenue</span>
                <p className="font-editorial mt-1 text-2xl text-[#19251F] tabular-nums dark:text-[#F4F1E9]">
                  {formatINR(dashboard.finance_summary.revenue)}
                </p>
              </div>
              <div>
                <span className="text-[#68736B]">Cost of Goods Sold</span>
                <p className="font-editorial mt-1 text-2xl text-[#19251F] tabular-nums dark:text-[#F4F1E9]">
                  {formatINR(dashboard.finance_summary.cogs)}
                </p>
              </div>
              <div>
                <span className="text-[#68736B]">Estimated Net Profit</span>
                <p className="font-editorial mt-1 text-2xl text-[#347A58] tabular-nums">
                  {formatINR(dashboard.finance_summary.estimated_net_profit)}
                </p>
              </div>
              <div>
                <span className="text-[#68736B]">Spendable Cash Budget</span>
                <p className="font-editorial mt-1 text-2xl text-[#527464] tabular-nums">
                  {formatINR(
                    dashboard.finance_summary.spendable_procurement_budget,
                  )}
                </p>
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                Action Plan Audit History
              </h3>
              <Badge variant="neutral">{actionPlans.length} plan(s)</Badge>
            </CardHeader>
            <CardContent className="divide-y divide-[#D9D7CC] text-xs dark:divide-[#2C3B32]">
              {actionPlans.length === 0 ? (
                <p className="text-[#68736B]">No action plans generated yet.</p>
              ) : (
                actionPlans.map((plan) => (
                  <div
                    key={plan.id}
                    className="flex flex-wrap items-center justify-between gap-2 py-3 first:pt-0 last:pb-0"
                  >
                    <div>
                      <span className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                        Plan {plan.id.slice(0, 8)}
                      </span>
                      <span className="ml-2 text-[#68736B]">
                        {formatDateTime(plan.created_at)}
                      </span>
                    </div>
                    <div className="flex items-center gap-2 tabular-nums">
                      <span>
                        Proposed {formatINR(plan.total_proposed_spend)} →
                        Feasible {formatINR(plan.feasible_spend)}
                      </span>
                      <Badge
                        variant={
                          plan.status === "executed"
                            ? "emerald"
                            : plan.status === "rejected"
                              ? "red"
                              : "amber"
                        }
                      >
                        {plan.status}
                      </Badge>
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
