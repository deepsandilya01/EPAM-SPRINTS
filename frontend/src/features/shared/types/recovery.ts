export type RecoveryLever =
  | "ALTERNATE_SOURCING"
  | "EXPRESS_FREIGHT"
  | "ORDER_PRIORITIZATION";

export type RecoveryStatus =
  | "SUCCESS"
  | "NO_FEASIBLE_SOLUTION"
  | "INSUFFICIENT_DATA";

export type RecoveryPreviewMode =
  | "auto"
  | "mock_feasible"
  | "mock_no_feasible"
  | "mock_insufficient";

export interface RecoveryOrder {
  order_id: string;
  required_quantity: number;
  deadline_hours: number;
  priority: number;
}

export interface SupplierOption {
  supplier_id: string;
  available_quantity: number;
  capacity_units: number;
  lead_time_hours: number;
  unit_cost: number;
  express_available: boolean;
  express_lead_time_hours: number | null;
  express_unit_cost: number | null;
}

/** Matches backend/app/schemas/recovery.py :: RecoveryRecommendRequest */
export interface RecoveryRecommendRequest {
  disruption_id?: string | null;
  supplier_id?: string | null;
  delay_duration_hours?: number;
  part_id?: string | null;
  current_supplier_id?: string | null;
  current_hour?: number;
  stockout_hour?: number | null;
  affected_orders?: RecoveryOrder[];
  supplier_options?: SupplierOption[];
  cost_weight?: number;
  delay_weight?: number;
  top_k?: number;
}

/** Matches backend/app/schemas/recovery.py :: RankedRecoveryOptionSchema */
export interface RankedRecoveryOption {
  option_id: string;
  supplier_id: string;
  transport_mode: string;
  levers: RecoveryLever[];
  feasible: boolean;
  status: string;
  solver_status: string;
  expected_arrival_hour: number;
  units_requested: number;
  units_fulfilled: number;
  total_cost: number;
  fulfilled_order_ids: string[];
  at_risk_order_ids: string[];
  reason_codes: string[];
  rationale: string[];
  rank: number;
  score: number;
  delivery_delay_hours: number;
  fulfillment_rate: number;
  ranking_rationale: string | null;
  // Optional fields from Sonal's recovery/ranking.py contract
  cost_score?: number | null;
  delay_score?: number | null;
  final_score?: number | null;
  ranking_status?: string;
  recommended?: boolean;
}

export interface RejectedCandidate {
  supplier_id: string;
  transport_mode: string;
  reason_codes: string[];
  message: string;
}

/** Matches backend/app/schemas/recovery.py :: RecoveryPlanResponseSchema */
export interface RecoveryPlanResponse {
  plan_id: string;
  disruption_id: string;
  part_id: string;
  current_supplier_id: string | null;
  stockout_hour: number | null;
  status: RecoveryStatus;
  recommended_option_id: string | null;
  total_feasible_options: number;
  options: RankedRecoveryOption[];
  rejected_candidates: RejectedCandidate[];
  simulation_summary: Record<string, unknown> | null;
  execution_time_ms: number;
  created_at: string;
  message: string;
}

/** Matches backend/app/schemas/recovery.py :: RecoveryCompareResponseSchema */
export interface RecoveryCompareResponse {
  plan_id: string;
  disruption_id: string;
  part_id: string;
  status: RecoveryStatus;
  recommended_option_id: string | null;
  cost_range: Record<string, number>;
  arrival_range_hours: Record<string, number>;
  options: RankedRecoveryOption[];
  rejected_candidates: RejectedCandidate[];
}
