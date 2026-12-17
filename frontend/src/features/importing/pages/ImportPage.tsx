"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { AlertCircle, ArrowRight, Check, CheckCircle2, Network, XCircle } from "lucide-react";

import { FileUploadDropzone } from "@/features/importing/components/FileUploadDropzone";
import { ImportHistoryTable } from "@/features/importing/components/ImportHistoryTable";
import { ImportModeModal } from "@/features/importing/components/ImportModeModal";
import { ImportPreviewTable } from "@/features/importing/components/ImportPreviewTable";
import {
  clearImportError,
  clearInspectedErrors,
  executeImportThunk,
  fetchImportErrorsThunk,
  fetchImportHistoryThunk,
  resetStagedImport,
  revalidateImportThunk,
  setReplaceScope,
  setSelectedImportMode,
  setStrictWarnings,
  uploadAndPreviewImportThunk,
} from "@/features/importing/slices/importSlice";
import { useBackendSync } from "@/shared/hooks/useBackendSync";
import { useAppDispatch, useAppSelector } from "@/store";
import { Badge } from "@/shared/components/Badge";
import { Button } from "@/shared/components/Button";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import { MetricStrip } from "@/shared/components/MetricStrip";
import { PageHeader } from "@/shared/components/PageHeader";
import { cn } from "@/shared/utils/format";

type StepState = "completed" | "current" | "failed" | "upcoming";

function ImportStepper({
  phase,
  hasFile,
  canExecute,
  hasBlockingErrors,
}: {
  phase: string;
  hasFile: boolean;
  canExecute: boolean;
  hasBlockingErrors: boolean;
}) {
  const step1: StepState =
    phase === "uploading"
      ? "current"
      : phase === "validating" ||
          phase === "preview_ready" ||
          phase === "executing" ||
          phase === "committed"
        ? "completed"
        : phase === "failed" && !hasBlockingErrors
          ? "failed"
          : hasFile
            ? "current"
            : "current";

  const step2: StepState =
    phase === "validating"
      ? "current"
      : phase === "preview_ready"
        ? canExecute
          ? "completed"
          : "failed"
        : phase === "executing" || phase === "committed"
          ? "completed"
          : "upcoming";

  const step3: StepState =
    phase === "committed"
      ? "completed"
      : phase === "executing"
        ? "current"
        : phase === "preview_ready" && canExecute
          ? "current"
          : phase === "failed" && hasBlockingErrors
            ? "failed"
            : "upcoming";

  const steps: Array<{ num: number; label: string; state: StepState }> = [
    { num: 1, label: "Upload", state: step1 },
    { num: 2, label: "Validate", state: step2 },
    { num: 3, label: "Commit", state: step3 },
  ];

  return (
    <nav aria-label="Import workflow progress" className="rounded border border-hairline bg-surface px-4 py-3">
      <ol className="flex flex-wrap items-center gap-3 sm:gap-6">
        {steps.map((step, index) => (
          <li key={step.num} className="flex items-center gap-2.5">
            <span
              className={cn(
                "flex h-6 w-6 items-center justify-center rounded-full text-xs font-semibold tabular-nums",
                step.state === "completed" &&
                  "bg-status-feasible text-white",
                step.state === "current" &&
                  "bg-accent text-white",
                step.state === "failed" &&
                  "bg-status-critical text-white",
                step.state === "upcoming" &&
                  "border border-hairline bg-rail text-ink-muted"
              )}
            >
              {step.state === "completed" ? (
                <Check className="h-3.5 w-3.5" aria-hidden="true" />
              ) : step.state === "failed" ? (
                <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                step.num
              )}
            </span>
            <span
              className={cn(
                "text-xs font-medium",
                step.state === "upcoming" ? "text-ink-muted" : "text-ink font-semibold"
              )}
            >
              {step.label}
            </span>
            {index < steps.length - 1 ? (
              <ArrowRight className="ml-1 h-3.5 w-3.5 text-ink-muted" aria-hidden="true" />
            ) : null}
          </li>
        ))}
      </ol>
    </nav>
  );
}

