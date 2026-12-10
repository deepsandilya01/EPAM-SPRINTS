"use client";

import { useRef, useState, type ChangeEvent, type DragEvent } from "react";
import { AlertCircle, Download, FileSpreadsheet, Loader2, RotateCcw, Upload } from "lucide-react";

import {
  buildCsvTemplateContent,
  IMPORT_TEMPLATES,
  type ImportTemplateDefinition,
} from "@/features/importing/services/importApi";
import { Badge } from "@/features/shared/components/Badge";
import { Card, CardBody, CardHeader } from "@/features/shared/components/Card";

const MAX_FILE_BYTES = 10 * 1024 * 1024;

const ENTITY_OPTIONS = [
  { value: "", label: "Auto-detect (XLSX sheets or CSV filename/headers)" },
  { value: "suppliers", label: "suppliers — Tier-1 & Alternate Suppliers" },
  { value: "parts", label: "parts — BOM Materials & Stock" },
  { value: "products", label: "products — Finished Products" },
  { value: "bom", label: "bom — Part-to-Product Links" },
  { value: "supplies", label: "supplies — Supplier-to-Part Links" },
  { value: "orders", label: "orders — Customer Orders" },
  { value: "inventory", label: "inventory — Warehouse Stock" },
  { value: "customers", label: "customers — Customer Master" },
  { value: "order_lines", label: "order_lines — Order Line Items" },
  { value: "warehouses", label: "warehouses — Storage Locations" },
  { value: "production_units", label: "production_units — Manufacturing Units" },
] as const;

interface FileUploadDropzoneProps {
  isBusy: boolean;
  strictWarnings: boolean;
  hasStagedImport: boolean;
  onToggleStrictWarnings: (strict: boolean) => void;
  onUploadFile: (file: File, entityType?: string) => void;
  onReset: () => void;
}

