import type { HTMLAttributes, ReactNode } from "react";

import { cn } from "@/shared/utils/format";

export type BadgeTone =
  | "neutral"
  | "feasible"
  | "breached"
  | "critical"
  | "dark"
  | "info"
  | "accent";

interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  children: ReactNode;
  tone?: BadgeTone;
  className?: string;
}

const TONE_CLASSES: Record<BadgeTone, string> = {
  neutral: "border-hairline bg-subtle/80 text-ink-deep",
  feasible: "border-status-feasible-border bg-status-feasible-bg text-status-feasible",
  breached: "border-status-breached-border bg-status-breached-bg text-status-danger",
  critical: "border-status-critical-border bg-status-critical-bg text-status-warning",
  info: "border-status-info-border bg-status-info-bg text-status-info",
  accent: "border-accent-border bg-accent-soft text-accent-label",
  dark: "border-carbon-950 bg-carbon-950 text-carbon-ink",
};

export function Badge({ children, tone = "neutral", className, ...rest }: BadgeProps) {
  return (
    <span
      {...rest}
      className={cn(
        "inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-[11px] font-medium tracking-tight tabular-nums",
        TONE_CLASSES[tone],
        className
      )}
    >
      {children}
    </span>
  );
}
