"use client";

import { useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, Loader2, ShieldAlert, X } from "lucide-react";

import { Badge } from "@/shared/components/Badge";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import type {
  ImportExecuteRequest,
  ImportMode,
  ImportPreviewResponse,
} from "@/shared/types/importing";

interface ImportModeModalProps {
  preview: ImportPreviewResponse | null;
  selectedMode: ImportMode;
  replaceScope: string[];
  isExecuting: boolean;
  isCommitted: boolean;
  onSelectMode: (mode: ImportMode) => void;
  onChangeScope: (scope: string[]) => void;
  onExecute: (payload: ImportExecuteRequest) => void;
}

export function ImportModeModal({
  preview,
  selectedMode,
  replaceScope,
  isExecuting,
  isCommitted,
  onSelectMode,
  onChangeScope,
  onExecute,
}: ImportModeModalProps) {
  const [showConfirmDialog, setShowConfirmDialog] = useState(false);
  const [confirmChecked, setConfirmChecked] = useState(false);

  const previewImportId = preview?.import_id;
  useEffect(() => {
    setShowConfirmDialog(false);
    setConfirmChecked(false);
  }, [previewImportId]);

  useEffect(() => {
    if (!showConfirmDialog) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setShowConfirmDialog(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [showConfirmDialog]);

  if (!preview) {
    return null;
  }

  const availableEntities = preview.entities.map((e) => e.entity_type);
  const isAllScope = replaceScope.includes("ALL");
  const estimatedDeletes = preview.entities
    .filter((ent) => isAllScope || replaceScope.includes(ent.entity_type))
    .reduce((sum, ent) => sum + ent.deletes_on_replace, 0);

  const canCommit =
    preview.can_execute &&
    !isExecuting &&
    !isCommitted &&
    (selectedMode === "UPDATE" || replaceScope.length > 0);

  const toggleEntityScope = (entityType: string) => {
    if (isAllScope) {
      onChangeScope([entityType]);
      return;
    }
    if (replaceScope.includes(entityType)) {
      const next = replaceScope.filter((item) => item !== entityType);
      onChangeScope(next.length > 0 ? next : ["ALL"]);
    } else {
      onChangeScope([...replaceScope, entityType]);
    }
  };

  const handlePrimaryClick = () => {
    if (!canCommit) return;
    if (selectedMode === "UPDATE") {
      onExecute({
        mode: "UPDATE",
        replace_scope: [],
        confirm_replace: false,
      });
    } else {
      setConfirmChecked(false);
      setShowConfirmDialog(true);
    }
  };

  const handleConfirmReplace = () => {
    if (!confirmChecked || isExecuting) return;
    setShowConfirmDialog(false);
    onExecute({
      mode: "REPLACE",
      replace_scope: replaceScope.length > 0 ? replaceScope : ["ALL"],
      confirm_replace: true,
    });
  };

  return (
    <>
      <Card>
        <CardHeader
          title="Step 3 · Choose Commit Mode & Execute"
          subtitle="Transactional commit updates the active supply-chain store and refreshes the NetworkX graph"
          action={
            <Badge tone={selectedMode === "REPLACE" ? "breached" : "feasible"}>
              Mode: {selectedMode}
            </Badge>
          }
        />
        <CardBody className="space-y-4">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <button
              type="button"
              disabled={isExecuting || isCommitted}
              onClick={() => onSelectMode("UPDATE")}
              className={`rounded-sm border p-4 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
                selectedMode === "UPDATE"
                  ? "border-carbon-950 bg-canvas"
                  : "border-hairline bg-surface hover:bg-canvas/50"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs font-semibold uppercase text-ink">
                  UPDATE (Upsert)
                </span>
                <Badge tone="feasible">Safe Default</Badge>
              </div>
              <p className="mt-1.5 text-xs text-ink-muted">
                Inserts new records and updates existing records matched by stable ID without deleting untouched entities.
              </p>
            </button>

            <button
              type="button"
              disabled={isExecuting || isCommitted}
              onClick={() => onSelectMode("REPLACE")}
              className={`rounded-sm border p-4 text-left transition-colors disabled:cursor-not-allowed disabled:opacity-60 ${
                selectedMode === "REPLACE"
                  ? "border-status-breached-border bg-status-breached-bg"
                  : "border-hairline bg-surface hover:bg-canvas/50"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="font-mono text-xs font-semibold uppercase text-ink">
                  REPLACE (Scoped Overwrite)
                </span>
                <Badge tone="breached">Confirmation Required</Badge>
              </div>
              <p className="mt-1.5 text-xs text-ink-muted">
                Deletes existing rows in the selected entity scope inside a single transaction before inserting uploaded rows.
              </p>
            </button>
          </div>

          {selectedMode === "REPLACE" ? (
            <div className="space-y-3 rounded-sm border border-status-breached-border bg-status-breached-bg/60 p-3.5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="text-xs font-semibold text-status-breached">
                  Select Replace Scope (existing rows affected: {estimatedDeletes})
                </span>
                <button
                  type="button"
                  disabled={isExecuting || isCommitted}
                  onClick={() => onChangeScope(["ALL"])}
                  className={`rounded-sm border px-2.5 py-1 font-mono text-[11px] font-medium ${
                    isAllScope
                      ? "border-carbon-950 bg-carbon-950 text-white"
                      : "border-hairline bg-surface text-ink"
                  }`}
                >
                  ALL Uploaded Entities
                </button>
              </div>

              <div className="flex flex-wrap gap-2">
                {availableEntities.map((entity) => {
                  const active = !isAllScope && replaceScope.includes(entity);
                  return (
                    <button
                      key={entity}
                      type="button"
                      disabled={isExecuting || isCommitted}
                      onClick={() => toggleEntityScope(entity)}
                      className={`rounded-sm border px-2.5 py-1 font-mono text-[11px] font-medium transition-colors ${
                        active
                          ? "border-carbon-950 bg-carbon-950 text-white"
                          : "border-hairline bg-surface text-ink-muted hover:text-ink"
                      }`}
                    >
                      {entity}
                    </button>
                  );
                })}
              </div>
            </div>
          ) : null}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline pt-3">
            <p className="text-xs text-ink-muted">
              {!preview.can_execute
                ? "Resolve all blocking errors above before committing."
                : isCommitted
                  ? "This staged import has already been committed."
                  : "NetworkX graph refreshes automatically only after commit succeeds."}
            </p>

            <button
              type="button"
              disabled={!canCommit}
              onClick={handlePrimaryClick}
              className={`inline-flex items-center gap-2 rounded-sm border px-4 py-2 text-xs font-semibold uppercase tracking-wider text-white transition-colors disabled:cursor-not-allowed disabled:opacity-50 ${
                selectedMode === "REPLACE"
                  ? "border-status-breached bg-status-breached hover:opacity-90"
                  : "border-carbon-950 bg-carbon-950 hover:bg-carbon-800"
              }`}
            >
              {isExecuting ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  Committing Transaction…
                </>
              ) : isCommitted ? (
                <>
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Committed
                </>
              ) : selectedMode === "REPLACE" ? (
                <>
                  <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
                  Review &amp; Replace
                </>
              ) : (
                "Commit Update Import"
              )}
            </button>
          </div>
        </CardBody>
      </Card>

      {showConfirmDialog ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="replace-confirm-title"
        >
          <div className="w-full max-w-md rounded-sm border border-hairline bg-surface shadow-xl">
            <div className="flex items-center justify-between border-b border-hairline px-5 py-3.5">
              <div className="flex items-center gap-2 text-status-breached">
                <AlertTriangle className="h-4 w-4" aria-hidden="true" />
                <h3 id="replace-confirm-title" className="text-sm font-semibold">
                  Confirm Destructive Replace
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setShowConfirmDialog(false)}
                aria-label="Close confirmation dialog"
                className="rounded-sm p-1 text-ink-muted hover:bg-canvas hover:text-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="space-y-3 px-5 py-4 text-xs text-ink">
              <p>
                You are about to execute a <span className="font-mono font-semibold">REPLACE</span> transaction for{" "}
                <span className="font-mono font-semibold">{preview.filename}</span>.
              </p>
              <div className="rounded-sm border border-status-breached-border bg-status-breached-bg p-3 text-status-breached">
                <p className="font-mono font-semibold">
                  Scope: {replaceScope.join(", ")}
                </p>
                <p className="mt-1">
                  Existing records to delete before insert: <strong>{estimatedDeletes}</strong>
                </p>
              </div>
              <label className="flex cursor-pointer items-start gap-2.5 rounded-sm border border-hairline bg-canvas p-3">
                <input
                  type="checkbox"
                  checked={confirmChecked}
                  onChange={(e) => setConfirmChecked(e.target.checked)}
                  className="mt-0.5 h-3.5 w-3.5 rounded-sm border-hairline"
                />
                <span>
                  I confirm replacing the selected scope. If any error occurs mid-transaction, all changes will roll back automatically.
                </span>
              </label>
            </div>

            <div className="flex items-center justify-end gap-2 border-t border-hairline px-5 py-3">
              <button
                type="button"
                onClick={() => setShowConfirmDialog(false)}
                className="rounded-sm border border-hairline bg-surface px-3.5 py-1.5 text-xs font-medium text-ink hover:bg-canvas"
              >
                Cancel
              </button>
              <button
                type="button"
                disabled={!confirmChecked || isExecuting}
                onClick={handleConfirmReplace}
                className="rounded-sm border border-status-breached bg-status-breached px-4 py-1.5 text-xs font-semibold text-white hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
              >
                Confirm &amp; Execute Replace
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </>
  );
}
