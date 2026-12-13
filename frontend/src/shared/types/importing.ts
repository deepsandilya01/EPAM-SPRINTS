export type ImportMode = "REPLACE" | "UPDATE";

export type ImportJobStatus =
  | "STAGED"
  | "VALIDATED"
  | "VALIDATION_FAILED"
  | "COMMITTED"
  | "ROLLED_BACK"
  | "FAILED";

export type ImportErrorSeverity = "BLOCKING" | "WARNING";

export interface ImportIssue {
  row_number: number | null;
  sheet_name: string;
  entity_type: string | null;
  field: string | null;
  entity_id: string | null;
  code: string;
  category: string;
  severity: ImportErrorSeverity;
  message: string;
}

export interface ImportUploadResponse {
  import_id: string;
  filename: string;
  file_type: string;
  file_size_bytes: number;
  status: ImportJobStatus;
  detected_sheets: string[];
  row_counts_by_sheet: Record<string, number>;
  uploaded_at: string;
  message: string;
}

export interface ImportValidateRequest {
  import_id: string;
  strict_warnings?: boolean;
}

export interface ImportValidateResponse {
  import_id: string;
  status: ImportJobStatus;
  is_valid: boolean;
  can_execute: boolean;
  blocking_error_count: number;
  warning_count: number;
  errors: ImportIssue[];
  warnings: ImportIssue[];
  validated_at: string;
  message: string;
}

export interface ImportEntitySummary {
  entity_type: string;
  sheet_name: string;
  incoming_rows: number;
  valid_rows: number;
  inserts: number;
  updates: number;
  deletes_on_replace: number;
  blocking_errors: number;
  warnings: number;
}

export interface ImportPreviewResponse {
  import_id: string;
  filename: string;
  status: ImportJobStatus;
  can_execute: boolean;
  supported_modes: ImportMode[];
  replace_requires_confirmation: boolean;
  total_incoming_rows: number;
  valid_rows: number;
  blocking_error_count: number;
  warning_count: number;
  entities: ImportEntitySummary[];
  errors: ImportIssue[];
  warnings: ImportIssue[];
  sample_rows: Record<string, Array<Record<string, unknown>>>;
  message: string;
}

export interface ImportExecuteRequest {
  mode: ImportMode;
  replace_scope: string[];
  confirm_replace: boolean;
}

export interface ImportExecuteResponse {
  import_id: string;
  status: ImportJobStatus;
  mode: ImportMode;
  committed: boolean;
  rolled_back: boolean;
  rows_inserted: number;
  rows_updated: number;
  rows_deleted: number;
  graph_refreshed: boolean;
  graph_node_count: number;
  graph_edge_count: number;
  executed_at: string;
  message: string;
}

export interface ImportHistoryItem {
  import_id: string;
  filename: string;
  file_type: string;
  mode: ImportMode | null;
  status: ImportJobStatus;
  total_rows: number;
  valid_rows: number;
  blocking_error_count: number;
  warning_count: number;
  rows_inserted: number;
  rows_updated: number;
  rows_deleted: number;
  graph_refreshed: boolean;
  uploaded_at: string;
  executed_at: string | null;
  message: string;
}

export interface ImportHistoryResponse {
  total: number;
  items: ImportHistoryItem[];
}

export interface ImportErrorsResponse {
  import_id: string;
  status: ImportJobStatus;
  blocking_error_count: number;
  warning_count: number;
  errors: ImportIssue[];
  warnings: ImportIssue[];
}
