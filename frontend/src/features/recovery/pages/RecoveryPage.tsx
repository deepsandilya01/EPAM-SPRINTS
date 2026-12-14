"use client";

import Link from "next/link";
import { ArrowLeft, Play, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import { RecoveryComparisonCards } from "@/features/recovery/components/RecoveryComparisonCards";
import { RecoveryOptionsTable } from "@/features/recovery/components/RecoveryOptionsTable";
import {
  clearRecoveryError,
  generateRecoveryPlanThunk,
  setRecoveryWeightPreset,
  setSelectedRecoveryOption,
  type RecoveryWeightPreset,
} from "@/features/recovery/slices/recoverySlice";
import { selectLatestResponse } from "@/features/simulation/slices/simulationSelectors";
import { Badge } from "@/shared/components/Badge";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import type { RecoveryRecommendRequest } from "@/shared/types/recovery";
import type { SimulationResponse } from "@/shared/types/simulation";
import { SUPPORTED_SUPPLIERS } from "@/shared/utils/constants";
import { useAppDispatch, useAppSelector } from "@/store";

const WEIGHT_PRESETS: Record<
  RecoveryWeightPreset,
  { cost_weight: number; delay_weight: number; label: string }
> = {
  balanced: { cost_weight: 0.5, delay_weight: 0.5, label: "Balanced (50 / 50)" },
  cost_first: { cost_weight: 0.8, delay_weight: 0.2, label: "Cost Priority (80 / 20)" },
  speed_first: { cost_weight: 0.2, delay_weight: 0.8, label: "Speed Priority (20 / 80)" },
};

function buildRecoveryRequestFromContext(
  simulation: SimulationResponse | null,
  fallbackSupplierId: string,
  fallbackDelayHours: number,
  weightPreset: RecoveryWeightPreset
): RecoveryRecommendRequest {
  const weights = WEIGHT_PRESETS[weightPreset];

  if (!simulation) {
    return {
      disruption_id: `RECOVERY-${fallbackSupplierId}-${fallbackDelayHours}H`,
      supplier_id: fallbackSupplierId,
      delay_duration_hours: fallbackDelayHours,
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
  const graphNodes = useAppSelector((state) => state.dashboard.nodes);
  const {
    loading,
    status,
    result,
    options,
    rejectedCandidates,
    selectedOptionId,
    weightPreset,
    dataSource,
    error,
  } = useAppSelector((state) => state.recovery);

  const supplierOptions = useMemo(() => {
    const graphSuppliers = graphNodes
      .filter((n) => n.kind === "supplier" || n.tier === "supplier")
      .map((node) => ({
        id: node.id,
        label:
          node.name && node.name !== node.id
            ? `${node.id} — ${node.name}`
            : node.id,
      }))
      .sort((a, b) => a.id.localeCompare(b.id));
    return graphSuppliers.length > 0 ? graphSuppliers : [...SUPPORTED_SUPPLIERS];
  }, [graphNodes]);

  const [selectedSupplierId, setSelectedSupplierId] = useState("SUP-01");
  const [delayHours, setDelayHours] = useState(8);

  useEffect(() => {
    const firstSupplier = supplierOptions[0];
    if (
      firstSupplier &&
      !supplierOptions.some((s) => s.id === selectedSupplierId)
    ) {
      setSelectedSupplierId(firstSupplier.id);
    }
  }, [selectedSupplierId, supplierOptions]);

  const recoveryRequest = useMemo(
    () =>
      buildRecoveryRequestFromContext(
        latestSimulation,
        selectedSupplierId,
        delayHours,
        weightPreset
      ),
    [delayHours, latestSimulation, selectedSupplierId, weightPreset]
  );

  const handleGenerate = useCallback(
    (presetOverride?: RecoveryWeightPreset) => {
      const targetPreset = presetOverride ?? weightPreset;
      const req = buildRecoveryRequestFromContext(
        latestSimulation,
        selectedSupplierId,
        delayHours,
        targetPreset
      );
      dispatch(generateRecoveryPlanThunk({ request: req }));
    },
    [delayHours, dispatch, latestSimulation, selectedSupplierId, weightPreset]
  );

  const handleWeightChange = useCallback(
    (preset: RecoveryWeightPreset) => {
      dispatch(setRecoveryWeightPreset(preset));
      handleGenerate(preset);
    },
    [dispatch, handleGenerate]
  );

  const displaySupplier =
    result?.current_supplier_id ??
    recoveryRequest.current_supplier_id ??
    recoveryRequest.supplier_id ??
    selectedSupplierId;
  const displayPart = result?.part_id ?? recoveryRequest.part_id ?? "Auto-resolved";
  const displayStockout =
    result?.stockout_hour ?? recoveryRequest.stockout_hour ?? null;

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader
          title="OR-Tools Recovery Action Engine"
          subtitle="Evaluate alternate sourcing, express freight, and order prioritization against hard stockout and deadline constraints."
          action={
            <div className="flex flex-wrap items-center gap-2">
              {dataSource === "live" ? (
                <Badge tone="feasible">Live FastAPI</Badge>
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
              {latestSimulation ? "Live Simulation Context" : "Direct Backend Lookup"}
            </Badge>
            <Badge tone="neutral">Supplier: {displaySupplier}</Badge>
            <Badge tone="neutral">Part: {displayPart}</Badge>
            <Badge tone="critical">
              Stockout: {displayStockout !== null ? `${displayStockout}h` : "Pending"}
            </Badge>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {!latestSimulation ? (
              <>
                <div className="flex items-center gap-2">
                  <label
                    htmlFor="recovery-supplier-select"
                    className="text-[11px] font-medium text-ink-muted"
                  >
                    Supplier:
                  </label>
                  <select
                    id="recovery-supplier-select"
                    value={selectedSupplierId}
                    onChange={(e) => setSelectedSupplierId(e.target.value)}
                    className="rounded-sm border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-carbon-950"
                  >
                    {supplierOptions.map((opt) => (
                      <option key={opt.id} value={opt.id}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="flex items-center gap-2">
                  <label
                    htmlFor="recovery-delay-hours"
                    className="text-[11px] font-medium text-ink-muted"
                  >
                    Delay (h):
                  </label>
                  <input
                    id="recovery-delay-hours"
                    type="number"
                    min={0.5}
                    max={720}
                    step={0.5}
                    value={delayHours}
                    onChange={(e) => {
                      const val = Number(e.target.value);
                      if (Number.isFinite(val) && val > 0) {
                        setDelayHours(val);
                      }
                    }}
                    className="w-20 rounded-sm border border-hairline bg-surface px-2 py-1.5 font-mono text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-carbon-950"
                  />
                </div>
              </>
            ) : null}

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
          </div>
        </CardBody>
      </Card>

      {error ? (
        <div
          role="alert"
          className="flex items-center justify-between gap-3 rounded-sm border border-status-breached-border bg-status-breached-bg px-4 py-3 text-xs text-status-breached"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={() => dispatch(clearRecoveryError())}
            className="font-medium underline"
          >
            Dismiss
          </button>
        </div>
      ) : null}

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
    </div>
  );
}
