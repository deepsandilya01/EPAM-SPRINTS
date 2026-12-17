"use client";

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
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import { EmptyState } from "@/shared/components/EmptyState";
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
  onRunDefault?: () => void;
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
  onRunDefault,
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
      <Card>
        <CardBody>
          <EmptyState
            icon={<AlertTriangle className="h-8 w-8 text-ink-muted" aria-hidden="true" />}
            title="Insufficient data for optimization"
            description={
              result?.message ??
              "Affected customer orders and alternate supplier options are required before generating a recovery plan."
            }
          />
        </CardBody>
      </Card>
    );
  }

  if (status === "NO_FEASIBLE_SOLUTION" || options.length === 0) {
    return (
      <Card>
        <CardHeader
          title="No Feasible Recovery Option Found"
          subtitle="Hard material, capacity, or order-deadline constraints could not be satisfied."
          action={<Badge tone="breached">NO FEASIBLE SOLUTION</Badge>}
        />
        <CardBody className="space-y-4">
          <div className="flex items-start gap-3 rounded-sm border border-status-breached-border bg-status-breached-bg px-4 py-3 text-xs text-status-breached">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">Optimization terminated without a valid plan</p>
              <p className="mt-1 leading-relaxed">
                {result?.message ??
                  "No candidate satisfied stockout and deadline constraints. Infeasible options are never fabricated."}
              </p>
            </div>
          </div>

          {result?.rejected_candidates && result.rejected_candidates.length > 0 ? (
            <div className="space-y-2">
              <p className="font-mono text-[11px] font-medium uppercase tracking-wider text-ink-muted">
                Rejected Candidates ({result.rejected_candidates.length})
              </p>
              <div className="grid grid-cols-1 gap-2.5 md:grid-cols-2">
                {result.rejected_candidates.map((cand, idx) => (
                  <div
                    key={`${cand.supplier_id}-${cand.transport_mode}-${idx}`}
                    className="rounded-sm border border-hairline bg-canvas/60 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-ink">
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
                    <p className="mt-1.5 text-ink-muted">{cand.message}</p>
                  </div>
                ))}
              </div>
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

  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
      <Card className="border-carbon-950/30">
        <CardBody className="p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-medium text-ink-muted">
              {activeOption.recommended ||
              activeOption.option_id === result?.recommended_option_id ||
              activeOption.rank === 1
                ? "Recommended (#1)"
                : `Selected Option (#${activeOption.rank})`}
            </span>
            <Badge tone={getOptionBadgeTone(activeOption)}>
              {activeOption.status}
            </Badge>
          </div>
          <p className="mt-2 font-mono text-base font-semibold text-ink">
            {activeOption.supplier_id} · {activeOption.transport_mode}
          </p>
          <div className="mt-2 flex flex-wrap gap-1">
            {activeOption.levers.map((lever) => (
              <Badge key={lever} tone="neutral">
                {lever.replace(/_/g, " ")}
              </Badge>
            ))}
          </div>
        </CardBody>
      </Card>

      <Card>
        <CardBody className="p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-medium text-ink-muted">
              Cost Comparison
            </span>
            <DollarSign className="h-3.5 w-3.5 text-ink-muted" aria-hidden="true" />
          </div>
          <p className="mt-2 font-mono text-base font-semibold text-ink">
            {formatCurrency(activeOption.total_cost)}
          </p>
          <p className="mt-1 text-xs text-ink-muted">
            Lowest option:{" "}
            <span className="font-mono font-medium text-ink">
              {formatCurrency(lowestCostOption.total_cost)}
            </span>{" "}
            ({lowestCostOption.option_id})
          </p>
        </CardBody>
      </Card>

      <Card>
        <CardBody className="p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-medium text-ink-muted">
              Delivery Timing & Buffer
            </span>
            <Clock className="h-3.5 w-3.5 text-ink-muted" aria-hidden="true" />
          </div>
          <p className="mt-2 font-mono text-base font-semibold text-ink">
            {formatNumber(activeOption.expected_arrival_hour)}h arrival
          </p>
          <p className="mt-1 text-xs text-ink-muted">
            {bufferHours !== null
              ? `${formatNumber(bufferHours)}h before ${formatNumber(effectiveStockout)}h stockout`
              : `Fastest: ${fastestOption.option_id} (${formatNumber(fastestOption.expected_arrival_hour)}h)`}
          </p>
        </CardBody>
      </Card>

      <Card>
        <CardBody className="p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-[11px] font-medium text-ink-muted">
              Order & Unit Coverage
            </span>
            {activeOption.at_risk_order_ids.length === 0 ? (
              <PackageCheck className="h-3.5 w-3.5 text-status-feasible" aria-hidden="true" />
            ) : (
              <Award className="h-3.5 w-3.5 text-ink-muted" aria-hidden="true" />
            )}
          </div>
          <p className="mt-2 font-mono text-base font-semibold text-ink">
            {activeOption.units_fulfilled} / {activeOption.units_requested} units (
            {Math.round(activeOption.fulfillment_rate * 100)}%)
          </p>
          <p className="mt-1 text-xs text-ink-muted">
            Fulfilled:{" "}
            <span className="font-mono font-medium text-ink">
              {activeOption.fulfilled_order_ids.length}
            </span>{" "}
            · At Risk:{" "}
            <span className="font-mono font-medium text-ink">
              {activeOption.at_risk_order_ids.length}
            </span>
          </p>
        </CardBody>
      </Card>
    </div>
  );
}
