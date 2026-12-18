"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Menu, RefreshCw } from "lucide-react";

import { Button } from "@/shared/components/Button";
import { GlobalSearch } from "@/shared/components/GlobalSearch";
import { ThemeToggle } from "@/shared/components/ThemeToggle";
import { useAppSelector } from "@/store";

interface TopNavProps {
  mobileMenuOpen: boolean;
  onOpenMobileMenu: () => void;
  onRefreshBackend: () => void;
}

const ROUTE_META: Record<string, { group: string; breadcrumb: string }> = {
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
  const { graphLoading } = useAppSelector((state) => state.dashboard);

  const normalizedPath = pathname === "/" ? "/" : pathname.replace(/\/+$/, "");
  const meta = ROUTE_META[normalizedPath] ?? {
    group: "Workspace",
    breadcrumb: "Workspace",
  };

  return (
    <header className="glass-surface sticky top-0 z-30 flex h-14 shrink-0 items-center justify-between gap-3 border-b border-hairline px-4 sm:px-6 lg:px-8">
      <div className="flex min-w-0 items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          aria-expanded={mobileMenuOpen}
          aria-controls="mobile-nav-drawer"
          className="rounded-lg border border-hairline bg-surface/80 p-1.5 text-ink hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent lg:hidden"
        >
          <Menu className="h-4 w-4" aria-hidden="true" />
        </button>

        <nav
          aria-label="Breadcrumb"
          className="flex min-w-0 items-center gap-1.5 text-xs text-ink-muted"
        >
          <Link
            href="/dashboard"
            className="font-semibold text-ink hover:underline focus-visible:outline-none focus-visible:underline"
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

      <div className="flex items-center gap-2 sm:gap-2.5">
        <GlobalSearch />
        <ThemeToggle compact />
        <Button
          variant="secondary"
          size="sm"
          onClick={onRefreshBackend}
          disabled={graphLoading}
          title="Refresh connection and graph"
          aria-label="Refresh connection and graph"
          className="h-9 rounded-lg px-2.5"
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
