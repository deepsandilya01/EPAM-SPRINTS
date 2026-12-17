import { createAsyncThunk, createSlice, type PayloadAction } from "@reduxjs/toolkit";

import { importApi } from "@/features/importing/services/importApi";
import { ApiClientError } from "@/shared/services/api/axiosInstance";
import type {
  ImportErrorsResponse,
  ImportExecuteRequest,
  ImportExecuteResponse,
  ImportHistoryItem,
  ImportMode,
  ImportPreviewResponse,
  ImportUploadResponse,
  ImportValidateResponse,
} from "@/shared/types/importing";

export type ImportWorkflowPhase =
  | "idle"
  | "uploading"
  | "validating"
  | "preview_ready"
  | "executing"
  | "committed"
  | "committed_refresh_pending"
  | "failed";

export interface ImportErrorState {
  code: string;
  message: string;
  statusCode: number | null;
  requestId?: string | null;
  committed?: boolean;
  rolledBack?: boolean;
  retryAvailable?: boolean;
  importId?: string | null;
}

export interface ImportState {
  phase: ImportWorkflowPhase;
  stagedImportId: string | null;
  pendingRefreshImportId: string | null;
  refreshingGraph: boolean;
  uploadResult: ImportUploadResponse | null;
  validationResult: ImportValidateResponse | null;
  preview: ImportPreviewResponse | null;
  executeResult: ImportExecuteResponse | null;
  selectedMode: ImportMode;
  replaceScope: string[];
  strictWarnings: boolean;
  history: ImportHistoryItem[];
  historyLoading: boolean;
  inspectedErrors: ImportErrorsResponse | null;
  errorsLoading: boolean;
  error: string | null;
  errorDetails: ImportErrorState | null;
}

const initialState: ImportState = {
  phase: "idle",
  stagedImportId: null,
  pendingRefreshImportId: null,
  refreshingGraph: false,
  uploadResult: null,
  validationResult: null,
  preview: null,
  executeResult: null,
  selectedMode: "UPDATE",
  replaceScope: ["ALL"],
  strictWarnings: false,
  history: [],
  historyLoading: false,
  inspectedErrors: null,
  errorsLoading: false,
  error: null,
  errorDetails: null,
};

function toImportError(err: unknown, fallback: string): ImportErrorState {
  if (err instanceof ApiClientError) {
    return {
      code: err.code,
      message: err.message,
      statusCode: err.statusCode,
      requestId: err.requestId,
      committed: err.committed,
      rolledBack: err.rolledBack,
      retryAvailable: err.retryAvailable,
      importId: err.importId,
    };
  }
  return {
    code: "UNKNOWN_ERROR",
    message: err instanceof Error ? err.message : fallback,
    statusCode: null,
  };
}

export const uploadAndPreviewImportThunk = createAsyncThunk<
  {
    upload: ImportUploadResponse;
    validation: ImportValidateResponse;
    preview: ImportPreviewResponse;
  },
  { file: File; entityType?: string; strictWarnings?: boolean },
  { rejectValue: ImportErrorState }
>(
  "importing/uploadAndPreview",
  async ({ file, entityType, strictWarnings = false }, { rejectWithValue }) => {
    try {
      const upload = await importApi.uploadFile(file, entityType);
      const validation = await importApi.validateImport(
        upload.import_id,
        strictWarnings
      );
      const preview = await importApi.getPreview(upload.import_id);
      return { upload, validation, preview };
    } catch (err) {
      return rejectWithValue(toImportError(err, "Failed to upload and preview file."));
    }
  }
);

export const revalidateImportThunk = createAsyncThunk<
  { validation: ImportValidateResponse; preview: ImportPreviewResponse },
  { importId: string; strictWarnings: boolean },
  { rejectValue: ImportErrorState }
>(
  "importing/revalidate",
  async ({ importId, strictWarnings }, { rejectWithValue }) => {
    try {
      const validation = await importApi.validateImport(importId, strictWarnings);
      const preview = await importApi.getPreview(importId);
      return { validation, preview };
    } catch (err) {
      return rejectWithValue(toImportError(err, "Failed to validate staged import."));
    }
  }
);

export const executeImportThunk = createAsyncThunk<
  ImportExecuteResponse,
  { importId: string; payload: ImportExecuteRequest },
  { rejectValue: ImportErrorState }
>("importing/execute", async ({ importId, payload }, { rejectWithValue }) => {
  try {
    return await importApi.executeImport(importId, payload);
  } catch (err) {
    return rejectWithValue(toImportError(err, "Import execution failed."));
  }
});

export const retryImportGraphRefreshThunk = createAsyncThunk<
  ImportExecuteResponse,
  string,
  { rejectValue: ImportErrorState }
>("importing/retryGraphRefresh", async (importId, { rejectWithValue }) => {
  try {
    return await importApi.retryGraphRefresh(importId);
  } catch (err) {
    return rejectWithValue(toImportError(err, "Failed to refresh graph after commit."));
  }
});

export const fetchImportHistoryThunk = createAsyncThunk<
  ImportHistoryItem[],
  void,
  { rejectValue: ImportErrorState }
>("importing/fetchHistory", async (_, { rejectWithValue }) => {
  try {
    const res = await importApi.getHistory();
    return res.items;
  } catch (err) {
    return rejectWithValue(toImportError(err, "Failed to load import history."));
  }
});

export const fetchImportErrorsThunk = createAsyncThunk<
  ImportErrorsResponse,
  string,
  { rejectValue: ImportErrorState }
