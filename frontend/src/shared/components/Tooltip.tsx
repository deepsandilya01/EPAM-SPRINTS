"use client";

import { useId, type ReactNode } from "react";
import { HelpCircle } from "lucide-react";

import { cn } from "@/shared/utils/format";

interface TooltipProps {
  content: string;
  children: ReactNode;
  className?: string;
}

export function Tooltip({ content, children, className }: TooltipProps) {
  const tipId = useId();

  return (
    <span className={cn("group relative inline-flex items-center", className)}>
      <span aria-describedby={tipId}>{children}</span>
      <span
        id={tipId}
        role="tooltip"
        className="pointer-events-none invisible absolute bottom-full left-1/2 z-40 mb-1.5 w-max max-w-[240px] -translate-x-1/2 rounded-lg border border-carbon-800 bg-carbon-950 px-2.5 py-1 text-center text-[11px] font-normal leading-snug text-carbon-ink opacity-0 shadow-sm transition-opacity group-focus-within:visible group-focus-within:opacity-100 group-hover:visible group-hover:opacity-100"
      >
        {content}
      </span>
    </span>
  );
}

export function HelpTip({
  content,
  label = "More information",
  className,
}: {
  content: string;
  label?: string;
  className?: string;
}) {
  return (
    <Tooltip content={content} className={className}>
      <button
        type="button"
        aria-label={label}
        className="inline-flex h-4 w-4 items-center justify-center rounded-full text-ink-subtle transition-colors hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
      >
        <HelpCircle className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
    </Tooltip>
  );
}
