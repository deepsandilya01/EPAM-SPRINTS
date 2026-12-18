"use client";

import { useState } from "react";
import { AlertTriangle, Check, Play, ShieldAlert } from "lucide-react";

import { Badge } from "@/shared/components/Badge";
import { Button } from "@/shared/components/Button";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import { Dialog } from "@/shared/components/Dialog";
import { Checkbox } from "@/shared/components/FormControls";
import { HelpTip } from "@/shared/components/Tooltip";
import type { ImportMode, ImportPreviewResponse } from "@/shared/types/importing";
import { cn } from "@/shared/utils/format";

interface ImportModeModalProps {
  preview: ImportPreviewResponse;
  selectedMode: ImportMode;
  onModeChange: (mode: ImportMode) => void;
  replaceScope: string[];
  onReplaceScopeChange: (scope: string[]) => void;
  isExecuting: boolean;
  onExecute: (confirmReplace: boolean) => void;
}

export function ImportModeModal({
  preview,
  selectedMode,
  onModeChange,
  replaceScope,
  onReplaceScopeChange,
  isExecuting,
  onExecute,
}: ImportModeModalProps) {
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [confirmChecked, setConfirmChecked] = useState(false);

  const entityTypes = Array.from(
    new Set(preview.entities.map((entity) => entity.entity_type))
  );
  const activeScope = replaceScope.length > 0 ? replaceScope : entityTypes;
  const totalDeletes = preview.entities
    .filter((entity) => activeScope.includes(entity.entity_type))
    .reduce((sum, entity) => sum + entity.deletes_on_replace, 0);

  const toggleScopeEntity = (entityType: string) => {
    const base = activeScope;
    const exists = base.includes(entityType);
    if (exists) {
      if (base.length <= 1) return;
      onReplaceScopeChange(base.filter((item) => item !== entityType));
    } else {
      onReplaceScopeChange([...base, entityType]);
    }
  };

  const handlePrimaryCommit = () => {
    if (!preview.can_execute || isExecuting) return;
    if (selectedMode === "REPLACE" && preview.replace_requires_confirmation) {
      setConfirmChecked(false);
      setConfirmOpen(true);
      return;
    }
    onExecute(selectedMode === "REPLACE");
  };

  return (
    <>
      <Card>
        <CardHeader
          title="Commit Mode"
          helpText="Update preserves existing unmatched records. Replace overwrites existing records in the selected entity scope inside an atomic transaction."
          action={
            <Button
              type="button"
              variant={selectedMode === "REPLACE" ? "destructive" : "primary"}
              size="sm"
              disabled={!preview.can_execute || isExecuting}
              onClick={handlePrimaryCommit}
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              {isExecuting
                ? "Committing…"
                : selectedMode === "REPLACE"
                  ? "Replace & Commit"
                  : "Commit Import"}
            </Button>
          }
        />

        <CardBody className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div
              role="radiogroup"
              aria-label="Import commit mode"
              className="inline-flex rounded border border-hairline bg-rail p-0.5"
            >
              {(["UPDATE", "REPLACE"] as ImportMode[]).map((mode) => {
                const supported = preview.supported_modes.includes(mode);
                const active = selectedMode === mode;
                return (
                  <button
                    key={mode}
                    type="button"
                    role="radio"
                    aria-checked={active}
                    disabled={!supported || isExecuting}
                    onClick={() => onModeChange(mode)}
                    className={cn(
                      "inline-flex items-center gap-1.5 whitespace-nowrap rounded px-3 py-1.5 text-xs font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-40",
                      active
                        ? mode === "REPLACE"
                          ? "bg-status-critical text-white"
                          : "bg-accent text-accent-ink"
                        : "text-ink-secondary hover:text-ink"
                    )}
                  >
                    {active ? <Check className="h-3 w-3" aria-hidden="true" /> : null}
                    <span>{mode === "UPDATE" ? "Update / Merge" : "Replace Scope"}</span>
                  </button>
                );
              })}
            </div>

            <div className="flex items-center gap-2 text-xs text-ink-secondary tabular-nums">
              {selectedMode === "UPDATE" ? (
                <Badge tone="neutral">Non-destructive merge</Badge>
              ) : (
                <Badge tone="critical">
                  <AlertTriangle className="mr-1 h-3 w-3" aria-hidden="true" />
                  {totalDeletes} delete{totalDeletes === 1 ? "" : "s"} in scope
                </Badge>
              )}
            </div>
          </div>

          {selectedMode === "REPLACE" && entityTypes.length > 0 ? (
            <div className="space-y-2 rounded border border-hairline bg-canvas/50 p-3">
              <div className="flex items-center gap-1.5">
                <span className="text-xs font-medium text-ink">Replace Scope</span>
                <HelpTip content="Only selected entities will have unreferenced existing rows deleted during replacement." />
              </div>
              <div className="flex flex-wrap gap-2">
                {entityTypes.map((entityType) => {
                  const checked = activeScope.includes(entityType);
                  return (
                    <button
                      key={entityType}
                      type="button"
                      disabled={isExecuting}
                      onClick={() => toggleScopeEntity(entityType)}
                      aria-pressed={checked}
                      className={cn(
                        "inline-flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs font-medium capitalize transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                        checked
                          ? "border-status-critical-border bg-status-critical-bg text-status-critical"
                          : "border-hairline bg-surface text-ink-secondary hover:bg-rail"
                      )}
                    >
                      {checked ? <Check className="h-3 w-3" aria-hidden="true" /> : null}
                      {entityType}
                    </button>
                  );
                })}
              </div>
            </div>
          ) : null}
        </CardBody>
      </Card>

      <Dialog
        open={confirmOpen}
        onClose={() => !isExecuting && setConfirmOpen(false)}
        title="Confirm Replace Import"
        icon={<ShieldAlert className="h-4 w-4 text-status-breached" aria-hidden="true" />}
        footer={
          <>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={isExecuting}
              onClick={() => setConfirmOpen(false)}
            >
              Cancel
            </Button>
            <Button
              type="button"
              variant="destructive"
              size="sm"
              disabled={!confirmChecked || isExecuting}
              onClick={() => {
                setConfirmOpen(false);
                onExecute(true);
              }}
            >
              Confirm Replace
            </Button>
          </>
        }
      >
        <div className="space-y-4">
          <div className="flex items-start gap-2.5 rounded border border-status-breached-border bg-status-breached-bg p-3 text-xs text-status-breached">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <p className="font-semibold">
              Replacing {activeScope.join(", ")} records ({totalDeletes} pending delete
              {totalDeletes === 1 ? "" : "s"}).
            </p>
          </div>

          <Checkbox
            id="confirm-replace-checkbox"
            checked={confirmChecked}
            onChange={(e) => setConfirmChecked(e.target.checked)}
            label="Confirm destructive scope replacement"
          />
        </div>
      </Dialog>
    </>
  );
}
