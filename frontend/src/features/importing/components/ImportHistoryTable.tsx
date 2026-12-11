"use client";

import { Eye, History, RefreshCw, X } from "lucide-react";

import { Badge, type BadgeTone } from "@/features/shared/components/Badge";
import { Card, CardBody, CardHeader } from "@/features/shared/components/Card";
import { EmptyState } from "@/features/shared/components/EmptyState";
import type {
  ImportErrorsResponse,
  ImportHistoryItem,
  ImportJobStatus,
} from "@/features/shared/types/importing";

interface ImportHistoryTableProps {
  history: ImportHistoryItem[];
  loading: boolean;
  inspectedErrors: ImportErrorsResponse | null;
  errorsLoading: boolean;
  onRefresh: () => void;
  onInspectErrors: (importId: string) => void;
  onCloseErrors: () => void;
}

function statusTone(status: ImportJobStatus): BadgeTone {
  if (status === "COMMITTED") return "feasible";
  if (status === "VALIDATED") return "dark";
  if (status === "VALIDATION_FAILED" || status === "FAILED" || status === "ROLLED_BACK") {
    return "breached";
  }
  return "neutral";
}

function formatTimestamp(iso: string | null): string {
  if (!iso) return "—";
  try {
    return new Date(iso).toLocaleString();
  } catch {
    return iso;
  }
}

export function ImportHistoryTable({
  history,
  loading,
  inspectedErrors,
  errorsLoading,
  onRefresh,
  onInspectErrors,
  onCloseErrors,
}: ImportHistoryTableProps) {
  return (
    <Card>
      <CardHeader
        title="Step 4 · Import Audit History"
        subtitle="Execution log from GET /api/import/history (mode, status, row counts, and graph sync)"
        action={
          <button
            type="button"
            disabled={loading}
            onClick={onRefresh}
            className="inline-flex items-center gap-1.5 rounded-sm border border-hairline bg-surface px-2.5 py-1 text-[11px] font-medium text-ink hover:bg-canvas disabled:opacity-50"
          >
            <RefreshCw className={`h-3 w-3 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
            Refresh
          </button>
        }
      />
      <CardBody className="space-y-4">
        {history.length === 0 ? (
          <EmptyState
            icon={<History className="h-8 w-8" />}
            title="No Import History Yet"
            description="Uploaded and committed CSV/XLSX imports in this session will appear here with row metrics and error details."
          />
        ) : (
          <div className="overflow-x-auto rounded-sm border border-hairline">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-hairline bg-canvas text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  <th className="px-3.5 py-2.5">Import ID</th>
                  <th className="px-3.5 py-2.5">File</th>
                  <th className="px-3.5 py-2.5">Mode</th>
                  <th className="px-3.5 py-2.5">Status</th>
                  <th className="px-3.5 py-2.5">Changes (+ / ~ / -)</th>
                  <th className="px-3.5 py-2.5">Issues</th>
                  <th className="px-3.5 py-2.5">Graph</th>
                  <th className="px-3.5 py-2.5">Executed At</th>
                  <th className="px-3.5 py-2.5">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline bg-surface">
                {history.map((item) => (
                  <tr key={item.import_id} className="hover:bg-canvas/60">
                    <td className="whitespace-nowrap px-3.5 py-2.5 font-mono font-semibold text-ink">
                      {item.import_id}
                    </td>
                    <td className="px-3.5 py-2.5 text-ink">
                      <span className="font-medium">{item.filename}</span>
                      <span className="ml-1.5 font-mono text-[10px] uppercase text-ink-muted">
                        ({item.file_type})
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5 font-mono">
                      {item.mode ?? "—"}
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5">
                      <Badge tone={statusTone(item.status)}>{item.status}</Badge>
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5 font-mono">
                      +{item.rows_inserted} / ~{item.rows_updated} / -{item.rows_deleted}
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5 font-mono">
                      <span className={item.blocking_error_count > 0 ? "text-status-breached" : ""}>
                        {item.blocking_error_count} err
                      </span>
                      {" · "}
                      <span className={item.warning_count > 0 ? "text-status-critical" : ""}>
                        {item.warning_count} warn
                      </span>
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5">
                      {item.graph_refreshed ? (
                        <Badge tone="feasible">Refreshed</Badge>
                      ) : (
                        <Badge tone="neutral">Unchanged</Badge>
                      )}
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5 text-[11px] text-ink-muted">
                      {formatTimestamp(item.executed_at ?? item.uploaded_at)}
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5">
                      <button
                        type="button"
                        disabled={errorsLoading}
                        onClick={() => onInspectErrors(item.import_id)}
                        className="inline-flex items-center gap-1 rounded-sm border border-hairline bg-surface px-2.5 py-1 text-[11px] font-medium text-ink hover:bg-canvas"
                      >
                        <Eye className="h-3 w-3" aria-hidden="true" />
                        Inspect
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {inspectedErrors ? (
          <div className="rounded-sm border border-hairline bg-canvas p-4 space-y-2.5">
            <div className="flex items-center justify-between gap-2">
              <div>
                <p className="font-mono text-xs font-semibold text-ink">
                  Validation Report · {inspectedErrors.import_id} ({inspectedErrors.status})
                </p>
                <p className="text-[11px] text-ink-muted">
                  {inspectedErrors.blocking_error_count} blocking errors ·{" "}
                  {inspectedErrors.warning_count} warnings
                </p>
              </div>
              <button
                type="button"
                onClick={onCloseErrors}
                aria-label="Close validation report"
                className="rounded-sm p-1 text-ink-muted hover:bg-surface hover:text-ink"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            {inspectedErrors.errors.length === 0 && inspectedErrors.warnings.length === 0 ? (
              <p className="text-xs text-status-feasible">
                Zero validation errors or warnings recorded for this import.
              </p>
            ) : (
              <ul className="space-y-1.5 text-xs">
                {inspectedErrors.errors.map((err, idx) => (
                  <li
                    key={`err-${idx}`}
                    className="rounded-sm border border-status-breached-border bg-status-breached-bg px-3 py-2 text-status-breached"
                  >
                    <span className="font-mono font-semibold">[{err.code}]</span>{" "}
                    {err.sheet_name}
                    {err.row_number ? ` row ${err.row_number}` : ""}: {err.message}
                  </li>
                ))}
                {inspectedErrors.warnings.map((warn, idx) => (
                  <li
                    key={`warn-${idx}`}
                    className="rounded-sm border border-status-critical-border bg-status-critical-bg px-3 py-2 text-status-critical"
                  >
                    <span className="font-mono font-semibold">[{warn.code}]</span>{" "}
                    {warn.sheet_name}
                    {warn.row_number ? ` row ${warn.row_number}` : ""}: {warn.message}
                  </li>
                ))}
              </ul>
            )}
          </div>
        ) : null}
      </CardBody>
    </Card>
  );
}
