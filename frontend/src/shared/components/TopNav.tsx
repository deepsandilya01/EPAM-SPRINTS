"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Menu, RefreshCw } from "lucide-react";

import { Button } from "@/shared/components/Button";
import { StatusIndicator } from "@/shared/components/StatusIndicator";
import { useAppSelector } from "@/store";

interface TopNavProps {
  mobileMenuOpen: boolean;
  onOpenMobileMenu: () => void;
  onRefreshBackend: () => void;
}

const ROUTE_META: Record<string, { group: string; breadcrumb: string }> = {
  "/": { group: "Workspace", breadcrumb: "Dashboard" },
  "/dashboard": { group: "Workspace", breadcrumb: "Dashboard" },
  "/overview": { group: "Workspace", breadcrumb: "Network" },
  "/import": { group: "Workspace", breadcrumb: "Data Import" },
  "/simulation": { group: "Analysis", breadcrumb: "Simulation" },
  "/recovery": { group: "Analysis", breadcrumb: "Recovery" },
  "/settings": { group: "System", breadcrumb: "Settings" },
};

export function TopNav({
  mobileMenuOpen,
  onOpenMobileMenu,
  onRefreshBackend,
}: TopNavProps) {
  const pathname = usePathname();
  const { connectionStatus, health, graphLoading } = useAppSelector(
    (state) => state.dashboard
  );

  const normalizedPath = pathname === "/" ? "/" : pathname.replace(/\/+$/, "");
  const meta = ROUTE_META[normalizedPath] ?? {
    group: "Workspace",
    breadcrumb: "Workspace",
  };

  const connectionTone =
    connectionStatus === "connected"
      ? "feasible"
      : connectionStatus === "not_ready"
        ? "critical"
        : connectionStatus === "disconnected"
          ? "breached"
          : "neutral";

  const connectionLabel =
    connectionStatus === "connected"
      ? "Backend Ready"
      : connectionStatus === "not_ready"
        ? "DB Not Ready"
        : connectionStatus === "disconnected"
          ? "Backend Offline"
          : "Checking Backend";

  return (
    <header className="sticky top-0 z-30 flex h-12 shrink-0 items-center justify-between gap-4 border-b border-hairline bg-surface px-4 sm:px-6 lg:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          aria-expanded={mobileMenuOpen}
          aria-controls="mobile-nav-drawer"
          className="rounded border border-hairline bg-surface p-1.5 text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent lg:hidden"
        >
          <Menu className="h-4 w-4" aria-hidden="true" />
        </button>

        <nav
          aria-label="Breadcrumb"
          className="flex min-w-0 items-center gap-1.5 text-xs text-ink-muted"
        >
          <Link
            href="/dashboard"
            className="font-medium text-ink hover:underline focus-visible:outline-none focus-visible:underline"
          >
            RE:Flow
          </Link>
          <span aria-hidden="true">/</span>
          <span className="hidden sm:inline">{meta.group}</span>
          <span className="hidden sm:inline" aria-hidden="true">
            /
          </span>
          <span className="truncate font-medium text-ink">
            {meta.breadcrumb}
          </span>
        </nav>
      </div>

      <div className="flex items-center gap-2.5">
        <Badge tone={connectionTone} className="hidden sm:inline-flex">
          <span
            className={`h-1.5 w-1.5 rounded-full ${
              connectionStatus === "connected"
                ? "bg-status-feasible"
                : connectionStatus === "not_ready"
                  ? "bg-status-critical"
                  : connectionStatus === "disconnected"
                    ? "bg-status-breached"
                    : "bg-ink-muted"
            }`}
          />

          {health ? (
            <>
              <span className="h-3.5 w-px bg-hairline hidden md:block" aria-hidden="true" />
              <span className="hidden text-[11px] tabular-nums text-ink-muted md:inline">
                {health.node_count}N · {health.edge_count}E
              </span>
            </>
          ) : null}
        </div>

        <Button
          variant="secondary"
          size="sm"
          onClick={onRefreshBackend}
          disabled={graphLoading}
          title="Refresh connection and graph"
          aria-label="Refresh connection and graph"
        >
          <RefreshCw
            className={`h-3.5 w-3.5 ${graphLoading ? "animate-spin" : ""}`}
            aria-hidden="true"
          />
          <span className="hidden sm:inline">Sync</span>
        </Button>
      </div>
    </header>
  );
}
