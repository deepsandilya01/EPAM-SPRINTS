"use client";

import Link from "next/link";
import { AlertCircle, ArrowLeft, GitCompare, Play, RefreshCw, Search } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";

import {
  fetchBackendHealthThunk,
  fetchSupplyChainGraphThunk,
} from "@/features/dashboard/slices/dashboardSlice";
import { RecoveryComparisonCards } from "@/features/recovery/components/RecoveryComparisonCards";
import { RecoveryOptionsTable } from "@/features/recovery/components/RecoveryOptionsTable";
import {
  clearRecoveryError,
  compareRecoveryPlanThunk,
  fetchRecoveryPlanThunk,
  generateRecoveryPlanThunk,
  setRecoveryWeightPreset,
  setSelectedRecoveryOption,
  type RecoveryWeightPreset,
} from "@/features/recovery/slices/recoverySlice";
import { selectLatestResponse } from "@/features/simulation/slices/simulationSelectors";
import { Badge } from "@/shared/components/Badge";
import { Button } from "@/shared/components/Button";
import { Card, CardBody } from "@/shared/components/Card";
import { FormField, Input, Select } from "@/shared/components/FormControls";
import { ErrorAlert, LoadingState } from "@/shared/components/LoadingState";
import { PageHeader } from "@/shared/components/PageHeader";
import type { RecoveryRecommendRequest } from "@/shared/types/recovery";
import type { SimulationResponse } from "@/shared/types/simulation";
import { deriveSupplierOptions } from "@/shared/utils/suppliers";
import { useAppDispatch, useAppSelector } from "@/store";

const WEIGHT_PRESETS: Record<
  RecoveryWeightPreset,
  { cost_weight: number; delay_weight: number; label: string; pctCost: number }
