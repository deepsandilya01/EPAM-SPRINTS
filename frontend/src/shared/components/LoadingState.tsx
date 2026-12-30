import type { ReactNode } from "react";
import { AlertCircle, Loader2, X } from "lucide-react";

import { cn } from "@/shared/utils/format";

export function LoadingState({
  label = "Loading...",
  className,
}: {
  label?: string;
  className?: string;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={cn(
        "glass-surface flex items-center justify-center gap-2.5 rounded-xl border border-hairline px-5 py-8 text-xs text-ink-muted",
        className
      )}
    >
      <Loader2 className="h-4 w-4 animate-spin text-accent-label" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function SkeletonBlock({ className }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn("animate-pulse rounded-lg bg-subtle/80", className)}
    />
  );
}

export function DashboardSkeleton({ label = "Loading supply network…" }: { label?: string }) {
  return (
    <div role="status" aria-live="polite" aria-label={label} className="space-y-5">
      <div className="glass-surface grid grid-cols-1 gap-4 rounded-xl border border-hairline p-4 sm:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((idx) => (
          <div key={idx} className="space-y-2">
            <SkeletonBlock className="h-3.5 w-24" />
            <SkeletonBlock className="h-7 w-20" />
            <SkeletonBlock className="h-3 w-28" />
          </div>
        ))}
      </div>
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <div className="glass-surface space-y-3 rounded-xl border border-hairline p-5 lg:col-span-6">
          <SkeletonBlock className="h-4 w-40" />
          <SkeletonBlock className="h-8 w-32" />
          <SkeletonBlock className="h-3 w-full" />
        </div>
        <div className="glass-surface space-y-3 rounded-xl border border-hairline p-5 lg:col-span-6">
          <SkeletonBlock className="h-4 w-44" />
          <SkeletonBlock className="h-3 w-full" />
          <SkeletonBlock className="h-3 w-5/6" />
          <SkeletonBlock className="h-3 w-4/6" />
        </div>
      </div>
      <p className="text-center text-xs text-ink-muted">{label}</p>
    </div>
  );
}

export function GraphSkeleton({ label = "Loading supply chain graph…" }: { label?: string }) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-label={label}
      className="glass-surface space-y-4 rounded-xl border border-hairline p-5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <SkeletonBlock className="h-4 w-44" />
        <SkeletonBlock className="h-7 w-36" />
      </div>
      <SkeletonBlock className="h-[420px] w-full rounded-xl" />
      <p className="text-center text-xs text-ink-muted">{label}</p>
    </div>
  );
}

export function TableSkeleton({
  rows = 4,
  label = "Loading data…",
}: {
  rows?: number;
  label?: string;
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      aria-label={label}
      className="glass-surface space-y-3 rounded-xl border border-hairline p-5"
    >
      <SkeletonBlock className="h-4 w-40" />
      <div className="space-y-2.5 pt-2">
        {Array.from({ length: rows }).map((_, idx) => (
          <SkeletonBlock key={idx} className="h-9 w-full" />
        ))}
      </div>
      <p className="text-center text-xs text-ink-muted">{label}</p>
    </div>
  );
}

interface ErrorAlertProps {
  title?: string;
  message: string;
  action?: ReactNode;
  onDismiss?: () => void;
  className?: string;
}

export function ErrorAlert({
  title,
  message,
  action,
  onDismiss,
  className,
}: ErrorAlertProps) {
  return (
    <div
      role="alert"
      className={cn(
        "glass-secondary flex flex-wrap items-start justify-between gap-3 rounded-xl border border-status-danger-border bg-status-danger-bg px-4 py-3 text-xs text-status-danger",
        className
      )}
    >
      <div className="flex min-w-0 items-start gap-2.5">
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
        <div className="min-w-0">
          {title ? <p className="font-semibold">{title}</p> : null}
          <p className={cn(title && "mt-0.5", "leading-relaxed")}>{message}</p>
          {action ? <div className="mt-2">{action}</div> : null}
        </div>
      </div>

      {onDismiss ? (
        <button
          type="button"
          onClick={onDismiss}
          aria-label="Dismiss error"
          className="rounded p-1 text-status-danger/80 hover:bg-status-danger-border/30 hover:text-status-danger focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-status-danger"
        >
          <X className="h-3.5 w-3.5" aria-hidden="true" />
        </button>
      ) : null}
    </div>
  );
}
