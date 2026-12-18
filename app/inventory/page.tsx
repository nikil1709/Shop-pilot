"use client";

import { useCallback, useEffect, useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";
import {
  AlertTriangle,
  ArrowDownUp,
  PackagePlus,
  Plus,
  Search,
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
  Skeleton,
} from "@/components/ui/primitives";
import { shopPilotApi } from "@/lib/api";
import { formatDate, formatDateTime, formatINR, makeIdempotencyKey } from "@/lib/utils";
import type { InventoryOverview, StockMovement } from "@/types/api";

const productSchema = z.object({
  sku: z.string().min(1, "SKU required").max(64),
  name: z.string().min(1, "Name required").max(180),
  category: z.string().min(1, "Category required"),
  unit: z.string().min(1, "Unit required"),
  selling_price: z.string().regex(/^\d+(\.\d{1,2})?$/, "Valid ₹ price"),
  reorder_threshold: z.coerce.number().int().min(0),
  target_stock: z.coerce.number().int().min(0),
});

type ProductFormValues = z.infer<typeof productSchema>;

export default function InventoryPage() {
  const { activeShop, refreshWorkspace } = useShop();
  const [overview, setOverview] = useState<InventoryOverview | null>(null);
  const [movements, setMovements] = useState<StockMovement[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("all");
  const [activePanel, setActivePanel] = useState<
    "none" | "addProduct" | "receiveBatch" | "adjustStock"
  >("none");

  // Batch & movement quick states
  const [batchProductId, setBatchProductId] = useState("");
  const [batchCode, setBatchCode] = useState("BATCH-NEW");
  const [batchQty, setBatchQty] = useState("10");
  const [batchCost, setBatchCost] = useState("50.00");
  const [batchExpiry, setBatchExpiry] = useState("");

  const [movProductId, setMovProductId] = useState("");
  const [movType, setMovType] = useState<"adjustment" | "wastage">("wastage");
  const [movDelta, setMovDelta] = useState("-1");
  const [movNotes, setMovNotes] = useState("");

  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<z.input<typeof productSchema>, unknown, ProductFormValues>({
    resolver: zodResolver(productSchema),
    defaultValues: {
      category: "staples",
      unit: "unit",
      reorder_threshold: 5,
      target_stock: 20,
    },
  });

  const loadInventory = useCallback(async () => {
    if (!activeShop) return;
    setLoading(true);
    setError(null);
    try {
      const [inv, movs] = await Promise.all([
        shopPilotApi.getInventoryOverview(activeShop.id),
        shopPilotApi.listStockMovements(activeShop.id),
      ]);
      setOverview(inv);
      setMovements(movs);
      if (inv.products[0]) {
        setBatchProductId((prev) => prev || inv.products[0].product_id);
        setMovProductId((prev) => prev || inv.products[0].product_id);
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to load inventory.",
      );
    } finally {
      setLoading(false);
    }
  }, [activeShop]);

  useEffect(() => {
    void loadInventory();
  }, [loadInventory]);

  async function onCreateProduct(values: ProductFormValues) {
    if (!activeShop) return;
    setError(null);
    try {
      await shopPilotApi.createProduct(activeShop.id, values);
      reset();
      setActivePanel("none");
      setNotice(`Added product '${values.name}' (${values.sku}).`);
      await Promise.all([loadInventory(), refreshWorkspace()]);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to create product.",
      );
    }
  }

  async function onReceiveBatch(e: React.FormEvent) {
    e.preventDefault();
    if (!activeShop || !batchProductId) return;
    setError(null);
    try {
      await shopPilotApi.receiveBatch(
        activeShop.id,
        {
          product_id: batchProductId,
          batch_code: batchCode,
          received_quantity: Number(batchQty),
          unit_cost: batchCost,
          expiry_date: batchExpiry || null,
        },
        makeIdempotencyKey("batch"),
      );
      setActivePanel("none");
      setNotice(`Received ${batchQty} units into batch ${batchCode}.`);
      await Promise.all([loadInventory(), refreshWorkspace()]);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to receive stock batch.",
      );
    }
  }

  async function onRecordMovement(e: React.FormEvent) {
    e.preventDefault();
    if (!activeShop || !movProductId) return;
    setError(null);
    try {
      await shopPilotApi.recordStockMovement(
        activeShop.id,
        {
          product_id: movProductId,
          movement_type: movType,
          quantity_delta: Number(movDelta),
          notes: movNotes || undefined,
        },
        makeIdempotencyKey("mov"),
      );
      setActivePanel("none");
      setMovNotes("");
      setNotice("Recorded stock movement cleanly.");
      await Promise.all([loadInventory(), refreshWorkspace()]);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Failed to record stock movement.",
      );
    }
  }

  const products = overview?.products ?? [];
  const categories = ["all", ...new Set(products.map((p) => p.category))];
  const filtered = products.filter((p) => {
    const matchCat = categoryFilter === "all" || p.category === categoryFilter;
    const q = search.toLowerCase();
    const matchQ =
      !q ||
      p.name.toLowerCase().includes(q) ||
      p.sku.toLowerCase().includes(q);
    return matchCat && matchQ;
  });

  return (
    <AppShell
      title="Inventory Intelligence"
      subtitle="Batch-tracked FEFO stock, expiry alerts, and reorder thresholds"
      actions={
        <>
          <Button
            variant="secondary"
            size="sm"
            onClick={() =>
              setActivePanel((p) =>
                p === "adjustStock" ? "none" : "adjustStock",
              )
            }
          >
            <ArrowDownUp className="h-3.5 w-3.5" />
            Adjust / Wastage
          </Button>
          <Button
            variant="secondary"
            size="sm"
            onClick={() =>
              setActivePanel((p) =>
                p === "receiveBatch" ? "none" : "receiveBatch",
              )
            }
          >
            <PackagePlus className="h-3.5 w-3.5" />
            Receive Batch
          </Button>
          <Button
            variant="emerald"
            size="sm"
            onClick={() =>
              setActivePanel((p) =>
                p === "addProduct" ? "none" : "addProduct",
              )
            }
          >
            <Plus className="h-3.5 w-3.5" />
            Add Product
          </Button>
        </>
      }
    >
      <div className="space-y-6">
        {error && <ErrorBanner message={error} onRetry={loadInventory} />}
        {notice && (
          <div className="rounded-lg border border-[#347A58]/35 bg-[#347A58]/10 px-4 py-3 text-xs font-medium text-[#265A41] dark:text-[#B9D4C5]">
            {notice}
          </div>
        )}

        {/* Add Product Panel */}
        {activePanel === "addProduct" && (
          <Card>
            <CardHeader>
              <h2 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                Add New Product
              </h2>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={handleSubmit(onCreateProduct)}
                className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4"
              >
                <div>
                  <label className="text-xs font-medium">SKU</label>
                  <input
                    {...register("sku")}
                    placeholder="SUGAR-01"
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                  {errors.sku && (
                    <p className="mt-1 text-[11px] text-[#B6504C]">
                      {errors.sku.message}
                    </p>
                  )}
                </div>
                <div>
                  <label className="text-xs font-medium">Product Name</label>
                  <input
                    {...register("name")}
                    placeholder="Cane Sugar 1kg"
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                  {errors.name && (
                    <p className="mt-1 text-[11px] text-[#B6504C]">
                      {errors.name.message}
                    </p>
                  )}
                </div>
                <div>
                  <label className="text-xs font-medium">Category</label>
                  <input
                    {...register("category")}
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium">Unit</label>
                  <input
                    {...register("unit")}
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium">
                    Selling Price (₹)
                  </label>
                  <input
                    {...register("selling_price")}
                    placeholder="55.00"
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                  {errors.selling_price && (
                    <p className="mt-1 text-[11px] text-[#B6504C]">
                      {errors.selling_price.message}
                    </p>
                  )}
                </div>
                <div>
                  <label className="text-xs font-medium">
                    Reorder Threshold
                  </label>
                  <input
                    type="number"
                    {...register("reorder_threshold")}
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium">Target Stock</label>
                  <input
                    type="number"
                    {...register("target_stock")}
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                </div>
                <div className="flex items-end gap-2">
                  <Button
                    type="submit"
                    variant="emerald"
                    size="sm"
                    disabled={isSubmitting}
                  >
                    Save Product
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setActivePanel("none")}
                  >
                    Cancel
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        )}

        {/* Receive Batch Panel */}
        {activePanel === "receiveBatch" && (
          <Card>
            <CardHeader>
              <h2 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                Receive Inventory Batch
              </h2>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={onReceiveBatch}
                className="grid gap-4 sm:grid-cols-2 lg:grid-cols-6"
              >
                <div className="lg:col-span-2">
                  <label className="text-xs font-medium">Product</label>
                  <select
                    value={batchProductId}
                    onChange={(e) => setBatchProductId(e.target.value)}
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  >
                    {products.map((p) => (
                      <option key={p.product_id} value={p.product_id}>
                        {p.name} ({p.sku})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="text-xs font-medium">Batch Code</label>
                  <input
                    value={batchCode}
                    onChange={(e) => setBatchCode(e.target.value)}
                    required
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium">Quantity</label>
                  <input
                    type="number"
                    min={1}
                    value={batchQty}
                    onChange={(e) => setBatchQty(e.target.value)}
                    required
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium">Unit Cost (₹)</label>
                  <input
                    value={batchCost}
                    onChange={(e) => setBatchCost(e.target.value)}
                    required
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium">
                    Expiry (Optional)
                  </label>
                  <input
                    type="date"
                    value={batchExpiry}
                    onChange={(e) => setBatchExpiry(e.target.value)}
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                </div>
                <div className="flex items-end gap-2 lg:col-span-6">
                  <Button type="submit" variant="emerald" size="sm">
                    Receive Batch
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setActivePanel("none")}
                  >
                    Cancel
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        )}

        {/* Stock Adjustment / Wastage Panel */}
        {activePanel === "adjustStock" && (
          <Card>
            <CardHeader>
              <h2 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                Record Stock Adjustment or Wastage
              </h2>
            </CardHeader>
            <CardContent>
              <form
                onSubmit={onRecordMovement}
                className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5"
              >
                <div>
                  <label className="text-xs font-medium">Product</label>
                  <select
                    value={movProductId}
                    onChange={(e) => setMovProductId(e.target.value)}
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  >
                    {products.map((p) => (
                      <option key={p.product_id} value={p.product_id}>
                        {p.name} (Stock: {p.sellable_stock})
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className="text-xs font-medium">Type</label>
                  <select
                    value={movType}
                    onChange={(e) =>
                      setMovType(e.target.value as "adjustment" | "wastage")
                    }
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  >
                    <option value="wastage">Wastage (negative)</option>
                    <option value="adjustment">Adjustment</option>
                  </select>
                </div>
                <div>
                  <label className="text-xs font-medium">Quantity Delta</label>
                  <input
                    type="number"
                    value={movDelta}
                    onChange={(e) => setMovDelta(e.target.value)}
                    required
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                </div>
                <div>
                  <label className="text-xs font-medium">Notes</label>
                  <input
                    value={movNotes}
                    onChange={(e) => setMovNotes(e.target.value)}
                    placeholder="Damaged or expired unit"
                    className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                  />
                </div>
                <div className="flex items-end gap-2">
                  <Button type="submit" variant="primary" size="sm">
                    Record Movement
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        )}

        {/* Search & Filterable Product Table */}
        <Card>
          <CardHeader>
            <div className="flex flex-wrap items-center gap-3">
              <div className="relative">
                <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-[#68736B]" />
                <input
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Filter by product or SKU..."
                  className="h-8 w-56 rounded-md border border-[#D9D7CC] bg-[#FFFEFA] pl-8 pr-3 text-xs focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16]"
                />
              </div>
              <div className="flex flex-wrap gap-1.5">
                {categories.map((cat) => (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setCategoryFilter(cat)}
                    className={`rounded-md px-3 py-1 text-xs font-medium capitalize transition-colors ${
                      categoryFilter === cat
                        ? "bg-[#19251F] text-[#FFFEFA] dark:bg-[#527464]"
                        : "border border-[#D9D7CC] bg-[#F4F1E9] text-[#68736B] hover:text-[#222923] dark:border-[#2C3B32] dark:bg-[#121A16] dark:text-[#A6B2A9]"
                    }`}
                  >
                    {cat}
                  </button>
                ))}
              </div>
            </div>
            <Badge variant="neutral">{filtered.length} product(s)</Badge>
          </CardHeader>
          <CardContent>
            {loading ? (
              <Skeleton className="h-56" />
            ) : filtered.length === 0 ? (
              <EmptyState
                title="No matching products"
                description="Try clearing your search filter or add a new product."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#D9D7CC] text-[11px] uppercase tracking-[0.04em] text-[#68736B] dark:border-[#2C3B32]">
                      <th className="pb-2.5 font-semibold">Product</th>
                      <th className="pb-2.5 font-semibold">Category</th>
                      <th className="pb-2.5 text-right font-semibold">
                        Sell Price
                      </th>
                      <th className="pb-2.5 text-right font-semibold">
                        Sellable
                      </th>
                      <th className="pb-2.5 text-right font-semibold">Target</th>
                      <th className="pb-2.5 font-semibold pl-4">Expiry Risk</th>
                      <th className="pb-2.5 text-right font-semibold">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#D9D7CC] dark:divide-[#2C3B32]">
                    {filtered.map((p) => {
                      const isOverstock =
                        p.target_stock > 0 && p.sellable_stock > p.target_stock;
                      return (
                        <tr key={p.product_id}>
                          <td className="py-3">
                            <div className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                              {p.name}
                            </div>
                            <div className="text-[11px] text-[#68736B]">
                              {p.sku} · {p.unit}
                            </div>
                          </td>
                          <td className="py-3 capitalize text-[#68736B] dark:text-[#A6B2A9]">
                            {p.category}
                          </td>
                          <td className="py-3 text-right font-medium tabular-nums">
                            {formatINR(p.selling_price)}
                          </td>
                          <td className="py-3 text-right font-semibold tabular-nums">
                            {p.sellable_stock}
                          </td>
                          <td className="py-3 text-right text-[#68736B] tabular-nums">
                            {p.target_stock}
                          </td>
                          <td className="py-3 pl-4">
                            {p.expiring_soon_stock > 0 ? (
                              <span className="inline-flex items-center gap-1 font-medium text-[#A87835]">
                                <AlertTriangle className="h-3.5 w-3.5" />
                                {p.expiring_soon_stock} expiring soon
                              </span>
                            ) : p.batches[0]?.expiry_date ? (
                              <span className="text-[#68736B] tabular-nums">
                                {formatDate(p.batches[0].expiry_date)}
                              </span>
                            ) : (
                              <span className="text-[#68736B]">No expiry</span>
                            )}
                          </td>
                          <td className="py-3 text-right">
                            {p.needs_reorder ? (
                              <Badge variant="red">
                                Reorder (+{p.shortage_to_target})
                              </Badge>
                            ) : isOverstock ? (
                              <Badge variant="copper">
                                Overstocked (+{p.sellable_stock - p.target_stock})
                              </Badge>
                            ) : (
                              <Badge variant="emerald">Healthy</Badge>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        {/* Stock Movement Ledger */}
        <Card>
          <CardHeader>
            <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
              Stock Movement History Ledger
            </h3>
            <Badge variant="neutral">{movements.length} event(s)</Badge>
          </CardHeader>
          <CardContent>
            {movements.length === 0 ? (
              <EmptyState
                title="No stock movements recorded"
                description="Batch receipts, sales, and adjustments appear in this immutable ledger."
              />
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead>
                    <tr className="border-b border-[#D9D7CC] text-[11px] uppercase tracking-[0.04em] text-[#68736B] dark:border-[#2C3B32]">
                      <th className="pb-2.5 font-semibold">Timestamp</th>
                      <th className="pb-2.5 font-semibold">Type</th>
                      <th className="pb-2.5 text-right font-semibold">Delta</th>
                      <th className="pb-2.5 text-right font-semibold">
                        Unit Cost
                      </th>
                      <th className="pb-2.5 pl-4 font-semibold">Notes</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#D9D7CC] dark:divide-[#2C3B32]">
                    {movements.slice(0, 12).map((m) => (
                      <tr key={m.id}>
                        <td className="py-2.5 text-[#68736B] tabular-nums">
                          {formatDateTime(m.created_at)}
                        </td>
                        <td className="py-2.5">
                          <Badge
                            variant={
                              m.quantity_delta > 0 ? "emerald" : "amber"
                            }
                          >
                            {m.movement_type}
                          </Badge>
                        </td>
                        <td className="py-2.5 text-right font-semibold tabular-nums">
                          {m.quantity_delta > 0
                            ? `+${m.quantity_delta}`
                            : m.quantity_delta}
                        </td>
                        <td className="py-2.5 text-right tabular-nums">
                          {m.unit_cost ? formatINR(m.unit_cost) : "—"}
                        </td>
                        <td className="py-2.5 pl-4 text-[#68736B]">
                          {m.notes ?? m.reference_type ?? "—"}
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
    </AppShell>
  );
}
