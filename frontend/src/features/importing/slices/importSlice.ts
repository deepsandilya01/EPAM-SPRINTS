import { createAsyncThunk, createSlice, type PayloadAction } from "@reduxjs/toolkit";

import { importApi } from "@/features/importing/services/importApi";
import { ApiClientError } from "@/features/shared/services/axiosInstance";
import type {
  ImportErrorsResponse,
  ImportExecuteRequest,
  ImportExecuteResponse,
  ImportHistoryItem,
  ImportMode,
  ImportPreviewResponse,
  ImportUploadResponse,
  ImportValidateResponse,
} from "@/features/shared/types/importing";

export type ImportWorkflowPhase =
  | "idle"
  | "uploading"
  | "validating"
  | "preview_ready"
  | "executing"
  | "committed"
  | "failed";

export interface ImportState {
  phase: ImportWorkflowPhase;
  stagedImportId: string | null;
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
}

const initialState: ImportState = {
  phase: "idle",
  stagedImportId: null,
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
};

function toErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof ApiClientError) {
    return err.message;
  }
  return err instanceof Error ? err.message : fallback;
}

export const uploadAndPreviewImportThunk = createAsyncThunk<
  {
    upload: ImportUploadResponse;
    validation: ImportValidateResponse;
    preview: ImportPreviewResponse;
  },
  { file: File; entityType?: string; strictWarnings?: boolean },
  { rejectValue: string }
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
      return rejectWithValue(toErrorMessage(err, "Failed to upload and preview file."));
    }
  }
);

export const revalidateImportThunk = createAsyncThunk<
  { validation: ImportValidateResponse; preview: ImportPreviewResponse },
  { importId: string; strictWarnings: boolean },
  { rejectValue: string }
>(
  "importing/revalidate",
  async ({ importId, strictWarnings }, { rejectWithValue }) => {
    try {
      const validation = await importApi.validateImport(importId, strictWarnings);
      const preview = await importApi.getPreview(importId);
      return { validation, preview };
    } catch (err) {
      return rejectWithValue(toErrorMessage(err, "Failed to validate staged import."));
    }
  }
);

export const executeImportThunk = createAsyncThunk<
  ImportExecuteResponse,
  { importId: string; payload: ImportExecuteRequest },
  { rejectValue: string }
>("importing/execute", async ({ importId, payload }, { rejectWithValue }) => {
  try {
    return await importApi.executeImport(importId, payload);
  } catch (err) {
    return rejectWithValue(toErrorMessage(err, "Import execution failed."));
  }
});

export const fetchImportHistoryThunk = createAsyncThunk<
  ImportHistoryItem[],
  void,
  { rejectValue: string }
>("importing/fetchHistory", async (_, { rejectWithValue }) => {
  try {
    const res = await importApi.getHistory();
    return res.items;
  } catch (err) {
    return rejectWithValue(toErrorMessage(err, "Failed to load import history."));
  }
});

export const fetchImportErrorsThunk = createAsyncThunk<
  ImportErrorsResponse,
  string,
  { rejectValue: string }
>("importing/fetchErrors", async (importId, { rejectWithValue }) => {
  try {
    return await importApi.getErrors(importId);
  } catch (err) {
    return rejectWithValue(toErrorMessage(err, "Failed to load import errors."));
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
    },
    resetStagedImport(state) {
      state.phase = "idle";
      state.stagedImportId = null;
      state.uploadResult = null;
      state.validationResult = null;
      state.preview = null;
      state.executeResult = null;
      state.selectedMode = "UPDATE";
      state.replaceScope = ["ALL"];
      state.error = null;
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(uploadAndPreviewImportThunk.pending, (state) => {
        state.phase = "uploading";
        state.error = null;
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
      })
      .addCase(uploadAndPreviewImportThunk.rejected, (state, action) => {
        state.phase = "failed";
        state.error = action.payload ?? "Upload failed.";
      })
      .addCase(revalidateImportThunk.pending, (state) => {
        state.phase = "validating";
        state.error = null;
      })
      .addCase(revalidateImportThunk.fulfilled, (state, action) => {
        state.phase = "preview_ready";
        state.validationResult = action.payload.validation;
        state.preview = action.payload.preview;
        state.error = null;
      })
      .addCase(revalidateImportThunk.rejected, (state, action) => {
        state.phase = "failed";
        state.error = action.payload ?? "Validation failed.";
      })
      .addCase(executeImportThunk.pending, (state) => {
        state.phase = "executing";
        state.error = null;
      })
      .addCase(executeImportThunk.fulfilled, (state, action) => {
        state.phase = "committed";
        state.executeResult = action.payload;
        state.error = null;
      })
      .addCase(executeImportThunk.rejected, (state, action) => {
        state.phase = "preview_ready";
        state.error = action.payload ?? "Import execution failed.";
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
        state.error = action.payload ?? "Failed to fetch import history.";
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
        state.error = action.payload ?? "Failed to load import errors.";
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
