import type { Metadata } from "next";
import Link from "next/link";
import {
  ArrowLeft,
  ArrowRight,
  Database,
  FileSpreadsheet,
  Info,
  LockKeyhole,
  ShieldCheck,
} from "lucide-react";

import { BrandLogo } from "@/shared/components/BrandLogo";
import { buttonClasses } from "@/shared/components/Button";
import { ThemeToggle } from "@/shared/components/ThemeToggle";

export const metadata: Metadata = {
  title: "Privacy, Security & Reliability — RE:Flow",
  description:
    "Verified privacy, security, data handling, quality, and operational scope disclosures for RE:Flow.",
};

const POLICY_SECTIONS = [
  {
    id: "privacy-policy",
    title: "Privacy Policy",
    icon: LockKeyhole,
    items: [
      "Interface preferences (reflow_theme, reflow_sidebar_collapsed, and optional reflow_api_base_url) are stored locally in your browser's localStorage.",
      "No third-party analytics, advertising trackers, or external profiling beacons are bundled in the RE:Flow frontend.",
      "Deleting or undoing nodes in the graph uses a functional HttpOnly, SameSite=Lax session cookie (STATE_COOKIE) strictly for undo snapshot state.",
    ],
  },
  {
    id: "security-data",
    title: "Security & Data Handling",
    icon: Database,
    items: [
      "Suppliers, BOM parts, products, orders, warehouses, and import audit trails reside in the connected FastAPI service backed by PostgreSQL (or local JSON fallback when unconfigured).",
      "CSV and XLSX uploads are streamed server-side with a strict 10 MB upload size limit and filename sanitization before parsing.",
      "Error handlers sanitize server exception messages and redact database connection URIs client-side before display.",
    ],
  },
  {
    id: "quality-reliability",
    title: "Quality & Reliability",
    icon: ShieldCheck,
    items: [
      "Graph structures undergo cycle detection and relationship validation (SUPPLIES, USED_IN, FULFILLS) prior to disruption simulation.",
      "Simulations compute exact downstream reachability, hourly depletion timelines, and intervention windows directly from active backend graph data.",
      "Data imports run pre-commit blocking/warning validation and impact previews inside transactional Update or confirmed Replace commits.",
    ],
  },
  {
    id: "terms-of-use",
    title: "Terms & Operational Scope",
    icon: Info,
    items: [
      "RE:Flow is a single-tenant supply-chain intelligence platform built by Team PHOTON (EPAM Sprints) without end-user login or role-based access control.",
      "No external compliance certifications or warranty guarantees are claimed; production deployments should enforce edge access control and restrict CORS_ORIGINS / ALLOWED_HOSTS.",
      "Uploaded operational datasets are analyzed strictly within your configured workspace instance.",
    ],
  },
];

export default function PrivacyPage() {
  return (
    <div className="bg-page-gradient min-h-screen text-ink">
      <header className="glass-surface sticky top-0 z-30 border-b border-hairline">
        <div className="mx-auto flex h-16 max-w-5xl items-center justify-between gap-3 px-4 sm:px-6 lg:px-8">
          <Link
            href="/"
            className="inline-flex items-center rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <BrandLogo variant="navbar" subtitle="Governance & Scope" />
          </Link>

          <div className="flex items-center gap-2">
            <Link
              href="/"
              className={buttonClasses({ variant: "secondary", size: "sm" })}
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Back to Home</span>
              <span className="sm:hidden">Home</span>
            </Link>
            <ThemeToggle compact />
            <Link
              href="/dashboard"
              className={buttonClasses({
                variant: "primary",
                size: "sm",
                className: "font-semibold",
              })}
            >
              Go to Dashboard
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-5xl space-y-8 px-4 py-12 sm:px-6 lg:px-8">
        <div className="space-y-3 border-b border-hairline pb-6">
          <span className="glass-amber inline-flex items-center gap-2 rounded-full border px-3 py-1 text-[11px] font-semibold text-accent-label">
            <FileSpreadsheet className="h-3.5 w-3.5" aria-hidden="true" />
            Verified Platform Documentation
          </span>
          <h1 className="text-3xl font-semibold tracking-tight text-ink sm:text-4xl">
            Privacy, Security &amp; Reliability
          </h1>
          <p className="max-w-2xl text-sm leading-relaxed text-ink-secondary">
            Factual summary of how RE:Flow handles browser state, backend storage,
            validation, and single-tenant workspace boundaries.
          </p>
        </div>

        <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
          {POLICY_SECTIONS.map((section) => {
            const Icon = section.icon;
            return (
              <section
                id={section.id}
                key={section.id}
                className="glass-surface scroll-mt-24 rounded-2xl border border-hairline p-6"
              >
                <div className="mb-4 flex items-center gap-2.5">
                  <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg border border-accent-border bg-accent-soft text-accent-label">
                    <Icon className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <h2 className="text-base font-semibold tracking-tight text-ink">
                    {section.title}
                  </h2>
                </div>
                <ul className="space-y-2.5 text-xs leading-relaxed text-ink-secondary">
                  {section.items.map((item) => (
                    <li key={item} className="flex items-start gap-2">
                      <span
                        className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-accent"
                        aria-hidden="true"
                      />
                      <span>{item}</span>
                    </li>
                  ))}
                </ul>
              </section>
            );
          })}
        </div>
      </main>

      <footer className="glass-secondary border-t border-hairline">
        <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-5 text-xs text-ink-muted sm:px-6 lg:px-8">
          <span>© {new Date().getFullYear()} RE:Flow · Team PHOTON</span>
          <div className="flex items-center gap-4">
            <Link href="/" className="hover:text-ink">
              Home
            </Link>
            <Link href="/dashboard" className="hover:text-ink">
              Dashboard
            </Link>
            <Link href="/settings" className="hover:text-ink">
              Settings
            </Link>
          </div>
        </div>
      </footer>
    </div>
  );
}
