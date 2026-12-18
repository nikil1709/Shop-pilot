"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Plus, Server, Store } from "lucide-react";

import { AppShell } from "@/components/layout/app-shell";
import { useShop } from "@/components/providers/shop-provider";
import { AccountPanel } from "@/components/providers/account-panel";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  ErrorBanner,
} from "@/components/ui/primitives";
import { DEFAULT_DEMO_USER_ID, shopPilotApi } from "@/lib/api";
import { supabase } from "@/lib/supabase";
import type { HealthResponse, Shop } from "@/types/api";

export default function SettingsPage() {
  const { activeShop, refreshWorkspace, setActiveShopId } = useShop();
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [shopName, setShopName] = useState("");
  const [shopType, setShopType] = useState<Shop["shop_type"]>("kirana");
  const [devUserId, setDevUserId] = useState(DEFAULT_DEMO_USER_ID);
  const [jwtToken, setJwtToken] = useState("");
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void shopPilotApi
      .getHealth()
      .then(setHealth)
      .catch(() => {});
    if (typeof window !== "undefined") {
      setDevUserId(
        window.localStorage.getItem("shoppilot_dev_user_id") ||
          DEFAULT_DEMO_USER_ID,
      );
      setJwtToken(window.localStorage.getItem("shoppilot_jwt") || "");
    }
  }, []);

  async function handleCreateShop(e: React.FormEvent) {
    e.preventDefault();
    if (!shopName.trim()) return;
    setError(null);
    try {
      const created = await shopPilotApi.createShop({
        name: shopName.trim(),
        shop_type: shopType,
      });
      setShopName("");
      setActiveShopId(created.id);
      await refreshWorkspace();
      setNotice(`Registered shop '${created.name}' and switched active store.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create shop.");
    }
  }

  function handleSaveAuth() {
    if (typeof window === "undefined") return;
    window.localStorage.setItem(
      "shoppilot_dev_user_id",
      devUserId.trim() || DEFAULT_DEMO_USER_ID,
    );
    if (jwtToken.trim()) {
      window.localStorage.setItem("shoppilot_jwt", jwtToken.trim());
    } else {
      window.localStorage.removeItem("shoppilot_jwt");
    }
    setNotice("Authentication settings saved. Refreshing workspace...");
    void refreshWorkspace();
  }

  return (
    <AppShell
      title="Settings & Store Setup"
      subtitle="Manage store profile, register shops, and verify FastAPI connectivity"
    >
      <div className="grid gap-6 lg:grid-cols-2">
        {error && (
          <div className="lg:col-span-2">
            <ErrorBanner message={error} />
          </div>
        )}
        {notice && (
          <div className="flex items-center gap-2 rounded-lg border border-[#347A58]/35 bg-[#347A58]/10 px-4 py-3 text-xs font-medium text-[#265A41] lg:col-span-2 dark:text-[#B9D4C5]">
            <CheckCircle2 className="h-4 w-4 text-[#347A58]" />
            <span>{notice}</span>
          </div>
        )}

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Store className="h-4 w-4 text-[#527464]" />
              <h2 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                Register New Shop
              </h2>
            </div>
            {activeShop && <Badge variant="emerald">{activeShop.name}</Badge>}
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateShop} className="space-y-3 text-xs">
              <div>
                <label className="font-medium text-[#222923] dark:text-[#D9D7CC]">
                  Shop Name
                </label>
                <input
                  value={shopName}
                  onChange={(e) => setShopName(e.target.value)}
                  placeholder="Lakshmi Supermart"
                  required
                  className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-[#222923] focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16] dark:text-[#F4F1E9]"
                />
              </div>
              <div>
                <label className="font-medium text-[#222923] dark:text-[#D9D7CC]">
                  Shop Category
                </label>
                <select
                  value={shopType}
                  onChange={(e) =>
                    setShopType(e.target.value as Shop["shop_type"])
                  }
                  className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-[#222923] focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16] dark:text-[#F4F1E9]"
                >
                  <option value="kirana">Kirana Store</option>
                  <option value="grocery">Grocery Shop</option>
                  <option value="stationery">Stationery Store</option>
                  <option value="clothing">Clothing Shop</option>
                  <option value="other">Other Retail</option>
                </select>
              </div>
              <Button type="submit" variant="emerald" size="sm">
                <Plus className="h-3.5 w-3.5" />
                Create Shop
              </Button>
            </form>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <div className="flex items-center gap-2">
              <Server className="h-4 w-4 text-[#B58B64]" />
              <h2 className="font-editorial text-xl text-[#19251F] dark:text-[#F4F1E9]">
                Backend &amp; Authentication Status
              </h2>
            </div>
            <Badge variant={health?.status === "ok" ? "emerald" : "red"}>
              {health?.status === "ok" ? "FastAPI Connected" : "Offline"}
            </Badge>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            {health && (
              <div className="flex flex-wrap gap-2">
                <Badge variant="neutral">API: {health.checks.api}</Badge>
                <Badge variant="emerald">DB: {health.checks.database}</Badge>
                <Badge
                  variant={
                    health.checks.adaption_ai === "configured"
                      ? "copper"
                      : "amber"
                  }
                >
                  Adaption AI: {health.checks.adaption_ai}
                </Badge>
              </div>
            )}
            {supabase ? <AccountPanel /> : <>
            <div>
              <label className="font-medium text-[#222923] dark:text-[#D9D7CC]">
                Local Dev User UUID (used when JWT is blank)
              </label>
              <input
                value={devUserId}
                onChange={(e) => setDevUserId(e.target.value)}
                className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 font-mono text-[11px] text-[#222923] focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16] dark:text-[#F4F1E9]"
              />
            </div>
            <div>
              <label className="font-medium text-[#222923] dark:text-[#D9D7CC]">
                Supabase Bearer JWT (Optional for Production Auth)
              </label>
              <input
                type="password"
                value={jwtToken}
                onChange={(e) => setJwtToken(e.target.value)}
                placeholder="Paste Supabase access token..."
                className="mt-1 h-9 w-full rounded-md border border-[#D9D7CC] bg-[#FFFEFA] px-3 text-xs text-[#222923] focus:border-[#527464] focus:outline-none dark:border-[#2C3B32] dark:bg-[#121A16] dark:text-[#F4F1E9]"
              />
            </div>
            <Button type="button" variant="primary" size="sm" onClick={handleSaveAuth}>
              Save Connection Settings
            </Button>
            </>}
          </CardContent>
        </Card>
      </div>
    </AppShell>
  );
}
