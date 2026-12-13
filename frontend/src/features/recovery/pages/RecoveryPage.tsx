"use client";

import Link from "next/link";
import { ArrowLeft, Play, RefreshCw } from "lucide-react";
import { useCallback, useMemo } from "react";

import { RecoveryComparisonCards } from "@/features/recovery/components/RecoveryComparisonCards";
import { RecoveryOptionsTable } from "@/features/recovery/components/RecoveryOptionsTable";
import {
  clearRecoveryError,
  generateRecoveryPlanThunk,
  setRecoveryPreviewMode,
  setRecoveryWeightPreset,
  setSelectedRecoveryOption,
  type RecoveryWeightPreset,
} from "@/features/recovery/slices/recoverySlice";
import { Badge } from "@/features/shared/components/Badge";
import { Card, CardBody, CardHeader } from "@/features/shared/components/Card";
import type {
  RecoveryPreviewMode,
  RecoveryRecommendRequest,
} from "@/features/shared/types/recovery";
import type { SimulationResponse } from "@/features/shared/types/simulation";
import { selectLatestResponse } from "@/features/simulation/slices/simulationSelectors";
import { useAppDispatch, useAppSelector } from "@/store";

const WEIGHT_PRESETS: Record<
  RecoveryWeightPreset,
  { cost_weight: number; delay_weight: number; label: string }
> = {
  balanced: { cost_weight: 0.5, delay_weight: 0.5, label: "Balanced (50 / 50)" },
  cost_first: { cost_weight: 0.8, delay_weight: 0.2, label: "Cost Priority (80 / 20)" },
  speed_first: { cost_weight: 0.2, delay_weight: 0.8, label: "Speed Priority (20 / 80)" },
};

function buildRecoveryRequestFromSimulation(
  simulation: SimulationResponse | null,
  weightPreset: RecoveryWeightPreset
): RecoveryRecommendRequest {
  const weights = WEIGHT_PRESETS[weightPreset];

  if (!simulation) {
    // Pass supplier_id + delay_duration_hours so Ansh's RecoveryService resolves
    // live stockout context, breached orders, and alternate suppliers automatically.
    return {
      disruption_id: "BENCHMARK-SUP01-8H",
      supplier_id: "SUP-01",
      delay_duration_hours: 8.0,
      current_hour: 0.0,
      cost_weight: weights.cost_weight,
      delay_weight: weights.delay_weight,
      top_k: 10,
    };
  }

  return {
    disruption_id: simulation.event.event_id,
    supplier_id: simulation.event.supplier_id,
    delay_duration_hours: simulation.event.delay_duration_hours,
    part_id: simulation.critical_part?.part_id ?? simulation.stockout.part_id,
    current_supplier_id: simulation.event.supplier_id,
    current_hour: simulation.intervention.current_hour,
    stockout_hour: simulation.stockout.stockout_hour,
    cost_weight: weights.cost_weight,
    delay_weight: weights.delay_weight,
    top_k: 10,
  };
}

