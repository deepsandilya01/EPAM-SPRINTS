"use client";

import Link from "next/link";
import { ArrowRight } from "lucide-react";

import { useAuth } from "@/features/auth/AuthProvider";
import { buttonClasses } from "@/shared/components/Button";

export function WorkspaceAccessCta({
  variant = "button",
}: {
  variant?: "button" | "footer-link";
}) {
  const { session, isAuthEnabled, loading } = useAuth();
  const canAccessDashboard = !isAuthEnabled || (!loading && Boolean(session));

  if (variant === "footer-link") {
    return (
      <Link
        href={canAccessDashboard ? "/dashboard" : "/login"}
        className="hover:text-ink"
      >
        {canAccessDashboard ? "Dashboard" : "Sign in"}
      </Link>
    );
  }

  return (
    <Link
      href={canAccessDashboard ? "/dashboard" : "/login"}
      className={buttonClasses({
        variant: "primary",
        size: "sm",
        className: "rounded-lg font-semibold",
      })}
    >
      {canAccessDashboard ? "Go to Dashboard" : "Sign in"}
      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
    </Link>
  );
}
