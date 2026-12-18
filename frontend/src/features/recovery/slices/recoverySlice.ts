import { createAsyncThunk, createSlice, type PayloadAction } from "@reduxjs/toolkit";

import { recoveryApi } from "@/features/recovery/services/recoveryApi";
import { ApiClientError } from "@/shared/services/api/axiosInstance";
import type {
  RankedRecoveryOption,
  RecoveryCompareResponse,
  RecoveryPlanResponse,
  RecoveryRecommendRequest,
  RecoveryStatus,
  RejectedCandidate,
} from "@/shared/types/recovery";

export type RecoveryWeightPreset = "balanced" | "cost_first" | "speed_first";

export interface RecoveryErrorState {
  code: string;
  message: string;
  statusCode: number | null;
  requestId?: string | null;
}

export interface RecoveryState {
  loading: boolean;
  lookupLoading: boolean;
  comparisonLoading: boolean;
  status: RecoveryStatus | "IDLE";
  result: RecoveryPlanResponse | null;
  comparison: RecoveryCompareResponse | null;
  options: RankedRecoveryOption[];
  rejectedCandidates: RejectedCandidate[];
  selectedOptionId: string | null;
  weightPreset: RecoveryWeightPreset;
  dataSource: "live" | null;
  lastRequest: RecoveryRecommendRequest | null;
  error: RecoveryErrorState | null;
}

const initialState: RecoveryState = {
  loading: false,
  lookupLoading: false,
  comparisonLoading: false,
  status: "IDLE",
  result: null,
  comparison: null,
  options: [],
  rejectedCandidates: [],
  selectedOptionId: null,
  weightPreset: "balanced",
  dataSource: null,
  lastRequest: null,
  error: null,
};

function toRecoveryError(err: unknown, fallback: string): RecoveryErrorState {
  if (err instanceof ApiClientError) {
    return {
      code: err.code,
      message: err.message,
      statusCode: err.statusCode,
      requestId: err.requestId,
    };
  }
  return {
    code: "UNKNOWN_ERROR",
    message: err instanceof Error ? err.message : fallback,
    statusCode: null,
    requestId: null,
  };
}

export const generateRecoveryPlanThunk = createAsyncThunk<
  { result: RecoveryPlanResponse; source: "live" },
  { request: RecoveryRecommendRequest },
  { rejectValue: RecoveryErrorState }
>("recovery/generatePlan", async ({ request }, { rejectWithValue }) => {
  try {
    return await recoveryApi.generateRecoveryPlan(request);
  } catch (err) {
    return rejectWithValue(toRecoveryError(err, "Failed to generate recovery plan."));
  }
});

export const fetchRecoveryPlanThunk = createAsyncThunk<
  { result: RecoveryPlanResponse; source: "live" },
  string,
  { rejectValue: RecoveryErrorState }
>("recovery/fetchPlan", async (planId, { rejectWithValue }) => {
  try {
    return await recoveryApi.getRecoveryPlan(planId);
  } catch (err) {
    return rejectWithValue(toRecoveryError(err, "Failed to retrieve recovery plan."));
  }
});

export const compareRecoveryPlanThunk = createAsyncThunk<
  RecoveryCompareResponse,
  string,
  { rejectValue: RecoveryErrorState }
>("recovery/comparePlan", async (planId, { rejectWithValue }) => {
  try {
    return await recoveryApi.compareRecoveryPlan(planId);
  } catch (err) {
    return rejectWithValue(toRecoveryError(err, "Failed to compare recovery options."));
  }
});

const recoverySlice = createSlice({
  name: "recovery",
  initialState,
  reducers: {
    setSelectedRecoveryOption(state, action: PayloadAction<string | null>) {
      state.selectedOptionId = action.payload;
    },
    setRecoveryWeightPreset(state, action: PayloadAction<RecoveryWeightPreset>) {
      state.weightPreset = action.payload;
    },
    clearRecoveryError(state) {
      state.error = null;
    },
    resetRecoveryState() {
      return initialState;
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(generateRecoveryPlanThunk.pending, (state, action) => {
        state.loading = true;
        state.error = null;
        state.comparison = null;
        state.lastRequest = action.meta.arg.request;
      })
      .addCase(generateRecoveryPlanThunk.fulfilled, (state, action) => {
        const { result, source } = action.payload;
        state.loading = false;
        state.status = result.status;
        state.result = result;
        state.options = result.options;
        state.rejectedCandidates = result.rejected_candidates;
        state.selectedOptionId =
          result.recommended_option_id ?? result.options[0]?.option_id ?? null;
        state.dataSource = source;
        state.error = null;
      })
      .addCase(generateRecoveryPlanThunk.rejected, (state, action) => {
        state.loading = false;
        state.error = action.payload ?? {
          code: "UNKNOWN_ERROR",
          message: "Recovery plan generation failed.",
          statusCode: null,
        };
      })
      .addCase(fetchRecoveryPlanThunk.pending, (state) => {
        state.lookupLoading = true;
        state.error = null;
      })
      .addCase(fetchRecoveryPlanThunk.fulfilled, (state, action) => {
        const { result, source } = action.payload;
        state.lookupLoading = false;
        state.status = result.status;
        state.result = result;
        state.comparison = null;
        state.options = result.options;
        state.rejectedCandidates = result.rejected_candidates;
        state.selectedOptionId =
          result.recommended_option_id ?? result.options[0]?.option_id ?? null;
        state.dataSource = source;
        state.error = null;
      })
      .addCase(fetchRecoveryPlanThunk.rejected, (state, action) => {
        state.lookupLoading = false;
        state.error = action.payload ?? {
          code: "UNKNOWN_ERROR",
          message: "Failed to load persisted recovery plan.",
          statusCode: null,
        };
      })
      .addCase(compareRecoveryPlanThunk.pending, (state) => {
        state.comparisonLoading = true;
        state.error = null;
      })
      .addCase(compareRecoveryPlanThunk.fulfilled, (state, action) => {
        state.comparisonLoading = false;
        state.comparison = action.payload;
      })
      .addCase(compareRecoveryPlanThunk.rejected, (state, action) => {
        state.comparisonLoading = false;
        state.error = action.payload ?? {
          code: "UNKNOWN_ERROR",
          message: "Failed to load recovery comparison.",
          statusCode: null,
        };
      });
  },
});

export const {
  setSelectedRecoveryOption,
  setRecoveryWeightPreset,
  clearRecoveryError,
  resetRecoveryState,
} = recoverySlice.actions;

export default recoverySlice.reducer;
