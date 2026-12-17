"use client";

import { useEffect, useMemo, useState, type CSSProperties } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import {
  Clock,
  FileText,
  Gauge,
  Play,
  RotateCcw,
  ShieldAlert,
} from "lucide-react";
import { useForm, type FieldErrors } from "react-hook-form";

import {
  fetchBackendHealthThunk,
  fetchSupplyChainGraphThunk,
  resetGraphThunk,
} from "@/features/dashboard/slices/dashboardSlice";
import { Badge } from "@/shared/components/Badge";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import {
  CANONICAL_BENCHMARK_SPEC,
  DEFAULT_SIMULATION_PARAMS,
  SUPPORTED_DISRUPTION_TYPES,
} from "@/shared/utils/constants";
import {
  deriveSupplierOptions,
  hasCanonicalBenchmarkInputs,
} from "@/shared/utils/suppliers";
import {
  disruptionFormSchema,
  type DisruptionFormValues,
} from "@/features/simulation/simulationSchema";
import {
  clearSimulationError,
  runDisruptionSimulationThunk,
  setSelectedDisruptionType,
  setSelectedSupplier,
  setValidating,
  setValidationFailed,
} from "@/features/simulation/slices/simulationSlice";
import { Button } from "@/shared/components/Button";
import { Card, CardBody } from "@/shared/components/Card";
import { Input, Select } from "@/shared/components/FormControls";
import { ErrorAlert } from "@/shared/components/LoadingState";
import { Tooltip } from "@/shared/components/Tooltip";
import type { DisruptionType } from "@/shared/types/simulation";
import {
  DEFAULT_BENCHMARK_REQUEST,
  SUPPORTED_SUPPLIERS,
} from "@/shared/utils/constants";
import { useAppDispatch, useAppSelector } from "@/store";

const DISRUPTION_TYPE_OPTIONS: Array<{
  value: DisruptionType;
  label: string;
  Icon: typeof Clock;
}> = [
  { value: "SUPPLIER_DELAY", label: "Delay", Icon: Clock },
  { value: "CAPACITY_DROP", label: "Capacity", Icon: Gauge },
  { value: "FORCE_MAJEURE", label: "Halt", Icon: ShieldAlert },
];

