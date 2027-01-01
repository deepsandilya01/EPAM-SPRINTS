"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowLeft } from "lucide-react";

import { BrandLogo } from "@/shared/components/BrandLogo";
import { buttonClasses } from "@/shared/components/Button";
import { ThemeToggle } from "@/shared/components/ThemeToggle";

interface AuthShellProps {
  mode: "login" | "signup";
  children: ReactNode;
}

/**
 * Shared public-page shell for /login and /signup matching RE:Flow's
 * Warm Ivory Stone / Obsidian Warm Carbon aesthetic.
 */
export function AuthShell({ mode, children }: AuthShellProps) {
  const alternateHref = mode === "login" ? "/signup" : "/login";
  const alternateLabel = mode === "login" ? "Create account" : "Sign in";

  return (
    <div className="bg-page-gradient relative flex min-h-screen flex-col overflow-x-clip text-ink">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-[560px]"
        style={{ background: "var(--gradient-hero)" }}
      />

      <header className="glass-surface sticky top-0 z-30 border-b border-hairline">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
          <Link
            href="/"
            className="inline-flex items-center rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <BrandLogo variant="navbar" subtitle="Workspace Access" />
          </Link>

          <div className="flex items-center gap-2 sm:gap-2.5">
            <Link
              href="/"
              className={buttonClasses({
                variant: "secondary",
                size: "sm",
                className: "rounded-lg",
              })}
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Back to Home</span>
              <span className="sm:hidden">Home</span>
            </Link>

            <ThemeToggle compact />

            <Link
              href={alternateHref}
              className={buttonClasses({
                variant: "primary",
                size: "sm",
                className: "rounded-lg px-3.5 font-semibold shadow-sm",
              })}
            >
              {alternateLabel}
            </Link>
          </div>
        </div>
      </header>

      <main className="relative mx-auto flex w-full max-w-6xl flex-1 flex-col items-center justify-center px-4 py-12 sm:px-6 lg:px-8">
        {children}
      </main>

      <footer className="glass-secondary border-t border-hairline">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-3 px-4 py-5 text-[11px] text-ink-muted sm:px-6 lg:px-8">
          <p>© {new Date().getFullYear()} RE:Flow · Team PHOTON.</p>
          <div className="flex items-center gap-4">
            <Link href="/" className="hover:text-ink">
              Home
            </Link>
            <Link href="/privacy" className="hover:text-ink">
              Privacy &amp; Security
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
