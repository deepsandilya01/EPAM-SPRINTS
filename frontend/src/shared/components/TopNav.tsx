"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { AnimatePresence, motion } from "framer-motion";
import {
  AlertTriangle,
  Bell,
  HelpCircle,
  LogOut,
  Menu,
  RefreshCw,
  ShieldCheck,
} from "lucide-react";

import { useAuth } from "@/features/auth/AuthProvider";
import { selectLatestResponse } from "@/features/simulation/slices/simulationSelectors";
import { GlobalSearch } from "@/shared/components/GlobalSearch";
import { ThemeToggle } from "@/shared/components/ThemeToggle";
import { cn } from "@/shared/utils/format";
import {
  getPartDaysOfSupply,
  getPartStockUnits,
} from "@/shared/utils/inventory";
import { useAppSelector } from "@/store";

interface TopNavProps {
  mobileMenuOpen: boolean;
  onOpenMobileMenu: () => void;
  onRefreshBackend: () => void;
}

const ROUTE_META: Record<string, { group: string; breadcrumb: string }> = {
  "/dashboard": { group: "Workspace", breadcrumb: "Dashboard" },
  "/overview": { group: "Workspace", breadcrumb: "Supply Chain Overview" },
  "/import": { group: "Workspace", breadcrumb: "Data Import" },
  "/simulation": { group: "Analysis", breadcrumb: "Disruption Simulation" },
  "/recovery": { group: "Analysis", breadcrumb: "Recovery Engine" },
  "/settings": { group: "System", breadcrumb: "Settings" },
};

