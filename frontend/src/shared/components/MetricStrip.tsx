import type { ReactNode } from "react";

import { cn } from "@/shared/utils/format";

export interface MetricItem {
  label: string;
  value: ReactNode;
  detail?: ReactNode;
  icon?: ReactNode;
}

interface MetricStripProps {
  items: MetricItem[];
  className?: string;
}

export function MetricStrip({ items, className }: MetricStripProps) {
  return (
    <dl
      className={cn(
        "glass-surface grid grid-cols-1 divide-y divide-hairline overflow-hidden rounded-xl border border-hairline shadow-card sm:grid-cols-2 sm:divide-x sm:divide-y-0 lg:grid-flow-col lg:auto-cols-fr",
        className
      )}
    >
      {items.map((item) => (
        <div
          key={item.label}
          className="min-w-0 px-4 py-3.5 transition-colors hover:bg-surface/40"
        >
          <dt className="flex items-center justify-between gap-2 text-[11px] font-medium text-ink-muted">
            <span className="truncate">{item.label}</span>
            {item.icon ? <span className="shrink-0 text-accent-label">{item.icon}</span> : null}
          </dt>
          <dd className="mt-1.5 text-xl font-normal tracking-[-0.02em] text-ink tabular-nums">
            {item.value}
          </dd>
          {item.detail ? (
            <dd className="mt-1 truncate text-[11px] text-ink-muted">{item.detail}</dd>
          ) : null}
        </div>
      ))}
    </dl>
  );
}