export function RecoveryPage() {
  const dispatch = useAppDispatch();
  const latestSimulation = useAppSelector(selectLatestResponse);
  const {
    loading,
    status,
    result,
    options,
    rejectedCandidates,
    selectedOptionId,
    previewMode,
    weightPreset,
    dataSource,
    error,
  } = useAppSelector((state) => state.recovery);

  const recoveryRequest = useMemo(
    () => buildRecoveryRequestFromSimulation(latestSimulation, weightPreset),
    [latestSimulation, weightPreset]
  );

  const handleGenerate = useCallback(
    (modeOverride?: RecoveryPreviewMode, presetOverride?: RecoveryWeightPreset) => {
      const targetMode = modeOverride ?? previewMode;
      const targetPreset = presetOverride ?? weightPreset;
      const baseReq = buildRecoveryRequestFromSimulation(latestSimulation, targetPreset);

      // For insufficient-data check, omit supplier_id so backend/mock returns INSUFFICIENT_DATA cleanly
      const req: RecoveryRecommendRequest =
        targetMode === "mock_insufficient"
          ? {
              disruption_id: baseReq.disruption_id,
              affected_orders: [],
              supplier_options: [],
            }
          : baseReq;

      dispatch(generateRecoveryPlanThunk({ request: req, mode: targetMode }));
    },
    [dispatch, latestSimulation, previewMode, weightPreset]
  );

  const handleModeChange = useCallback(
    (mode: RecoveryPreviewMode) => {
      dispatch(setRecoveryPreviewMode(mode));
      handleGenerate(mode, weightPreset);
    },
    [dispatch, handleGenerate, weightPreset]
  );

  const handleWeightChange = useCallback(
    (preset: RecoveryWeightPreset) => {
      dispatch(setRecoveryWeightPreset(preset));
      handleGenerate(previewMode, preset);
    },
    [dispatch, handleGenerate, previewMode]
  );

  const displaySupplier =
    result?.current_supplier_id ??
    recoveryRequest.current_supplier_id ??
    recoveryRequest.supplier_id ??
    "SUP-01";
  const displayPart = result?.part_id ?? recoveryRequest.part_id ?? "PART-05";
  const displayStockout =
    result?.stockout_hour ?? recoveryRequest.stockout_hour ?? 8.0;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader
          title="OR-Tools Recovery Action Engine"
          subtitle="Evaluate alternate sourcing, express freight, and order prioritization against hard stockout and deadline constraints."
          action={
            <div className="flex flex-wrap items-center gap-2">
              {dataSource ? (
                <Badge tone={dataSource === "live" ? "feasible" : "neutral"}>
                  {dataSource === "live" ? "Live FastAPI" : "Mock Contract Preview"}
                </Badge>
              ) : null}
              {result ? (
                <Badge tone="neutral">
                  {result.plan_id} · {result.execution_time_ms.toFixed(2)} ms
                </Badge>
              ) : null}
              <Link
                href="/simulation"
                className="inline-flex items-center gap-1.5 rounded-sm border border-hairline bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:bg-canvas"
              >
                <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
                Back to Simulation
              </Link>
              <button
                type="button"
                onClick={() => handleGenerate()}
                disabled={loading}
                className="inline-flex items-center gap-1.5 rounded-sm bg-carbon-950 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-carbon-800 disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-carbon-950"
              >
                {loading ? (
                  <RefreshCw className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : (
                  <Play className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                {loading ? "Optimizing..." : "Generate Recovery Plan"}
              </button>
            </div>
          }
        />
        <CardBody className="flex flex-col justify-between gap-4 lg:flex-row lg:items-center">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="font-mono text-ink-muted">Context:</span>
            <Badge tone="dark">
              {latestSimulation ? "Live Simulation Context" : "Canonical 8h Benchmark"}
            </Badge>
            <Badge tone="neutral">Supplier: {displaySupplier}</Badge>
            <Badge tone="neutral">Part: {displayPart}</Badge>
            <Badge tone="critical">
              Stockout: {displayStockout !== null ? `${displayStockout}h` : "None"}
            </Badge>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <div className="flex items-center gap-2">
              <label
                htmlFor="recovery-weight-preset"
                className="text-[11px] font-medium text-ink-muted"
              >
                Ranking Priority:
              </label>
              <select
                id="recovery-weight-preset"
                value={weightPreset}
                onChange={(e) =>
                  handleWeightChange(e.target.value as RecoveryWeightPreset)
                }
                className="rounded-sm border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-carbon-950"
              >
                {Object.entries(WEIGHT_PRESETS).map(([key, cfg]) => (
                  <option key={key} value={key}>
                    {cfg.label}
                  </option>
                ))}
              </select>
            </div>

            <div className="flex items-center gap-2">
              <label
                htmlFor="recovery-preview-mode"
                className="text-[11px] font-medium text-ink-muted"
              >
                Source:
              </label>
              <select
                id="recovery-preview-mode"
                value={previewMode}
                onChange={(e) =>
                  handleModeChange(e.target.value as RecoveryPreviewMode)
                }
                className="rounded-sm border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-carbon-950"
              >
                <option value="auto">Auto (Live FastAPI / Fallback)</option>
                <option value="mock_feasible">Preview: Feasible (3 Options)</option>
                <option value="mock_no_feasible">Preview: No Feasible Solution</option>
                <option value="mock_insufficient">Preview: Insufficient Data</option>
              </select>
            </div>
          </div>
        </CardBody>
      </Card>

      {error ? (
        <div className="flex items-center justify-between gap-3 rounded-sm border border-status-breached-border bg-status-breached-bg px-4 py-3 text-xs text-status-breached">
          <span>{error}</span>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => handleGenerate()}
              className="font-medium underline"
            >
              Retry
            </button>
            <button
              type="button"
              onClick={() => dispatch(clearRecoveryError())}
              className="font-medium underline"
            >
              Dismiss
            </button>
          </div>
        </div>
      ) : (
        <>
          <RecoveryComparisonCards
            status={status}
            result={result}
            options={options}
            selectedOptionId={selectedOptionId}
            stockoutHour={displayStockout}
            onRunDefault={() => handleGenerate()}
          />

          <RecoveryOptionsTable
            options={options}
            rejectedCandidates={rejectedCandidates}
            selectedOptionId={selectedOptionId}
            onSelectOption={(id) => dispatch(setSelectedRecoveryOption(id))}
          />
        </>
      )}
    </div>
  );
}