export function TopNav({
  mobileMenuOpen,
  onOpenMobileMenu,
  onRefreshBackend,
}: TopNavProps) {
  const pathname = usePathname();
  const { user, role, isAuthEnabled, signOut } = useAuth();
  const { nodes, graphLoading, connectionStatus } = useAppSelector(
    (state) => state.dashboard
  );
  const [signingOut, setSigningOut] = useState(false);

  const initials = useMemo(() => {
    const email = user?.email ?? "";
    if (!email) return "TP";
    const prefix = email.split("@")[0] ?? "";
    return (prefix.slice(0, 2) || "TP").toUpperCase();
  }, [user?.email]);

  const handleSignOut = async () => {
    setSigningOut(true);
    try {
      await signOut();
    } finally {
      setSigningOut(false);
    }
  };
  const latestResponse = useAppSelector(selectLatestResponse);
  const recoveryResult = useAppSelector((state) => state.recovery.result);

  const [notifOpen, setNotifOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const notifRef = useRef<HTMLDivElement | null>(null);
  const helpRef = useRef<HTMLDivElement | null>(null);

  const normalizedPath =
    !pathname || pathname === "/" ? "/" : pathname.replace(/\/+$/, "") || "/";
  const meta = ROUTE_META[normalizedPath] ?? {
    group: "Operations",
    breadcrumb: "Workspace",
  };

  const todayStamp = useMemo(
    () =>
      new Intl.DateTimeFormat("en-US", {
        weekday: "long",
        month: "short",
        day: "numeric",
      }).format(new Date()),
    []
  );

  const alerts = useMemo(() => {
    const items: Array<{
      id: string;
      title: string;
      detail: string;
      href: string;
      severity: "critical" | "warning" | "info";
    }> = [];

    if (connectionStatus === "disconnected") {
      items.push({
        id: "backend-offline",
        title: "Backend connection offline",
        detail: "Verify PostgreSQL and FastAPI service in Settings.",
        href: "/settings",
        severity: "critical",
      });
    }

    const lowStockParts = nodes.filter(
      (n) =>
        (n.kind === "part" || n.tier === "part") &&
        getPartDaysOfSupply(n) < 2
    );
    for (const part of lowStockParts) {
      items.push({
        id: `low-${part.id}`,
        title: `Low stock buffer: ${part.id}`,
        detail: `${part.name ?? part.label ?? part.id} · ${getPartDaysOfSupply(part).toFixed(2)}d coverage (${getPartStockUnits(part)} units)`,
        href: "/overview",
        severity: "warning",
      });
    }

    if (latestResponse) {
      items.push({
        id: `sim-${latestResponse.event.event_id}`,
        title: `Disruption active: ${latestResponse.event.supplier_id}`,
        detail: `${latestResponse.impact.affected_orders.length} orders impacted · ${latestResponse.stockout.total_breached} breached`,
        href: "/overview",
        severity: latestResponse.stockout.total_breached > 0 ? "critical" : "warning",
      });
    }

    if (recoveryResult) {
      items.push({
        id: `rec-${recoveryResult.plan_id}`,
        title: `Recovery plan ${recoveryResult.plan_id} ready`,
        detail: `${recoveryResult.total_feasible_options} feasible CP-SAT option(s) generated`,
        href: "/recovery",
        severity: "info",
      });
    }

    return items;
  }, [connectionStatus, latestResponse, nodes, recoveryResult]);

  useEffect(() => {
    const onPointerDown = (e: MouseEvent) => {
      if (notifRef.current && !notifRef.current.contains(e.target as Node)) {
        setNotifOpen(false);
      }
      if (helpRef.current && !helpRef.current.contains(e.target as Node)) {
        setHelpOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setNotifOpen(false);
        setHelpOpen(false);
      }
    };
    window.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  return (
    <header className="sticky top-0 z-30 flex h-14 shrink-0 items-center justify-between gap-3 bg-canvas/95 px-4 backdrop-blur-sm sm:px-6 lg:px-7">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          aria-expanded={mobileMenuOpen}
          aria-controls="mobile-nav-drawer"
          className="rounded-full border border-hairline bg-surface p-2 text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent lg:hidden"
        >
          <Menu className="h-4 w-4" aria-hidden="true" />
        </button>

        <nav
          aria-label="Breadcrumb"
          className="flex min-w-0 items-center gap-1.5 text-xs text-ink-secondary"
        >
          <Link
            href="/dashboard"
            className="font-display font-semibold text-ink hover:text-accent-label focus-visible:outline-none"
          >
            {meta.group}
          </Link>
          <span aria-hidden="true" className="text-ink-subtle">
            /
          </span>
          <span className="truncate font-medium text-ink-secondary">
            {meta.breadcrumb}
          </span>
        </nav>
      </div>

      {/* Centered Pill Search Bar matching V40 Top Nav */}
      <div className="flex justify-center">
        <GlobalSearch />
      </div>

      <div className="flex items-center gap-1.5 sm:gap-2">
        {/* Live date pill matching V40 */}
        <div className="hidden items-center gap-2 rounded-full border border-hairline bg-surface px-3 py-1.5 text-[11px] xl:inline-flex">
          <span
            className={cn(
              "h-2 w-2 rounded-full",
              connectionStatus === "connected" ? "bg-status-feasible" : "bg-status-danger"
            )}
            aria-hidden="true"
          />
          <span className="font-medium text-ink-secondary">{todayStamp}</span>
          <span className="font-mono font-semibold text-ink">72h Horizon</span>
        </div>

        {/* Notification Center */}
        <div ref={notifRef} className="relative">
          <button
            type="button"
            onClick={() => {
              setHelpOpen(false);
              setNotifOpen((prev) => !prev);
            }}
            aria-label={`Notifications (${alerts.length})`}
            aria-expanded={notifOpen}
            className="relative inline-flex h-9 w-9 items-center justify-center rounded-full border border-hairline bg-surface text-ink-secondary transition-colors hover:border-hairline-strong hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <Bell className="h-4 w-4" aria-hidden="true" />
            {alerts.length > 0 ? (
              <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-status-danger ring-2 ring-surface" />
            ) : null}
          </button>

          <AnimatePresence>
            {notifOpen ? (
              <motion.div
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: 4 }}
                transition={{ duration: 0.16, ease: "easeOut" }}
                className="absolute right-0 z-50 mt-2 w-80 overflow-hidden rounded-xl border border-hairline bg-surface shadow-card-hover"
              >
                <div className="flex items-center justify-between border-b border-hairline bg-elevated px-3.5 py-2.5">
                  <span className="font-display text-xs font-semibold text-ink">
                    Operational Alerts ({alerts.length})
                  </span>
                  <span className="font-mono text-[10px] text-ink-secondary">
                    Live Feed
                  </span>
                </div>
                <div className="max-h-72 divide-y divide-hairline overflow-y-auto">
                  {alerts.length === 0 ? (
                    <div className="flex items-center gap-2 px-4 py-6 text-xs text-ink-secondary">
                      <ShieldCheck className="h-4 w-4 text-status-feasible" aria-hidden="true" />
                      All monitored supply nodes nominal.
                    </div>
                  ) : (
                    alerts.map((alert) => (
                      <Link
                        key={alert.id}
                        href={alert.href}
                        onClick={() => setNotifOpen(false)}
                        className="flex items-start gap-2.5 px-3.5 py-2.5 transition-colors hover:bg-elevated"
                      >
                        <AlertTriangle
                          className={cn(
                            "mt-0.5 h-3.5 w-3.5 shrink-0",
                            alert.severity === "critical"
                              ? "text-status-danger"
                              : alert.severity === "warning"
                                ? "text-status-warning"
                                : "text-status-feasible"
                          )}
                          aria-hidden="true"
                        />
                        <div className="min-w-0 flex-1">
                          <p className="text-xs font-semibold text-ink">{alert.title}</p>
                          <p className="mt-0.5 text-[11px] text-ink-secondary">
                            {alert.detail}
                          </p>
                        </div>
                      </Link>
                    ))
                  )}
                </div>
              </motion.div>
            ) : null}
          </AnimatePresence>
        </div>

        {/* Help & Support */}
        <div ref={helpRef} className="relative hidden sm:block">
          <button
            type="button"
            onClick={() => {
              setNotifOpen(false);
              setHelpOpen((prev) => !prev);
            }}
            aria-label="Help and operational guide"
            aria-expanded={helpOpen}
            className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-hairline bg-surface text-ink-secondary transition-colors hover:border-hairline-strong hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <HelpCircle className="h-4 w-4" aria-hidden="true" />
          </button>

          <AnimatePresence>
            {helpOpen ? (
              <motion.div
                initial={{ opacity: 0, y: 4 }}
                animate={{ opacity: 1, y: 0 }}
                exit={{ opacity: 0, y: 4 }}
                transition={{ duration: 0.16, ease: "easeOut" }}
                className="absolute right-0 z-50 mt-2 w-72 rounded-xl border border-hairline bg-surface p-3.5 text-xs shadow-card-hover"
              >
                <p className="font-display font-semibold text-ink">
                  RE:Flow Intelligence Guide
                </p>
                <ul className="mt-2 space-y-2 text-[11px] text-ink-secondary">
                  <li>
                    <strong className="text-ink">Search (⌘K):</strong> Jump directly to any
                    supplier, BOM SKU, order, or warehouse.
                  </li>
                  <li>
                    <strong className="text-ink">Intervention Margin (ΔT):</strong>{" "}
                    Stockout hour minus recovery lead time. Positive values keep orders
                    recoverable.
                  </li>
                  <li>
                    <strong className="text-ink">Recovery Engine:</strong> Ranked using
                    OR-Tools CP-SAT constraint optimization.
                  </li>
                </ul>
              </motion.div>
            ) : null}
          </AnimatePresence>
        </div>

        <ThemeToggle compact />

        <button
          type="button"
          onClick={onRefreshBackend}
          disabled={graphLoading}
          title="Sync with PostgreSQL"
          aria-label="Sync with PostgreSQL"
          className="inline-flex h-9 w-9 items-center justify-center rounded-full border border-hairline bg-surface text-ink-secondary transition-colors hover:border-hairline-strong hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-50"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${graphLoading ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
        </button>

        {isAuthEnabled && user ? (
          <span
            title={`Signed in role: ${role}`}
            className="hidden items-center rounded-full border border-hairline bg-surface px-2.5 py-1 font-mono text-[10px] font-semibold uppercase tracking-wider text-ink-secondary sm:inline-flex"
          >
            {role}
          </span>
        ) : null}

        <Link
          href="/settings"
          title={user?.email ? `${user.email} (${role})` : "Operations Lead profile"}
          className="hidden h-9 w-9 items-center justify-center rounded-full bg-accent font-mono text-[11px] font-bold text-accent-ink transition-opacity hover:opacity-90 sm:inline-flex"
        >
          {initials}
        </Link>

        {isAuthEnabled && user ? (
          <button
            type="button"
            onClick={() => void handleSignOut()}
            disabled={signingOut}
            title="Sign out"
            aria-label="Sign out"
            className="inline-flex h-9 items-center gap-1.5 rounded-full border border-hairline bg-surface px-3 text-xs font-medium text-ink-secondary transition-colors hover:border-hairline-strong hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-50"
          >
            <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="hidden md:inline">{signingOut ? "Signing out…" : "Sign out"}</span>
          </button>
        ) : null}
      </div>
    </header>
  );
}