>("importing/fetchErrors", async (importId, { rejectWithValue }) => {
  try {
    return await importApi.getErrors(importId);
  } catch (err) {
    return rejectWithValue(toImportError(err, "Failed to load import errors."));
  }
});

const importSlice = createSlice({
  name: "importing",
  initialState,
  reducers: {
    setSelectedImportMode(state, action: PayloadAction<ImportMode>) {
      state.selectedMode = action.payload;
    },
    setReplaceScope(state, action: PayloadAction<string[]>) {
      state.replaceScope = action.payload;
    },
    setStrictWarnings(state, action: PayloadAction<boolean>) {
      state.strictWarnings = action.payload;
    },
    clearInspectedErrors(state) {
      state.inspectedErrors = null;
    },
    clearImportError(state) {
      state.error = null;
      state.errorDetails = null;
    },
    resetStagedImport(state) {
      state.phase = "idle";
      state.stagedImportId = null;
      state.pendingRefreshImportId = null;
      state.refreshingGraph = false;
      state.uploadResult = null;
      state.validationResult = null;
      state.preview = null;
      state.executeResult = null;
      state.selectedMode = "UPDATE";
      state.replaceScope = ["ALL"];
      state.error = null;
      state.errorDetails = null;
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(uploadAndPreviewImportThunk.pending, (state) => {
        state.phase = "uploading";
        state.pendingRefreshImportId = null;
        state.error = null;
        state.errorDetails = null;
        state.executeResult = null;
      })
      .addCase(uploadAndPreviewImportThunk.fulfilled, (state, action) => {
        const { upload, validation, preview } = action.payload;
        state.phase = "preview_ready";
        state.stagedImportId = upload.import_id;
        state.uploadResult = upload;
        state.validationResult = validation;
        state.preview = preview;
        state.error = null;
        state.errorDetails = null;
      })
      .addCase(uploadAndPreviewImportThunk.rejected, (state, action) => {
        state.phase = "failed";
        state.errorDetails = action.payload ?? null;
        state.error = action.payload?.message ?? "Upload failed.";
      })
      .addCase(revalidateImportThunk.pending, (state) => {
        state.phase = "validating";
        state.error = null;
        state.errorDetails = null;
      })
      .addCase(revalidateImportThunk.fulfilled, (state, action) => {
        state.phase = "preview_ready";
        state.validationResult = action.payload.validation;
        state.preview = action.payload.preview;
        state.error = null;
        state.errorDetails = null;
      })
      .addCase(revalidateImportThunk.rejected, (state, action) => {
        state.phase = "failed";
        state.errorDetails = action.payload ?? null;
        state.error = action.payload?.message ?? "Validation failed.";
      })
      .addCase(executeImportThunk.pending, (state) => {
        state.phase = "executing";
        state.error = null;
        state.errorDetails = null;
      })
      .addCase(executeImportThunk.fulfilled, (state, action) => {
        state.phase = "committed";
        state.pendingRefreshImportId = null;
        state.executeResult = action.payload;
        state.error = null;
        state.errorDetails = null;
      })
      .addCase(executeImportThunk.rejected, (state, action) => {
        const payload = action.payload;
        state.errorDetails = payload ?? null;
        if (payload?.code === "GRAPH_REFRESH_FAILED" && payload.committed) {
          state.phase = "committed_refresh_pending";
          state.pendingRefreshImportId =
            payload.importId ?? state.stagedImportId;
          state.error = null;
          return;
        }
        state.phase = "preview_ready";
        state.error = payload?.message ?? "Import execution failed.";
      })
      .addCase(retryImportGraphRefreshThunk.pending, (state) => {
        state.refreshingGraph = true;
      })
      .addCase(retryImportGraphRefreshThunk.fulfilled, (state, action) => {
        state.refreshingGraph = false;
        state.phase = "committed";
        state.pendingRefreshImportId = null;
        state.executeResult = action.payload;
        state.error = null;
        state.errorDetails = null;
      })
      .addCase(retryImportGraphRefreshThunk.rejected, (state, action) => {
        state.refreshingGraph = false;
        state.phase = "committed_refresh_pending";
        state.errorDetails = action.payload ?? null;
        state.error =
          action.payload?.message ??
          "Graph refresh retry failed; committed database records remain intact.";
      })
      .addCase(fetchImportHistoryThunk.pending, (state) => {
        state.historyLoading = true;
      })
      .addCase(fetchImportHistoryThunk.fulfilled, (state, action) => {
        state.historyLoading = false;
        state.history = action.payload;
      })
      .addCase(fetchImportHistoryThunk.rejected, (state, action) => {
        state.historyLoading = false;
        state.errorDetails = action.payload ?? null;
        state.error = action.payload?.message ?? "Failed to fetch import history.";
      })
      .addCase(fetchImportErrorsThunk.pending, (state) => {
        state.errorsLoading = true;
      })
      .addCase(fetchImportErrorsThunk.fulfilled, (state, action) => {
        state.errorsLoading = false;
        state.inspectedErrors = action.payload;
      })
      .addCase(fetchImportErrorsThunk.rejected, (state, action) => {
        state.errorsLoading = false;
        state.errorDetails = action.payload ?? null;
        state.error = action.payload?.message ?? "Failed to load import errors.";
      });
  },
});

export const {
  setSelectedImportMode,
  setReplaceScope,
  setStrictWarnings,
  clearInspectedErrors,
  clearImportError,
  resetStagedImport,
} = importSlice.actions;

export default importSlice.reducer;
