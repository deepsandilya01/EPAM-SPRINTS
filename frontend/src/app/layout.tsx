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

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen bg-canvas text-ink antialiased">
        <Providers>
          <AppShell>{children}</AppShell>
        </Providers>
      </body>
    </html>
  );
}
