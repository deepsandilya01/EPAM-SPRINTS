import { createAsyncThunk, createSlice, type PayloadAction } from "@reduxjs/toolkit";

import { recoveryApi } from "@/features/recovery/services/recoveryApi";
import { ApiClientError } from "@/features/shared/services/axiosInstance";
import type {
  RankedRecoveryOption,
  RecoveryPlanResponse,
  RecoveryRecommendRequest,
  RecoveryStatus,
  RejectedCandidate,
} from "@/features/shared/types/recovery";

export type RecoveryWeightPreset = "balanced" | "cost_first" | "speed_first";

export interface RecoveryState {
  loading: boolean;
  status: RecoveryStatus | "IDLE";
  result: RecoveryPlanResponse | null;
  options: RankedRecoveryOption[];
  rejectedCandidates: RejectedCandidate[];
  selectedOptionId: string | null;
  weightPreset: RecoveryWeightPreset;
  lastRequest: RecoveryRecommendRequest | null;
  error: string | null;
}

const initialState: RecoveryState = {
  loading: false,
  status: "IDLE",
  result: null,
  options: [],
  rejectedCandidates: [],
  selectedOptionId: null,
  weightPreset: "balanced",
  lastRequest: null,
  error: null,
};

export const generateRecoveryPlanThunk = createAsyncThunk<
  RecoveryPlanResponse,
  RecoveryRecommendRequest,
  { rejectValue: string }
>("recovery/generatePlan", async (request, { rejectWithValue }) => {
  try {
    return await recoveryApi.generateRecoveryPlan(request);
  } catch (err) {
    if (err instanceof ApiClientError) {
      return rejectWithValue(err.message);
    }
    return rejectWithValue(
      err instanceof Error ? err.message : "Failed to generate recovery plan."
    );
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
        state.lastRequest = action.meta.arg;
      })
      .addCase(generateRecoveryPlanThunk.fulfilled, (state, action) => {
        const result = action.payload;
        state.loading = false;
        state.status = result.status;
        state.result = result;
        state.options = result.options;
        state.rejectedCandidates = result.rejected_candidates;
        state.selectedOptionId =
          result.recommended_option_id ?? result.options[0]?.option_id ?? null;
        state.error = null;
      })
      .addCase(generateRecoveryPlanThunk.rejected, (state, action) => {
        state.loading = false;
        state.status = "IDLE";
        state.result = null;
        state.options = [];
        state.rejectedCandidates = [];
        state.selectedOptionId = null;
        state.error = action.payload ?? "Recovery plan generation failed.";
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
