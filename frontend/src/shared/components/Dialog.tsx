"use client";

import { useEffect, useId, useRef, type ReactNode } from "react";
import { AlertTriangle, X } from "lucide-react";

import { Button } from "@/shared/components/Button";
import { cn } from "@/shared/utils/format";

interface DialogProps {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  icon?: ReactNode;
  children: ReactNode;
  footer?: ReactNode;
  lightDismiss?: boolean;
  className?: string;
}

export function Dialog({
  open,
  onClose,
  title,
  description,
  icon,
  children,
  footer,
  lightDismiss = true,
  className,
}: DialogProps) {
  const dialogRef = useRef<HTMLDialogElement | null>(null);
  const titleId = useId();
  const descId = useId();

  useEffect(() => {
    const el = dialogRef.current;
    if (!el) return;

    if (open && !el.open) {
      el.showModal();
    } else if (!open && el.open) {
      el.close();
    }
  }, [open]);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby={titleId}
      aria-describedby={description ? descId : undefined}
      {...(lightDismiss ? { closedby: "any" } : {})}
      onClose={onClose}
      onCancel={(e) => {
        if (!lightDismiss) {
          e.preventDefault();
          onClose();
        }
      }}
      onClick={(e) => {
        if (!lightDismiss) return;
        const el = dialogRef.current;
        if (!el || e.target !== el) return;
        const rect = el.getBoundingClientRect();
        const inside =
          rect.top <= e.clientY &&
          e.clientY <= rect.bottom &&
          rect.left <= e.clientX &&
          e.clientX <= rect.right;
        if (!inside) {
          onClose();
        }
      }}
      className={cn(
        "m-auto w-[calc(100%-2rem)] max-w-md rounded-md border border-hairline bg-surface p-0 text-ink shadow-xl",
        className
      )}
    >
      <div className="flex items-start justify-between gap-3 border-b border-hairline px-5 py-3.5">
        <div className="flex items-start gap-2.5">
          {icon ? <span className="mt-0.5 shrink-0">{icon}</span> : null}
          <div>
            <h1 id={titleId} className="text-sm font-semibold text-ink">
              {title}
            </h1>
            {description ? (
              <p id={descId} className="mt-0.5 text-xs text-ink-muted">
                {description}
              </p>
            ) : null}
          </div>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close dialog"
          className="rounded p-1 text-ink-muted hover:bg-subtle hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <div className="px-5 py-4 text-xs text-ink">{children}</div>

      {footer ? (
        <div className="flex flex-wrap items-center justify-end gap-2 border-t border-hairline bg-subtle/40 px-5 py-3">
          {footer}
        </div>
      ) : null}
    </dialog>
  );
}

interface ConfirmDialogProps {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void;
  title: string;
  description?: string;
  children?: ReactNode;
  confirmLabel?: string;
  cancelLabel?: string;
  destructive?: boolean;
  confirmDisabled?: boolean;
  loading?: boolean;
}

export function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title,
  description,
  children,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  destructive = false,
  confirmDisabled = false,
  loading = false,
}: ConfirmDialogProps) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={title}
      description={description}
      icon={
        destructive ? (
          <AlertTriangle className="h-4 w-4 text-status-danger" aria-hidden="true" />
        ) : undefined
      }
      footer={
        <>
          <Button variant="secondary" size="sm" autoFocus onClick={onClose}>
            {cancelLabel}
          </Button>
          <Button
            variant={destructive ? "destructive" : "primary"}
            size="sm"
            loading={loading}
            disabled={confirmDisabled}
            onClick={onConfirm}
          >
            {confirmLabel}
          </Button>
        </>
      }
    >
      {children}
    </Dialog>
  );
}
