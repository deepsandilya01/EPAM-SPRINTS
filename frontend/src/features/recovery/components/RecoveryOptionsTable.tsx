"use client";

import { CheckCircle2, ChevronDown, ChevronUp, Info } from "lucide-react";
import { useState } from "react";

import { Badge, type BadgeTone } from "@/shared/components/Badge";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import type {
  RankedRecoveryOption,
  RejectedCandidate,
} from "@/shared/types/recovery";
import { cn, formatNumber } from "@/shared/utils/format";

interface RecoveryOptionsTableProps {
  options: RankedRecoveryOption[];
  rejectedCandidates: RejectedCandidate[];
  selectedOptionId: string | null;
  onSelectOption: (optionId: string) => void;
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

function getFeasibilityTone(option: RankedRecoveryOption): BadgeTone {
  if (!option.feasible) {
    return "breached";
  }
  if (option.status === "FEASIBLE") {
    return "feasible";
  }
  return "critical";
}

export function RecoveryOptionsTable({
  options,
  rejectedCandidates,
  selectedOptionId,
  onSelectOption,
}: RecoveryOptionsTableProps) {
  const [showRejected, setShowRejected] = useState(false);

  const fallbackOption = options[0];
  if (!fallbackOption) {
    return null;
  }

  const selectedOption =
    options.find((opt) => opt.option_id === selectedOptionId) ?? fallbackOption;

  const usesWeightedScore = options.some(
    (opt) => opt.final_score !== undefined && opt.final_score !== null
  );

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader
          title="Ranked Recovery Options"
          subtitle={
            usesWeightedScore
              ? "Feasible OR-Tools recovery plans ordered by weighted score (higher score ranks higher)."
              : "Feasible OR-Tools recovery plans ordered by composite penalty score (lower score ranks higher)."
          }
          action={<Badge tone="dark">{options.length} Ranked Plans</Badge>}
        />
        <CardBody className="p-0">
          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-hairline bg-canvas/70 font-mono text-[11px] uppercase tracking-wider text-ink-muted">
                  <th className="px-4 py-3 font-medium">Rank</th>
                  <th className="px-4 py-3 font-medium">Option / Supplier</th>
                  <th className="px-4 py-3 font-medium">Feasibility</th>
                  <th className="px-4 py-3 font-medium">Arrival</th>
                  <th className="px-4 py-3 font-medium">Fulfillment</th>
                  <th className="px-4 py-3 font-medium">Total Cost</th>
                  <th className="px-4 py-3 font-medium">Score</th>
                  <th className="px-4 py-3 font-medium">Orders Covered</th>
                  <th className="px-4 py-3 font-medium text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-hairline">
                {options.map((option) => {
                  const isSelected = option.option_id === selectedOption.option_id;

                  return (
                    <tr
                      key={option.option_id}
                      onClick={() => onSelectOption(option.option_id)}
                      className={cn(
                        "cursor-pointer transition-colors hover:bg-canvas/60",
                        isSelected && "bg-canvas"
                      )}
                    >
                      <td className="px-4 py-3 font-mono font-semibold text-ink">
                        <div className="flex items-center gap-1.5">
                          <span>#{option.rank}</span>
                          {option.recommended || option.rank === 1 ? (
                            <Badge tone="feasible">Best</Badge>
                          ) : null}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="font-mono font-semibold text-ink">
                          {option.option_id}
                        </div>
                        <div className="mt-1 flex flex-wrap gap-1">
                          {option.levers.map((lever) => (
                            <span
                              key={lever}
                              className="rounded-sm border border-hairline bg-surface px-1.5 py-0.5 font-mono text-[10px] text-ink-muted"
                            >
                              {lever}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <Badge tone={getFeasibilityTone(option)}>
                          {option.status}
                        </Badge>
                      </td>
                      <td className="px-4 py-3 font-mono text-ink">
                        {formatNumber(option.expected_arrival_hour)}h
                      </td>
                      <td className="px-4 py-3 font-mono text-ink">
                        {option.units_fulfilled}/{option.units_requested} (
                        {Math.round(option.fulfillment_rate * 100)}%)
                      </td>
                      <td className="px-4 py-3 font-mono font-medium text-ink">
                        {formatCurrency(option.total_cost)}
                      </td>
                      <td className="px-4 py-3 font-mono text-ink-muted">
                        {option.final_score !== undefined &&
                        option.final_score !== null
                          ? option.final_score.toFixed(1)
                          : option.score.toFixed(2)}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex flex-wrap gap-1">
                          {option.fulfilled_order_ids.map((id) => (
                            <Badge key={id} tone="feasible">
                              {id}
                            </Badge>
                          ))}
                          {option.at_risk_order_ids.map((id) => (
                            <Badge key={id} tone="breached">
                              {id} AT RISK
                            </Badge>
                          ))}
                        </div>
                      </td>
                      <td className="px-4 py-3 text-right">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation();
                            onSelectOption(option.option_id);
                          }}
                          className={cn(
                            "rounded-sm border px-2.5 py-1 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-carbon-950",
                            isSelected
                              ? "border-carbon-950 bg-carbon-950 text-white"
                              : "border-hairline bg-surface text-ink hover:bg-canvas"
                          )}
                        >
                          {isSelected ? "Selected" : "Inspect"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title={`Ranking Rationale — ${selectedOption.option_id}`}
          subtitle={`Solver: ${selectedOption.solver_status} · Transport: ${selectedOption.transport_mode} · Delay: ${formatNumber(selectedOption.delivery_delay_hours)}h`}
          action={
            <div className="flex flex-wrap items-center gap-1.5">
              {selectedOption.cost_score !== undefined &&
              selectedOption.cost_score !== null ? (
                <Badge tone="neutral">
                  Cost {selectedOption.cost_score.toFixed(1)}/100
                </Badge>
              ) : null}
              {selectedOption.delay_score !== undefined &&
              selectedOption.delay_score !== null ? (
                <Badge tone="neutral">
                  Delay {selectedOption.delay_score.toFixed(1)}/100
                </Badge>
              ) : null}
              <Badge tone="dark">
                {selectedOption.final_score !== undefined &&
                selectedOption.final_score !== null
                  ? `Weighted ${selectedOption.final_score.toFixed(2)}/100`
                  : `Penalty Score ${selectedOption.score.toFixed(2)}`}
              </Badge>
            </div>
          }
        />
        <CardBody className="space-y-3">
          {selectedOption.ranking_rationale ? (
            <p className="rounded-sm border border-hairline bg-canvas/60 px-3 py-2 text-xs font-medium text-ink">
              {selectedOption.ranking_rationale}
            </p>
          ) : null}

          <ul className="space-y-2 text-xs text-ink">
            {selectedOption.rationale.map((line, idx) => (
              <li key={idx} className="flex items-start gap-2">
                <CheckCircle2
                  className="mt-0.5 h-3.5 w-3.5 shrink-0 text-status-feasible"
                  aria-hidden="true"
                />
                <span>{line}</span>
              </li>
            ))}
          </ul>

          {selectedOption.reason_codes.length > 0 ? (
            <div className="flex flex-wrap items-center gap-1.5 border-t border-hairline pt-3">
              <span className="font-mono text-[11px] uppercase tracking-wider text-ink-muted">
                Constraints / Flags:
              </span>
              {selectedOption.reason_codes.map((code) => (
                <Badge key={code} tone="critical">
                  {code}
                </Badge>
              ))}
            </div>
          ) : null}
        </CardBody>
      </Card>

      {rejectedCandidates.length > 0 ? (
        <Card>
          <CardHeader
            title={`Excluded Infeasible Candidates (${rejectedCandidates.length})`}
            subtitle="Candidates filtered out by hard material, capacity, or deadline feasibility checks."
            action={
              <button
                type="button"
                onClick={() => setShowRejected((prev) => !prev)}
                className="inline-flex items-center gap-1 rounded-sm border border-hairline bg-surface px-2.5 py-1 text-xs font-medium text-ink hover:bg-canvas"
              >
                {showRejected ? (
                  <>
                    Hide <ChevronUp className="h-3.5 w-3.5" />
                  </>
                ) : (
                  <>
                    View Details <ChevronDown className="h-3.5 w-3.5" />
                  </>
                )}
              </button>
            }
          />
          {showRejected ? (
            <CardBody className="space-y-2.5">
              {rejectedCandidates.map((cand, idx) => (
                <div
                  key={`${cand.supplier_id}-${cand.transport_mode}-${idx}`}
                  className="flex flex-col justify-between gap-2 rounded-sm border border-hairline bg-canvas/50 p-3 text-xs sm:flex-row sm:items-center"
                >
                  <div className="flex items-start gap-2">
                    <Info
                      className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-muted"
                      aria-hidden="true"
                    />
                    <div>
                      <p className="font-mono font-semibold text-ink">
                        {cand.supplier_id} · {cand.transport_mode}
                      </p>
                      <p className="mt-0.5 text-ink-muted">{cand.message}</p>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {cand.reason_codes.map((code) => (
                      <Badge key={code} tone="breached">
                        {code}
                      </Badge>
                    ))}
                  </div>
                </div>
              ))}
            </CardBody>
          ) : null}
        </Card>
      ) : null}
    </div>
  );
}
