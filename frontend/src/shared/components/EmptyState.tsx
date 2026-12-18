import type { ReactNode } from "react";

import { cn } from "@/shared/utils/format";

interface EmptyStateProps {
  icon?: ReactNode;
  title: string;
  description?: string;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({
  icon,
  title,
  description,
  action,
  className,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-xl border border-dashed border-hairline-strong bg-elevated/60 px-6 py-8 text-center",
        className
      )}
    >
      {icon ? <div className="mb-2.5 text-ink-secondary">{icon}</div> : null}
      <p className="font-display text-sm font-semibold text-ink">{title}</p>
      {description ? (
        <p className="mt-1 max-w-md text-xs text-ink-secondary">{description}</p>
      ) : null}
      {action ? <div className="mt-3.5">{action}</div> : null}
    </div>
  );
}
