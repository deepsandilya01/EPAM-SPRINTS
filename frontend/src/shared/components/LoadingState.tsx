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
        "flex items-center justify-center gap-2.5 rounded-md border border-hairline bg-surface px-5 py-8 text-xs text-ink-muted",
        className
      )}
    >
      <Loader2 className="h-4 w-4 animate-spin text-accent" aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

export function SkeletonBlock({ className }: { className?: string }) {
  return (
    <div
      aria-hidden="true"
      className={cn("animate-pulse rounded bg-subtle", className)}
    />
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
        "flex flex-wrap items-start justify-between gap-3 rounded border border-status-danger-border bg-status-danger-bg px-4 py-3 text-xs text-status-danger",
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
