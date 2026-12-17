import {
  forwardRef,
  useId,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
} from "react";
import { Search } from "lucide-react";

import { HelpTip } from "@/shared/components/Tooltip";
import { cn } from "@/shared/utils/format";

interface FormFieldProps {
  id: string;
  label: string;
  required?: boolean;
  optionalLabel?: string;
  helpText?: string;
  error?: string | null;
  children: ReactNode;
  className?: string;
}

export function FormField({
  id,
  label,
  required = false,
  optionalLabel,
  helpText,
  error,
  children,
  className,
}: FormFieldProps) {
  return (
    <div className={cn("space-y-1.5", className)}>
      <div className="flex items-center gap-1.5">
        <label htmlFor={id} className="block text-xs font-medium text-ink">
          {label}
          {required ? (
            <span className="ml-0.5 text-status-danger" aria-hidden="true">
              *
            </span>
          ) : null}
          {optionalLabel ? (
            <span className="ml-1 font-normal text-ink-muted">({optionalLabel})</span>
          ) : null}
        </label>
        {helpText ? <HelpTip content={helpText} label={`${label} help`} /> : null}
      </div>
      {children}
      {error ? (
        <p id={`${id}-error`} role="alert" className="text-[11px] text-status-danger">
          {error}
        </p>
      ) : null}
    </div>
  );
}

const CONTROL_BASE =
  "w-full rounded border border-hairline bg-surface px-3 py-2 text-xs text-ink placeholder:text-ink-subtle transition-colors focus:border-accent focus:outline-none focus:ring-1 focus:ring-accent disabled:cursor-not-allowed disabled:bg-subtle/60 disabled:text-ink-muted";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  hasError?: boolean;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { hasError = false, className, ...rest },
  ref
) {
  return (
    <input
      ref={ref}
      aria-invalid={hasError || undefined}
      className={cn(
        CONTROL_BASE,
        hasError && "border-status-danger focus:border-status-danger focus:ring-status-danger",
        className
      )}
      {...rest}
    />
  );
});

export interface SearchInputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "type"> {
  wrapperClassName?: string;
}

export const SearchInput = forwardRef<HTMLInputElement, SearchInputProps>(
  function SearchInput({ wrapperClassName, className, ...rest }, ref) {
    return (
      <div className={cn("relative", wrapperClassName)}>
        <Search
          className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-muted"
          aria-hidden="true"
        />
        <input
          ref={ref}
          type="search"
          className={cn(CONTROL_BASE, "py-1.5 pl-8 pr-3", className)}
          {...rest}
        />
      </div>
    );
  }
);

export interface SelectProps extends SelectHTMLAttributes<HTMLSelectElement> {
  hasError?: boolean;
}

export const Select = forwardRef<HTMLSelectElement, SelectProps>(function Select(
  { hasError = false, className, children, ...rest },
  ref
) {
  return (
    <select
      ref={ref}
      aria-invalid={hasError || undefined}
      className={cn(
        CONTROL_BASE,
        hasError && "border-status-danger focus:border-status-danger focus:ring-status-danger",
        className
      )}
      {...rest}
    >
      {children}
    </select>
  );
});

export interface CheckboxProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "type"> {
  label: ReactNode;
  helpText?: string;
}

export const Checkbox = forwardRef<HTMLInputElement, CheckboxProps>(function Checkbox(
  { id, label, helpText, className, ...rest },
  ref
) {
  const autoId = useId();
  const controlId = id ?? autoId;

  return (
    <div className={cn("flex items-center gap-2", className)}>
      <label
        htmlFor={controlId}
        className={cn(
          "flex cursor-pointer items-center gap-2 text-xs text-ink",
          rest.disabled && "cursor-not-allowed opacity-60"
        )}
      >
        <input
          ref={ref}
          id={controlId}
          type="checkbox"
          className="h-3.5 w-3.5 shrink-0 rounded border-hairline-strong accent-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-1"
          {...rest}
        />
        <span>{label}</span>
      </label>
      {helpText ? <HelpTip content={helpText} /> : null}
    </div>
  );
});
