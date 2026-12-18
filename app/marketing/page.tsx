"use client";

import { FlaskConical, Megaphone, Sparkles } from "lucide-react";

import { AppShell } from "@/components/layout/app-shell";
import { MarketingPlanner } from "@/components/marketing/marketing-planner";
import { useShop } from "@/components/providers/shop-provider";
import {
  Badge,
  Button,
  ButtonLink,
  Card,
  CardContent,
  CardHeader,
  EmptyState,
} from "@/components/ui/primitives";

export default function MarketingPage() {
  const { activeShop, latestRun, runningAnalysis, triggerAnalysis } = useShop();
  const marketingFinding = latestRun?.findings.find(
    (f) => f.agent_name === "marketing",
  );
  const promoRecs = (latestRun?.recommendations ?? []).filter(
    (r) => r.agent_name === "marketing",
  );

  return (
    <AppShell
      title="Marketing Studio"
      subtitle="Track campaign results, compare promotions, and forecast demand"
      actions={
        <>
          <ButtonLink href="/decision-lab" variant="secondary" size="sm">
            <FlaskConical className="h-3.5 w-3.5 text-[#B58B64]" />
            Test Discounts in Decision Lab
          </ButtonLink>
          <Button
            variant="emerald"
            size="sm"
            disabled={runningAnalysis || !activeShop}
            onClick={() => void triggerAnalysis()}
          >
            <Sparkles className="h-3.5 w-3.5" />
            Refresh Promotions
          </Button>
        </>
      }
    >
      <div className="space-y-6">
        {activeShop && <MarketingPlanner key={activeShop.id} shopId={activeShop.id} />}
        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Megaphone className="h-4 w-4 text-[#B58B64]" />
              <h2 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                Clearance proposals from shop analysis
              </h2>
            </div>
            <Badge variant="copper">{promoRecs.length} clearance proposals</Badge>
          </CardHeader>
          <CardContent className="space-y-4">
            {!marketingFinding ? (
              <EmptyState
                title="No Marketing Agent analysis yet"
                description="Run AI Analysis to identify overstocked or near-expiry SKUs eligible for cash-freeing promotions."
              />
            ) : (
              <>
                <p className="text-sm leading-relaxed text-[#222923] dark:text-[#D9D7CC]">
                  {marketingFinding.summary}
                </p>
                {promoRecs.length === 0 ? (
                  <EmptyState
                    title="No promotions recommended"
                    description="No products are currently overstocked or near expiry."
                  />
                ) : (
                  <div className="grid gap-4 md:grid-cols-2">
                    {promoRecs.map((rec) => (
                      <div
                        key={rec.id}
                        className="rounded-md border border-[#D9D7CC] border-l-2 border-l-[#B58B64] bg-[#F4F1E9]/50 p-4 dark:border-[#2C3B32] dark:bg-[#121A16]/50"
                      >
                        <div className="flex items-center justify-between">
                          <Badge variant="copper">{rec.action_type}</Badge>
                          <Badge variant="amber">Approval Required</Badge>
                        </div>
                        <h3 className="mt-2.5 text-sm font-semibold text-[#19251F] dark:text-[#F4F1E9]">
                          {rec.title}
                        </h3>
                        <p className="mt-1 text-xs leading-relaxed text-[#68736B] dark:text-[#A6B2A9]">
                          {rec.rationale}
                        </p>
                        {rec.uncertainty_notes.length > 0 && (
                          <p className="mt-2 text-[11px] text-[#A87835]">
                            Note: {rec.uncertainty_notes.join(" ")}
                          </p>
                        )}
                      </div>
                    ))}
                  </div>
                )}
              </>
            )}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
