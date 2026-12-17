"use client";

import Link from "next/link";
import {
  AlertTriangle,
  Award,
  Clock,
  DollarSign,
  PackageCheck,
  ShieldAlert,
  Sparkles,
} from "lucide-react";

import { Badge, type BadgeTone } from "@/shared/components/Badge";
import { buttonClasses } from "@/shared/components/Button";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import { EmptyState } from "@/shared/components/EmptyState";
import { MetricStrip } from "@/shared/components/MetricStrip";
import { StatusIndicator } from "@/shared/components/StatusIndicator";
import type {
  RankedRecoveryOption,
  RecoveryPlanResponse,
  RecoveryStatus,
} from "@/shared/types/recovery";
import { formatNumber } from "@/shared/utils/format";

interface RecoveryComparisonCardsProps {
  status: RecoveryStatus | "IDLE";
  result: RecoveryPlanResponse | null;
  options: RankedRecoveryOption[];
  selectedOptionId: string | null;
  stockoutHour: number | null;
  hasSimulation: boolean;
}

function formatCurrency(amount: number | null | undefined): string {
  if (typeof amount !== "number" || !Number.isFinite(amount)) {
    return "N/A";
  }
  return new Intl.NumberFormat("en-US", {
    style: "currency",
    currency: "USD",
    maximumFractionDigits: 0,
  }).format(amount);
}

function getOptionBadgeTone(option: RankedRecoveryOption): BadgeTone {
  if (!option.feasible) {
    return "breached";
  }
  return option.status === "FEASIBLE" ? "feasible" : "critical";
}

