import type { ReactNode, TdHTMLAttributes, ThHTMLAttributes, HTMLAttributes } from "react";

import { cn } from "@/shared/utils/format";

interface TableContainerProps {
  children: ReactNode;
  label: string;
  className?: string;
}

export function TableContainer({ children, label, className }: TableContainerProps) {
  return (
    <div
      tabIndex={0}
      role="region"
      aria-label={label}
      className={cn(
        "glass-surface overflow-x-auto rounded-xl border border-hairline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
        className
      )}
    >
      {children}
    </div>
  );
}

export function Table({
  children,
  caption,
  className,
}: {
  children: ReactNode;
  caption?: string;
  className?: string;
}) {
  return (
    <table className={cn("w-full border-collapse text-left text-xs", className)}>
      {caption ? <caption className="sr-only">{caption}</caption> : null}
      {children}
    </table>
  );
}

export function TableHead({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <thead
      className={cn(
        "border-b border-hairline bg-rail/80 text-[11px] font-semibold tracking-wide text-ink-secondary",
        className
      )}
    >
      {children}
    </thead>
  );
}

export function TableBody({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <tbody className={cn("divide-y divide-hairline bg-surface/60", className)}>
      {children}
    </tbody>
  );
}

export function TableRow({
  children,
  selected = false,
  className,
  ...rest
}: HTMLAttributes<HTMLTableRowElement> & { selected?: boolean }) {
  return (
    <tr
      className={cn(
        "transition-colors hover:bg-canvas/80",
        selected && "bg-accent-soft/60",
        className
      )}
      {...rest}
    >
      {children}
    </tr>
  );
}

export function TableHeaderCell({
  children,
  align = "left",
  scope = "col",
  className,
  ...rest
}: ThHTMLAttributes<HTMLTableCellElement> & { align?: "left" | "right" }) {
  return (
    <th
      scope={scope}
      className={cn(
        "whitespace-nowrap px-3.5 py-2.5 font-semibold",
        align === "right" && "text-right",
        className
      )}
      {...rest}
    >
      {children}
    </th>
  );
}

export function TableCell({
  children,
  numeric = false,
  mono = false,
  className,
  ...rest
}: TdHTMLAttributes<HTMLTableCellElement> & { numeric?: boolean; mono?: boolean }) {
  return (
    <td
      className={cn(
        "px-3.5 py-2.5 text-ink",
        (numeric || mono) && "tabular-nums font-medium",
        numeric && "text-right",
        className
      )}
      {...rest}
    >
      {children}
    </td>
  );
}
