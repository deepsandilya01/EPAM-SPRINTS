import axios from "axios";

import {
  ApiClientError,
  axiosInstance,
  extractErrorMessage,
} from "@/features/shared/services/axiosInstance";
import type {
  RankedRecoveryOption,
  RecoveryCompareResponse,
  RecoveryPlanResponse,
  RecoveryPreviewMode,
  RecoveryRecommendRequest,
} from "@/features/shared/types/recovery";

export interface RecoveryFetchResponse {
  result: RecoveryPlanResponse;
  source: "live" | "mock";
}

function buildMockFeasibleResult(
  request: RecoveryRecommendRequest
): RecoveryPlanResponse {
  const disruptionId = request.disruption_id ?? "BENCHMARK-SUP01-8H";
  const partId = request.part_id ?? "PART-05";
  const currentSupplier =
    request.current_supplier_id ?? request.supplier_id ?? "SUP-01";
  const stockoutHour = request.stockout_hour ?? 8.0;

  const options: RankedRecoveryOption[] = [
    {
      option_id: "SUP-02-EXPRESS",
      supplier_id: "SUP-02",
      transport_mode: "EXPRESS",
      levers: ["ALTERNATE_SOURCING", "ORDER_PRIORITIZATION", "EXPRESS_FREIGHT"],
      feasible: true,
      status: "FEASIBLE",
      solver_status: "OPTIMAL",
      expected_arrival_hour: 4.5,
      units_requested: 40,
      units_fulfilled: 40,
      total_cost: 3450,
      fulfilled_order_ids: ["ORD-01", "ORD-02"],
      at_risk_order_ids: [],
      reason_codes: [],
      rationale: [
        "SUP-02 is the alternate qualified Tier-1 supplier.",
        "EXPRESS transport lead time is 4.5 hours.",
        "40 of 40 requested units can be allocated.",
      ],
      rank: 1,
      score: 0.25,
      delivery_delay_hours: 4.5,
      fulfillment_rate: 1.0,
      ranking_rationale:
        "Rank #1: SUP-02 (EXPRESS) fulfills 40/40 units in 4.5h at cost 3450.00.",
    },
    {
      option_id: "SUP-02-STANDARD",
      supplier_id: "SUP-02",
      transport_mode: "STANDARD",
      levers: ["ALTERNATE_SOURCING", "ORDER_PRIORITIZATION"],
      feasible: true,
      status: "FEASIBLE",
      solver_status: "OPTIMAL",
      expected_arrival_hour: 7.0,
      units_requested: 40,
      units_fulfilled: 40,
      total_cost: 2180,
      fulfilled_order_ids: ["ORD-01", "ORD-02"],
      at_risk_order_ids: [],
      reason_codes: [],
      rationale: [
        "SUP-02 standard ground dispatch arrives at 7.0h (1.0h before stockout).",
        "Lowest total cost among full-coverage options.",
      ],
      rank: 2,
      score: 0.5,
      delivery_delay_hours: 7.0,
      fulfillment_rate: 1.0,
      ranking_rationale:
        "Rank #2: SUP-02 (STANDARD) fulfills 40/40 units in 7.0h at cost 2180.00.",
    },
    {
      option_id: "SUP-03-EXPRESS",
      supplier_id: "SUP-03",
      transport_mode: "EXPRESS",
      levers: ["ALTERNATE_SOURCING", "ORDER_PRIORITIZATION", "EXPRESS_FREIGHT"],
      feasible: true,
      status: "FEASIBLE_PARTIAL",
      solver_status: "FEASIBLE",
      expected_arrival_hour: 6.0,
      units_requested: 40,
      units_fulfilled: 26,
      total_cost: 1920,
      fulfilled_order_ids: ["ORD-01"],
      at_risk_order_ids: ["ORD-02"],
      reason_codes: ["CAPACITY_LIMITED"],
      rationale: [
        "SUP-03 covers top-priority ORD-01 within 10.0h deadline.",
        "Remaining order ORD-02 remains at risk due to supplier capacity.",
      ],
      rank: 3,
      score: 1.12,
      delivery_delay_hours: 6.0,
      fulfillment_rate: 0.65,
      ranking_rationale:
        "Rank #3: SUP-03 (EXPRESS) fulfills 26/40 units in 6.0h at cost 1920.00.",
    },
  ];

  return {
    plan_id: "REC-PREVIEW-01",
    disruption_id: disruptionId,
    part_id: partId,
    current_supplier_id: currentSupplier,
    stockout_hour: stockoutHour,
    status: "SUCCESS",
    recommended_option_id: "SUP-02-EXPRESS",
    total_feasible_options: options.length,
    options,
    rejected_candidates: [
      {
        supplier_id: "SUP-03",
        transport_mode: "STANDARD",
        reason_codes: ["ARRIVAL_AFTER_STOCKOUT", "DEADLINE_CONSTRAINT"],
        message: "Standard lead time (14.0h) arrives after 8.0h stockout.",
      },
    ],
    simulation_summary: null,
    execution_time_ms: 4.2,
    created_at: new Date().toISOString(),
    message: "Generated 3 feasible recovery option(s) via offline preview.",
  };
}

