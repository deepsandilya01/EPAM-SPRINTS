"use client";

import { useState, type ReactNode } from "react";
import { usePathname } from "next/navigation";

import { isPublicAuthPath } from "@/features/auth/AuthProvider";
import { useBackendSync } from "@/shared/hooks/useBackendSync";

import { Sidebar } from "./Sidebar";
import { TopNav } from "./TopNav";

function WorkspaceShell({ children }: { children: ReactNode }) {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const { refreshBackendData } = useBackendSync();

  return (
    <div className="bg-page-gradient flex min-h-screen w-full text-ink lg:h-dvh lg:overflow-hidden">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-3 focus:z-50 focus:rounded focus:border focus:border-accent focus:bg-surface focus:px-3 focus:py-1.5 focus:text-xs font-medium text-ink focus:shadow-md"
      >
        Skip to main content
      </a>

      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((prev) => !prev)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
      />

      <div className="flex min-w-0 flex-1 flex-col lg:min-h-0">
        <TopNav
          mobileMenuOpen={mobileOpen}
          onOpenMobileMenu={() => setMobileOpen(true)}
          onRefreshBackend={refreshBackendData}
        />
        <main
          id="main-content"
          tabIndex={-1}
          className="mx-auto w-full max-w-[1440px] flex-1 px-4 py-5 focus:outline-none sm:px-6 sm:py-6 lg:min-h-0 lg:overflow-y-auto lg:px-8"
        >
          {children}
        </main>
      </div>
    </div>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const isStandalonePage = isPublicAuthPath(pathname);

  if (isStandalonePage) {
    return <>{children}</>;
  }

  return <WorkspaceShell>{children}</WorkspaceShell>;
}
