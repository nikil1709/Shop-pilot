"use client";

import { useCallback, useEffect, useState } from "react";
import {
  IndianRupee,
  Plus,
  ReceiptText,
  RotateCcw,
  ShoppingCart,
  Wallet,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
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
  Skeleton,
} from "@/components/ui/primitives";
import { shopPilotApi } from "@/lib/api";
import { formatDate, formatDateTime, formatINR, makeIdempotencyKey } from "@/lib/utils";
import type { Expense, FinanceSummary, Product, Sale } from "@/types/api";

export default function FinancePage() {
  const { activeShop, refreshWorkspace } = useShop();
  const [summary, setSummary] = useState<FinanceSummary | null>(null);
  const [sales, setSales] = useState<Sale[]>([]);
  const [expenses, setExpenses] = useState<Expense[]>([]);
  const [products, setProducts] = useState<Product[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Quick POS Sale state
  const [saleProductId, setSaleProductId] = useState("");
  const [saleQty, setSaleQty] = useState("1");
  const [salePayment, setSalePayment] = useState("upi");

  // Quick Expense state
  const [expCategory, setExpCategory] = useState("utilities");
  const [expDesc, setExpDesc] = useState("");
  const [expAmount, setExpAmount] = useState("");

  // Quick Budget state
  const [budgetTotal, setBudgetTotal] = useState("5000.00");
  const [budgetReserve, setBudgetReserve] = useState("500.00");

  const loadFinance = useCallback(async () => {
    if (!activeShop) return;
    setLoading(true);
    setError(null);
    try {
      const [fin, sls, exps, prods] = await Promise.all([
        shopPilotApi.getFinanceSummary(activeShop.id),
        shopPilotApi.listSales(activeShop.id),
        shopPilotApi.listExpenses(activeShop.id),
        shopPilotApi.listProducts(activeShop.id),
      ]);
      setSummary(fin);
      setSales(sls);
      setExpenses(exps);
      setProducts(prods);
      if (fin.budget_configured) {
        setBudgetTotal(fin.total_budget);
        setBudgetReserve(fin.minimum_cash_reserve);
      }
      if (prods[0]) {
        setSaleProductId((prev) => prev || prods[0].id);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load finance data.",
      );
    } finally {
      setLoading(false);
    }
  }, [activeShop]);

  useEffect(() => {
    void loadFinance();
  }, [loadFinance]);

  async function handleCreateSale(e: React.FormEvent) {
    e.preventDefault();
    if (!activeShop || !saleProductId) return;
    setError(null);
    try {
      const sale = await shopPilotApi.createSale(
        activeShop.id,
        {
          items: [{ product_id: saleProductId, quantity: Number(saleQty) }],
          payment_method: salePayment,
        },
        makeIdempotencyKey("pos-sale"),
      );
      setNotice(
        `Recorded sale ${sale.sale_number} (${formatINR(sale.total_revenue)}, Gross profit ${formatINR(sale.gross_profit)}).`,
      );
      await Promise.all([loadFinance(), refreshWorkspace()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create sale.");
    }
  }

  async function handleReverseSale(saleId: string) {
    if (!activeShop) return;
    setError(null);
    try {
      await shopPilotApi.reverseSale(
        activeShop.id,
        saleId,
        "Reversed from Sales & Finance console",
      );
      setNotice("Sale reversed and batch inventory restored.");
      await Promise.all([loadFinance(), refreshWorkspace()]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to reverse sale.");
    }
  }

  async function handleRecordExpense(e: React.FormEvent) {
    e.preventDefault();
    if (!activeShop || !expDesc.trim() || !expAmount) return;
    setError(null);
    const today = new Date().toISOString().slice(0, 10);
    try {
      await shopPilotApi.recordExpense(
        activeShop.id,
        {
          category: expCategory,
          description: expDesc.trim(),
          amount: expAmount,
          expense_date: today,
        },
        makeIdempotencyKey("expense"),
      );
      setExpDesc("");
      setExpAmount("");
      setNotice("Operating expense recorded.");
      await Promise.all([loadFinance(), refreshWorkspace()]);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to record expense.",
      );
    }
  }

  async function handleUpdateBudget(e: React.FormEvent) {
    e.preventDefault();
    if (!activeShop) return;
    setError(null);
    const now = new Date();
    const start = new Date(now.getFullYear(), now.getMonth(), 1)
      .toISOString()
      .slice(0, 10);
    const end = new Date(now.getFullYear(), now.getMonth() + 1, 0)
      .toISOString()
      .slice(0, 10);
    try {
      await shopPilotApi.upsertBudget(activeShop.id, {
        period_start: start,
        period_end: end,
        total_budget: budgetTotal,
        minimum_cash_reserve: budgetReserve,
      });
      setNotice("Purchasing budget and cash reserve updated.");
      await Promise.all([loadFinance(), refreshWorkspace()]);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to update budget.",
      );
    }
  }

  const chartData = summary
    ? [
        { name: "Revenue", value: Number(summary.revenue), fill: "#19251F" },
        { name: "COGS", value: Number(summary.cogs), fill: "#68736B" },
        {
          name: "Gross Profit",
          value: Number(summary.gross_profit),
          fill: "#527464",
        },
        {
          name: "Expenses",
          value: Number(summary.operating_expenses),
          fill: "#A87835",
        },
        {
          name: "Net Profit",
          value: Number(summary.estimated_net_profit),
          fill: "#B58B64",
        },
      ]
    : [];

  return (
    <AppShell
      title="Sales & Finance Analytics"
      subtitle="Verified revenue, COGS, operating expenses, and protected purchasing budget"
    >
      <div className="space-y-6">
        {error && <ErrorBanner message={error} onRetry={loadFinance} />}
        {notice && (
          <div className="rounded-lg border border-[#347A58]/35 bg-[#347A58]/10 px-4 py-3 text-xs font-medium text-[#265A41] dark:text-[#B9D4C5]">
            {notice}
          </div>
        )}

        {loading || !summary ? (
          <Skeleton className="h-44" />
        ) : (
          <>
            {/* Financial Strip separating Accounting vs Cash Budget */}
            <div className="overflow-hidden rounded-lg border border-[#D9D7CC] bg-[#FFFEFA] dark:border-[#2C3B32] dark:bg-[#19251F]">
              <div className="grid grid-cols-1 divide-y divide-[#D9D7CC] dark:divide-[#2C3B32] sm:grid-cols-2 sm:divide-x sm:divide-y-0 xl:grid-cols-4">
                <div className="p-5">
                  <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#68736B]">
                    Actual Revenue
                  </span>
                  <p className="font-editorial mt-2 text-3xl text-[#19251F] tabular-nums dark:text-[#F4F1E9]">
                    {formatINR(summary.revenue)}
                  </p>
                  <p className="mt-1 text-xs text-[#68736B] tabular-nums">
                    COGS: {formatINR(summary.cogs)}
                  </p>
                </div>
                <div className="p-5">
                  <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#68736B]">
                    Gross &amp; Est. Net Profit
                  </span>
                  <p className="font-editorial mt-2 text-3xl text-[#347A58] tabular-nums">
                    {formatINR(summary.estimated_net_profit)}
                  </p>
                  <p className="mt-1 text-xs text-[#68736B] tabular-nums">
                    Gross {formatINR(summary.gross_profit)} · Expenses{" "}
                    {formatINR(summary.operating_expenses)}
                  </p>
                </div>
                <div className="p-5">
                  <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#68736B]">
                    Purchasing Budget &amp; Reserve
                  </span>
                  <p className="font-editorial mt-2 text-3xl text-[#19251F] tabular-nums dark:text-[#F4F1E9]">
                    {formatINR(summary.total_budget)}
                  </p>
                  <p className="mt-1 text-xs text-[#A87835] tabular-nums">
                    Minimum Cash Reserve:{" "}
                    {formatINR(summary.minimum_cash_reserve)}
                  </p>
                </div>
                <div className="bg-[#F4F1E9]/60 p-5 dark:bg-[#2C3B32]/40">
                  <span className="text-[11px] font-semibold uppercase tracking-[0.06em] text-[#527464]">
                    Spendable Procurement Cash
                  </span>
                  <p className="font-editorial mt-2 text-3xl text-[#527464] tabular-nums dark:text-[#9CC1AE]">
                    {formatINR(summary.spendable_procurement_budget)}
                  </p>
                  <p className="mt-1 text-xs text-[#68736B] tabular-nums">
                    Allocated so far: {formatINR(summary.allocated_budget)}
                  </p>
                </div>
              </div>
            </div>

            {/* Chart + Budget Control */}
            <div className="grid gap-6 lg:grid-cols-3">
              <Card className="lg:col-span-2">
                <CardHeader>
                  <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                    Profitability Breakdown (Actual vs. Estimated Net)
                  </h3>
                  <Badge variant="neutral" className="tabular-nums">
                    {summary.period_start} → {summary.period_end}
                  </Badge>
                </CardHeader>
                <CardContent className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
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
                      <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                        {chartData.map((d, i) => (
                          <Cell key={i} fill={d.fill} />
                        ))}
                      </Bar>
                    </BarChart>
                  </ResponsiveContainer>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <div className="flex items-center gap-2">
                    <Wallet className="h-4 w-4 text-[#B58B64]" />
                    <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                      Budget &amp; Cash Reserve
                    </h3>
                  </div>
                </CardHeader>
                <CardContent>
                  <form onSubmit={handleUpdateBudget} className="space-y-3">
                    <div>
                      <label className="text-xs font-medium">
                        Total Purchasing Budget (₹)
                      </label>
                      <input
                        value={budgetTotal}
                        onChange={(e) => setBudgetTotal(e.target.value)}
                        className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                      />
                    </div>
                    <div>
                      <label className="text-xs font-medium">
                        Minimum Cash Reserve (₹)
                      </label>
                      <input
                        value={budgetReserve}
                        onChange={(e) => setBudgetReserve(e.target.value)}
                        className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                      />
                    </div>
                    <Button type="submit" variant="primary" size="sm" className="w-full">
                      <IndianRupee className="h-3.5 w-3.5" />
                      Update Budget Limits
                    </Button>
                  </form>
                </CardContent>
              </Card>
            </div>

            {/* POS Sale Creation & Operating Expense Forms */}
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <div className="flex items-center gap-2">
                    <ShoppingCart className="h-4 w-4 text-[#527464]" />
                    <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                      Record Counter Sale (FEFO Deduction)
                    </h3>
                  </div>
                </CardHeader>
                <CardContent>
                  <form
                    onSubmit={handleCreateSale}
                    className="grid gap-3 sm:grid-cols-4"
                  >
                    <select
                      value={saleProductId}
                      onChange={(e) => setSaleProductId(e.target.value)}
                      className="h-9 rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none sm:col-span-2 dark:border-[#2C3B32] dark:bg-[#121A16]"
                    >
                      {products.map((p) => (
                        <option key={p.id} value={p.id}>
                          {p.name} ({p.current_stock} left ·{" "}
                          {formatINR(p.selling_price)})
                        </option>
                      ))}
                    </select>
                    <input
                      type="number"
                      min={1}
                      value={saleQty}
                      onChange={(e) => setSaleQty(e.target.value)}
                      className="h-9 rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                    />
                    <select
                      value={salePayment}
                      onChange={(e) => setSalePayment(e.target.value)}
                      className="h-9 rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                    >
                      <option value="upi">UPI</option>
                      <option value="cash">Cash</option>
                      <option value="card">Card</option>
                    </select>
                    <Button
                      type="submit"
                      variant="emerald"
                      size="sm"
                      className="sm:col-span-4"
                    >
                      <Plus className="h-3.5 w-3.5" />
                      Complete Sale
                    </Button>
                  </form>
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <div className="flex items-center gap-2">
                    <ReceiptText className="h-4 w-4 text-[#A87835]" />
                    <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                      Record Operating Expense
                    </h3>
                  </div>
                </CardHeader>
                <CardContent>
                  <form
                    onSubmit={handleRecordExpense}
                    className="grid gap-3 sm:grid-cols-4"
                  >
                    <input
                      value={expCategory}
                      onChange={(e) => setExpCategory(e.target.value)}
                      placeholder="Category"
                      className="h-9 rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                    />
                    <input
                      value={expDesc}
                      onChange={(e) => setExpDesc(e.target.value)}
                      placeholder="Description"
                      required
                      className="h-9 rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none sm:col-span-2 dark:border-[#2C3B32] dark:bg-[#121A16]"
                    />
                    <input
                      value={expAmount}
                      onChange={(e) => setExpAmount(e.target.value)}
                      placeholder="₹ Amount"
                      required
                      className="h-9 rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                    />
                    <Button
                      type="submit"
                      variant="primary"
                      size="sm"
                      className="sm:col-span-4"
                    >
                      Save Expense
                    </Button>
                  </form>
                </CardContent>
              </Card>
            </div>

            {/* Sales & Expenses Tables */}
            <div className="grid gap-6 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                    Sales Transactions
                  </h3>
                  <Badge variant="neutral">{sales.length} total</Badge>
                </CardHeader>
                <CardContent>
                  {sales.length === 0 ? (
                    <EmptyState
                      title="No sales yet"
                      description="Complete a sale above to track revenue and COGS."
                    />
                  ) : (
                    <div className="divide-y divide-[#D9D7CC] dark:divide-[#2C3B32]">
                      {sales.slice(0, 8).map((s) => (
                        <div
                          key={s.id}
                          className="flex items-center justify-between py-2.5 text-xs first:pt-0 last:pb-0"
                        >
                          <div>
                            <div className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                              {s.sale_number}
                            </div>
                            <div className="text-[#68736B]">
                              {formatDateTime(s.created_at)} ·{" "}
                              {s.payment_method.toUpperCase()}
                            </div>
                          </div>
                          <div className="flex items-center gap-2.5 tabular-nums">
                            <div className="text-right">
                              <div className="font-semibold">
                                {formatINR(s.total_revenue)}
                              </div>
                              <div className="text-[11px] text-[#347A58]">
                                Profit {formatINR(s.gross_profit)}
                              </div>
                            </div>
                            {s.status === "completed" ? (
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => void handleReverseSale(s.id)}
                                title="Reverse sale & restore stock"
                              >
                                <RotateCcw className="h-3.5 w-3.5 text-[#A87835]" />
                              </Button>
                            ) : (
                              <Badge variant="neutral">reversed</Badge>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader>
                  <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                    Operating Expenses
                  </h3>
                  <Badge variant="neutral">{expenses.length} total</Badge>
                </CardHeader>
                <CardContent>
                  {expenses.length === 0 ? (
                    <EmptyState
                      title="No expenses logged"
                      description="Operating expenses appear separately from inventory COGS."
                    />
                  ) : (
                    <div className="divide-y divide-[#D9D7CC] dark:divide-[#2C3B32]">
                      {expenses.slice(0, 8).map((ex) => (
                        <div
                          key={ex.id}
                          className="flex items-center justify-between py-2.5 text-xs first:pt-0 last:pb-0"
                        >
                          <div>
                            <div className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                              {ex.description}
                            </div>
                            <div className="text-[#68736B]">
                              {ex.category} · {formatDate(ex.expense_date)}
                            </div>
                          </div>
                          <span className="font-semibold text-[#A87835] tabular-nums">
                            {formatINR(ex.amount)}
                          </span>
                        </div>
                      ))}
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
