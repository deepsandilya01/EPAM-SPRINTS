import {
  ApiClientError,
  axiosInstance,
  extractErrorMessage,
} from "@/shared/services/api/axiosInstance";
import type {
  RecoveryCompareResponse,
  RecoveryPlanResponse,
  RecoveryRecommendRequest,
} from "@/shared/types/recovery";

export interface RecoveryFetchResponse {
  result: RecoveryPlanResponse;
  source: "live";
}

function normalizeRecoveryPlanResponse(data: unknown): RecoveryPlanResponse {
  if (!data || typeof data !== "object") {
    throw new ApiClientError(
      "Recovery response is empty or not a JSON object.",
      "INVALID_RESPONSE"
    );
  }

  const candidate = data as Partial<RecoveryPlanResponse>;
  if (!candidate.status || !Array.isArray(candidate.options)) {
    throw new ApiClientError(
      "Incomplete recovery payload: missing required status or options array.",
      "INVALID_RESPONSE"
    );
  }

  const sortedOptions = [...candidate.options].sort((a, b) => a.rank - b.rank);

  return {
    plan_id: candidate.plan_id ?? "REC-LIVE",
    disruption_id: candidate.disruption_id ?? "SIM-RUN",
    part_id: candidate.part_id ?? "UNKNOWN",
    current_supplier_id: candidate.current_supplier_id ?? null,
    stockout_hour:
      typeof candidate.stockout_hour === "number" ? candidate.stockout_hour : null,
    status: candidate.status,
    recommended_option_id:
      candidate.recommended_option_id ?? sortedOptions[0]?.option_id ?? null,
    total_feasible_options:
      candidate.total_feasible_options ?? sortedOptions.length,
    options: sortedOptions,
    rejected_candidates: Array.isArray(candidate.rejected_candidates)
      ? candidate.rejected_candidates
      : [],
    simulation_summary: candidate.simulation_summary ?? null,
    execution_time_ms: Number(candidate.execution_time_ms ?? 0),
    created_at: candidate.created_at ?? new Date().toISOString(),
    message: candidate.message ?? "Recovery evaluation completed.",
  };
}

export const recoveryApi = {
  async generateRecoveryPlan(
    request: RecoveryRecommendRequest
  ): Promise<RecoveryFetchResponse> {
    try {
      const response = await axiosInstance.post<RecoveryPlanResponse>(
        "/api/v1/recovery/recommend",
        request
      );
      return {
        result: normalizeRecoveryPlanResponse(response.data),
        source: "live",
      };
    } catch (err) {
      throw extractErrorMessage(err);
    }
  },

  async getRecoveryPlan(planId: string): Promise<RecoveryFetchResponse> {
    try {
      const response = await axiosInstance.get<RecoveryPlanResponse>(
        `/api/v1/recovery/${encodeURIComponent(planId.trim())}`
      );
      return {
        result: normalizeRecoveryPlanResponse(response.data),
        source: "live",
      };
    } catch (err) {
      throw extractErrorMessage(err);
    }
  },

  async compareRecoveryPlan(planId: string): Promise<RecoveryCompareResponse> {
    try {
      const response = await axiosInstance.get<RecoveryCompareResponse>(
        `/api/v1/recovery/${encodeURIComponent(planId.trim())}/compare`
      );
      return response.data;
    } catch (err) {
      throw extractErrorMessage(err);
    }
  },
};