export function RecoveryComparisonCards({
  status,
  result,
  options,
  selectedOptionId,
  stockoutHour,
  hasSimulation,
}: RecoveryComparisonCardsProps) {
  if (status === "IDLE") {
    return (
      <Card>
        <CardBody>
          <EmptyState
            icon={<Sparkles className="h-8 w-8" aria-hidden="true" />}
            title="No recovery evaluation executed yet"
            description={
              onRunDefault
                ? "Run a disruption simulation first or click 'Generate Recovery Plan' above to compute ranked OR-Tools recovery options."
                : "Select an active backend supplier or run a disruption simulation first to compute ranked OR-Tools recovery options."
            }
            action={
              onRunDefault ? (
                <button
                  type="button"
                  onClick={onRunDefault}
                  className="inline-flex items-center gap-2 rounded-sm bg-carbon-950 px-3.5 py-2 text-xs font-medium text-white hover:bg-carbon-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-carbon-950"
                >
                  Evaluate Recovery Plan
                </button>
              ) : undefined
            }
          />
        </CardBody>
      </Card>
    );
  }

  if (status === "INSUFFICIENT_DATA") {
    return (
      <EmptyState
        icon={
          <AlertTriangle className="h-6 w-6 text-status-warning" aria-hidden="true" />
        }
        title="Insufficient data"
        action={
          !hasSimulation ? (
            <Link
              href="/simulation"
              className={buttonClasses({ variant: "secondary", size: "sm" })}
            >
              Run Simulation
            </Link>
          ) : undefined
        }
      />
    );
  }

  if (status === "NO_FEASIBLE_SOLUTION" || options.length === 0) {
    return (
      <Card>
        <CardHeader
          title="No Feasible Plan"
          action={<Badge tone="breached">Infeasible</Badge>}
        />
        <CardBody className="space-y-4">
          <div className="flex items-center gap-2.5 rounded border border-status-breached-border bg-status-breached-bg px-3.5 py-2.5 text-xs text-status-breached">
            <ShieldAlert className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span className="font-medium">
              {result?.message ?? "No candidate met deadline and capacity constraints."}
            </span>
          </div>

          {result?.rejected_candidates && result.rejected_candidates.length > 0 ? (
            <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
              {result.rejected_candidates.map((cand, idx) => (
                <div
                  key={`${cand.supplier_id}-${cand.transport_mode}-${idx}`}
                  className="rounded border border-hairline bg-canvas/60 p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-ink tabular-nums">
                      {cand.supplier_id} · {cand.transport_mode}
                    </span>
                    <div className="flex flex-wrap gap-1">
                      {cand.reason_codes.map((code) => (
                        <Badge key={code} tone="breached">
                          {code}
                        </Badge>
                      ))}
                    </div>
                  </div>
                  <p className="mt-1 text-ink-muted">{cand.message}</p>
                </div>
              ))}
            </div>
          ) : null}
        </CardBody>
      </Card>
    );
  }

  const topOption = options[0];
  if (!topOption) {
    return null;
  }

  const activeOption =
    options.find((opt) => opt.option_id === selectedOptionId) ?? topOption;
  const lowestCostOption = options.reduce(
    (min, opt) => (opt.total_cost < min.total_cost ? opt : min),
    topOption
  );
  const fastestOption = options.reduce(
    (min, opt) =>
      opt.expected_arrival_hour < min.expected_arrival_hour ? opt : min,
    topOption
  );
  const effectiveStockout = result?.stockout_hour ?? stockoutHour;
  const bufferHours =
    effectiveStockout !== null
      ? effectiveStockout - activeOption.expected_arrival_hour
      : null;

  const isRecommended =
    activeOption.recommended ||
    activeOption.option_id === result?.recommended_option_id ||
    activeOption.rank === 1;

  const maxCost = Math.max(...options.map((opt) => opt.total_cost), 1);
  const maxArrival = Math.max(...options.map((opt) => opt.expected_arrival_hour), 1);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-medium text-ink">
            {isRecommended
              ? `Recommended (#1 · ${activeOption.supplier_id})`
              : `Option #${activeOption.rank} · ${activeOption.supplier_id}`}
          </span>
          <Badge tone={getOptionBadgeTone(activeOption)}>{activeOption.status}</Badge>
          {activeOption.levers.map((lever) => (
            <Badge key={lever} tone="neutral">
              {lever.replace(/_/g, " ")}
            </Badge>
          ))}
        </div>
        <StatusIndicator
          tone="feasible"
          label={`${result?.total_feasible_options ?? options.length} feasible`}
        />
      </div>

      <MetricStrip
        items={[
          {
            label: "Sourcing",
            value: `${activeOption.supplier_id} · ${activeOption.transport_mode}`,
            icon: <Award className="h-3.5 w-3.5" aria-hidden="true" />,
          },
          {
            label: "Cost",
            value: formatCurrency(activeOption.total_cost),
            detail: `Lowest: ${formatCurrency(lowestCostOption.total_cost)}`,
            icon: <DollarSign className="h-3.5 w-3.5" aria-hidden="true" />,
          },
          {
            label: "Arrival",
            value: `${formatNumber(activeOption.expected_arrival_hour)}h`,
            detail:
              bufferHours !== null
                ? `${formatNumber(bufferHours)}h margin`
                : `Fastest: ${formatNumber(fastestOption.expected_arrival_hour)}h`,
            icon: <Clock className="h-3.5 w-3.5" aria-hidden="true" />,
          },
          {
            label: "Fulfillment",
            value: `${Math.round(activeOption.fulfillment_rate * 100)}%`,
            detail: `${activeOption.units_fulfilled} / ${activeOption.units_requested} units`,
            icon: <PackageCheck className="h-3.5 w-3.5" aria-hidden="true" />,
          },
        ]}
      />

      {options.length > 1 ? (
        <Card>
          <CardHeader title="Cost & Arrival Comparison" />
          <CardBody className="space-y-3">
            {options.map((opt) => {
              const isSelected = opt.option_id === activeOption.option_id;
              const costWidth = Math.max(6, Math.round((opt.total_cost / maxCost) * 100));
              const arrivalWidth = Math.max(
                6,
                Math.round((opt.expected_arrival_hour / maxArrival) * 100)
              );
              return (
                <div
                  key={opt.option_id}
                  className={`rounded border px-3.5 py-2.5 text-xs ${
                    isSelected
                      ? "border-accent-border bg-accent-soft/60"
                      : "border-hairline bg-canvas/50"
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 tabular-nums">
                    <span className="font-medium text-ink">
                      #{opt.rank} {opt.supplier_id} · {opt.transport_mode}
                    </span>
                    <span className="text-ink-muted">
                      {formatCurrency(opt.total_cost)} · {formatNumber(opt.expected_arrival_hour)}h
                    </span>
                  </div>
                  <div className="mt-2 grid grid-cols-1 gap-2 sm:grid-cols-2">
                    <div className="flex items-center gap-2">
                      <span className="w-12 shrink-0 text-[11px] text-ink-muted">Cost</span>
                      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-subtle">
                        <div
                          className="h-full bg-ink"
                          style={{ width: `${costWidth}%` }}
                        />
                      </div>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className="w-12 shrink-0 text-[11px] text-ink-muted">Arrival</span>
                      <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-subtle">
                        <div
                          className="h-full bg-signal-blue"
                          style={{ width: `${arrivalWidth}%` }}
                        />
                      </div>
                    </div>
                  </div>
                </div>
              );
            })}
          </CardBody>
        </Card>
      ) : null}
    </div>
  );
}