export function DisruptionForm() {
  const dispatch = useAppDispatch();
  const executionState = useAppSelector((state) => state.simulation.executionState);
  const error = useAppSelector((state) => state.simulation.error);
  const nodes = useAppSelector((state) => state.dashboard.nodes);
  const graphLoading = useAppSelector((state) => state.dashboard.graphLoading);
  const hasLoadedGraph = useAppSelector((state) => state.dashboard.hasLoadedGraph);
  const graphError = useAppSelector((state) => state.dashboard.graphError);

  const supplierOptions = useMemo(() => deriveSupplierOptions(nodes), [nodes]);
  const benchmarkAvailable = useMemo(
    () => hasCanonicalBenchmarkInputs(nodes),
    [nodes]
  );

  const {
    register,
    handleSubmit,
    reset,
    setValue,
    setFocus,
    watch,
    formState: { errors, isSubmitting },
  } = useForm<DisruptionFormValues>({
    resolver: zodResolver(disruptionFormSchema),
    mode: "onBlur",
    reValidateMode: "onChange",
    defaultValues: {
      supplier_id: "",
      disruption_type: DEFAULT_SIMULATION_PARAMS.disruption_type,
      delay_duration_hours: DEFAULT_SIMULATION_PARAMS.delay_duration_hours,
      description: DEFAULT_SIMULATION_PARAMS.description,
    },
  });

  const watchedSupplier = watch("supplier_id");
  const watchedType = watch("disruption_type");
  const watchedDelay = watch("delay_duration_hours");
  const watchedNotes = watch("description");

  useEffect(() => {
    const firstSupplier = supplierOptions[0];
    if (!firstSupplier) {
      if (watchedSupplier !== "") {
        setValue("supplier_id", "", { shouldValidate: false });
      }
      return;
    }
    if (!supplierOptions.some((opt) => opt.id === watchedSupplier)) {
      setValue("supplier_id", firstSupplier.id, { shouldValidate: true });
    }
  }, [setValue, supplierOptions, watchedSupplier]);

  useEffect(() => {
    dispatch(setSelectedSupplier(watchedSupplier ?? ""));
  }, [dispatch, watchedSupplier]);

  useEffect(() => {
    if (watchedType) {
      dispatch(setSelectedDisruptionType(watchedType));
    }
  }, [dispatch, watchedType]);

  const hasValidSupplier =
    supplierOptions.length > 0 &&
    supplierOptions.some((opt) => opt.id === watchedSupplier);

  const isBusy =
    isSubmitting || executionState === "validating" || executionState === "running";

  const onValidSubmit = async (values: DisruptionFormValues) => {
    if (isBusy || !hasValidSupplier) return;

    const payload = {
      supplier_id: values.supplier_id,
      disruption_type: values.disruption_type,
      delay_duration_hours: Number(values.delay_duration_hours),
      description: values.description ?? "",
    };

    dispatch(setValidating(payload));
    const parsed = disruptionFormSchema.safeParse(payload);
    if (!parsed.success) {
      const msg = parsed.error.issues[0]?.message ?? "Invalid simulation input.";
      dispatch(setValidationFailed(msg));
      return;
    }

    await dispatch(runDisruptionSimulationThunk(payload));
  };

  const onInvalidSubmit = (fieldErrors: FieldErrors<DisruptionFormValues>) => {
    const firstInvalidKey = (
      ["supplier_id", "disruption_type", "delay_duration_hours", "description"] as const
    ).find((key) => Boolean(fieldErrors[key]));
    if (firstInvalidKey) {
      if (firstInvalidKey === "description") setNotesOpen(true);
      setFocus(firstInvalidKey);
    }
  };

  const sliderVal = Number.isFinite(Number(watchedDelay))
    ? Math.max(1, Math.min(72, Number(watchedDelay)))
    : 8;
  const sliderStyle = {
    "--attr-min": "1",
    "--attr-max": "72",
    "--control-value": String(sliderVal),
  } as CSSProperties;

  return (
    <Card>
      <CardBody className="p-4">
        <form
          onSubmit={handleSubmit(onValidSubmit, onInvalidSubmit)}
          noValidate
          aria-label="Simulation configuration"
          className="space-y-3"
        >
          <div className="flex flex-wrap items-end gap-3">
            {/* 1. Supplier */}
            <div className="min-w-[180px] flex-1 space-y-1">
              <label htmlFor="supplier_id" className="block text-[11px] font-medium text-ink-muted">
                Supplier
              </label>
              <Select
                id="supplier_id"
                disabled={isBusy || graphLoading || supplierOptions.length === 0}
                {...register("supplier_id")}
              >
                {supplierOptions.length === 0 ? (
                  <option value="">
                    {graphLoading
                      ? "Loading suppliers from PostgreSQL…"
                      : graphError
                        ? "Suppliers unavailable — retry connection"
                        : "No active suppliers in database"}
                  </option>
                ) : (
                  supplierOptions.map((opt) => (
                    <option key={opt.id} value={opt.id}>
                      {opt.label}
                    </option>
                  ))
                )}
              </select>
              {errors.supplier_id ? (
                <p className="mt-1 text-[11px] text-status-breached">
                  {errors.supplier_id.message}
                </p>
              ) : null}
              {!graphLoading && supplierOptions.length === 0 ? (
                <div className="mt-1.5 flex flex-wrap items-center gap-2 text-[11px] text-status-breached">
                  <span>
                    {graphError
                      ? "Unable to load suppliers from backend."
                      : hasLoadedGraph
                        ? "No suppliers found in PostgreSQL graph."
                        : "Awaiting backend supplier sync."}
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
            </div>

            {/* 2. Disruption Type Segmented Selector */}
            <div className="space-y-1">
              <span className="block text-[11px] font-medium text-ink-muted">
                Type
              </span>
              <div
                role="radiogroup"
                aria-label="Disruption type"
                className="inline-flex rounded border border-hairline bg-canvas p-0.5"
              >
                {DISRUPTION_TYPE_OPTIONS.map(({ value, label, Icon }) => {
                  const active = watchedType === value;
                  return (
                    <button
                      key={value}
                      type="button"
                      role="radio"
                      aria-checked={active}
                      disabled={isBusy}
                      onClick={() =>
                        setValue("disruption_type", value, { shouldValidate: true })
                      }
                      className={`inline-flex items-center gap-1.5 rounded px-2.5 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent disabled:opacity-50 ${
                        active
                          ? "bg-accent text-white"
                          : "text-ink-secondary hover:text-ink"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                      {label}
                    </button>
                  );
                })}
              </div>
            </div>

            {/* 3 & 4. Delay Slider + Numeric Input */}
            <div className="min-w-[210px] flex-1 space-y-1">
              <label
                htmlFor="delay_duration_hours"
                className="block text-[11px] font-medium text-ink-muted"
              >
                Delay (Hours)
              </label>
              <div className="flex items-center gap-2.5">
                <input
                  type="range"
                  min={1}
                  max={72}
                  step={0.5}
                  disabled={isBusy}
                  value={sliderVal}
                  style={sliderStyle}
                  aria-label="Delay duration slider"
                  aria-valuetext={`${sliderVal} hours`}
                  onChange={(e) =>
                    setValue("delay_duration_hours", Number(e.target.value), {
                      shouldValidate: true,
                    })
                  }
                  className="reflow-slider flex-1 disabled:opacity-40"
                />
                <Input
                  id="delay_duration_hours"
                  type="number"
                  step="0.5"
                  min="0.5"
                  max="720"
                  disabled={isBusy}
                  required
                  hasError={Boolean(errors.delay_duration_hours)}
                  aria-invalid={errors.delay_duration_hours ? "true" : "false"}
                  className="w-20 shrink-0 tabular-nums"
                  {...register("delay_duration_hours", { valueAsNumber: true })}
                />
              </div>
            </div>

            {/* 5 & 6. Notes Toggle, Reset, Primary Run */}
            <div className="flex flex-wrap items-center gap-2">
              <Tooltip content="Scenario notes">
                <Button
                  type="button"
                  variant={notesOpen || watchedNotes ? "secondary" : "tertiary"}
                  size="icon"
                  disabled={isBusy}
                  aria-expanded={notesOpen}
                  aria-label="Toggle scenario notes"
                  onClick={() => setNotesOpen((prev) => !prev)}
                >
                  <FileText className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              </Tooltip>

              <Tooltip content="Reset defaults">
                <Button
                  type="button"
                  variant="secondary"
                  size="icon"
                  disabled={isBusy}
                  aria-label="Reset scenario form"
                  onClick={() =>
                    reset({
                      supplier_id: DEFAULT_BENCHMARK_REQUEST.supplier_id,
                      disruption_type: DEFAULT_BENCHMARK_REQUEST.disruption_type,
                      delay_duration_hours: DEFAULT_BENCHMARK_REQUEST.delay_duration_hours,
                      description: DEFAULT_BENCHMARK_REQUEST.description,
                    })
                  }
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                </Button>
              </Tooltip>

              <Button
                type="submit"
                variant="primary"
                disabled={isBusy}
                loading={isBusy}
              >
                {!isBusy ? <Play className="h-3.5 w-3.5" aria-hidden="true" /> : null}
                {isBusy ? "Running…" : "Run Simulation"}
              </Button>
            </div>
          </div>

          {notesOpen ? (
            <div className="border-t border-hairline pt-3">
              <label htmlFor="description" className="mb-1 block text-[11px] font-medium text-ink-muted">
                Notes
              </label>
              <Input
                id="description"
                type="text"
                placeholder="Optional scenario notes…"
                disabled={isBusy}
                hasError={Boolean(errors.description)}
                aria-invalid={errors.description ? "true" : "false"}
                {...register("description")}
              />
              {errors.description ? (
                <p className="mt-1 text-[11px] text-status-breached">
                  {errors.description.message}
                </p>
              ) : null}
            </div>
          </div>

          {error ? (
            <div
              role="alert"
              className="flex flex-wrap items-start justify-between gap-3 rounded-sm border border-status-breached-border bg-status-breached-bg px-3.5 py-2.5 text-xs text-status-breached"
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
                  {error.message.includes("not found in graph") ? (
                    <button
                      type="button"
                      disabled={graphLoading}
                      onClick={async () => {
                        const result = await dispatch(resetGraphThunk());
                        if (resetGraphThunk.fulfilled.match(result)) {
                          void dispatch(fetchBackendHealthThunk());
                          dispatch(clearSimulationError());
                        }
                      }}
                      className="mt-2 inline-flex items-center gap-1.5 rounded-sm border border-status-breached-border bg-white px-2.5 py-1 font-medium text-status-breached hover:bg-canvas disabled:cursor-not-allowed disabled:opacity-50"
                    >
                      <RotateCcw className="h-3 w-3" aria-hidden="true" />
                      {graphLoading ? "Restoring Baseline Graph…" : "Restore Baseline Graph"}
                    </button>
                  ) : null}
                </div>
              </div>
              <button
                type="button"
                onClick={() => dispatch(clearSimulationError())}
                className="text-[11px] font-medium underline hover:opacity-80"
              >
                Dismiss
              </button>
            </div>
          ) : null}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline pt-3.5">
            <div className="flex items-center gap-2 text-xs text-ink-muted">
              {executionState === "success" ? (
                <span className="inline-flex items-center gap-1.5 text-status-feasible">
                  <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                  Backend response synchronized
                </span>
              ) : benchmarkAvailable ? (
                <span>
                  Canonical 8h benchmark available: {CANONICAL_BENCHMARK_SPEC.supplierId} ·{" "}
                  {CANONICAL_BENCHMARK_SPEC.delayDurationHours.toFixed(1)}h (standard simulation runs use selected supplier)
                </span>
              ) : (
                <span>
                  {supplierOptions.length > 0
                    ? `Dynamic simulation mode · ${supplierOptions.length} active DB supplier(s)`
                    : "Simulation disabled until active supplier data loads from PostgreSQL"}
                </span>
              )}
            </div>

            <div className="flex items-center gap-2.5">
              <button
                type="button"
                disabled={isBusy || supplierOptions.length === 0}
                onClick={() =>
                  reset({
                    supplier_id: supplierOptions[0]?.id ?? "",
                    disruption_type: DEFAULT_SIMULATION_PARAMS.disruption_type,
                    delay_duration_hours: DEFAULT_SIMULATION_PARAMS.delay_duration_hours,
                    description: DEFAULT_SIMULATION_PARAMS.description,
                  })
                }
                className="inline-flex items-center gap-1.5 rounded-sm border border-hairline bg-surface px-3 py-2 text-xs font-medium text-ink hover:bg-canvas disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-carbon-950"
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Reset Form
              </button>

              <button
                type="submit"
                disabled={isBusy || graphLoading || !hasValidSupplier}
                className="inline-flex items-center gap-2 rounded-sm border border-carbon-950 bg-carbon-950 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-white transition-colors hover:bg-carbon-800 disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-carbon-950 focus-visible:ring-offset-2"
              >
                {isBusy ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    Running Simulation…
                  </>
                ) : (
                  <>
                    <Play className="h-3.5 w-3.5" aria-hidden="true" />
                    RUN SIMULATION
                  </>
                )}
              </button>
            </div>
          </div>
        </form>
      </CardBody>
    </Card>
  );
}