> = {
  cost_first: { cost_weight: 0.8, delay_weight: 0.2, label: "Cost", pctCost: 80 },
  balanced: { cost_weight: 0.5, delay_weight: 0.5, label: "Balanced", pctCost: 50 },
  speed_first: { cost_weight: 0.2, delay_weight: 0.8, label: "Speed", pctCost: 20 },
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
  const graphLoading = useAppSelector((state) => state.dashboard.graphLoading);
  const graphError = useAppSelector((state) => state.dashboard.graphError);
  const {
    loading,
    lookupLoading,
    comparisonLoading,
    status,
    result,
    comparison,
    options,
    rejectedCandidates,
    selectedOptionId,
    weightPreset,
    error,
  } = useAppSelector((state) => state.recovery);

  const supplierOptions = useMemo(() => deriveSupplierOptions(graphNodes), [graphNodes]);

  const [selectedSupplierId, setSelectedSupplierId] = useState("");
  const [delayHours, setDelayHours] = useState(8);
  const [lookupPlanId, setLookupPlanId] = useState("");

  useEffect(() => {
    const firstSupplier = supplierOptions[0];
    if (!firstSupplier) {
      if (selectedSupplierId !== "") {
        setSelectedSupplierId("");
      }
      return;
    }
    if (!supplierOptions.some((s) => s.id === selectedSupplierId)) {
      setSelectedSupplierId(firstSupplier.id);
    }
  }, [selectedSupplierId, supplierOptions]);

  useEffect(() => {
    if (result?.plan_id) {
      setLookupPlanId(result.plan_id);
    }
  }, [result?.plan_id]);

  const hasValidContext =
    Boolean(latestSimulation) ||
    (supplierOptions.length > 0 &&
      supplierOptions.some((s) => s.id === selectedSupplierId));

  const recoveryRequest = useMemo(
    () =>
      buildRecoveryRequestFromContext(
        latestSimulation,
        selectedSupplierId,
        effectiveDelayHours,
        weightPreset
      ),
    [effectiveDelayHours, latestSimulation, selectedSupplierId, weightPreset]
  );

  const handleGenerate = useCallback(
    (presetOverride?: RecoveryWeightPreset) => {
      if (loading || lookupLoading || !hasValidContext) return;
      const targetPreset = presetOverride ?? weightPreset;
      const req = buildRecoveryRequestFromContext(
        latestSimulation,
        selectedSupplierId,
        effectiveDelayHours,
        targetPreset
      );
      void dispatch(generateRecoveryPlanThunk({ request: req })).then((res) => {
        if (
          generateRecoveryPlanThunk.fulfilled.match(res) &&
          res.payload.result.plan_id
        ) {
          void dispatch(compareRecoveryPlanThunk(res.payload.result.plan_id));
        }
      });
    },
    [
      delayHours,
      dispatch,
      hasValidContext,
      latestSimulation,
      loading,
      lookupLoading,
      selectedSupplierId,
      weightPreset,
    ]
  );

  const handleLoadPlan = useCallback(() => {
    const trimmed = lookupPlanId.trim();
    if (!trimmed || loading || lookupLoading) return;
    void dispatch(fetchRecoveryPlanThunk(trimmed)).then((res) => {
      if (fetchRecoveryPlanThunk.fulfilled.match(res)) {
        void dispatch(compareRecoveryPlanThunk(res.payload.result.plan_id));
      }
    });
  }, [dispatch, loading, lookupLoading, lookupPlanId]);

  const handleWeightChange = useCallback(
    (preset: RecoveryWeightPreset) => {
      dispatch(setRecoveryWeightPreset(preset));
      if (hasValidContext) {
        handleGenerate(preset);
      }
    },
    [dispatch, handleGenerate, hasValidContext]
  );

  const displaySupplier =
    result?.current_supplier_id ??
    recoveryRequest.current_supplier_id ??
    recoveryRequest.supplier_id ??
    selectedSupplierId;
  const displayPart = result?.part_id ?? recoveryRequest.part_id;
  const displayDelay =
    latestSimulation?.event.delay_duration_hours ?? effectiveDelayHours;
  const displayStockout =
    result?.stockout_hour ?? recoveryRequest.stockout_hour ?? null;

  const isContextStale =
    Boolean(latestSimulation) &&
    Boolean(result) &&
    result?.disruption_id !== latestSimulation?.event.event_id;

  const activeWeightCfg = WEIGHT_PRESETS[weightPreset];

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
                <>
                  <Badge tone="neutral">
                    {result.plan_id} · {result.execution_time_ms.toFixed(2)} ms
                  </Badge>
                  <button
                    type="button"
                    onClick={() =>
                      void dispatch(compareRecoveryPlanThunk(result.plan_id))
                    }
                    disabled={comparisonLoading}
                    className="inline-flex items-center gap-1.5 rounded-sm border border-hairline bg-surface px-3 py-1.5 text-xs font-medium text-ink hover:bg-canvas disabled:opacity-50"
                  >
                    <GitCompare className="h-3.5 w-3.5" aria-hidden="true" />
                    {comparisonLoading ? "Comparing..." : "Compare Tradeoffs"}
                  </button>
                </>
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
                disabled={loading || lookupLoading || !hasValidContext}
                className="inline-flex items-center gap-1.5 rounded-sm bg-carbon-950 px-3.5 py-1.5 text-xs font-medium text-white hover:bg-carbon-800 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-carbon-950"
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
            {displayStockout !== null ? (
              <Badge tone="critical">Stockout {displayStockout}h</Badge>
            ) : null}
          </div>
        }
        actions={
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={loading || !isDirectDelayValid}
            loading={loading}
            onClick={() => handleGenerate()}
          >
            {!loading ? <Play className="h-3.5 w-3.5" aria-hidden="true" /> : null}
            {loading ? "Optimizing…" : "Generate Plan"}
          </Button>
        }
      />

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
                    disabled={graphLoading || supplierOptions.length === 0 || loading}
                    value={selectedSupplierId}
                    onChange={(e) => setSelectedSupplierId(e.target.value)}
                    className="rounded-sm border border-hairline bg-surface px-2.5 py-1.5 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-carbon-950 disabled:cursor-not-allowed disabled:bg-canvas"
                  >
                    {supplierOptions.length === 0 ? (
                      <option value="">
                        {graphLoading
                          ? "Loading DB suppliers…"
                          : graphError
                            ? "Suppliers unavailable"
                            : "No active suppliers in DB"}
                      </option>
                    ) : (
                      supplierOptions.map((opt) => (
                        <option key={opt.id} value={opt.id}>
                          {opt.label}
                        </option>
                      ))
                    )}
                  </select>
                </div>

              <FormField
                id="recovery-delay-hours"
                label="Delay (h)"
                error={delayValidationError}
                className="w-28"
              >
                <Input
                  id="recovery-delay-hours"
                  type="number"
                  min={0.5}
                  max={720}
                  step={0.5}
                  disabled={loading}
                  hasError={Boolean(delayValidationError)}
                  aria-invalid={delayValidationError ? "true" : "false"}
                  value={delayInput}
                  onChange={(e) => {
                    setDelayInput(e.target.value);
                    if (delayValidationError) setDelayValidationError(null);
                  }}
                  onBlur={() => {
                    if (
                      delayInput.trim() === "" ||
                      !Number.isFinite(Number(delayInput)) ||
                      Number(delayInput) <= 0 ||
                      Number(delayInput) > 720
                    ) {
                      setDelayValidationError("0.5–720h required");
                    }
                  }}
                  className="tabular-nums"
                />
              </FormField>
            </div>
          ) : (
            <div className="flex items-center gap-2 text-xs text-ink-muted tabular-nums">
              <span className="font-medium text-ink">Active Scenario:</span>
              <span>
                {latestSimulation.event.supplier_id} ·{" "}
                {latestSimulation.critical_part?.part_id ??
                  latestSimulation.stockout.part_id}{" "}
                · {latestSimulation.event.delay_duration_hours}h delay
              </span>
            </div>
          )}

            <div className="flex items-center gap-1.5">
              <label htmlFor="recovery-plan-lookup" className="sr-only">
                Persisted Plan ID
              </label>
              <input
                id="recovery-plan-lookup"
                type="text"
                value={lookupPlanId}
                onChange={(e) => setLookupPlanId(e.target.value)}
                placeholder="Load REC-... plan ID"
                className="w-40 rounded-sm border border-hairline bg-surface px-2.5 py-1.5 font-mono text-xs text-ink placeholder:text-ink-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-carbon-950"
              />
              <button
                type="button"
                onClick={handleLoadPlan}
                disabled={lookupLoading || !lookupPlanId.trim()}
                className="inline-flex items-center gap-1 rounded-sm border border-hairline bg-surface px-2.5 py-1.5 text-xs font-medium text-ink hover:bg-canvas disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Search className="h-3.5 w-3.5" aria-hidden="true" />
                {lookupLoading ? "Loading..." : "Load Plan"}
              </button>
            </div>

            <div className="flex items-center gap-2">
              <span className="text-[11px] font-medium text-ink-muted">Priority</span>
              <div
                role="radiogroup"
                aria-label="Optimization priority"
                className="inline-flex rounded border border-hairline bg-canvas p-0.5"
              >
                {(
                  Object.entries(WEIGHT_PRESETS) as [
                    RecoveryWeightPreset,
                    (typeof WEIGHT_PRESETS)[RecoveryWeightPreset],
                  ][]
                ).map(([key, cfg]) => {
                  const active = weightPreset === key;
                  return (
                    <button
                      key={key}
                      type="button"
                      role="radio"
                      aria-checked={active}
                      disabled={loading}
                      onClick={() => handleWeightChange(key)}
                      className={`rounded px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-50 ${
                        active
                          ? "bg-accent text-white"
                          : "text-ink-secondary hover:text-ink"
                      }`}
                    >
                      {cfg.label}
                    </button>
                  );
                })}
              </div>
            </div>

            <div
              className="hidden items-center gap-2 text-[11px] text-ink-muted tabular-nums sm:flex"
              aria-label={`Weight balance ${activeWeightCfg.pctCost}% cost, ${100 - activeWeightCfg.pctCost}% speed`}
            >
              <span>Cost {activeWeightCfg.pctCost}%</span>
              <div className="flex h-1.5 w-20 overflow-hidden rounded-full bg-subtle">
                <div
                  className="h-full bg-ink transition-all"
                  style={{ width: `${activeWeightCfg.pctCost}%` }}
                />
                <div
                  className="h-full bg-signal-blue transition-all"
                  style={{ width: `${100 - activeWeightCfg.pctCost}%` }}
                />
              </div>
              <span>{100 - activeWeightCfg.pctCost}% Speed</span>
            </div>
          </div>
        </CardBody>
      </Card>

      {!latestSimulation && !graphLoading && supplierOptions.length === 0 ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-status-breached-border bg-status-breached-bg px-4 py-3 text-xs text-status-breached"
        >
          <span>
            {graphError
              ? `Supplier data unavailable (${graphError}). Retry backend sync before generating recovery plans.`
              : "No active suppliers found in PostgreSQL. Import or seed suppliers to enable recovery optimization."}
          </span>
          <button
            type="button"
            onClick={() => {
              void dispatch(fetchBackendHealthThunk());
              void dispatch(fetchSupplyChainGraphThunk());
            }}
            className="font-semibold underline hover:opacity-80"
          >
            Retry Sync
          </button>
        </div>
      ) : null}

      {error ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-status-breached-border bg-status-breached-bg px-4 py-3 text-xs text-status-breached"
        >
          <div className="flex items-start gap-2">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">
                {error.code}
                {error.statusCode ? ` (HTTP ${error.statusCode})` : ""}
                {error.requestId ? ` · Req ${error.requestId}` : ""}
              </p>
              <p className="mt-0.5">{error.message}</p>
            </div>
          </div>
          <button
            type="button"
            variant="secondary"
            size="sm"
            onClick={() => handleGenerate()}
          >
            Refresh Plan
          </Button>
        </div>
      ) : null}

      {comparison ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-hairline bg-surface px-4 py-2.5 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone="dark">Persisted Plan Comparison · {comparison.plan_id}</Badge>
            <span className="font-mono text-ink">
              Cost Range: $
              {typeof comparison.cost_range?.min === "number"
                ? comparison.cost_range.min.toFixed(0)
                : "N/A"}{" "}
              – $
              {typeof comparison.cost_range?.max === "number"
                ? comparison.cost_range.max.toFixed(0)
                : "N/A"}
            </span>
            <span className="font-mono text-ink-muted">
              Arrival Window:{" "}
              {typeof comparison.arrival_range_hours?.min === "number"
                ? `${comparison.arrival_range_hours.min}h`
                : "N/A"}{" "}
              –{" "}
              {typeof comparison.arrival_range_hours?.max === "number"
                ? `${comparison.arrival_range_hours.max}h`
                : "N/A"}
            </span>
          </div>
          {comparison.recommended_option_id ? (
            <Badge tone="feasible">Recommended: {comparison.recommended_option_id}</Badge>
          ) : null}
        </div>
      ) : null}

      <RecoveryComparisonCards
        status={status}
        result={result}
        options={options}
        selectedOptionId={selectedOptionId}
        stockoutHour={displayStockout}
        onRunDefault={hasValidContext ? () => handleGenerate() : undefined}
      />

      {loading ? (
        <LoadingState label="Generating recovery options…" />
      ) : (
        <>
          <RecoveryComparisonCards
            status={status}
            result={result}
            options={options}
            selectedOptionId={selectedOptionId}
            stockoutHour={displayStockout}
            hasSimulation={Boolean(latestSimulation)}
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
