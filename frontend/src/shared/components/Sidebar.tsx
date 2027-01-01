"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  ChevronDown,
  LayoutDashboard,
  Network,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Settings,
  ShieldCheck,
  Upload,
  X,
  type LucideIcon,
} from "lucide-react";

import { useAuth } from "@/features/auth/AuthProvider";
import { selectLatestResponse } from "@/features/simulation/slices/simulationSelectors";
import { BrandLogo } from "@/shared/components/BrandLogo";
import { cn } from "@/shared/utils/format";
import { useAppSelector } from "@/store";

interface NavItem {
  label: string;
  href: string;
  matchPaths: string[];
  icon: LucideIcon;
  badge?: string | number;
  badgeTone?: "neutral" | "accent" | "warning" | "danger" | "feasible";
}

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const pathname = usePathname();
  const normalizedPath =
    !pathname || pathname === "/" ? "/" : pathname.replace(/\/+$/, "") || "/";
  const mobileDialogRef = useRef<HTMLDialogElement | null>(null);
  const [navFilter, setNavFilter] = useState("");
  const [analysisOpen, setAnalysisOpen] = useState(true);

  const { nodes, connectionStatus } = useAppSelector((state) => state.dashboard);
  const { user, role, canAdmin, isAuthEnabled } = useAuth();
  const displayInitials = user?.email
    ? (user.email.split("@")[0]?.slice(0, 2) || "TP").toUpperCase()
    : "TP";
  const displayName =
    (typeof user?.user_metadata?.full_name === "string" && user.user_metadata.full_name.trim()) ||
    user?.email ||
    "Operations Lead";
  const displaySubtitle = isAuthEnabled && user ? `Role · ${role}` : "Team PHOTON";
  const latestResponse = useAppSelector(selectLatestResponse);
  const recoveryResult = useAppSelector((state) => state.recovery.result);

  const breachedOrdersCount = latestResponse?.stockout.total_breached ?? 0;

  const workspaceItems: NavItem[] = useMemo(
    () => [
      {
        label: "Dashboard",
        href: "/dashboard",
        matchPaths: ["/dashboard"],
        icon: LayoutDashboard,
      },
      {
        label: "Supply Chain Overview",
        href: "/overview",
        matchPaths: ["/overview"],
        icon: Network,
        badge: nodes.length > 0 ? nodes.length : undefined,
        badgeTone: "neutral",
      },
      {
        label: "Data Import",
        href: "/import",
        matchPaths: ["/import"],
        icon: Upload,
        badge: isAuthEnabled && !canAdmin ? "Admin" : undefined,
        badgeTone: "neutral",
      },
    ],
    [canAdmin, isAuthEnabled, nodes.length]
  );

  const analysisItems: NavItem[] = useMemo(
    () => [
      {
        label: "Disruption Simulation",
        href: "/simulation",
        matchPaths: ["/simulation"],
        icon: Activity,
        badge:
          breachedOrdersCount > 0
            ? breachedOrdersCount
            : latestResponse
              ? 1
              : undefined,
        badgeTone:
          breachedOrdersCount > 0
            ? "danger"
            : latestResponse
              ? "warning"
              : "neutral",
      },
      {
        label: "Recovery Engine",
        href: "/recovery",
        matchPaths: ["/recovery"],
        icon: ShieldCheck,
        badge: recoveryResult?.total_feasible_options,
        badgeTone: recoveryResult ? "feasible" : "neutral",
      },
    ],
    [breachedOrdersCount, latestResponse, recoveryResult]
  );

  const systemItems: NavItem[] = useMemo(
    () => [
      {
        label: "Settings",
        href: "/settings",
        matchPaths: ["/settings"],
        icon: Settings,
      },
    ],
    []
  );

  const filterList = (items: NavItem[]) => {
    const q = navFilter.trim().toLowerCase();
    if (!q) return items;
    return items.filter((item) => item.label.toLowerCase().includes(q));
  };

  useEffect(() => {
    const dialog = mobileDialogRef.current;
    if (!dialog) return;

    if (mobileOpen && !dialog.open) {
      dialog.showModal();
    } else if (!mobileOpen && dialog.open) {
      dialog.close();
    }
  }, [mobileOpen]);

  const badgeClass = (tone: NavItem["badgeTone"], isActive: boolean) => {
    if (isActive) {
      return "bg-canvas/15 text-canvas border-canvas/20";
    }
    switch (tone) {
      case "danger":
        return "bg-status-breached-bg text-status-danger border-status-breached-border";
      case "warning":
        return "bg-status-critical-bg text-status-warning border-status-critical-border";
      case "feasible":
        return "bg-status-feasible-bg text-status-feasible border-status-feasible-border";
      default:
        return "bg-surface text-ink-secondary border-hairline";
    }
  };

  const renderItem = (
    item: NavItem,
    isCollapsed: boolean,
    onItemClick?: () => void,
    nested = false
  ) => {
    const Icon = item.icon;
    const isActive = item.matchPaths.includes(normalizedPath);

    return (
      <li key={item.href}>
        <Link
          href={item.href}
          onClick={onItemClick}
          aria-current={isActive ? "page" : undefined}
          title={isCollapsed ? item.label : undefined}
          className={cn(
            "group relative flex items-center justify-between gap-2 rounded-full px-3 py-2 text-[12.5px] transition-all duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
            isActive
              ? "bg-ink font-semibold text-canvas shadow-sm"
              : "font-medium text-ink-secondary hover:bg-surface/70 hover:text-ink",
            nested &&
              !isCollapsed &&
              "ml-3 rounded-l-none rounded-r-full border-l border-hairline pl-3",
            isCollapsed && "justify-center px-2 py-2"
          )}
        >
          <span className="flex min-w-0 items-center gap-2.5">
            <Icon
              className={cn(
                "h-4 w-4 shrink-0 transition-colors",
                isActive ? "text-accent" : "text-ink-subtle group-hover:text-ink"
              )}
              aria-hidden="true"
            />
            {!isCollapsed ? <span className="truncate">{item.label}</span> : null}
          </span>

          {!isCollapsed && item.badge !== undefined ? (
            <span
              className={cn(
                "inline-flex h-5 min-w-[20px] shrink-0 items-center justify-center rounded-full border px-1.5 font-mono text-[10px] font-semibold tabular-nums",
                badgeClass(item.badgeTone, isActive)
              )}
            >
              {item.badge}
            </span>
          ) : null}
        </Link>
      </li>
    );
  };

  const renderNav = (isCollapsed: boolean, onItemClick?: () => void) => {
    const workspace = filterList(workspaceItems);
    const analysis = filterList(analysisItems);
    const system = filterList(systemItems);
    const isAnalysisActive = analysisItems.some((i) =>
      i.matchPaths.includes(normalizedPath)
    );

    return (
      <nav aria-label="Primary" className="flex-1 overflow-y-auto px-3 py-3">
        {!isCollapsed ? (
          <div className="mb-3.5">
            <div className="relative flex items-center">
              <Search
                className="pointer-events-none absolute left-3 h-3.5 w-3.5 text-ink-subtle"
                aria-hidden="true"
              />
              <input
                type="search"
                value={navFilter}
                onChange={(e) => setNavFilter(e.target.value)}
                placeholder="Search modules..."
                aria-label="Filter navigation modules"
                className="h-8 w-full rounded-lg border border-hairline bg-surface/75 pl-8 pr-8 text-xs text-ink placeholder:text-ink-subtle focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent"
              />
              <kbd className="pointer-events-none absolute right-2 rounded border border-hairline bg-elevated px-1 font-mono text-[9px] text-ink-secondary">
                ⌘K
              </kbd>
            </div>
          </div>
        ) : null}

        {workspace.length > 0 ? (
          <div>
            {!isCollapsed ? (
              <p className="mb-1.5 px-3 font-mono text-[10px] font-semibold uppercase tracking-wider text-ink-subtle">
                Workspace
              </p>
            ) : null}
            <ul className="space-y-1">
              {workspace.map((item) => renderItem(item, isCollapsed, onItemClick))}
            </ul>
          </div>
        ) : null}

        {analysis.length > 0 ? (
          <div className="mt-3 border-t border-hairline/70 pt-2">
            {!isCollapsed ? (
              <button
                type="button"
                onClick={() => setAnalysisOpen((o) => !o)}
                className={cn(
                  "mb-1 flex w-full items-center justify-between rounded-full px-3 py-1.5 font-mono text-[10px] font-semibold uppercase tracking-wider transition-colors",
                  isAnalysisActive ? "text-ink" : "text-ink-subtle hover:text-ink"
                )}
              >
                <span>Analysis</span>
                <ChevronDown
                  className={cn(
                    "h-3.5 w-3.5 transition-transform duration-150",
                    analysisOpen ? "rotate-0" : "-rotate-90"
                  )}
                  aria-hidden="true"
                />
              </button>
            ) : null}

            {isCollapsed || analysisOpen ? (
              <ul className="space-y-1">
                {analysis.map((item) =>
                  renderItem(item, isCollapsed, onItemClick, true)
                )}
              </ul>
            ) : null}
          </div>
        ) : null}

        {system.length > 0 ? (
          <div className="mt-3 border-t border-hairline/70 pt-2">
            {!isCollapsed ? (
              <p className="mb-1 px-3 font-mono text-[10px] font-semibold uppercase tracking-wider text-ink-subtle">
                System
              </p>
            ) : null}
            <ul className="space-y-1">
              {system.map((item) => renderItem(item, isCollapsed, onItemClick))}
            </ul>
          </div>
        ) : null}
      </nav>
    );
  };

  const footerCard = (
    <div className="space-y-2 border-t border-hairline/80 p-3">
      <div className="rounded-xl border border-hairline bg-surface/90 p-2.5">
        <div className="flex items-center justify-between gap-2">
          <div>
            <p className="text-[11px] font-semibold text-ink">Decision Engine</p>
            <p className="font-mono text-[10px] text-ink-secondary">
              {nodes.length} nodes · 72h Sim
            </p>
          </div>
          <span
            className={cn(
              "rounded-full border px-2 py-0.5 font-mono text-[10px] font-semibold",
              connectionStatus === "connected"
                ? "border-accent-border bg-accent text-accent-ink"
                : "border-status-breached-border bg-status-breached-bg text-status-danger"
            )}
          >
            {connectionStatus === "connected" ? "CP-SAT" : "Offline"}
          </span>
        </div>
        <div className="mt-2 h-1.5 w-full overflow-hidden rounded-full bg-subtle">
          <div
            className={cn(
              "h-full rounded-full transition-all",
              connectionStatus === "connected"
                ? "w-full bg-status-feasible"
                : "w-1/4 bg-status-danger"
            )}
          />
        </div>
      </div>

      <Link
        href="/settings"
        className="flex items-center gap-2.5 rounded-xl border border-hairline bg-surface/75 px-2.5 py-2 transition-colors hover:border-hairline-strong"
      >
        <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-accent text-[11px] font-bold text-accent-ink">
          {displayInitials}
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-xs font-semibold text-ink">{displayName}</p>
          <p className="truncate font-mono text-[10px] text-ink-secondary">
            {displaySubtitle}
          </p>
        </div>
      </Link>
    </div>
  );

  return (
    <>
      <aside
        aria-label="Sidebar"
        className={cn(
          "hidden shrink-0 flex-col border border-hairline bg-rail text-ink shadow-card transition-[width] duration-200 lg:sticky lg:top-3 lg:my-3 lg:ml-3 lg:flex lg:h-[calc(100dvh-1.5rem)] lg:rounded-2xl",
          collapsed ? "w-[72px]" : "w-[252px]"
        )}
      >
        <div
          className={cn(
            "flex h-14 items-center border-b border-hairline/80",
            collapsed ? "justify-center gap-1 px-1.5" : "justify-between px-3.5"
          )}
        >
          <Link
            href="/"
            title={collapsed ? "RE:Flow Home" : undefined}
            className={cn(
              "flex min-w-0 items-center rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
              collapsed && "justify-center"
            )}
          >
            <BrandLogo variant="sidebar" collapsed={collapsed} subtitle="Team PHOTON" />
          </Link>

          <button
            type="button"
            data-testid="sidebar-toggle"
            onClick={onToggleCollapse}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            aria-expanded={!collapsed}
            className="shrink-0 rounded-lg border border-hairline bg-surface/80 p-1.5 text-ink-secondary transition-colors hover:border-hairline-strong hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            {collapsed ? (
              <PanelLeftOpen className="h-3.5 w-3.5" aria-hidden="true" />
            ) : (
              <PanelLeftClose className="h-3.5 w-3.5" aria-hidden="true" />
            )}
          </button>
        </div>

        {renderNav(collapsed)}

        {!collapsed ? footerCard : null}
      </aside>

      <dialog
        ref={mobileDialogRef}
        id="mobile-nav-drawer"
        aria-label="Navigation menu"
        onClose={onCloseMobile}
        onClick={(e) => {
          if (e.target === mobileDialogRef.current) {
            onCloseMobile();
          }
        }}
        className="m-0 h-dvh max-h-none w-72 max-w-[86vw] border-r border-hairline bg-rail p-0 text-ink shadow-xl lg:hidden"
      >
        <div className="flex h-full flex-col">
          <div className="flex h-14 items-center justify-between border-b border-hairline px-4">
            <Link
              href="/"
              onClick={onCloseMobile}
              className="flex items-center rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <BrandLogo variant="sidebar" subtitle="Team PHOTON" />
            </Link>
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="rounded-md p-1.5 text-ink-secondary hover:bg-subtle-hover hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          {renderNav(false, onCloseMobile)}

          {footerCard}
        </div>
      </dialog>
    </>
  );
}
