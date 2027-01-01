"use client";

import { LockKeyhole } from "lucide-react";

import { useAuth } from "@/features/auth/AuthProvider";
import { Badge } from "@/shared/components/Badge";
import type { AppRole } from "@/shared/lib/supabaseClient";

interface RoleNoticeProps {
  requiredRole: Exclude<AppRole, "viewer">;
  actionLabel: string;
}

/**
 * Displays an unobtrusive Warm Ivory / Obsidian Carbon RBAC notice when the
 * signed-in user's role is below the required threshold for write/compute actions.
 */
export function RoleNotice({ requiredRole, actionLabel }: RoleNoticeProps) {
  const { role } = useAuth();
  const requiredTitle = requiredRole === "admin" ? "Admin" : "Planner";

  return (
    <div
      role="status"
      className="glass-secondary flex flex-wrap items-center justify-between gap-3 rounded-xl border border-hairline px-4 py-3 text-xs text-ink-secondary"
    >
      <div className="flex items-center gap-2.5">
        <span className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-lg border border-hairline bg-surface text-ink-muted">
          <LockKeyhole className="h-3.5 w-3.5" aria-hidden="true" />
        </span>
        <div>
          <p className="font-medium text-ink">
            Read-only mode · Requires <span className="font-semibold">{requiredTitle}</span> role
          </p>
          <p className="mt-0.5 text-[11px] text-ink-secondary">
            Your current role (<span className="font-mono font-semibold text-ink">{role}</span>) allows viewing data, while {actionLabel} requires {requiredTitle} access.
          </p>
        </div>
      </div>
      <Badge tone="neutral" className="uppercase">
        {role}
      </Badge>
    </div>
  );
}
