"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  ShieldAlert,
  Sparkles,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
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
  ButtonLink,
  Card,
  CardContent,
  CardHeader,
  EmptyState,
  ErrorBanner,
  Skeleton,
} from "@/components/ui/primitives";
import { shopPilotApi } from "@/lib/api";
import { UI_COPY } from "@/lib/i18n";
import { formatDate, formatDateTime, formatINR } from "@/lib/utils";
import type { InventoryOverview } from "@/types/api";

export default function DashboardPage() {
  const {
    activeShop,
    dashboard,
    latestRun,
    loading,
    runningAnalysis,
    error,
    language,
    refreshWorkspace,
    triggerAnalysis,
  } = useShop();

  const [inventory, setInventory] = useState<InventoryOverview | null>(null);
  const copy = UI_COPY[language];

  useEffect(() => {
    if (!activeShop) return;
    void shopPilotApi
      .getInventoryOverview(activeShop.id)
      .then(setInventory)
      .catch(() => {});
  }, [activeShop, dashboard]);

  const inventoryChartData =
    inventory?.products.map((p) => ({
      name: p.name,
      sellable: p.sellable_stock,
      target: p.target_stock,
      shortage: p.shortage_to_target,
    })) ?? [];

  const financialChartData = dashboard
    ? [
        {
          metric: "Revenue",
          amount: Number(dashboard.finance_summary.revenue),
          fill: "#19251F",
        },
        {
          metric: "COGS",
          amount: Number(dashboard.finance_summary.cogs),
          fill: "#68736B",
        },
        {
          metric: "Gross Profit",
          amount: Number(dashboard.finance_summary.gross_profit),
          fill: "#527464",
        },
        {
          metric: "Expenses",
          amount: Number(dashboard.finance_summary.operating_expenses),
          fill: "#A87835",
        },
        {
          metric: "Spendable",
          amount: Number(dashboard.finance_summary.spendable_procurement_budget),
          fill: "#B58B64",
        },
      ]
    : [];

  return (
    <AppShell
      title="Business Overview"
      subtitle={
        activeShop
          ? `${activeShop.name} · ${activeShop.currency} · Live store ledger`
          : "Connect or seed a shop to view metrics"
      }
      actions={
        <>
          <ButtonLink href="/decision-war-room" variant="secondary" size="sm">
            <ShieldAlert className="h-3.5 w-3.5 text-[#A87835]" />
            Decision War Room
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

        {loading && !dashboard ? (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-12">
            {Array.from({ length: 5 }).map((_, i) => (
              <Skeleton key={i} className="h-28 lg:col-span-2" />
            ))}
          </div>
        ) : !dashboard ? (
          <EmptyState
            title="No shop selected"
            description="Create a shop in Settings or seed the demo kirana store to see live metrics."
            action={
              <ButtonLink href="/settings" variant="primary" size="sm">
                Go to Settings
              </ButtonLink>
            }
          />
        ) : (
          <>
            {/* Editorial Metrics Strip — Varied Proportions, Fine 1px Dividers */}
            <section
              aria-label="Key Store Metrics"
              className="overflow-hidden rounded-lg border border-[#D9D7CC] bg-[#FFFEFA] dark:border-[#2C3B32] dark:bg-[#19251F]"
            >
              <div className="grid grid-cols-1 divide-y divide-[#D9D7CC] dark:divide-[#2C3B32] sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-cols-12">
                <div className="flex flex-col justify-between p-5 lg:col-span-3">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#68736B]">
                      {copy.todaySales}
                    </span>
                    <span className="text-[11px] font-medium text-[#347A58]">
                      {dashboard.today_sales.sale_count} order(s)
                    </span>
                  </div>
                  <div className="mt-3">
                    <p className="font-editorial text-3xl text-[#19251F] tabular-nums dark:text-[#F4F1E9]">
                      {formatINR(dashboard.today_sales.total_revenue)}
                    </p>
                    <p className="mt-1 text-xs text-[#68736B]">
                      Gross profit{" "}
                      <span className="font-medium text-[#222923] tabular-nums dark:text-[#D9D7CC]">
                        {formatINR(dashboard.today_sales.gross_profit)}
                      </span>
                    </p>
                  </div>
                </div>

                <div className="flex flex-col justify-between p-5 lg:col-span-3">
                  <div className="flex items-center justify-between">
                    <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#68736B]">
                      {copy.availableBudget}
                    </span>
                    <span className="text-[11px] text-[#68736B]">
                      After reserve
                    </span>
                  </div>
                  <div className="mt-3">
                    <p className="font-editorial text-3xl text-[#527464] tabular-nums dark:text-[#9CC1AE]">
                      {formatINR(
                        dashboard.finance_summary.spendable_procurement_budget,
                      )}
                    </p>
                    <p className="mt-1 text-xs text-[#68736B] tabular-nums">
                      Reserve protected:{" "}
                      {formatINR(dashboard.finance_summary.minimum_cash_reserve)}
                    </p>
                  </div>
                </div>

                <div className="flex flex-col justify-between p-5 lg:col-span-2">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#68736B]">
                      {copy.lowStock}
                    </span>
                    <AlertTriangle className="h-3.5 w-3.5 text-[#A87835]" />
                  </div>
                  <div className="mt-3">
                    <p className="font-editorial text-3xl text-[#A87835] tabular-nums">
                      {dashboard.inventory_kpis.low_stock_products_count}
                    </p>
                    <p className="mt-1 text-xs text-[#68736B]">
                      {dashboard.inventory_kpis.expiring_soon_products_count}{" "}
                      expiring in 7d
                    </p>
                  </div>
                </div>

                <div className="flex flex-col justify-between p-5 lg:col-span-2">
                  <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#68736B]">
                    {copy.inventoryValue}
                  </span>
                  <div className="mt-3">
                    <p className="font-editorial text-3xl text-[#19251F] tabular-nums dark:text-[#F4F1E9]">
                      {formatINR(
                        dashboard.inventory_kpis.total_inventory_cost_value,
                      )}
                    </p>
                    <p className="mt-1 text-xs text-[#68736B]">
                      {dashboard.inventory_kpis.active_products_count} active
                      SKUs
                    </p>
                  </div>
                </div>

                <div className="flex flex-col justify-between bg-[#F4F1E9]/60 p-5 lg:col-span-2 dark:bg-[#2C3B32]/40">
                  <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#875F3B] dark:text-[#DFBE9F]">
                    {copy.pendingRecommendations}
                  </span>
                  <div className="mt-3">
                    <p className="font-editorial text-3xl text-[#19251F] tabular-nums dark:text-[#F4F1E9]">
                      {dashboard.pending_action_plans_count}
                    </p>
                    <Link
                      href="/decision-war-room"
                      className="mt-1 inline-flex items-center gap-1 text-xs font-medium text-[#527464] hover:text-[#3D5D4E] hover:underline"
                    >
                      Open War Room <ArrowRight className="h-3 w-3" />
                    </Link>
                  </div>
                </div>
              </div>
            </section>

            {/* Editorial Central AI Manager Briefing */}
            <Card className="border-l-2 border-l-[#B58B64]">
              <CardContent className="flex flex-col justify-between gap-4 sm:flex-row sm:items-center">
                <div className="flex items-start gap-3.5">
                  <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-md bg-[#19251F] text-[#F4F1E9]">
                    <Bot className="h-4 w-4 text-[#B58B64]" />
                  </div>
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="text-sm font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                        Central AI Manager Briefing
                      </h2>
                      {latestRun ? (
                        <Badge
                          variant={
                            latestRun.status === "completed"
                              ? "emerald"
                              : "amber"
                          }
                        >
                          {latestRun.status}
                        </Badge>
                      ) : (
                        <Badge variant="neutral">No Run Yet</Badge>
                      )}
                    </div>
                    <p className="mt-1 text-xs leading-relaxed text-[#68736B] dark:text-[#A6B2A9] sm:text-sm">
                      {latestRun?.action_plan?.narrative_summary ||
                        "Click 'Run AI Analysis' to let the 6-agent workforce evaluate current stock, expiries, sales velocity, and your cash reserve."}
                    </p>
                  </div>
                </div>
                <div className="flex shrink-0 gap-2">
                  <ButtonLink href="/agents" variant="secondary" size="sm">
                    Command Center
                  </ButtonLink>
                  <ButtonLink href="/decision-war-room" variant="primary" size="sm">
                    War Room
                  </ButtonLink>
                </div>
              </CardContent>
            </Card>

            {/* Charts Row — Muted Sage & Olive Series */}
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <div>
                    <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                      Period Financial Breakdown
                    </h3>
                    <p className="text-xs text-[#68736B]">
                      Accounting profit tracked separately from spendable cash.
                    </p>
                  </div>
                  <Badge variant="neutral" className="tabular-nums">
                    {dashboard.finance_summary.period_start} →{" "}
                    {dashboard.finance_summary.period_end}
                  </Badge>
                </CardHeader>
                <CardContent className="h-72">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={financialChartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#D9D7CC" />
                      <XAxis
                        dataKey="metric"
                        tick={{ fontSize: 11, fill: "#68736B" }}
                      />
                      <YAxis tick={{ fontSize: 11, fill: "#68736B" }} />
                      <Tooltip
                        formatter={(val: number) => formatINR(val)}
                        contentStyle={{
                          borderRadius: 6,
                          borderColor: "#D9D7CC",
                          backgroundColor: "#FFFEFA",
                          color: "#222923",
                          fontSize: 12,
                        }}
                      />
                      <Bar dataKey="amount" radius={[4, 4, 0, 0]}>
                        {financialChartData.map((entry, idx) => (
                          <Cell key={idx} fill={entry.fill} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <div>
                    <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                      Inventory Health: Sellable vs. Target
                    </h3>
                    <p className="text-xs text-[#68736B]">
                      Identifies critical restock needs and overstocked SKUs.
                    </p>
                  </div>
                  <Link
                    href="/inventory"
                    className="text-xs font-medium text-[#527464] hover:text-[#3D5D4E] hover:underline"
                  >
                    Manage Inventory →
                  </Link>
                </CardHeader>
                <CardContent className="h-72">
                  {inventoryChartData.length === 0 ? (
                    <EmptyState
                      title="No active products"
                      description="Add products in Inventory to visualize stock levels."
                    />
                  ) : (
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={inventoryChartData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#D9D7CC" />
                        <XAxis
                          dataKey="name"
                          tick={{ fontSize: 11, fill: "#68736B" }}
                        />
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
                          dataKey="sellable"
                          name="Sellable Stock"
                          fill="#527464"
                          radius={[4, 4, 0, 0]}
                        />
                        <Bar
                          dataKey="target"
                          name="Target Stock"
                          fill="#19251F"
                          radius={[4, 4, 0, 0]}
                        />
                      </BarChart>
                    </ResponsiveContainer>
                  )}
                </CardContent>
              </Card>
            </div>

            {/* Bottom Tables: Low Stock & Expiry Alerts + Recent Sales */}
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                    Low-Stock & Expiry Alerts
                  </h3>
                  <Badge variant="amber">
                    {dashboard.low_stock_products.length} low ·{" "}
                    {dashboard.expiring_soon_batches.length} expiring
                  </Badge>
                </CardHeader>
                <CardContent className="divide-y divide-[#D9D7CC] dark:divide-[#2C3B32]">
                  {dashboard.low_stock_products.length === 0 &&
                  dashboard.expiring_soon_batches.length === 0 ? (
                    <EmptyState
                      title="All inventory healthy"
                      description="No products are below reorder threshold or near expiry."
                    />
                  ) : (
                    <>
                      {dashboard.low_stock_products.map((p) => (
                        <div
                          key={p.product_id}
                          className="flex items-center justify-between py-3 text-xs first:pt-0 last:pb-0"
                        >
                          <div>
                            <p className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                              {p.name}{" "}
                              <span className="font-normal text-[#68736B]">
                                ({p.sku})
                              </span>
                            </p>
                            <p className="mt-0.5 text-[#68736B] tabular-nums">
                              Sellable {p.sellable_stock} · Target{" "}
                              {p.target_stock} · Shortage {p.shortage_to_target}
                            </p>
                          </div>
                          <Badge
                            variant={p.sellable_stock <= 5 ? "red" : "amber"}
                          >
                            {p.expiring_soon_stock > 0
                              ? `${p.expiring_soon_stock} expiring`
                              : "Low Stock"}
                          </Badge>
                        </div>
                      ))}
                      {dashboard.expiring_soon_batches.map((b) => (
                        <div
                          key={b.id}
                          className="flex items-center justify-between border-l-2 border-l-[#A87835] bg-[#A87835]/8 px-3 py-2.5 text-xs text-[#7A541F] dark:text-[#DFB985]"
                        >
                          <span>
                            Batch <strong>{b.batch_code}</strong> ·{" "}
                            {b.remaining_quantity} units left
                          </span>
                          <span className="tabular-nums">
                            Expires {formatDate(b.expiry_date)}
                          </span>
                        </div>
                      ))}
                    </>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                    Recent Completed Sales
                  </h3>
                  <Link
                    href="/finance"
                    className="text-xs font-medium text-[#527464] hover:text-[#3D5D4E] hover:underline"
                  >
                    Sales & Finance →
                  </Link>
                </CardHeader>
                <CardContent>
                  {dashboard.recent_sales.length === 0 ? (
                    <EmptyState
                      title="No sales recorded yet"
                      description="Create a sale in Sales & Finance to see real-time FEFO deductions and profit."
                    />
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead>
                          <tr className="border-b border-[#D9D7CC] text-[11px] uppercase tracking-[0.04em] text-[#68736B] dark:border-[#2C3B32]">
                            <th className="pb-2.5 font-semibold">Sale #</th>
                            <th className="pb-2.5 font-semibold">Method</th>
                            <th className="pb-2.5 text-right font-semibold">
                              Revenue
                            </th>
                            <th className="pb-2.5 text-right font-semibold">
                              Gross Profit
                            </th>
                            <th className="pb-2.5 text-right font-semibold">
                              Status
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-[#D9D7CC] dark:divide-[#2C3B32]">
                          {dashboard.recent_sales.map((sale) => (
                            <tr key={sale.id}>
                              <td className="py-2.5 font-medium text-[#19251F] dark:text-[#F4F1E9]">
                                <div>{sale.sale_number}</div>
                                <div className="text-[11px] font-normal text-[#68736B]">
                                  {formatDateTime(sale.created_at)}
                                </div>
                              </td>
                              <td className="py-2.5 uppercase text-[#68736B]">
                                {sale.payment_method}
                              </td>
                              <td className="py-2.5 text-right font-medium tabular-nums">
                                {formatINR(sale.total_revenue)}
                              </td>
                              <td className="py-2.5 text-right font-medium text-[#347A58] tabular-nums">
                                {formatINR(sale.gross_profit)}
                              </td>
                              <td className="py-2.5 text-right">
                                <Badge
                                  variant={
                                    sale.status === "completed"
                                      ? "emerald"
                                      : "neutral"
                                  }
                                >
                                  {sale.status}
                                </Badge>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </CardContent>
              </Card>
            </div>
          </>
        )}
      </div>
    </AppShell>
  );
}
