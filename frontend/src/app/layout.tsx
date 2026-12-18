import type { Metadata } from "next";
import type { ReactNode } from "react";

import { AppShell } from "@/shared/components/AppShell";

import "./globals.css";
import { Providers } from "./providers";

export const metadata: Metadata = {
  title: "RE:Flow — Supply Chain Graph, Disruption Simulation & Recovery Platform",
  description:
    "Team PHOTON decision-intelligence platform for 4-tier supply-chain dependency mapping, 72-hour disruption simulation, OR-Tools recovery optimization, and CSV/XLSX data import.",
};

const THEME_INIT_SCRIPT = `
(function() {
  try {
    var stored = window.localStorage.getItem("reflow_theme");
    var prefersDark = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;
    var mode = (stored === "dark" || stored === "deep-black") ? "dark" : (stored === "light" ? "light" : (prefersDark ? "dark" : "light"));
    var root = document.documentElement;
    if (mode === "dark") {
      root.classList.add("dark");
    } else {
      root.classList.remove("dark");
    }
    root.dataset.theme = mode;
    root.style.colorScheme = mode;
  } catch (e) {}
})();
`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="bg-page-gradient min-h-screen text-ink antialiased">
        <Providers>
          <AppShell>{children}</AppShell>
        </Providers>
      </body>
    </html>
  );
}
