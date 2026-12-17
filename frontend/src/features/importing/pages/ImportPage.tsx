"use client";

import Link from "next/link";
import { useEffect } from "react";
import {
  AlertCircle,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Network,
  RefreshCw,
} from "lucide-react";

import {
  fetchBackendHealthThunk,
  fetchSupplyChainGraphThunk,
} from "@/features/dashboard/slices/dashboardSlice";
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
  retryImportGraphRefreshThunk,
  revalidateImportThunk,
  setReplaceScope,
  setSelectedImportMode,
  setStrictWarnings,
  uploadAndPreviewImportThunk,
} from "@/features/importing/slices/importSlice";
import { Badge } from "@/shared/components/Badge";
import { Card, CardBody } from "@/shared/components/Card";
import type { ImportExecuteRequest } from "@/shared/types/importing";
import { useAppDispatch, useAppSelector } from "@/store";

export function ImportPage() {
  const dispatch = useAppDispatch();
  const {
    phase,
    stagedImportId,
    pendingRefreshImportId,
    refreshingGraph,
    preview,
    executeResult,
    selectedMode,
    replaceScope,
    strictWarnings,
    history,
    historyLoading,
    inspectedErrors,
    errorsLoading,
    error,
    errorDetails,
  } = useAppSelector((state) => state.importing);

  useEffect(() => {
    void dispatch(fetchImportHistoryThunk());
  }, [dispatch]);

  const isBusy =
    phase === "uploading" ||
    phase === "validating" ||
    phase === "executing" ||
    refreshingGraph;
  const isRefreshPending =
    phase === "committed_refresh_pending" && Boolean(pendingRefreshImportId);
  const isCommitted =
    (phase === "committed" && Boolean(executeResult?.committed)) || isRefreshPending;

  const handleRetryGraphRefresh = () => {
    if (!pendingRefreshImportId || refreshingGraph) return;
    void dispatch(retryImportGraphRefreshThunk(pendingRefreshImportId)).then((res) => {
      if (retryImportGraphRefreshThunk.fulfilled.match(res)) {
        void dispatch(fetchSupplyChainGraphThunk());
        void dispatch(fetchBackendHealthThunk());
      }
      void dispatch(fetchImportHistoryThunk());
    });
  };

  const handleUpload = (file: File, entityType?: string) => {
    void dispatch(
      uploadAndPreviewImportThunk({
        file,
        entityType,
        strictWarnings,
      })
    ).then((res) => {
      if (uploadAndPreviewImportThunk.fulfilled.match(res)) {
        void dispatch(fetchImportHistoryThunk());
      }
    });
  };

  const handleToggleStrict = (nextStrict: boolean) => {
    dispatch(setStrictWarnings(nextStrict));
    if (stagedImportId && !isCommitted) {
      void dispatch(
        revalidateImportThunk({
          importId: stagedImportId,
          strictWarnings: nextStrict,
        })
      );
    }
  };

  const handleExecute = (payload: ImportExecuteRequest) => {
    if (!stagedImportId) return;
    void dispatch(
      executeImportThunk({
        importId: stagedImportId,
        payload,
      })
    ).then((res) => {
      if (executeImportThunk.fulfilled.match(res)) {
        void dispatch(fetchSupplyChainGraphThunk());
        void dispatch(fetchBackendHealthThunk());
        void dispatch(fetchImportHistoryThunk());
      } else {
        void dispatch(fetchImportHistoryThunk());
      }
    });
  };

  return (
    <div className="space-y-6">
      <Card>
        <CardBody className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="dark">RE:Flow Sprint 3</Badge>
              <Badge tone="neutral">CSV &amp; XLSX Import</Badge>
              {isCommitted ? <Badge tone="feasible">Graph Synced</Badge> : null}
            </div>
            <h2 className="text-base font-semibold tracking-tight text-ink">
              Supply-Chain Data Import &amp; Transactional Graph Refresh
            </h2>
            <p className="text-xs text-ink-muted">
              Upload predefined CSV/XLSX templates, review blocking vs warning checks, commit via Update or scoped Replace, and refresh the live NetworkX graph.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Link
              href="/overview"
              className="inline-flex items-center gap-1.5 rounded-sm border border-hairline bg-surface px-3.5 py-2 text-xs font-medium text-ink hover:bg-canvas"
            >
              <Network className="h-3.5 w-3.5" aria-hidden="true" />
              View Graph
            </Link>
            <Link
              href="/simulation"
              className="inline-flex items-center gap-1.5 rounded-sm border border-carbon-950 bg-carbon-950 px-3.5 py-2 text-xs font-semibold text-white hover:bg-carbon-800"
            >
              Run Simulation
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          </div>
        </CardBody>
      </Card>

      {error ? (
        <div
          role="alert"
          className="flex items-start justify-between gap-3 rounded-sm border border-status-breached-border bg-status-breached-bg px-4 py-3 text-xs text-status-breached"
        >
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">
                Import Operation Error
                {errorDetails?.code ? ` (${errorDetails.code})` : ""}
                {errorDetails?.statusCode ? ` · HTTP ${errorDetails.statusCode}` : ""}
                {errorDetails?.requestId ? ` · Req ${errorDetails.requestId}` : ""}
              </p>
              <p className="mt-0.5">{error}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => dispatch(clearImportError())}
            className="text-[11px] font-medium underline hover:opacity-80"
          >
            Dismiss
          </button>
        </div>
      ) : null}

      {isRefreshPending ? (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-status-critical-border bg-status-critical-bg px-4 py-3 text-xs text-ink"
        >
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-status-breached" aria-hidden="true" />
            <div>
              <p className="font-semibold">
                Database Committed · Graph Refresh Pending ({pendingRefreshImportId})
              </p>
              <p className="mt-0.5 text-ink-muted">
                Your PostgreSQL import transaction committed cleanly (not rolled back), but post-commit NetworkX graph refresh did not complete. Retry graph refresh without re-running the import.
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={refreshingGraph}
            onClick={handleRetryGraphRefresh}
            className="inline-flex items-center gap-1.5 rounded-sm border border-carbon-950 bg-carbon-950 px-3 py-1.5 text-xs font-semibold text-white hover:bg-carbon-800 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${refreshingGraph ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
            {refreshingGraph ? "Retrying Refresh…" : "Retry Graph Refresh"}
          </button>
        </div>
      ) : null}

      {executeResult?.committed ? (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-status-feasible-border bg-status-feasible-bg px-4 py-3 text-xs text-status-feasible"
        >
          <div className="flex items-start gap-2.5">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">
                Import Committed ({executeResult.mode}) · {executeResult.import_id}
              </p>
              <p className="mt-0.5">
                {executeResult.rows_inserted} inserted · {executeResult.rows_updated} updated ·{" "}
                {executeResult.rows_deleted} deleted · Active Graph:{" "}
                <span className="font-mono font-semibold">
                  {executeResult.graph_node_count} nodes, {executeResult.graph_edge_count} edges
                </span>{" "}
                ({executeResult.graph_refreshed ? "refreshed" : "unchanged"})
              </p>
            </div>
          </div>

          <Link
            href="/overview"
            className="inline-flex items-center gap-1 rounded-sm border border-status-feasible-border bg-white px-3 py-1.5 font-medium text-status-feasible hover:bg-canvas"
          >
            Inspect Updated Graph
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      ) : null}

      <FileUploadDropzone
        isBusy={isBusy}
        strictWarnings={strictWarnings}
        hasStagedImport={Boolean(stagedImportId)}
        onToggleStrictWarnings={handleToggleStrict}
        onUploadFile={handleUpload}
        onReset={() => dispatch(resetStagedImport())}
      />

      <ImportPreviewTable preview={preview} />

      <ImportModeModal
        preview={preview}
        selectedMode={selectedMode}
        replaceScope={replaceScope}
        isExecuting={phase === "executing"}
        isCommitted={isCommitted}
        onSelectMode={(mode) => dispatch(setSelectedImportMode(mode))}
        onChangeScope={(scope) => dispatch(setReplaceScope(scope))}
        onExecute={handleExecute}
      />

      <ImportHistoryTable
        history={history}
        loading={historyLoading}
        inspectedErrors={inspectedErrors}
        errorsLoading={errorsLoading}
        onRefresh={() => void dispatch(fetchImportHistoryThunk())}
        onInspectErrors={(id) => void dispatch(fetchImportErrorsThunk(id))}
        onCloseErrors={() => dispatch(clearInspectedErrors())}
      />
    </div>
  );
}