function buildMockNoFeasibleResult(
  request: RecoveryRecommendRequest
): RecoveryPlanResponse {
  return {
    plan_id: "REC-PREVIEW-NF",
    disruption_id: request.disruption_id ?? "BENCHMARK-SUP01-8H",
    part_id: request.part_id ?? "PART-05",
    current_supplier_id:
      request.current_supplier_id ?? request.supplier_id ?? "SUP-01",
    stockout_hour: request.stockout_hour ?? 8.0,
    status: "NO_FEASIBLE_SOLUTION",
    recommended_option_id: null,
    total_feasible_options: 0,
    options: [],
    rejected_candidates: [
      {
        supplier_id: "SUP-02",
        transport_mode: "STANDARD",
        reason_codes: ["ARRIVAL_AFTER_STOCKOUT"],
        message: "Expected arrival exceeds critical stockout hour (8.0h).",
      },
      {
        supplier_id: "SUP-02",
        transport_mode: "EXPRESS",
        reason_codes: ["NO_SUPPLIER_CAPACITY"],
        message: "Alternate supplier reported 0 available capacity units.",
      },
      {
        supplier_id: "SUP-03",
        transport_mode: "STANDARD",
        reason_codes: ["DEADLINE_CONSTRAINT"],
        message: "Arrival time exceeds all affected customer order deadlines.",
      },
    ],
    simulation_summary: null,
    execution_time_ms: 2.1,
    created_at: new Date().toISOString(),
    message:
      "No feasible recovery option was found. Review supplier, capacity, stock and deadline data.",
  };
}

function buildMockInsufficientDataResult(
  request: RecoveryRecommendRequest
): RecoveryPlanResponse {
  return {
    plan_id: "REC-PREVIEW-ID",
    disruption_id: request.disruption_id ?? "BENCHMARK-SUP01-8H",
    part_id: request.part_id ?? "PART-05",
    current_supplier_id:
      request.current_supplier_id ?? request.supplier_id ?? "SUP-01",
    stockout_hour: request.stockout_hour ?? 8.0,
    status: "INSUFFICIENT_DATA",
    recommended_option_id: null,
    total_feasible_options: 0,
    options: [],
    rejected_candidates: [],
    simulation_summary: null,
    execution_time_ms: 0.8,
    created_at: new Date().toISOString(),
    message:
      "Affected orders and supplier options are required. No recommendation was generated.",
  };
}

function buildMockResult(
  request: RecoveryRecommendRequest,
  mode: Exclude<RecoveryPreviewMode, "auto">
): RecoveryPlanResponse {
  if (mode === "mock_no_feasible") {
    return buildMockNoFeasibleResult(request);
  }
  if (mode === "mock_insufficient") {
    return buildMockInsufficientDataResult(request);
  }
  return buildMockFeasibleResult(request);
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
    request: RecoveryRecommendRequest,
    mode: RecoveryPreviewMode = "auto"
  ): Promise<RecoveryFetchResponse> {
    if (mode !== "auto") {
      return {
        result: buildMockResult(request, mode),
        source: "mock",
      };
    }

    try {
      const response = await axiosInstance.post<RecoveryPlanResponse>(
        "/api/recovery/recommend",
        request
      );
      return {
        result: normalizeRecoveryPlanResponse(response.data),
        source: "live",
      };
    } catch (err) {
      // Only fall back to preview mock if backend is unreachable (offline dev) or 404.
      if (axios.isAxiosError(err)) {
        const status = err.response?.status;
        if (status === 404 || !err.response) {
          return {
            result: buildMockFeasibleResult(request),
            source: "mock",
          };
        }
      }
      throw extractErrorMessage(err);
    }
  },

  async compareRecoveryPlan(planId: string): Promise<RecoveryCompareResponse> {
    try {
      const response = await axiosInstance.get<RecoveryCompareResponse>(
        `/api/recovery/${encodeURIComponent(planId)}/compare`
      );
      return response.data;
    } catch (err) {
      throw extractErrorMessage(err);
    }
  },
};
