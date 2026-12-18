"use client";

import { useRef, useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  Download,
  FileSpreadsheet,
  RotateCcw,
  SlidersHorizontal,
  Upload,
  X,
} from "lucide-react";

import {
  IMPORT_TEMPLATES,
  buildCsvTemplateContent,
} from "@/features/importing/services/importApi";
import { Button } from "@/shared/components/Button";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import { Checkbox, FormField, Select } from "@/shared/components/FormControls";
import { HelpTip } from "@/shared/components/Tooltip";
import { cn } from "@/shared/utils/format";

const MAX_FILE_BYTES = 10 * 1024 * 1024;

const ENTITY_OPTIONS = [
  { value: "", label: "Auto-detect" },
  { value: "suppliers", label: "Suppliers" },
  { value: "parts", label: "Parts" },
  { value: "products", label: "Products" },
  { value: "bom", label: "Bill of Materials (BOM)" },
  { value: "supplies", label: "Supplier-Part Links" },
  { value: "orders", label: "Customer Orders" },
  { value: "inventory", label: "Inventory" },
  { value: "customers", label: "Customers" },
  { value: "order_lines", label: "Order Lines" },
  { value: "warehouses", label: "Warehouses" },
  { value: "production_units", label: "Production Units" },
];

interface FileUploadDropzoneProps {
  selectedFile: File | null;
  onFileSelect: (file: File | null) => void;
  entityType: string;
  onEntityTypeChange: (value: string) => void;
  strictWarnings: boolean;
  onStrictWarningsChange: (checked: boolean) => void;
  isBusy: boolean;
  onUploadAndValidate: () => void;
  onResetSession: () => void;
  hasPreviewOrResult: boolean;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

export function FileUploadDropzone({
  selectedFile,
  onFileSelect,
  entityType,
  onEntityTypeChange,
  strictWarnings,
  onStrictWarningsChange,
  isBusy,
  onUploadAndValidate,
  onResetSession,
  hasPreviewOrResult,
}: FileUploadDropzoneProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [clientError, setClientError] = useState<string | null>(null);
  const [showOptions, setShowOptions] = useState(false);

  const handleCandidateFile = (file: File | null) => {
    setClientError(null);
    if (!file) {
      onFileSelect(null);
      return;
    }

    const lower = file.name.toLowerCase();
    if (!lower.endsWith(".csv") && !lower.endsWith(".xlsx")) {
      setClientError("Only .csv and .xlsx files are supported.");
      return;
    }
    if (file.size === 0) {
      setClientError("Selected file is empty.");
      return;
    }
    if (file.size > MAX_FILE_BYTES) {
      setClientError("File exceeds the 10 MB size limit.");
      return;
    }

    onFileSelect(file);
  };

  const handleDownloadTemplate = (entityTypeKey: string) => {
    const template = IMPORT_TEMPLATES.find(
      (item) => item.entityType === entityTypeKey
    );
    if (!template) return;

    const csvContent = buildCsvTemplateContent(template);
    const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = template.filename;
    document.body.appendChild(anchor);
    anchor.click();
    document.body.removeChild(anchor);
    URL.revokeObjectURL(url);
  };

  return (
    <Card>
      <CardHeader
        title="Upload File"
        action={
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="tertiary"
              size="sm"
              aria-expanded={showOptions}
              onClick={() => setShowOptions((prev) => !prev)}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
              Templates &amp; Options
              {showOptions ? (
                <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </Button>

            {hasPreviewOrResult ? (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={isBusy}
                onClick={onResetSession}
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Reset
              </Button>
            ) : null}
          </div>
        }
      />
      <CardBody className="space-y-4">
        <div
          role="button"
          tabIndex={0}
          aria-label="Upload CSV or XLSX file"
          onClick={() => !isBusy && inputRef.current?.click()}
          onKeyDown={(e) => {
            if ((e.key === "Enter" || e.key === " ") && !isBusy) {
              e.preventDefault();
              inputRef.current?.click();
            }
          }}
          onDragOver={(e) => {
            e.preventDefault();
            if (!isBusy) setDragActive(true);
          }}
          onDragLeave={() => setDragActive(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragActive(false);
            if (isBusy) return;
            const file = e.dataTransfer.files?.[0] ?? null;
            handleCandidateFile(file);
          }}
          className={cn(
            "flex flex-col items-center justify-center gap-2 rounded border border-dashed px-5 py-7 text-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent sm:flex-row sm:justify-between sm:text-left",
            dragActive
              ? "border-accent bg-accent-soft/60"
              : "border-hairline-strong bg-canvas/50 hover:border-ink-muted hover:bg-rail/60",
            isBusy && "cursor-not-allowed opacity-60"
          )}
        >
          <input
            ref={inputRef}
            type="file"
            accept=".csv,.xlsx"
            className="hidden"
            onChange={(e) => {
              const file = e.target.files?.[0] ?? null;
              handleCandidateFile(file);
              e.target.value = "";
            }}
          />

          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded border border-hairline bg-surface text-ink">
              <FileSpreadsheet className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <p className="text-sm font-medium text-ink">
                {selectedFile ? selectedFile.name : "Drop CSV or XLSX"}
              </p>
              <p className="text-xs text-ink-secondary tabular-nums">
                {selectedFile
                  ? `${formatBytes(selectedFile.size)} · Ready to validate`
                  : "CSV or XLSX · Max 10 MB"}
              </p>
            </div>
          </div>

          <div
            className="flex flex-wrap items-center gap-2"
            onClick={(e) => e.stopPropagation()}
          >
            {selectedFile ? (
              <>
                <Button
                  type="button"
                  variant="tertiary"
                  size="sm"
                  disabled={isBusy}
                  aria-label="Remove selected file"
                  onClick={() => handleCandidateFile(null)}
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                  Clear
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  disabled={Boolean(clientError) || isBusy}
                  onClick={onUploadAndValidate}
                >
                  <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                  {isBusy ? "Validating…" : "Upload & Validate"}
                </Button>
              </>
            ) : (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={isBusy}
                onClick={() => inputRef.current?.click()}
              >
                Browse File
              </Button>
            )}
          </div>
        </div>

        {clientError ? (
          <p
            role="alert"
            className="rounded border border-status-critical-border bg-status-critical-bg px-3.5 py-2 text-xs text-status-critical"
          >
            {clientError}
          </p>
        ) : null}

        {showOptions ? (
          <div className="space-y-4 rounded border border-hairline bg-canvas/50 p-4">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 md:items-end">
              <FormField
                id="csv-entity-hint"
                label="CSV Entity Type"
                helpText="Optional entity override for single-table CSV uploads when headers match multiple entities. Multi-sheet XLSX files auto-detect each sheet."
              >
                <Select
                  id="csv-entity-hint"
                  value={entityType}
                  disabled={isBusy}
                  onChange={(e) => onEntityTypeChange(e.target.value)}
                >
                  {ENTITY_OPTIONS.map((option) => (
                    <option key={option.value || "auto"} value={option.value}>
                      {option.label}
                    </option>
                  ))}
                </Select>
              </FormField>

              <div className="pb-1">
                <Checkbox
                  id="strict-validation-mode"
                  checked={strictWarnings}
                  disabled={isBusy}
                  onChange={(e) => onStrictWarningsChange(e.target.checked)}
                  label="Strict Validation"
                  helpText="Treats non-blocking validation warnings as errors that prevent commit."
                />
              </div>
            </div>

            <div className="border-t border-hairline pt-3">
              <div className="mb-2 flex items-center gap-1.5">
                <span className="text-xs font-medium text-ink-secondary">
                  Sample CSV Templates
                </span>
                <HelpTip content="Download starter CSV schemas with required column headers and example records." />
              </div>
              <div className="flex flex-wrap gap-2">
                {IMPORT_TEMPLATES.map((tpl) => (
                  <Button
                    key={tpl.entityType}
                    type="button"
                    variant="secondary"
                    size="sm"
                    onClick={() => handleDownloadTemplate(tpl.entityType)}
                  >
                    <Download className="h-3 w-3" aria-hidden="true" />
                    {tpl.label}
                  </Button>
                ))}
              </div>
            </div>
          </div>
        ) : null}
      </CardBody>
    </Card>
  );
}
