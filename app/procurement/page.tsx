"use client";

import { useEffect, useState } from "react";
import { PackageCheck, Truck } from "lucide-react";

import { AppShell } from "@/components/layout/app-shell";
import { useShop } from "@/components/providers/shop-provider";
import {
  Badge,
  ButtonLink,
  Card,
  CardContent,
  CardHeader,
  EmptyState,
} from "@/components/ui/primitives";
import { shopPilotApi } from "@/lib/api";
import { formatINR } from "@/lib/utils";
import type { Product, Supplier, SupplierPrice } from "@/types/api";

export default function ProcurementPage() {
  const { activeShop, latestRun } = useShop();
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [prices, setPrices] = useState<SupplierPrice[]>([]);
  const [products, setProducts] = useState<Product[]>([]);

  useEffect(() => {
    if (!activeShop) return;
    void Promise.all([
      shopPilotApi.listSuppliers(activeShop.id),
      shopPilotApi.listSupplierPrices(activeShop.id),
      shopPilotApi.listProducts(activeShop.id),
    ])
      .then(([sups, prs, prods]) => {
        setSuppliers(sups);
        setPrices(prs);
        setProducts(prods);
      })
      .catch(() => {});
  }, [activeShop]);

  const productMap = new Map(products.map((p) => [p.id, p]));
  const supplierMap = new Map(suppliers.map((s) => [s.id, s]));
  const procFinding = latestRun?.findings.find(
    (f) => f.agent_name === "procurement",
  );

  return (
    <AppShell
      title="Procurement & Supplier Terms"
      subtitle="Supplier unit prices, MOQs, pack sizes, and OR-Tools order recommendations"
      actions={
        <ButtonLink href="/decision-war-room" variant="primary" size="sm">
          Approve Orders in War Room
        </ButtonLink>
      }
    >
      <div className="space-y-6">
        {procFinding && (
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <PackageCheck className="h-4 w-4 text-[#527464]" />
                <h2 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                  Procurement Agent Summary
                </h2>
              </div>
              <Badge variant="emerald">{procFinding.status}</Badge>
            </CardHeader>
            <CardContent className="text-sm text-[#222923] dark:text-[#D9D7CC]">
              {procFinding.summary}
            </CardContent>
          </Card>
        )}

        <div className="grid gap-6 lg:grid-cols-3">
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <Truck className="h-4 w-4 text-[#B58B64]" />
                <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                  Active Suppliers
                </h3>
              </div>
              <Badge variant="neutral">{suppliers.length}</Badge>
            </CardHeader>
            <CardContent className="space-y-2.5 text-xs">
              {suppliers.length === 0 ? (
                <EmptyState
                  title="No suppliers configured"
                  description="Register suppliers to enable constrained procurement optimization."
                />
              ) : (
                suppliers.map((s) => (
                  <div
                    key={s.id}
                    className="rounded-md border border-[#D9D7CC] bg-[#F4F1E9]/45 p-3 dark:border-[#2C3B32] dark:bg-[#121A16]/45"
                  >
                    <div className="font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                      {s.name}
                    </div>
                    <div className="mt-1 text-[#68736B] tabular-nums">
                      Lead time: {s.lead_time_days} day(s) · {s.phone ?? "—"}
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card className="lg:col-span-2">
            <CardHeader>
              <h3 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                Supplier Pricing, MOQ &amp; Pack Rules
              </h3>
              <Badge variant="neutral">{prices.length} term(s)</Badge>
            </CardHeader>
            <CardContent>
              {prices.length === 0 ? (
                <EmptyState
                  title="No supplier prices yet"
                  description="Link product costs, MOQs, and pack sizes via /supplier-prices."
                />
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead>
                      <tr className="border-b border-[#D9D7CC] text-[11px] uppercase tracking-[0.04em] text-[#68736B] dark:border-[#2C3B32]">
                        <th className="pb-2.5 font-semibold">Product</th>
                        <th className="pb-2.5 font-semibold">Supplier</th>
                        <th className="pb-2.5 text-right font-semibold">
                          Unit Cost
                        </th>
                        <th className="pb-2.5 text-right font-semibold">MOQ</th>
                        <th className="pb-2.5 text-right font-semibold">
                          Pack Size
                        </th>
                        <th className="pb-2.5 text-right font-semibold">
                          Max Stock
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-[#D9D7CC] dark:divide-[#2C3B32]">
                      {prices.map((pr) => (
                        <tr key={pr.id}>
                          <td className="py-2.5 font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                            {productMap.get(pr.product_id)?.name ??
                              pr.product_id.slice(0, 8)}
                          </td>
                          <td className="py-2.5 text-[#68736B] dark:text-[#A6B2A9]">
                            {supplierMap.get(pr.supplier_id)?.name ?? "—"}
                          </td>
                          <td className="py-2.5 text-right font-medium tabular-nums">
                            {formatINR(pr.unit_cost)}
                          </td>
                          <td className="py-2.5 text-right tabular-nums">
                            {pr.min_order_qty}
                          </td>
                          <td className="py-2.5 text-right tabular-nums">
                            {pr.pack_size}
                          </td>
                          <td className="py-2.5 text-right tabular-nums">
                            {pr.max_stock_limit ?? "—"}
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
      </div>
    </AppShell>
  );
}
