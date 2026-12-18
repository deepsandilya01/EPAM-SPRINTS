import { cn } from "@/shared/utils/format";

export type StatusTone = "feasible" | "warning" | "danger" | "info" | "neutral";

interface StatusIndicatorProps {
  tone?: StatusTone;
  label: string;
  pulse?: boolean;
  className?: string;
}

const DOT_CLASSES: Record<StatusTone, string> = {
  feasible: "bg-status-feasible",
  warning: "bg-status-warning",
  danger: "bg-status-danger",
  info: "bg-status-info",
  neutral: "bg-ink-muted",
};

const TEXT_CLASSES: Record<StatusTone, string> = {
  feasible: "text-status-feasible",
  warning: "text-status-warning",
  danger: "text-status-danger",
  info: "text-status-info",
  neutral: "text-ink-muted",
};

export function StatusIndicator({
  tone = "neutral",
  label,
  pulse = false,
  className,
}: StatusIndicatorProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-2 text-xs font-medium",
        TEXT_CLASSES[tone],
        className
      )}
    >
      <span
        aria-hidden="true"
        className={cn(
          "h-2 w-2 shrink-0 rounded-full",
          DOT_CLASSES[tone],
          pulse && "animate-pulse"
        )}
      />
      <span>{label}</span>
    </span>
  );
}