function downloadTemplate(template: ImportTemplateDefinition): void {
  const csv = buildCsvTemplateContent(template);
  const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = template.filename;
  document.body.appendChild(anchor);
  anchor.click();
  document.body.removeChild(anchor);
  URL.revokeObjectURL(url);
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function FileUploadDropzone({
  isBusy,
  strictWarnings,
  hasStagedImport,
  onToggleStrictWarnings,
  onUploadFile,
  onReset,
}: FileUploadDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [entityType, setEntityType] = useState("");
  const [clientError, setClientError] = useState<string | null>(null);

  const validateAndSelect = (file: File | undefined | null) => {
    if (!file) return;
    const ext = file.name.includes(".") ? file.name.split(".").pop()?.toLowerCase() : "";
    if (ext !== "csv" && ext !== "xlsx") {
      setClientError("Unsupported file type. Only .csv and .xlsx files are accepted.");
      setSelectedFile(null);
      return;
    }
    if (file.size === 0) {
      setClientError("Selected file is empty.");
      setSelectedFile(null);
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setClientError("File exceeds the 10 MB upload limit.");
      setSelectedFile(null);
      return;
    }
    setClientError(null);
    setSelectedFile(file);
  };

  const handleFileChange = (e: ChangeEvent<HTMLInputElement>) => {
    validateAndSelect(e.target.files?.[0]);
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setDragActive(false);
    if (isBusy) return;
    validateAndSelect(e.dataTransfer.files?.[0]);
  };

  const handleSubmit = () => {
    if (!selectedFile || isBusy) return;
    onUploadFile(selectedFile, entityType || undefined);
  };

  const handleClear = () => {
    setSelectedFile(null);
    setClientError(null);
    setEntityType("");
    if (inputRef.current) {
      inputRef.current.value = "";
    }
    onReset();
  };

  return (
    <Card>
      <CardHeader
        title="Step 1 · Upload CSV or Excel Workbook"
        subtitle="Stage and validate predefined supply-chain templates (.csv or .xlsx, max 10 MB)"
        action={<Badge tone="neutral">CSV · XLSX</Badge>}
      />
      <CardBody className="space-y-4">
        <div
          onDragOver={(e) => {
            e.preventDefault();
            if (!isBusy) setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={handleDrop}
          className={`flex flex-col items-center justify-center rounded-sm border border-dashed px-6 py-8 text-center transition-colors ${
            dragActive
              ? "border-carbon-950 bg-canvas"
              : "border-hairline bg-canvas/50 hover:border-carbon-700"
          }`}
        >
          <FileSpreadsheet className="h-8 w-8 text-ink-muted" aria-hidden="true" />
          <p className="mt-2 text-xs font-semibold text-ink">
            {selectedFile
              ? `${selectedFile.name} (${formatBytes(selectedFile.size)})`
              : "Drag and drop a .csv or .xlsx file here"}
          </p>
          <p className="mt-1 text-[11px] text-ink-muted">
            Supports single-entity CSVs or multi-sheet XLSX workbooks (Suppliers, Parts, Products, BOM, Supplies, Orders)
          </p>

          <input
            ref={inputRef}
            type="file"
            accept=".csv,.xlsx"
            disabled={isBusy}
            onChange={handleFileChange}
            aria-label="Choose CSV or XLSX file"
            className="sr-only"
          />

          <div className="mt-4 flex flex-wrap items-center justify-center gap-2.5">
            <button
              type="button"
              disabled={isBusy}
              onClick={() => inputRef.current?.click()}
              className="inline-flex items-center gap-1.5 rounded-sm border border-hairline bg-surface px-3.5 py-2 text-xs font-medium text-ink hover:bg-canvas disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Upload className="h-3.5 w-3.5" aria-hidden="true" />
              {selectedFile ? "Change File" : "Browse File"}
            </button>

            <button
              type="button"
              disabled={!selectedFile || isBusy}
              onClick={handleSubmit}
              className="inline-flex items-center gap-1.5 rounded-sm border border-carbon-950 bg-carbon-950 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-white hover:bg-carbon-800 disabled:cursor-not-allowed disabled:opacity-50"
            >
              {isBusy ? (
                <>
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                  Staging &amp; Validating…
                </>
              ) : (
                "Upload & Preview"
              )}
            </button>

            {(selectedFile || hasStagedImport) ? (
              <button
                type="button"
                disabled={isBusy}
                onClick={handleClear}
                className="inline-flex items-center gap-1.5 rounded-sm border border-hairline bg-surface px-3 py-2 text-xs font-medium text-ink-muted hover:bg-canvas hover:text-ink disabled:opacity-50"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Reset
              </button>
            ) : null}
          </div>
        </div>

        {clientError ? (
          <div
            role="alert"
            className="flex items-center gap-2 rounded-sm border border-status-breached-border bg-status-breached-bg px-3.5 py-2.5 text-xs text-status-breached"
          >
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{clientError}</span>
          </div>
        ) : null}

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
          <div>
            <label
              htmlFor="import-entity-type"
              className="mb-1.5 block text-xs font-medium text-ink"
            >
              CSV Entity Hint <span className="text-ink-muted">(Optional)</span>
            </label>
            <select
              id="import-entity-type"
              value={entityType}
              disabled={isBusy}
              onChange={(e) => setEntityType(e.target.value)}
              className="w-full rounded-sm border border-hairline bg-surface px-3 py-2 text-xs text-ink focus:border-carbon-950 focus:outline-none focus:ring-1 focus:ring-carbon-950 disabled:bg-canvas"
            >
              {ENTITY_OPTIONS.map((opt) => (
                <option key={opt.value || "auto"} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </div>

          <div className="flex items-end">
            <label className="flex cursor-pointer items-center gap-2.5 rounded-sm border border-hairline bg-canvas px-3.5 py-2 text-xs text-ink">
              <input
                type="checkbox"
                checked={strictWarnings}
                disabled={isBusy}
                onChange={(e) => onToggleStrictWarnings(e.target.checked)}
                className="h-3.5 w-3.5 rounded-xs border-hairline text-carbon-950 focus:ring-carbon-950"
              />
              <span>
                Strict mode: treat non-blocking warnings as blocking errors
              </span>
            </label>
          </div>
        </div>

        <div className="border-t border-hairline pt-3">
          <p className="mb-2 text-[11px] font-medium text-ink-muted">
            Download Sample CSV Templates (predefined column headers):
          </p>
          <div className="flex flex-wrap gap-1.5">
            {IMPORT_TEMPLATES.map((tpl) => (
              <button
                key={tpl.entityType}
                type="button"
                onClick={() => downloadTemplate(tpl)}
                className="inline-flex items-center gap-1 rounded-sm border border-hairline bg-surface px-2.5 py-1 font-mono text-[11px] text-ink hover:bg-canvas"
                title={`Headers: ${tpl.headers.join(", ")}`}
              >
                <Download className="h-3 w-3 text-ink-muted" aria-hidden="true" />
                {tpl.label}
              </button>
            ))}
          </div>
        </div>
      </CardBody>
    </Card>
  );
}
