"use client";

import { useEffect, useRef } from "react";
import Image from "next/image";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  Activity,
  ChevronLeft,
  ChevronRight,
  LayoutDashboard,
  Network,
  Settings,
  ShieldCheck,
  Upload,
  X,
  type LucideIcon,
} from "lucide-react";

import reflowLogo from "@/assets/reflow-logo.svg";
import { cn } from "@/shared/utils/format";

interface NavItem {
  label: string;
  href: string;
  matchPaths: string[];
  icon: LucideIcon;
}

interface NavGroup {
  heading: string;
  items: NavItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    heading: "Workspace",
    items: [
      {
        label: "Dashboard",
        href: "/dashboard",
        matchPaths: ["/", "/dashboard"],
        icon: LayoutDashboard,
      },
      {
        label: "Supply Chain Overview",
        href: "/overview",
        matchPaths: ["/overview"],
        icon: Network,
      },
      {
        label: "Data Import",
        href: "/import",
        matchPaths: ["/import"],
        icon: Upload,
      },
    ],
  },
  {
    heading: "Analysis",
    items: [
      {
        label: "Disruption Simulation",
        href: "/simulation",
        matchPaths: ["/simulation"],
        icon: Activity,
      },
      {
        label: "Recovery Engine",
        href: "/recovery",
        matchPaths: ["/recovery"],
        icon: ShieldCheck,
      },
    ],
  },
  {
    heading: "System",
    items: [
      {
        label: "Settings",
        href: "/settings",
        matchPaths: ["/settings"],
        icon: Settings,
      },
    ],
  },
];

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

function BrandMark({ collapsed }: { collapsed: boolean }) {
  return (
    <Link
      href="/dashboard"
      title={collapsed ? "RE:Flow" : undefined}
      className={cn(
        "flex items-center gap-2.5 rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-rail",
        collapsed && "justify-center"
      )}
    >
      <Image
        src={reflowLogo}
        alt="RE:Flow logo"
        unoptimized
        priority
        className={cn(
          "block shrink-0 object-contain",
          collapsed ? "aspect-[1000/540] h-auto w-11" : "aspect-[1000/540] h-8 w-auto"
        )}
      />
      {!collapsed ? (
        <span className="min-w-0 leading-tight">
          <span className="block text-base font-semibold tracking-tight text-ink">
            RE:Flow
          </span>
          <span className="block text-[10px] font-medium tracking-wide text-ink-muted">
            Team PHOTON
          </span>
        </span>
      ) : null}
    </Link>
  );
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  const pathname = usePathname();
  const normalizedPath = pathname === "/" ? "/" : pathname.replace(/\/+$/, "");
  const mobileDialogRef = useRef<HTMLDialogElement | null>(null);

  useEffect(() => {
    const dialog = mobileDialogRef.current;
    if (!dialog) return;

    if (mobileOpen && !dialog.open) {
      dialog.showModal();
    } else if (!mobileOpen && dialog.open) {
      dialog.close();
    }
  }, [mobileOpen]);

  const renderNav = (isCollapsed: boolean, onItemClick?: () => void) => (
    <nav aria-label="Primary" className="flex-1 overflow-y-auto px-2.5 py-4">
      <div className="space-y-5">
        {NAV_GROUPS.map((group) => (
          <div key={group.heading}>
            {!isCollapsed ? (
              <p className="mb-1.5 px-2.5 text-[11px] font-medium uppercase tracking-wider text-ink-secondary">
                {group.heading}
              </p>
            ) : (
              <div className="mx-2 mb-2 border-t border-hairline" aria-hidden="true" />
            )}
            <ul className="space-y-0.5">
              {group.items.map((item) => {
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
                        "group relative flex items-center gap-2.5 rounded px-2.5 py-2 text-[13px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-1 focus-visible:ring-offset-rail",
                        isActive
                          ? "border border-hairline bg-surface font-medium text-ink"
                          : "border border-transparent font-normal text-ink-secondary hover:bg-subtle-hover/80 hover:text-ink",
                        isCollapsed && "justify-center px-2"
                      )}
                    >
                      {isActive && !isCollapsed ? (
                        <span
                          aria-hidden="true"
                          className="absolute inset-y-1.5 left-0.5 w-0.5 rounded-full bg-accent"
                        />
                      ) : null}
                      <Icon
                        className={cn(
                          "h-4 w-4 shrink-0 transition-colors",
                          isActive ? "text-accent" : "text-ink-muted group-hover:text-ink"
                        )}
                        aria-hidden="true"
                      />
                      {!isCollapsed ? <span className="truncate">{item.label}</span> : null}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>
    </nav>
  );

  return (
    <>
      <aside
        aria-label="Sidebar"
        className={cn(
          "hidden shrink-0 flex-col border-r border-hairline bg-rail text-ink transition-[width] duration-200 lg:flex",
          collapsed ? "w-16" : "w-60"
        )}
      >
        <div
          className={cn(
            "flex h-14 items-center border-b border-hairline",
            collapsed ? "justify-center px-2" : "justify-between px-3.5"
          )}
        >
          <BrandMark collapsed={collapsed} />

          {!collapsed ? (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label="Collapse sidebar"
              aria-expanded={true}
              className="rounded p-1.5 text-ink-muted hover:bg-subtle-hover hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </button>
          ) : null}
        </div>

        {renderNav(collapsed)}

        <div className="border-t border-hairline p-2.5">
          {collapsed ? (
            <button
              type="button"
              onClick={onToggleCollapse}
              aria-label="Expand sidebar"
              aria-expanded={false}
              className="flex w-full items-center justify-center rounded p-2 text-ink-muted hover:bg-subtle-hover hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          ) : (
            <div className="rounded border border-hairline bg-surface px-3 py-2">
              <p className="text-[10px] font-medium uppercase tracking-wider text-ink-muted">
                Decision Engine
              </p>
              <p className="mt-0.5 font-mono text-[11px] font-medium text-ink-secondary">
                DAG · 72h Sim · CP-SAT
              </p>
            </div>
          )}
        </div>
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
        className="m-0 h-dvh max-h-none w-72 max-w-[85vw] border-r border-hairline bg-rail p-0 text-ink shadow-xl lg:hidden"
      >
        <div className="flex h-full flex-col">
          <div className="flex h-14 items-center justify-between border-b border-hairline px-4">
            <BrandMark collapsed={false} />
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="rounded p-1.5 text-ink-muted hover:bg-subtle-hover hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>

          {renderNav(false, onCloseMobile)}

          <div className="border-t border-hairline p-3">
            <div className="rounded border border-hairline bg-surface px-3 py-2">
              <p className="text-[10px] font-medium uppercase tracking-wider text-ink-muted">
                Decision Engine
              </p>
              <p className="mt-0.5 font-mono text-[11px] font-medium text-ink-secondary">
                DAG · 72h Sim · CP-SAT
              </p>
            </div>
          </div>
        </div>
      </dialog>
    </>
  );
}
