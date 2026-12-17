"use client";

import { Eye, FileClock, RefreshCw } from "lucide-react";

import { Badge } from "@/shared/components/Badge";
import { Button } from "@/shared/components/Button";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import {
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@/shared/components/DataTable";
import { Dialog } from "@/shared/components/Dialog";
import { EmptyState } from "@/shared/components/EmptyState";
import type {
  ImportErrorsResponse,
  ImportHistoryItem,
  ImportJobStatus,
} from "@/shared/types/importing";

function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString(undefined, {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

interface ImportHistoryTableProps {
  items: ImportHistoryItem[];
  loading: boolean;
  onRefresh: () => void;
  onInspectErrors: (importId: string) => void;
  inspectedErrors: ImportErrorsResponse | null;
  errorsLoading: boolean;
  onCloseErrors: () => void;
}

const STATUS_DISPLAY: Record<
  ImportJobStatus,
  { label: string; tone: "feasible" | "critical" | "breached" | "neutral" | "info" }
> = {
  COMMITTED: { label: "Committed", tone: "feasible" },
  VALIDATED: { label: "Validated", tone: "info" },
  STAGED: { label: "Staged", tone: "neutral" },
  VALIDATION_FAILED: { label: "Validation Failed", tone: "breached" },
  ROLLED_BACK: { label: "Rolled Back", tone: "critical" },
  FAILED: { label: "Failed", tone: "breached" },
};

export function ImportHistoryTable({
  items,
  loading,
  onRefresh,
  onInspectErrors,
  inspectedErrors,
  errorsLoading,
  onCloseErrors,
}: ImportHistoryTableProps) {
  return (
    <>
      <Card>
        <CardHeader
          title="Import History"
          action={
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={loading}
              onClick={onRefresh}
            >
              <RefreshCw
                className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`}
                aria-hidden="true"
              />
              Refresh
            </Button>
          }
        />
        <CardBody>
          {items.length === 0 ? (
            <EmptyState
              icon={<FileClock className="h-5 w-5" />}
              title="No import history recorded"
            />
          ) : (
            <TableContainer label="Import history">
              <Table>
                <TableHead>
                  <tr>
                    <TableHeaderCell>File</TableHeaderCell>
                    <TableHeaderCell>Mode</TableHeaderCell>
                    <TableHeaderCell>Status</TableHeaderCell>
                    <TableHeaderCell align="right">Rows</TableHeaderCell>
                    <TableHeaderCell align="right">Changes</TableHeaderCell>
                    <TableHeaderCell align="right">Issues</TableHeaderCell>
                    <TableHeaderCell>Timestamp</TableHeaderCell>
                    <TableHeaderCell align="right">Details</TableHeaderCell>
                  </tr>
                </TableHead>
                <TableBody>
                  {items.map((item) => {
                    const statusMeta = STATUS_DISPLAY[item.status] ?? {
                      label: item.status,
                      tone: "neutral" as const,
                    };
                    const totalChanges =
                      item.rows_inserted + item.rows_updated + item.rows_deleted;
                    const issueCount = item.blocking_error_count + item.warning_count;

                    return (
                      <TableRow key={item.import_id}>
                        <TableCell className="font-medium">{item.filename}</TableCell>
                        <TableCell className="text-ink-secondary">
                          {item.mode ?? "—"}
                        </TableCell>
                        <TableCell>
                          <Badge tone={statusMeta.tone}>{statusMeta.label}</Badge>
                        </TableCell>
                        <TableCell numeric>
                          {item.valid_rows}/{item.total_rows}
                        </TableCell>
                        <TableCell numeric>
                          {totalChanges > 0
                            ? `+${item.rows_inserted} · ~${item.rows_updated} · -${item.rows_deleted}`
                            : "—"}
                        </TableCell>
                        <TableCell numeric>
                          {issueCount > 0 ? (
                            <span
                              className={
                                item.blocking_error_count > 0
                                  ? "text-status-critical font-semibold"
                                  : "text-status-critical font-semibold"
                              }
                            >
                              {item.blocking_error_count}E · {item.warning_count}W
                            </span>
                          ) : (
                            "0"
                          )}
                        </TableCell>
                        <TableCell className="whitespace-nowrap text-ink-secondary tabular-nums">
                          {formatTimestamp(item.executed_at ?? item.uploaded_at)}
                        </TableCell>
                        <TableCell numeric>
                          {issueCount > 0 ? (
                            <Button
                              type="button"
                              variant="tertiary"
                              size="sm"
                              disabled={errorsLoading}
                              onClick={() => onInspectErrors(item.import_id)}
                            >
                              <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                              Issues
                            </Button>
                          ) : (
                            <span className="text-ink-muted">—</span>
                          )}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </TableContainer>
          )}
        </CardBody>
      </Card>

      <Dialog
        open={Boolean(inspectedErrors)}
        onClose={onCloseErrors}
        title="Import Validation Issues"
        className="max-w-3xl"
        footer={
          <Button type="button" variant="secondary" size="sm" onClick={onCloseErrors}>
            Close
          </Button>
        }
      >
        <div className="space-y-4">
          {inspectedErrors ? (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="breached">
                  {inspectedErrors.blocking_error_count} Errors
                </Badge>
                <Badge tone="critical">{inspectedErrors.warning_count} Warnings</Badge>
              </div>

              <TableContainer label="Historical import issues">
                <Table>
                  <TableHead>
                    <tr>
                      <TableHeaderCell>Severity</TableHeaderCell>
                      <TableHeaderCell>Sheet</TableHeaderCell>
                      <TableHeaderCell align="right">Row</TableHeaderCell>
                      <TableHeaderCell>Field</TableHeaderCell>
                      <TableHeaderCell>Message</TableHeaderCell>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {[...inspectedErrors.errors, ...inspectedErrors.warnings].map(
                      (issue, idx) => (
                        <TableRow key={`${issue.code}-${idx}`}>
                          <TableCell>
                            <Badge
                              tone={
                                issue.severity === "BLOCKING" ? "breached" : "critical"
                              }
                            >
                              {issue.severity === "BLOCKING" ? "Error" : "Warning"}
                            </Badge>
                          </TableCell>
                          <TableCell>{issue.sheet_name}</TableCell>
                          <TableCell numeric>{issue.row_number ?? "—"}</TableCell>
                          <TableCell mono>{issue.field ?? "—"}</TableCell>
                          <TableCell className="text-ink-secondary">
                            {issue.message}
                          </TableCell>
                        </TableRow>
                      )
                    )}
                  </TableBody>
                </Table>
              </TableContainer>
            </>
          ) : null}
        </div>
      </Dialog>
    </>
  );
}
