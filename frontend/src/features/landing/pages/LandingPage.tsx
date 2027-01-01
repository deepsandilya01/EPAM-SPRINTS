"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity,
  ArrowDown,
  ArrowRight,
  Layers,
  Menu,
  Network,
  ShieldCheck,
  X,
} from "lucide-react";

import { BrandLogo } from "@/shared/components/BrandLogo";
import { buttonClasses } from "@/shared/components/Button";
import { SkeletonBlock } from "@/shared/components/LoadingState";
import { ThemeToggle } from "@/shared/components/ThemeToggle";
import { useAuth } from "@/features/auth/AuthProvider";
import { cn } from "@/shared/utils/format";

const HeroNetwork3D = dynamic(
  () => import("@/features/landing/components/HeroNetwork3D"),
  {
    ssr: false,
    loading: () => (
      <div className="glass-surface rounded-2xl border border-hairline p-4 sm:p-5">
        <SkeletonBlock className="mb-3 h-5 w-44" />
        <SkeletonBlock className="my-3 h-[300px] w-full rounded-xl sm:h-[360px]" />
        <SkeletonBlock className="mt-3 h-4 w-56" />
      </div>
    ),
  }
);

const NAV_LINKS = [
  { label: "Product", href: "#product" },
  { label: "Features", href: "#features" },
  { label: "How It Works", href: "#how-it-works" },
];

const WORKFLOW_STEPS = [
  {
    step: "01",
    title: "Map dependencies",
    description:
      "Inspect suppliers, BOM parts, finished products, and customer orders in a validated directed graph.",
    icon: Layers,
    href: "/overview",
  },
  {
    step: "02",
    title: "Simulate disruptions",
    description:
      "Trace ripple effects across tiers and evaluate hourly inventory depletion and order breach windows.",
    icon: Activity,
    href: "/simulation",
  },
  {
    step: "03",
    title: "Optimize recovery",
    description:
      "Rank feasible alternate suppliers and express freight strategies tuned by cost and delivery speed.",
    icon: ShieldCheck,
    href: "/recovery",
  },
];

const PLATFORM_MODULES = [
  {
    id: "mapping",
    title: "Supply Chain Mapping",
    route: "/overview",
    actionLabel: "Open Network Overview",
    summary:
      "Inspect validated directed dependencies linking suppliers, BOM parts, finished products, and customer orders.",
    stages: [
      { label: "Node Tiers", detail: "Supplier · BOM Part · Finished Product · Customer Order" },
      { label: "Edge Semantics", detail: "SUPPLIES · USED_IN · FULFILLS directed validation" },
      { label: "Integrity Checks", detail: "Directed acyclic validation & scenario import pipeline" },
    ],
  },
  {
    id: "simulation",
    title: "Disruption Simulation",
    route: "/simulation",
    actionLabel: "Launch Simulation Workbench",
    summary:
      "Configure supplier disruption duration and capacity impact to evaluate downstream ripple effects and intervention windows.",
    stages: [
      { label: "Propagation Engine", detail: "Downstream dependency traversal from disrupted nodes" },
      { label: "Timeline Model", detail: "Hourly buffer depletion and delivery delay calculation" },
      { label: "Order Impact", detail: "Affected finished products and SLA breach visibility" },
    ],
  },
  {
    id: "recovery",
    title: "Recovery Optimization",
    route: "/recovery",
    actionLabel: "Explore Recovery Planner",
    summary:
      "Evaluate alternate suppliers, express freight alternatives, and priority fulfillment trade-offs under operational constraints.",
    stages: [
      { label: "Solver Engine", detail: "Constraint-based optimization using OR-Tools" },
      { label: "Option Ranking", detail: "Cost vs. recovery lead-time feasibility comparison" },
      { label: "Execution Plan", detail: "Structured supplier switching and expedition actions" },
    ],
  },
] as const;

const VIEWPORT_ONCE = { once: true, amount: 0.2 } as const;