export function ImportPage() {
  const dispatch = useAppDispatch();
  const { refreshBackendData } = useBackendSync();
  const importing = useAppSelector((state) => state.importing);

  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [entityType, setEntityType] = useState("");

  useEffect(() => {
    void dispatch(fetchImportHistoryThunk());
  }, [dispatch]);

  const isBusy =
    importing.phase === "uploading" ||
    importing.phase === "validating" ||
    importing.phase === "executing";

  const handleUploadAndValidate = async () => {
    if (!selectedFile || isBusy) return;
    await dispatch(
      uploadAndPreviewImportThunk({
        file: selectedFile,
        entityType: entityType || undefined,
        strictWarnings: importing.strictWarnings,
      })
    );
    void dispatch(fetchImportHistoryThunk());
  };

  const handleStrictWarningsChange = async (checked: boolean) => {
    dispatch(setStrictWarnings(checked));
    if (importing.stagedImportId && importing.phase === "preview_ready") {
      await dispatch(
        revalidateImportThunk({
          importId: importing.stagedImportId,
          strictWarnings: checked,
        })
      );
    }
  };

  const handleExecuteCommit = async (confirmReplace: boolean) => {
    if (!importing.stagedImportId) return;
    const result = await dispatch(
      executeImportThunk({
        importId: importing.stagedImportId,
        payload: {
          mode: importing.selectedMode,
          replace_scope: importing.replaceScope,
          confirm_replace: confirmReplace,
        },
      })
    );

    if (executeImportThunk.fulfilled.match(result)) {
      await refreshBackendData();
    }
    void dispatch(fetchImportHistoryThunk());
  };

  const handleResetSession = () => {
    setSelectedFile(null);
    dispatch(resetStagedImport());
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Data Import"
        helpText="Stage a CSV or XLSX dataset, inspect row-level validation issues, and commit updates atomically to the supply network."
        actions={
          <Link href="/overview">
            <Button type="button" variant="secondary" size="sm">
              <Network className="h-3.5 w-3.5" aria-hidden="true" />
              Network Explorer
            </Button>
          </Link>
        }
      />

      <ImportStepper
        phase={importing.phase}
        hasFile={Boolean(selectedFile)}
        canExecute={Boolean(importing.preview?.can_execute)}
        hasBlockingErrors={Boolean(
          importing.preview && importing.preview.blocking_error_count > 0
        )}
      />

      {importing.error ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded border border-status-critical-border bg-status-critical-bg px-4 py-3 text-xs text-status-critical"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{importing.error}</span>
          </div>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => dispatch(clearImportError())}
          >
            Dismiss
          </Button>
        </div>
      ) : null}

      <FileUploadDropzone
        selectedFile={selectedFile}
        onFileSelect={setSelectedFile}
        entityType={entityType}
        onEntityTypeChange={setEntityType}
        strictWarnings={importing.strictWarnings}
        onStrictWarningsChange={handleStrictWarningsChange}
        isBusy={isBusy}
        onUploadAndValidate={handleUploadAndValidate}
        onResetSession={handleResetSession}
        hasPreviewOrResult={Boolean(importing.preview || importing.executeResult)}
      />

      {importing.preview && importing.phase !== "committed" ? (
        <div className="space-y-6">
          <ImportPreviewTable preview={importing.preview} />
          <ImportModeModal
            preview={importing.preview}
            selectedMode={importing.selectedMode}
            onModeChange={(mode) => dispatch(setSelectedImportMode(mode))}
            replaceScope={importing.replaceScope}
            onReplaceScopeChange={(scope) => dispatch(setReplaceScope(scope))}
            isExecuting={importing.phase === "executing"}
            onExecute={handleExecuteCommit}
          />
        </div>
      ) : null}

      {importing.executeResult ? (
        <Card>
          <CardHeader
            title="Import Committed"
            action={
              <div className="flex items-center gap-2">
                <Badge tone={importing.executeResult.committed ? "feasible" : "critical"}>
                  <CheckCircle2 className="mr-1 h-3 w-3" aria-hidden="true" />
                  {importing.executeResult.mode}
                </Badge>
                <Link href="/overview">
                  <Button type="button" variant="primary" size="sm">
                    Open Network
                  </Button>
                </Link>
              </div>
            }
          />
          <CardBody>
            <MetricStrip
              items={[
                { label: "Inserted", value: importing.executeResult.rows_inserted },
                { label: "Updated", value: importing.executeResult.rows_updated },
                { label: "Deleted", value: importing.executeResult.rows_deleted },
                {
                  label: "Network Size",
                  value: `${importing.executeResult.graph_node_count}N · ${importing.executeResult.graph_edge_count}E`,
                },
              ]}
            />
          </CardBody>
        </Card>
      ) : null}

      <ImportHistoryTable
        items={importing.history}
        loading={importing.historyLoading}
        onRefresh={() => void dispatch(fetchImportHistoryThunk())}
        onInspectErrors={(importId) => void dispatch(fetchImportErrorsThunk(importId))}
        inspectedErrors={importing.inspectedErrors}
        errorsLoading={importing.errorsLoading}
        onCloseErrors={() => dispatch(clearInspectedErrors())}
      />
    </div>
  );
}
