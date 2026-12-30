"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, XCircle } from "lucide-react";

import { Badge } from "@/shared/components/Badge";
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
import { MetricStrip } from "@/shared/components/MetricStrip";
import type { ImportIssue, ImportPreviewResponse } from "@/shared/types/importing";
import { cn } from "@/shared/utils/format";

type PreviewTab = "summary" | "errors" | "warnings" | "samples";

interface ImportPreviewTableProps {
  preview: ImportPreviewResponse;
}

function IssueList({
  issues,
  emptyLabel,
  tone,
}: {
  issues: ImportIssue[];
  emptyLabel: string;
  tone: "critical" | "warning";
}) {
  if (issues.length === 0) {
    return (
      <div className="flex items-center gap-2 rounded border border-hairline bg-canvas/60 px-3.5 py-3 text-xs text-ink-secondary">
        <CheckCircle2 className="h-4 w-4 text-status-feasible" aria-hidden="true" />
        {emptyLabel}
      </div>
    );
  }

  return (
    <TableContainer label={tone === "critical" ? "Blocking errors" : "Warnings"}>
      <Table>
        <TableHead>
          <tr>
            <TableHeaderCell>Severity</TableHeaderCell>
            <TableHeaderCell>Sheet / Entity</TableHeaderCell>
            <TableHeaderCell align="right">Row</TableHeaderCell>
            <TableHeaderCell>Field</TableHeaderCell>
            <TableHeaderCell>Record ID</TableHeaderCell>
            <TableHeaderCell>Issue</TableHeaderCell>
          </tr>
        </TableHead>
        <TableBody>
          {issues.map((issue, idx) => (
            <TableRow key={`${issue.code}-${issue.row_number ?? "x"}-${idx}`}>
              <TableCell>
                <Badge tone={issue.severity === "BLOCKING" ? "breached" : "critical"}>
                  {issue.severity === "BLOCKING" ? "Error" : "Warning"}
                </Badge>
              </TableCell>
              <TableCell className="whitespace-nowrap">
                {issue.sheet_name}
                {issue.entity_type && issue.entity_type !== issue.sheet_name
                  ? ` · ${issue.entity_type}`
                  : ""}
              </TableCell>
              <TableCell numeric>
                {issue.row_number !== null ? issue.row_number : "—"}
              </TableCell>
              <TableCell mono>{issue.field ?? "—"}</TableCell>
              <TableCell mono>{issue.entity_id ?? "—"}</TableCell>
              <TableCell className="min-w-[240px] text-ink-secondary">
                {issue.message}
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </TableContainer>
  );
}

export function ImportPreviewTable({ preview }: ImportPreviewTableProps) {
  const [activeTab, setActiveTab] = useState<PreviewTab>(() =>
    preview.blocking_error_count > 0 ? "errors" : "summary"
  );

  const sampleEntries = Object.entries(preview.sample_rows ?? {});
  const invalidRows = Math.max(0, preview.total_incoming_rows - preview.valid_rows);
  const validPct =
    preview.total_incoming_rows > 0
      ? Math.round((preview.valid_rows / preview.total_incoming_rows) * 100)
      : 0;

  const tabs: Array<{ id: PreviewTab; label: string; count?: number }> = [
    { id: "summary", label: "Summary", count: preview.entities.length },
    { id: "errors", label: "Errors", count: preview.blocking_error_count },
    { id: "warnings", label: "Warnings", count: preview.warning_count },
    { id: "samples", label: "Sample Rows", count: sampleEntries.length },
  ];

  return (
    <Card>
      <CardHeader
        title={`Validation · ${preview.filename}`}
        action={
          <Badge tone={preview.can_execute ? "feasible" : "critical"}>
            {preview.can_execute ? (
              <CheckCircle2 className="mr-1 h-3 w-3" aria-hidden="true" />
            ) : (
              <XCircle className="mr-1 h-3 w-3" aria-hidden="true" />
            )}
            {preview.can_execute ? "Ready to Commit" : "Blocked"}
          </Badge>
        }
      />

      <CardBody className="space-y-4">
        <MetricStrip
          items={[
            { label: "Total Rows", value: preview.total_incoming_rows },
            { label: "Valid Rows", value: preview.valid_rows, detail: `${validPct}%` },
            { label: "Errors", value: preview.blocking_error_count },
            { label: "Warnings", value: preview.warning_count },
          ]}
        />

        {preview.total_incoming_rows > 0 ? (
          <div className="space-y-1.5">
            <div className="flex items-center justify-between text-[11px] text-ink-secondary tabular-nums">
              <span>Row Integrity</span>
              <span>
                {preview.valid_rows} valid · {invalidRows} invalid
              </span>
            </div>
            <div
              className="flex h-2 w-full overflow-hidden rounded-full bg-rail"
              aria-label={`Row integrity: ${preview.valid_rows} valid, ${invalidRows} invalid`}
            >
              <div
                className="bg-status-feasible transition-all"
                style={{ width: `${validPct}%` }}
              />
              {invalidRows > 0 ? (
                <div
                  className="bg-status-critical transition-all"
                  style={{ width: `${100 - validPct}%` }}
                />
              ) : null}
            </div>
          </div>
        ) : null}

        {!preview.can_execute && preview.blocking_error_count > 0 ? (
          <div
            role="status"
            className="flex items-center gap-2 rounded border border-status-critical-border bg-status-critical-bg px-3.5 py-2 text-xs text-status-critical"
          >
            <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>
              {preview.blocking_error_count} blocking error
              {preview.blocking_error_count === 1 ? "" : "s"} must be resolved before commit.
            </span>
          </div>
        ) : null}

        <div
          role="tablist"
          aria-label="Validation preview tabs"
          className="flex flex-wrap gap-1 border-b border-hairline pb-2"
        >
          {tabs.map((tab) => {
            const selected = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                type="button"
                role="tab"
                aria-selected={selected}
                onClick={() => setActiveTab(tab.id)}
                className={cn(
                  "inline-flex items-center gap-1.5 whitespace-nowrap rounded px-3 py-1.5 text-xs font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                  selected
                    ? "bg-accent text-accent-ink"
                    : "text-ink-secondary hover:bg-rail hover:text-ink"
                )}
              >
                <span>{tab.label}</span>
                {typeof tab.count === "number" ? (
                  <span
                    className={cn(
                      "rounded px-1.5 py-0.5 text-[10px] font-semibold tabular-nums transition-colors duration-150",
                      selected
                        ? "bg-accent-ink/15 text-accent-ink"
                        : "bg-rail text-ink-muted"
                    )}
                  >
                    {tab.count}
                  </span>
                ) : null}
              </button>
            );
          })}
        </div>

        <div>
          {activeTab === "summary" ? (
            <TableContainer label="Entity validation summary">
              <Table>
                <TableHead>
                  <tr>
                    <TableHeaderCell>Entity</TableHeaderCell>
                    <TableHeaderCell>Sheet</TableHeaderCell>
                    <TableHeaderCell align="right">Rows</TableHeaderCell>
                    <TableHeaderCell align="right">Valid</TableHeaderCell>
                    <TableHeaderCell align="right">Inserts</TableHeaderCell>
                    <TableHeaderCell align="right">Updates</TableHeaderCell>
                    <TableHeaderCell align="right">Deletes</TableHeaderCell>
                    <TableHeaderCell align="right">Errors</TableHeaderCell>
                    <TableHeaderCell align="right">Warnings</TableHeaderCell>
                  </tr>
                </TableHead>
                <TableBody>
                  {preview.entities.map((entity) => (
                    <TableRow key={`${entity.sheet_name}-${entity.entity_type}`}>
                      <TableCell className="font-medium capitalize">
                        {entity.entity_type}
                      </TableCell>
                      <TableCell className="text-ink-secondary">
                        {entity.sheet_name}
                      </TableCell>
                      <TableCell numeric>{entity.incoming_rows}</TableCell>
                      <TableCell numeric>{entity.valid_rows}</TableCell>
                      <TableCell numeric>{entity.inserts}</TableCell>
                      <TableCell numeric>{entity.updates}</TableCell>
                      <TableCell numeric>{entity.deletes_on_replace}</TableCell>
                      <TableCell
                        numeric
                        className={
                          entity.blocking_errors > 0 ? "text-status-critical font-semibold" : ""
                        }
                      >
                        {entity.blocking_errors}
                      </TableCell>
                      <TableCell
                        numeric
                        className={
                          entity.warnings > 0 ? "text-status-critical font-semibold" : ""
                        }
                      >
                        {entity.warnings}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </TableContainer>
          ) : activeTab === "errors" ? (
            <IssueList
              issues={preview.errors}
              emptyLabel="No blocking errors."
              tone="critical"
            />
          ) : activeTab === "warnings" ? (
            <IssueList
              issues={preview.warnings}
              emptyLabel="No warnings."
              tone="warning"
            />
          ) : (
            <div className="space-y-4">
              {sampleEntries.length === 0 ? (
                <p className="rounded border border-hairline bg-canvas/60 px-3.5 py-3 text-xs text-ink-muted">
                  No sample rows available.
                </p>
              ) : (
                sampleEntries.map(([entityName, rows]) => {
                  const firstRow = rows[0];
                  const columns = firstRow ? Object.keys(firstRow) : [];
                  return (
                    <div key={entityName} className="space-y-2">
                      <p className="text-xs font-semibold capitalize text-ink tabular-nums">
                        {entityName} ({rows.length})
                      </p>
                      {rows.length === 0 ? (
                        <p className="text-xs text-ink-muted">Empty sheet.</p>
                      ) : (
                        <TableContainer label={`Sample rows for ${entityName}`}>
                          <Table>
                            <TableHead>
                              <tr>
                                {columns.map((col) => (
                                  <TableHeaderCell key={col}>{col}</TableHeaderCell>
                                ))}
                              </tr>
                            </TableHead>
                            <TableBody>
                              {rows.map((row, rowIdx) => (
                                <TableRow key={`${entityName}-${rowIdx}`}>
                                  {columns.map((col) => (
                                    <TableCell
                                      key={col}
                                      className="whitespace-nowrap tabular-nums"
                                    >
                                      {row[col] === null || row[col] === undefined
                                        ? "—"
                                        : String(row[col])}
                                    </TableCell>
                                  ))}
                                </TableRow>
                              ))}
                            </TableBody>
                          </Table>
                        </TableContainer>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          )}
        </div>
      </CardBody>
    </Card>
  );
}