export function LandingPage() {
  const { session, isAuthEnabled, loading, signOut } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [activeModuleId, setActiveModuleId] = useState<(typeof PLATFORM_MODULES)[number]["id"]>("mapping");
  const canAccessDashboard = !isAuthEnabled || (!loading && Boolean(session));
  const workspaceTarget = (protectedHref: string) =>
    canAccessDashboard ? protectedHref : "/login";

  useEffect(() => {
    if (!mobileMenuOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileMenuOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [mobileMenuOpen]);

  return (
    <div className="bg-page-gradient relative flex min-h-screen flex-col overflow-x-clip text-ink">
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-x-0 top-0 h-[760px]"
        style={{ background: "var(--gradient-hero)" }}
      />

      {/* A. Minimal Navbar */}
      <header className="glass-surface sticky top-0 z-30 border-b border-hairline">
        <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
          <Link
            href="/"
            className="inline-flex items-center rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <BrandLogo variant="navbar" animateEntrance />
          </Link>

          <nav
            aria-label="Primary landing navigation"
            className="hidden items-center gap-1 md:flex"
          >
            {NAV_LINKS.map((link) => (
              <a
                key={link.href}
                href={link.href}
                className="rounded-lg px-3 py-1.5 text-xs font-medium text-ink-secondary transition-colors hover:bg-subtle/70 hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              >
                {link.label}
              </a>
            ))}
          </nav>

          <div className="flex items-center gap-2 sm:gap-2.5">
            <ThemeToggle compact className="sm:px-1" />

            {canAccessDashboard ? (
              <>
                {isAuthEnabled && session ? (
                  <button
                    type="button"
                    onClick={() => void signOut()}
                    className={buttonClasses({
                      variant: "secondary",
                      size: "sm",
                      className: "hidden rounded-lg px-3 sm:inline-flex",
                    })}
                  >
                    Sign out
                  </button>
                ) : null}
                <motion.div whileHover={{ y: -1 }} whileTap={{ scale: 0.98 }}>
                  <Link
                    href="/dashboard"
                    className={buttonClasses({
                      variant: "primary",
                      size: "sm",
                      className: "hidden rounded-lg px-3.5 font-semibold shadow-sm sm:inline-flex",
                    })}
                  >
                    Go to Dashboard
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </motion.div>
              </>
            ) : (
              <>
                <Link
                  href="/login"
                  className={buttonClasses({
                    variant: "secondary",
                    size: "sm",
                    className: "hidden rounded-lg px-3 sm:inline-flex",
                  })}
                >
                  Sign in
                </Link>
                <motion.div whileHover={{ y: -1 }} whileTap={{ scale: 0.98 }}>
                  <Link
                    href="/signup"
                    className={buttonClasses({
                      variant: "primary",
                      size: "sm",
                      className: "hidden rounded-lg px-3.5 font-semibold shadow-sm sm:inline-flex",
                    })}
                  >
                    Get Started
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </motion.div>
              </>
            )}

            <button
              type="button"
              onClick={() => setMobileMenuOpen((prev) => !prev)}
              aria-label={mobileMenuOpen ? "Close menu" : "Open menu"}
              aria-expanded={mobileMenuOpen}
              aria-controls="landing-mobile-menu"
              className="inline-flex h-8 w-8 items-center justify-center rounded-lg border border-hairline bg-surface/80 text-ink transition-colors hover:bg-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent md:hidden"
            >
              {mobileMenuOpen ? (
                <X className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Menu className="h-4 w-4" aria-hidden="true" />
              )}
            </button>
          </div>
        </div>

        <AnimatePresence>
          {mobileMenuOpen ? (
            <motion.div
              id="landing-mobile-menu"
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: "auto" }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
              className="glass-surface overflow-hidden border-t border-hairline md:hidden"
            >
              <nav
                aria-label="Mobile landing navigation"
                className="mx-auto flex max-w-6xl flex-col gap-1 px-4 py-3 sm:px-6"
              >
                {NAV_LINKS.map((link) => (
                  <a
                    key={link.href}
                    href={link.href}
                    onClick={() => setMobileMenuOpen(false)}
                    className="rounded-lg px-3 py-2 text-sm font-medium text-ink-secondary transition-colors hover:bg-subtle hover:text-ink"
                  >
                    {link.label}
                  </a>
                ))}
                <div className="mt-2 flex flex-col gap-2 border-t border-hairline pt-3">
                  {canAccessDashboard ? (
                    <>
                      <Link
                        href="/dashboard"
                        onClick={() => setMobileMenuOpen(false)}
                        className={buttonClasses({
                          variant: "primary",
                          size: "md",
                          className: "w-full justify-center rounded-lg font-semibold",
                        })}
                      >
                        Go to Dashboard
                        <ArrowRight className="h-4 w-4" aria-hidden="true" />
                      </Link>
                      {isAuthEnabled && session ? (
                        <button
                          type="button"
                          onClick={() => {
                            setMobileMenuOpen(false);
                            void signOut();
                          }}
                          className={buttonClasses({
                            variant: "secondary",
                            size: "md",
                            className: "w-full justify-center rounded-lg",
                          })}
                        >
                          Sign out
                        </button>
                      ) : null}
                    </>
                  ) : (
                    <>
                      <Link
                        href="/login"
                        onClick={() => setMobileMenuOpen(false)}
                        className={buttonClasses({
                          variant: "primary",
                          size: "md",
                          className: "w-full justify-center rounded-lg font-semibold",
                        })}
                      >
                        Sign in
                        <ArrowRight className="h-4 w-4" aria-hidden="true" />
                      </Link>
                      <Link
                        href="/signup"
                        onClick={() => setMobileMenuOpen(false)}
                        className={buttonClasses({
                          variant: "secondary",
                          size: "md",
                          className: "w-full justify-center rounded-lg",
                        })}
                      >
                        Create account
                      </Link>
                    </>
                  )}
                </div>
              </nav>
            </motion.div>
          ) : null}
        </AnimatePresence>
      </header>

      <main className="relative mx-auto w-full max-w-6xl flex-1 space-y-20 px-4 py-12 sm:space-y-24 sm:px-6 sm:py-16 lg:px-8 lg:py-20">
        {/* B. Hero */}
        <section
          id="product"
          aria-labelledby="hero-heading"
          className="scroll-mt-24 grid grid-cols-1 items-center gap-10 lg:grid-cols-12 lg:gap-12"
        >
          <motion.div
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
            className="space-y-6 lg:col-span-5"
          >
            <motion.span
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.22, delay: 0.04 }}
              className="glass-secondary inline-flex items-center gap-2 rounded-full border border-hairline px-3.5 py-1 text-xs font-medium text-ink-secondary"
            >
              <span className="h-2 w-2 rounded-full bg-accent" aria-hidden="true" />
              Supply Chain Decision Intelligence
            </motion.span>

            <motion.h1
              id="hero-heading"
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.26, delay: 0.08 }}
              className="text-4xl font-semibold tracking-tight text-ink sm:text-5xl lg:leading-[1.06]"
            >
              <span className="block">See the Ripple.</span>
              <span className="mt-1 block text-accent-label">Recover Smarter.</span>
            </motion.h1>

            <motion.p
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.26, delay: 0.12 }}
              className="max-w-lg text-base leading-relaxed text-ink-secondary sm:text-lg"
            >
              Understand supply-chain dependencies, simulate disruption impact, and
              discover smarter recovery decisions.
            </motion.p>

            <motion.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.26, delay: 0.16 }}
              className="flex flex-wrap items-center gap-3 pt-1"
            >
              <motion.div whileHover={{ y: -1 }} whileTap={{ scale: 0.98 }}>
                <Link
                  href={workspaceTarget("/dashboard")}
                  className={buttonClasses({
                    variant: "primary",
                    size: "md",
                    className: "h-11 rounded-xl px-5 text-sm font-semibold shadow-card",
                  })}
                >
                  {canAccessDashboard ? "Go to Dashboard" : "Sign in to Dashboard"}
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Link>
              </motion.div>

              <motion.div whileHover={{ y: -1 }} whileTap={{ scale: 0.98 }}>
                <a
                  href="#features"
                  className={buttonClasses({
                    variant: "secondary",
                    size: "md",
                    className: "glass-secondary h-11 rounded-xl px-5 text-sm",
                  })}
                >
                  Explore Platform
                  <ArrowDown className="h-4 w-4" aria-hidden="true" />
                </a>
              </motion.div>
            </motion.div>
          </motion.div>

          <motion.div
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.3, delay: 0.06, ease: [0.22, 1, 0.36, 1] }}
            className="lg:col-span-7"
          >
            <HeroNetwork3D />
          </motion.div>
        </section>

        {/* C. Core Capabilities */}
        <motion.section
          id="features"
          aria-labelledby="capabilities-heading"
          initial={{ opacity: 0, y: 14 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={VIEWPORT_ONCE}
          transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
          className="scroll-mt-24 space-y-7"
        >
          <div className="max-w-2xl space-y-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-accent-label">
              Core Capabilities
            </span>
            <h2
              id="capabilities-heading"
              className="text-2xl font-semibold tracking-tight text-ink sm:text-3xl"
            >
              Supply Chain Intelligence, Connected.
            </h2>
          </div>

          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <motion.article
              whileHover={{ y: -3 }}
              transition={{ duration: 0.18, ease: "easeOut" }}
              className="glass-surface flex flex-col justify-between rounded-2xl border border-hairline p-6 lg:col-span-4"
            >
              <div className="space-y-3">
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-accent-border bg-accent-soft text-accent-label">
                  <Network className="h-4.5 w-4.5" aria-hidden="true" />
                </span>
                <h3 className="text-base font-semibold tracking-tight text-ink">
                  Supply Chain Mapping
                </h3>
                <p className="text-xs leading-relaxed text-ink-secondary">
                  Map suppliers, BOM parts, finished products, and customer orders in a
                  cycle-validated directed graph.
                </p>
              </div>
              <div className="mt-5 border-t border-hairline pt-3.5">
                <Link
                  href={workspaceTarget("/overview")}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink transition-colors hover:text-accent-label"
                >
                  {canAccessDashboard ? "Open Network" : "Sign in to Open"}
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
            </motion.article>

            <motion.article
              whileHover={{ y: -3 }}
              transition={{ duration: 0.18, ease: "easeOut" }}
              className="glass-surface flex flex-col justify-between rounded-2xl border border-hairline p-6 lg:col-span-4"
            >
              <div className="space-y-3">
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-status-critical-border bg-status-critical-bg text-status-critical">
                  <Activity className="h-4.5 w-4.5" aria-hidden="true" />
                </span>
                <h3 className="text-base font-semibold tracking-tight text-ink">
                  Disruption Simulation
                </h3>
                <p className="text-xs leading-relaxed text-ink-secondary">
                  Trace downstream impact across dependent assemblies and calculate exact
                  inventory stockout and order breach timing.
                </p>
              </div>
              <div className="mt-5 border-t border-hairline pt-3.5">
                <Link
                  href={workspaceTarget("/simulation")}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink transition-colors hover:text-accent-label"
                >
                  {canAccessDashboard ? "Run Simulation" : "Sign in to Simulate"}
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
            </motion.article>

            <motion.article
              whileHover={{ y: -3 }}
              transition={{ duration: 0.18, ease: "easeOut" }}
              className="glass-surface flex flex-col justify-between rounded-2xl border border-hairline p-6 lg:col-span-4"
            >
              <div className="space-y-3">
                <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl border border-status-feasible-border bg-status-feasible-bg text-status-feasible">
                  <ShieldCheck className="h-4.5 w-4.5" aria-hidden="true" />
                </span>
                <h3 className="text-base font-semibold tracking-tight text-ink">
                  Recovery Optimization
                </h3>
                <p className="text-xs leading-relaxed text-ink-secondary">
                  Evaluate feasible alternate suppliers and express freight trade-offs
                  using constraint-based optimization.
                </p>
              </div>
              <div className="mt-5 border-t border-hairline pt-3.5">
                <Link
                  href={workspaceTarget("/recovery")}
                  className="inline-flex items-center gap-1.5 text-xs font-semibold text-ink transition-colors hover:text-accent-label"
                >
                  {canAccessDashboard ? "Optimize Recovery" : "Sign in to Optimize"}
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              </div>
            </motion.article>
          </div>
        </motion.section>

        {/* D. How It Works */}
        <motion.section
          id="how-it-works"
          aria-labelledby="how-heading"
          initial={{ opacity: 0, y: 14 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={VIEWPORT_ONCE}
          transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
          className="scroll-mt-24 space-y-7"
        >
          <div className="max-w-2xl space-y-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-accent-label">
              How It Works
            </span>
            <h2
              id="how-heading"
              className="text-2xl font-semibold tracking-tight text-ink sm:text-3xl"
            >
              From Disruption to Recovery.
            </h2>
          </div>

          <div className="relative">
            <motion.div
              aria-hidden="true"
              initial={{ scaleX: 0 }}
              whileInView={{ scaleX: 1 }}
              viewport={VIEWPORT_ONCE}
              transition={{ duration: 0.45, ease: [0.22, 1, 0.36, 1] }}
              style={{ originX: 0 }}
              className="pointer-events-none absolute left-12 right-12 top-11 hidden h-px bg-gradient-to-r from-accent-border via-accent to-accent-border md:block"
            />

            <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
              {WORKFLOW_STEPS.map((item, idx) => {
                const Icon = item.icon;
                return (
                  <motion.div
                    key={item.step}
                    initial={{ opacity: 0, y: 10 }}
                    whileInView={{ opacity: 1, y: 0 }}
                    viewport={VIEWPORT_ONCE}
                    transition={{ duration: 0.24, delay: 0.06 * idx }}
                    className="glass-surface relative flex flex-col justify-between rounded-2xl border border-hairline p-6"
                  >
                    <div>
                      <div className="mb-4 flex items-center justify-between gap-3">
                        <span className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-accent-border bg-accent-soft px-2.5 text-xs font-semibold tabular-nums text-accent-label">
                          {item.step}
                        </span>
                        <Icon className="h-4 w-4 text-ink-muted" aria-hidden="true" />
                      </div>
                      <h3 className="text-sm font-semibold text-ink">{item.title}</h3>
                      <p className="mt-2 text-xs leading-relaxed text-ink-secondary">
                        {item.description}
                      </p>
                    </div>
                  </motion.div>
                );
              })}
            </div>
          </div>
        </motion.section>

        {/* E. Actual Platform Preview */}
        <motion.section
          id="platform-preview"
          aria-labelledby="preview-heading"
          initial={{ opacity: 0, y: 14 }}
          whileInView={{ opacity: 1, y: 0 }}
          viewport={VIEWPORT_ONCE}
          transition={{ duration: 0.28, ease: [0.22, 1, 0.36, 1] }}
          className="scroll-mt-24 space-y-6"
        >
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div className="max-w-2xl space-y-2">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-accent-label">
                Platform Preview
              </span>
              <h2
                id="preview-heading"
                className="text-2xl font-semibold tracking-tight text-ink sm:text-3xl"
              >
                Built for Real Supply-Chain Decisions.
              </h2>
            </div>

            <Link
              href={workspaceTarget("/dashboard")}
              className="inline-flex items-center gap-1.5 text-xs font-semibold text-accent-label transition-colors hover:text-ink"
            >
              {canAccessDashboard ? "Open Full Workspace" : "Sign in to Open Workspace"}
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>

          <div className="glass-surface overflow-hidden rounded-2xl border border-hairline p-4 shadow-card sm:p-6">
            <div
              className="flex flex-wrap items-center gap-2 border-b border-hairline pb-4"
              role="tablist"
              aria-label="RE:Flow module preview"
            >
              {PLATFORM_MODULES.map((mod) => {
                const isSelected = mod.id === activeModuleId;
                return (
                  <button
                    key={mod.id}
                    type="button"
                    role="tab"
                    aria-selected={isSelected}
                    onClick={() => setActiveModuleId(mod.id)}
                    className={cn(
                      "rounded-lg border px-3.5 py-2 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                      isSelected
                        ? "border-accent-border bg-accent text-accent-ink"
                        : "border-hairline bg-surface/65 text-ink-secondary hover:bg-subtle/70 hover:text-ink"
                    )}
                  >
                    {mod.title}
                  </button>
                );
              })}
            </div>

            {PLATFORM_MODULES.filter((mod) => mod.id === activeModuleId).map((mod) => (
              <div
                key={mod.id}
                role="tabpanel"
                className="mt-5 grid grid-cols-1 items-start gap-6 lg:grid-cols-12"
              >
                <div className="space-y-4 lg:col-span-5">
                  <h3 className="text-lg font-semibold tracking-tight text-ink">
                    {mod.title}
                  </h3>
                  <p className="text-sm leading-relaxed text-ink-secondary">
                    {mod.summary}
                  </p>
                  <div className="pt-1">
                    <Link
                      href={workspaceTarget(mod.route)}
                      className={buttonClasses({
                        variant: "primary",
                        size: "md",
                        className: "rounded-xl px-4 text-xs font-semibold",
                      })}
                    >
                      {canAccessDashboard ? mod.actionLabel : "Sign in to Access"}
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3 lg:col-span-7">
                  {mod.stages.map((stage) => (
                    <div
                      key={stage.label}
                      className="glass-secondary flex flex-col justify-between rounded-xl border border-hairline p-4"
                    >
                      <span className="text-[11px] font-semibold uppercase tracking-wider text-accent-label">
                        {stage.label}
                      </span>
                      <p className="mt-2 text-xs leading-relaxed text-ink-secondary">
                        {stage.detail}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            ))}
          </div>
        </motion.section>
      </main>

      {/* E. Minimal Footer */}
      <footer className="glass-secondary border-t border-hairline">
        <div className="mx-auto max-w-6xl px-4 py-10 sm:px-6 lg:px-8">
          <div className="grid grid-cols-1 gap-8 sm:grid-cols-2 lg:grid-cols-12">
            <div className="space-y-3 lg:col-span-5">
              <Link
                href="/"
                className="inline-flex items-center rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              >
                <BrandLogo variant="footer" subtitle="Team PHOTON" />
              </Link>
              <p className="max-w-sm text-xs leading-relaxed text-ink-secondary">
                Supply-chain dependency mapping, disruption simulation, and constraint-based
                recovery intelligence.
              </p>
            </div>

            <div className="space-y-2.5 lg:col-span-3">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                Product
              </h3>
              <ul className="space-y-2 text-xs text-ink-secondary">
                <li>
                  <Link href={workspaceTarget("/dashboard")} className="hover:text-ink">
                    Dashboard
                  </Link>
                </li>
                <li>
                  <Link href={workspaceTarget("/overview")} className="hover:text-ink">
                    Supply Chain Mapping
                  </Link>
                </li>
                <li>
                  <Link href={workspaceTarget("/simulation")} className="hover:text-ink">
                    Disruption Simulation
                  </Link>
                </li>
                <li>
                  <Link href={workspaceTarget("/recovery")} className="hover:text-ink">
                    Recovery Optimization
                  </Link>
                </li>
              </ul>
            </div>

            <div className="space-y-2.5 lg:col-span-4">
              <h3 className="text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                Governance &amp; Trust
              </h3>
              <ul className="space-y-2 text-xs text-ink-secondary">
                <li>
                  <Link href="/privacy#privacy-policy" className="hover:text-ink">
                    Privacy Policy
                  </Link>
                </li>
                <li>
                  <Link href="/privacy#terms-of-use" className="hover:text-ink">
                    Terms of Use
                  </Link>
                </li>
                <li>
                  <Link href="/privacy#security-data" className="hover:text-ink">
                    Security &amp; Data Handling
                  </Link>
                </li>
                <li>
                  <Link href="/privacy#quality-reliability" className="hover:text-ink">
                    Quality &amp; Reliability
                  </Link>
                </li>
              </ul>
            </div>
          </div>

          <div className="mt-8 flex flex-wrap items-center justify-between gap-3 border-t border-hairline pt-6 text-[11px] text-ink-muted">
            <p>© {new Date().getFullYear()} RE:Flow · Team PHOTON.</p>
            <p>Supply Chain Decision Intelligence</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
