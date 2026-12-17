import type { ReactNode } from "react";

import { cn } from "@/shared/utils/format";

interface EmptyStateProps {
  icon?: ReactNode;
  title: string;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({
  icon,
  title,
  action,
  className,
}: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center rounded-md border border-dashed border-hairline-strong bg-canvas/70 px-6 py-8 text-center",
        className
      )}
    >
      {icon ? <div className="mb-2.5 text-ink-muted">{icon}</div> : null}
      <p className="text-sm font-medium text-ink">{title}</p>
      {action ? <div className="mt-3.5">{action}</div> : null}
    </div>
  );
}
