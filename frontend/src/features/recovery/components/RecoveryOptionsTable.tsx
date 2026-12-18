"use client";

import { useState } from "react";
import { CheckCircle2, ChevronDown, ChevronUp, Info } from "lucide-react";

import { Badge, type BadgeTone } from "@/shared/components/Badge";
import { Button } from "@/shared/components/Button";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import {
  Table,
  TableBody,
  TableCell,
  TableContainer,
  TableHead,
  TableHeaderCell,
  TableRow,
} from "@/shared/components/DataTable";
import type {
  RankedRecoveryOption,
  RejectedCandidate,
} from "@/shared/types/recovery";
import { cn, formatNumber } from "@/shared/utils/format";
import { describeReasonCode, formatRecoveryLever } from "@/shared/utils/recoveryLabels";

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

  return (
    <div className="space-y-5">
      <Card>
        <CardHeader
          title="Ranked Options"
          action={<Badge tone="neutral">{options.length} Plans</Badge>}
        />
        <CardBody className="p-0">
          <TableContainer
            label="Ranked recovery options"
            className="rounded-none border-0"
          >
            <Table>
              <TableHead>
                <tr>
                  <TableHeaderCell>Rank</TableHeaderCell>
                  <TableHeaderCell>Option</TableHeaderCell>
                  <TableHeaderCell>Status</TableHeaderCell>
                  <TableHeaderCell align="right">Arrival</TableHeaderCell>
                  <TableHeaderCell align="right">Fulfillment</TableHeaderCell>
                  <TableHeaderCell align="right">Cost</TableHeaderCell>
                  <TableHeaderCell align="right">Score</TableHeaderCell>
                  <TableHeaderCell>Orders</TableHeaderCell>
                  <TableHeaderCell align="right">Action</TableHeaderCell>
                </tr>
              </TableHead>
              <TableBody>
                {options.map((option) => {
                  const isSelected = option.option_id === selectedOption.option_id;

                  return (
                    <TableRow
                      key={option.option_id}
                      onClick={() => onSelectOption(option.option_id)}
                      className={cn(
                        "cursor-pointer",
                        isSelected && "bg-accent-soft/60 hover:bg-accent-soft/75"
                      )}
                    >
                      <TableCell mono className="whitespace-nowrap font-medium">
                        <div className="flex items-center gap-1.5">
                          <span>#{option.rank}</span>
                          {option.recommended || option.rank === 1 ? (
                            <Badge tone="feasible">Best</Badge>
                          ) : null}
                        </div>
                      </TableCell>
                      <TableCell>
                        <div className="font-medium text-ink tabular-nums">
                          {option.supplier_id} · {option.transport_mode}
                        </div>
                        <div className="mt-1 flex flex-wrap gap-1">
                          {option.levers.map((lever) => (
                            <span
                              key={lever}
                              className="rounded border border-hairline bg-canvas px-1.5 py-0.5 text-[10px] text-ink-secondary"
                            >
                              {formatRecoveryLever(lever)}
                            </span>
                          ))}
                        </div>
                      </TableCell>
                      <TableCell className="whitespace-nowrap">
                        <Badge tone={getFeasibilityTone(option)}>
                          {option.status}
                        </Badge>
                      </TableCell>
                      <TableCell numeric>
                        {formatNumber(option.expected_arrival_hour)}h
                      </TableCell>
                      <TableCell numeric>
                        {option.units_fulfilled}/{option.units_requested} (
                        {Math.round(option.fulfillment_rate * 100)}%)
                      </TableCell>
                      <TableCell numeric className="font-medium">
                        {formatCurrency(option.total_cost)}
                      </TableCell>
                      <TableCell numeric className="text-ink-secondary">
                        {option.final_score !== undefined &&
                        option.final_score !== null
                          ? option.final_score.toFixed(1)
                          : option.score.toFixed(2)}
                      </TableCell>
                      <TableCell>
                        <div className="flex flex-wrap gap-1">
                          {option.fulfilled_order_ids.map((id) => (
                            <Badge key={id} tone="feasible">
                              {id}
                            </Badge>
                          ))}
                          {option.at_risk_order_ids.map((id) => (
                            <Badge key={id} tone="breached">
                              {id}
                            </Badge>
                          ))}
                        </div>
                      </TableCell>
                      <TableCell className="text-right">
                        <Button
                          type="button"
                          size="sm"
                          variant={isSelected ? "primary" : "secondary"}
                          onClick={(e) => {
                            e.stopPropagation();
                            onSelectOption(option.option_id);
                          }}
                        >
                          {isSelected ? "Selected" : "Select"}
                        </Button>
                      </TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </TableContainer>
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title={`Rationale — #${selectedOption.rank} ${selectedOption.supplier_id} (${selectedOption.transport_mode})`}
          action={
            <div className="flex flex-wrap items-center gap-1.5">
              <Badge tone="neutral">
                Delay {formatNumber(selectedOption.delivery_delay_hours)}h
              </Badge>
              <Badge tone="accent">
                {selectedOption.final_score !== undefined &&
                selectedOption.final_score !== null
                  ? `Score ${selectedOption.final_score.toFixed(1)}/100`
                  : `Score ${selectedOption.score.toFixed(2)}`}
              </Badge>
            </div>
          }
        />
        <CardBody className="space-y-4">
          {selectedOption.cost_score !== undefined &&
          selectedOption.cost_score !== null &&
          selectedOption.delay_score !== undefined &&
          selectedOption.delay_score !== null ? (
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="space-y-1">
                <div className="flex justify-between text-xs tabular-nums">
                  <span className="text-ink-muted">Cost Score</span>
                  <span className="font-medium text-ink">
                    {selectedOption.cost_score.toFixed(1)} / 100
                  </span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-subtle">
                  <div
                    className="h-full bg-ink"
                    style={{ width: `${Math.min(100, Math.max(0, selectedOption.cost_score))}%` }}
                  />
                </div>
              </div>
              <div className="space-y-1">
                <div className="flex justify-between text-xs tabular-nums">
                  <span className="text-ink-muted">Speed Score</span>
                  <span className="font-medium text-ink">
                    {selectedOption.delay_score.toFixed(1)} / 100
                  </span>
                </div>
                <div className="h-1.5 w-full overflow-hidden rounded-full bg-subtle">
                  <div
                    className="h-full bg-signal-blue"
                    style={{ width: `${Math.min(100, Math.max(0, selectedOption.delay_score))}%` }}
                  />
                </div>
              </div>
            </div>
          ) : null}

          {selectedOption.ranking_rationale ? (
            <p className="rounded border border-hairline bg-canvas/70 px-3.5 py-2 text-xs text-ink">
              {selectedOption.ranking_rationale}
            </p>
          ) : null}

          <ul className="space-y-1.5 text-xs text-ink">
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
              {selectedOption.reason_codes.map((code) => {
                const desc = describeReasonCode(code);
                return (
                  <Badge key={code} tone="critical" title={desc.explanation}>
                    {desc.label}
                  </Badge>
                );
              })}
            </div>
          ) : null}
        </CardBody>
      </Card>

      {rejectedCandidates.length > 0 ? (
        <Card>
          <CardHeader
            title={`Excluded Candidates (${rejectedCandidates.length})`}
            action={
              <Button
                type="button"
                variant="secondary"
                size="sm"
                aria-expanded={showRejected}
                onClick={() => setShowRejected((prev) => !prev)}
              >
                {showRejected ? (
                  <>
                    Hide <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                  </>
                ) : (
                  <>
                    Show <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                  </>
                )}
              </Button>
            }
          />
          {showRejected ? (
            <CardBody className="space-y-2">
              {rejectedCandidates.map((cand, idx) => (
                <div
                  key={`${cand.supplier_id}-${cand.transport_mode}-${idx}`}
                  className="flex flex-col justify-between gap-2 rounded border border-hairline bg-canvas/60 p-3 text-xs sm:flex-row sm:items-center"
                >
                  <div className="flex items-start gap-2">
                    <Info
                      className="mt-0.5 h-3.5 w-3.5 shrink-0 text-ink-muted"
                      aria-hidden="true"
                    />
                    <div>
                      <p className="font-medium text-ink tabular-nums">
                        {cand.supplier_id} · {cand.transport_mode}
                      </p>
                      <p className="mt-0.5 text-ink-muted">{cand.message}</p>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {cand.reason_codes.map((code) => {
                      const desc = describeReasonCode(code);
                      return (
                        <Badge key={code} tone="breached" title={desc.explanation}>
                          {desc.label}
                        </Badge>
                      );
                    })}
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
