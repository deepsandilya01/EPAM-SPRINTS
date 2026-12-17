import type { ReactNode } from "react";

import { HelpTip } from "@/shared/components/Tooltip";
import { cn } from "@/shared/utils/format";

interface PageHeaderProps {
  title: string;
  helpText?: string;
  meta?: ReactNode;
  actions?: ReactNode;
  className?: string;
}

export function PageHeader({
  title,
  helpText,
  meta,
  actions,
  className,
}: PageHeaderProps) {
  return (
    <div
      className={cn(
        "flex flex-col justify-between gap-3 border-b border-hairline pb-4 sm:flex-row sm:items-center",
        className
      )}
    >
      <div className="min-w-0 flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-2">
          <h1 className="text-2xl font-normal tracking-[-0.03em] leading-[1.15] text-ink sm:text-[26px]">
            {title}
          </h1>
          {helpText ? <HelpTip content={helpText} label={`${title} info`} /> : null}
        </div>
        {meta ? (
          <div className="flex flex-wrap items-center gap-2 text-xs text-ink-muted">
            {meta}
          </div>
        ) : null}
      </div>

      {actions ? (
        <div className="flex shrink-0 flex-wrap items-center gap-2">{actions}</div>
      ) : null}
    </div>
  );
}
