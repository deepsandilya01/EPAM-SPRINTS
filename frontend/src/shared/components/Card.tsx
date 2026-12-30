import type { ReactNode } from "react";

import { HelpTip } from "@/shared/components/Tooltip";
import { cn } from "@/shared/utils/format";

interface CardProps {
  children: ReactNode;
  className?: string;
}

export function Card({ children, className }: CardProps) {
  return (
    <section
      className={cn(
        "glass-surface min-w-0 rounded-xl border border-hairline shadow-card",
        className
      )}
    >
      {children}
    </section>
  );
}

interface CardHeaderProps {
  title: string;
  helpText?: string;
  action?: ReactNode;
  className?: string;
}

export function CardHeader({ title, helpText, action, className }: CardHeaderProps) {
  return (
    <div
      className={cn(
        "flex flex-wrap items-center justify-between gap-3 border-b border-hairline px-5 py-3",
        className
      )}
    >
      <div className="min-w-0 flex items-center gap-1.5">
        <h2 className="text-sm font-medium tracking-[-0.015em] text-ink">{title}</h2>
        {helpText ? <HelpTip content={helpText} label={`${title} info`} /> : null}
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}

export function CardBody({ children, className }: CardProps) {
  return <div className={cn("min-w-0 p-5", className)}>{children}</div>;
}

export function CardFooter({ children, className }: CardProps) {
  return (
    <div
      className={cn(
        "flex flex-wrap items-center justify-between gap-3 border-t border-hairline bg-subtle/40 px-5 py-3",
        className
      )}
    >
      {children}
    </div>
  );
}
