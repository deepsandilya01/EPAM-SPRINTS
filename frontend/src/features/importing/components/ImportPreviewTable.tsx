"use client";

import { useState } from "react";
import { AlertTriangle, CheckCircle2, FileWarning, Table2, XCircle } from "lucide-react";

import { Badge } from "@/features/shared/components/Badge";
import { Card, CardBody, CardHeader } from "@/features/shared/components/Card";
import { EmptyState } from "@/features/shared/components/EmptyState";
import type { ImportIssue, ImportPreviewResponse } from "@/features/shared/types/importing";

interface ImportPreviewTableProps {
  preview: ImportPreviewResponse | null;
}

function IssueList({
  issues,
  emptyLabel,
  tone,
}: {
  issues: ImportIssue[];
  emptyLabel: string;
  tone: "breached" | "critical";
}) {
  if (issues.length === 0) {
    return (
      <p className="rounded-sm border border-hairline bg-canvas px-3.5 py-3 text-xs text-ink-muted">
        {emptyLabel}
      </p>
    );
  }

  return (
    <div className="overflow-x-auto rounded-sm border border-hairline">
      <table className="w-full border-collapse text-left text-xs">
        <thead>
          <tr className="border-b border-hairline bg-canvas text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
            <th className="px-3 py-2">Sheet / Entity</th>
            <th className="px-3 py-2">Row</th>
            <th className="px-3 py-2">Field</th>
            <th className="px-3 py-2">Code</th>
            <th className="px-3 py-2">Message</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-hairline bg-surface">
          {issues.map((issue, idx) => (
            <tr key={`${issue.code}-${issue.row_number ?? "x"}-${idx}`} className="hover:bg-canvas/60">
              <td className="whitespace-nowrap px-3 py-2 font-mono text-ink">
                {issue.sheet_name}
                {issue.entity_type ? (
                  <span className="ml-1 text-ink-muted">({issue.entity_type})</span>
                ) : null}
              </td>
              <td className="whitespace-nowrap px-3 py-2 font-mono">
                {issue.row_number ?? "—"}
              </td>
              <td className="whitespace-nowrap px-3 py-2 font-mono text-ink-muted">
                {issue.field ?? "—"}
              </td>
              <td className="whitespace-nowrap px-3 py-2">
                <Badge tone={tone}>{issue.code}</Badge>
              </td>
              <td className="px-3 py-2 text-ink">{issue.message}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function ImportPreviewTable({ preview }: ImportPreviewTableProps) {
  const [issueTab, setIssueTab] = useState<"errors" | "warnings" | "samples">("errors");

  if (!preview) {
    return (
      <Card>
        <CardHeader
          title="Step 2 · Validation & Impact Preview"
          subtitle="Row counts, blocking errors vs warnings, and sample parsed records"
        />
        <CardBody>
          <EmptyState
            icon={<Table2 className="h-8 w-8" />}
            title="No Staged Import Preview"
            description="Upload a .csv or .xlsx file above to validate headers, foreign keys, and preview inserts/updates before committing."
          />
        </CardBody>
      </Card>
    );
  }

  const sampleEntries = Object.entries(preview.sample_rows);

  return (
    <Card>
      <CardHeader
        title="Step 2 · Validation & Impact Preview"
        subtitle={`${preview.filename} · Import ID: ${preview.import_id}`}
        action={
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={preview.can_execute ? "feasible" : "breached"}>
              {preview.can_execute ? "Ready to Commit" : "Commit Blocked"}
            </Badge>
            <Badge tone="dark">{preview.status}</Badge>
          </div>
        }
      />
      <CardBody className="space-y-5">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-sm border border-hairline bg-canvas p-3">
            <span className="text-[11px] text-ink-muted">Incoming Rows</span>
            <p className="mt-1 font-mono text-lg font-semibold text-ink">
              {preview.total_incoming_rows}
            </p>
          </div>
          <div className="rounded-sm border border-hairline bg-canvas p-3">
            <span className="text-[11px] text-ink-muted">Valid Rows</span>
            <p className="mt-1 font-mono text-lg font-semibold text-status-feasible">
              {preview.valid_rows}
            </p>
          </div>
          <div className="rounded-sm border border-hairline bg-canvas p-3">
            <span className="text-[11px] text-ink-muted">Blocking Errors</span>
            <p
              className={`mt-1 font-mono text-lg font-semibold ${
                preview.blocking_error_count > 0 ? "text-status-breached" : "text-ink"
              }`}
            >
              {preview.blocking_error_count}
            </p>
          </div>
          <div className="rounded-sm border border-hairline bg-canvas p-3">
            <span className="text-[11px] text-ink-muted">Warnings</span>
            <p
              className={`mt-1 font-mono text-lg font-semibold ${
                preview.warning_count > 0 ? "text-status-critical" : "text-ink"
              }`}
            >
              {preview.warning_count}
            </p>
          </div>
        </div>

        <div
          className={`flex items-center gap-2.5 rounded-sm border px-3.5 py-2.5 text-xs ${
            preview.can_execute
              ? "border-status-feasible-border bg-status-feasible-bg text-status-feasible"
              : "border-status-breached-border bg-status-breached-bg text-status-breached"
          }`}
        >
          {preview.can_execute ? (
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          ) : (
            <XCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
          )}
          <span>{preview.message}</span>
        </div>

        {preview.entities.length > 0 ? (
          <div className="overflow-x-auto rounded-sm border border-hairline">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-hairline bg-canvas text-[11px] font-semibold uppercase tracking-wider text-ink-muted">
                  <th className="px-3.5 py-2.5">Entity</th>
                  <th className="px-3.5 py-2.5">Sheet</th>
                  <th className="px-3.5 py-2.5">Incoming</th>
                  <th className="px-3.5 py-2.5">Valid</th>
                  <th className="px-3.5 py-2.5">Inserts</th>
                  <th className="px-3.5 py-2.5">Updates</th>
                  <th className="px-3.5 py-2.5">Deletes (Replace)</th>
                  <th className="px-3.5 py-2.5">Issues</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline bg-surface">
                {preview.entities.map((ent) => (
                  <tr key={ent.entity_type} className="hover:bg-canvas/60">
                    <td className="whitespace-nowrap px-3.5 py-2.5 font-mono font-semibold text-ink">
                      {ent.entity_type}
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5 font-mono text-ink-muted">
                      {ent.sheet_name}
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5 font-mono">
                      {ent.incoming_rows}
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5 font-mono text-status-feasible">
                      {ent.valid_rows}
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5 font-mono">
                      +{ent.inserts}
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5 font-mono">
                      ~{ent.updates}
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5 font-mono text-ink-muted">
                      {ent.deletes_on_replace}
                    </td>
                    <td className="whitespace-nowrap px-3.5 py-2.5">
                      <div className="flex items-center gap-1.5">
                        {ent.blocking_errors > 0 ? (
                          <Badge tone="breached">{ent.blocking_errors} err</Badge>
                        ) : null}
                        {ent.warnings > 0 ? (
                          <Badge tone="critical">{ent.warnings} warn</Badge>
                        ) : null}
                        {ent.blocking_errors === 0 && ent.warnings === 0 ? (
                          <Badge tone="feasible">Clean</Badge>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}

        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-2 border-b border-hairline pb-2.5">
            <button
              type="button"
              onClick={() => setIssueTab("errors")}
              className={`inline-flex items-center gap-1.5 rounded-sm border px-3 py-1.5 font-mono text-[11px] font-medium transition-colors ${
                issueTab === "errors"
                  ? "border-carbon-950 bg-carbon-950 text-white"
                  : "border-hairline bg-surface text-ink-muted hover:bg-canvas hover:text-ink"
              }`}
            >
              <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
              Blocking Errors ({preview.blocking_error_count})
            </button>

            <button
              type="button"
              onClick={() => setIssueTab("warnings")}
              className={`inline-flex items-center gap-1.5 rounded-sm border px-3 py-1.5 font-mono text-[11px] font-medium transition-colors ${
                issueTab === "warnings"
                  ? "border-carbon-950 bg-carbon-950 text-white"
                  : "border-hairline bg-surface text-ink-muted hover:bg-canvas hover:text-ink"
              }`}
            >
              <AlertTriangle className="h-3.5 w-3.5" aria-hidden="true" />
              Warnings ({preview.warning_count})
            </button>

            <button
              type="button"
              onClick={() => setIssueTab("samples")}
              className={`inline-flex items-center gap-1.5 rounded-sm border px-3 py-1.5 font-mono text-[11px] font-medium transition-colors ${
                issueTab === "samples"
                  ? "border-carbon-950 bg-carbon-950 text-white"
                  : "border-hairline bg-surface text-ink-muted hover:bg-canvas hover:text-ink"
              }`}
            >
              <FileWarning className="h-3.5 w-3.5" aria-hidden="true" />
              Sample Rows ({sampleEntries.length} sheets)
            </button>
          </div>

          {issueTab === "errors" ? (
            <IssueList
              issues={preview.errors}
              emptyLabel="No blocking errors detected."
              tone="breached"
            />
          ) : issueTab === "warnings" ? (
            <IssueList
              issues={preview.warnings}
              emptyLabel="No non-blocking warnings detected."
              tone="critical"
            />
          ) : (
            <div className="space-y-3">
              {sampleEntries.length === 0 ? (
                <p className="rounded-sm border border-hairline bg-canvas px-3.5 py-3 text-xs text-ink-muted">
                  No sample rows available.
                </p>
              ) : (
                sampleEntries.map(([entityName, rows]) => {
                  const firstRow = rows[0];
                  const columns = firstRow ? Object.keys(firstRow) : [];
                  return (
                    <div key={entityName} className="space-y-1.5">
                      <p className="font-mono text-[11px] font-semibold uppercase text-ink">
                        {entityName} (showing {rows.length} sample row{rows.length === 1 ? "" : "s"})
                      </p>
                      {rows.length === 0 ? (
                        <p className="text-xs text-ink-muted">Empty sheet.</p>
                      ) : (
                        <div className="overflow-x-auto rounded-sm border border-hairline">
                          <table className="w-full border-collapse text-left text-[11px]">
                            <thead>
                              <tr className="border-b border-hairline bg-canvas font-mono font-semibold text-ink-muted">
                                {columns.map((col) => (
                                  <th key={col} className="whitespace-nowrap px-3 py-1.5">
                                    {col}
                                  </th>
                                ))}
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-hairline bg-surface">
                              {rows.map((row, rowIdx) => (
                                <tr key={`${entityName}-${rowIdx}`}>
                                  {columns.map((col) => (
                                    <td
                                      key={col}
                                      className="whitespace-nowrap px-3 py-1.5 font-mono text-ink"
                                    >
                                      {row[col] === null || row[col] === undefined
                                        ? "—"
                                        : String(row[col])}
                                    </td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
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
