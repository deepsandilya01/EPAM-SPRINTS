"use client";

import { usePathname } from "next/navigation";

import { DashboardPage } from "@/features/dashboard/pages/DashboardPage";
import { OverviewPage } from "@/features/dashboard/pages/OverviewPage";
import { ImportPage } from "@/features/importing/pages/ImportPage";
import { LandingPage } from "@/features/landing/pages/LandingPage";
import { RecoveryPage } from "@/features/recovery/pages/RecoveryPage";
import { SettingsPage } from "@/features/settings/pages/SettingsPage";
import { SimulationPage } from "@/features/simulation/pages/SimulationPage";

export function AppRoutes() {
  const pathname = usePathname();

  if (pathname === "/") {
    return <LandingPage />;
  }
  if (pathname === "/simulation") {
    return <SimulationPage />;
  }
  if (pathname === "/recovery") {
    return <RecoveryPage />;
  }
  if (pathname === "/import") {
    return <ImportPage />;
  }
  if (pathname === "/overview") {
    return <OverviewPage />;
  }
  if (pathname === "/settings") {
    return <SettingsPage />;
  }

  return <DashboardPage />;
}
