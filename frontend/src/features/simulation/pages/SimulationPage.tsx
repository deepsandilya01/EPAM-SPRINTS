"use client";

import Link from "next/link";
import { useCallback, useState } from "react";
import { ArrowRight, ChevronDown, ChevronUp, GitBranch, ShieldCheck } from "lucide-react";

import { AffectedOrdersTable } from "@/features/simulation/components/AffectedOrdersTable";
import { DisruptionForm } from "@/features/simulation/components/DisruptionForm";
import { InterventionGauge } from "@/features/simulation/components/InterventionGauge";
import { InventoryDepletionChart } from "@/features/simulation/components/InventoryDepletionChart";
import { TimelineScrubber } from "@/features/simulation/components/TimelineScrubber";
import {
  selectDepletionTimeline,
  selectExecutionState,
  selectLatestResponse,
  selectSelectedTimelineHour,
  selectSessionRuns,
  selectStockoutHour,
} from "@/features/simulation/slices/simulationSelectors";
import { setSelectedTimelineHour } from "@/features/simulation/slices/simulationSlice";
import { Badge } from "@/shared/components/Badge";
import { buttonClasses } from "@/shared/components/Button";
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
import { EmptyState } from "@/shared/components/EmptyState";
import { TableSkeleton } from "@/shared/components/LoadingState";
import { MetricStrip } from "@/shared/components/MetricStrip";
import { PageTransition } from "@/shared/components/Motion";
import { PageHeader } from "@/shared/components/PageHeader";
import { formatDeltaT, formatNumber } from "@/shared/utils/format";
import { useAppDispatch, useAppSelector } from "@/store";

export function SimulationPage() {
  const dispatch = useAppDispatch();
  const executionState = useAppSelector(selectExecutionState);
  const latestResponse = useAppSelector(selectLatestResponse);
  const timeline = useAppSelector(selectDepletionTimeline);
  const selectedHour = useAppSelector(selectSelectedTimelineHour);
  const stockoutHour = useAppSelector(selectStockoutHour);
  const sessionRuns = useAppSelector(selectSessionRuns);
  const graphNodes = useAppSelector((state) => state.dashboard.nodes);
  const [showHistory, setShowHistory] = useState(false);

  const handleSelectHour = useCallback(
    (hour: number) => {
      dispatch(setSelectedTimelineHour(hour));
    },
    [dispatch]
  );

  const isRunning =
    executionState === "validating" || executionState === "running";

  const partTotal = Math.max(
    graphNodes.filter((n) => n.kind === "part" || n.tier === "part").length,
    latestResponse?.impact.affected_parts.length ?? 0,
    1
  );
  const productTotal = Math.max(
    graphNodes.filter((n) => n.kind === "product" || n.tier === "product").length,
    latestResponse?.impact.affected_products.length ?? 0,
    1
  );
  const orderTotal = Math.max(
    graphNodes.filter((n) => n.kind === "order" || n.tier === "order").length,
    latestResponse?.impact.affected_orders.length ?? 0,
    1
  );

  return (
    <PageTransition className="space-y-5">
      <PageHeader
        title="Simulation"
        meta={
          latestResponse && !isRunning ? (
            <span className="tabular-nums">
              {latestResponse.event.supplier_id} ·{" "}
              {latestResponse.event.delay_duration_hours}h
            </span>
          ) : undefined
        }
      />

      <DisruptionForm />

      {isRunning ? (
        <TableSkeleton rows={5} label="Running disruption propagation and inventory simulation…" />
      ) : !latestResponse ? (
        <EmptyState
          icon={<GitBranch className="h-6 w-6" aria-hidden="true" />}
          title="No simulation results"
        />
      ) : (
        <div className="space-y-5">
          {executionState === "failed" ? (
            <div
              role="status"
              className="rounded border border-status-critical-border bg-status-critical-bg px-3.5 py-2 text-xs text-status-critical"
            >
              Latest run failed — showing prior scenario ({latestResponse.event.supplier_id},{" "}
              {latestResponse.event.delay_duration_hours}h).
            </div>
          ) : null}

          <MetricStrip
            items={[
              {
                label: "Origin",
                value: latestResponse.impact.disrupted_supplier,
                detail: `${latestResponse.event.delay_duration_hours}h delay`,
              },
              {
                label: "Impacted",
                value: `${latestResponse.impact.total_affected_nodes} nodes`,
                detail: `${latestResponse.impact.affected_parts.length} parts · ${latestResponse.impact.affected_products.length} products`,
              },
              {
                label: "Stockout",
                value:
                  latestResponse.stockout.stockout_hour !== null
                    ? `Hour ${latestResponse.stockout.stockout_hour.toFixed(1)}`
                    : "None",
                detail:
                  latestResponse.critical_part?.part_id ??
                  latestResponse.stockout.part_id,
              },
              {
                label: "Intervention",
                value: (
                  <span className="inline-flex items-center gap-2">
                    <span>{formatDeltaT(latestResponse.intervention.delta_t_hours)}</span>
                    <Badge
                      tone={
                        latestResponse.intervention.status === "FEASIBLE"
                          ? "feasible"
                          : latestResponse.intervention.status === "CRITICAL"
                            ? "critical"
                            : "breached"
                      }
                    >
                      {latestResponse.intervention.status}
                    </Badge>
                  </span>
                ),
                detail: `${latestResponse.stockout.total_breached} breached orders`,
              },
            ]}
          />

          {/* Visual Blast-Radius Breakdown & Single Recovery Action */}
          <Card>
            <CardHeader
              title="Blast Radius"
              action={
                <div className="flex flex-wrap items-center gap-2">
                  <Link
                    href="/overview"
                    className={buttonClasses({ variant: "secondary", size: "sm" })}
                  >
                    Network
                  </Link>
                  <Link
                    href="/recovery"
                    className={buttonClasses({ variant: "primary", size: "sm" })}
                  >
                    <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
                    Optimize Recovery
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </div>
              }
            />
            <CardBody>
              {latestResponse.impact.total_affected_nodes === 0 ? (
                <EmptyState title="Zero downstream nodes affected" />
              ) : (
                <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                  {[
                    {
                      label: "Parts",
                      items: latestResponse.impact.affected_parts,
                      total: partTotal,
                      renderTone: (id: string) =>
                        id === latestResponse.critical_part?.part_id
                          ? ("breached" as const)
                          : ("critical" as const),
                    },
                    {
                      label: "Products",
                      items: latestResponse.impact.affected_products,
                      total: productTotal,
                      renderTone: () => "critical" as const,
                    },
                    {
                      label: "Orders",
                      items: latestResponse.impact.affected_orders,
                      total: orderTotal,
                      renderTone: (id: string) => {
                        const isBreached =
                          latestResponse.intervention.affected_order_ids.includes(id) ||
                          latestResponse.stockout.breached_orders.some(
                            (b) => b.order_id === id && b.will_fail
                          );
                        return isBreached
                          ? ("breached" as const)
                          : ("neutral" as const);
                      },
                    },
                  ].map((group) => {
                    const ratio = Math.min(
                      100,
                      Math.round((group.items.length / group.total) * 100)
                    );
                    return (
                      <div
                        key={group.label}
                        className="space-y-2.5 rounded border border-hairline bg-canvas/50 p-3.5"
                      >
                        <div className="flex items-center justify-between text-xs tabular-nums">
                          <span className="font-medium text-ink">{group.label}</span>
                          <span className="text-ink-muted">
                            {group.items.length} / {group.total}
                          </span>
                        </div>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-subtle">
                          <div
                            className="h-full bg-signal-orange"
                            style={{ width: `${ratio}%` }}
                          />
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {group.items.length > 0 ? (
                            group.items.map((id) => (
                              <Badge key={id} tone={group.renderTone(id)}>
                                {id}
                              </Badge>
                            ))
                          ) : (
                            <span className="text-[11px] text-ink-muted">None</span>
                          )}
                        </div>
                      </div>
                    );
                  })}
                </div>
              )}
            </CardBody>
          </Card>

          <InventoryDepletionChart
            timeline={timeline}
            selectedHour={selectedHour}
            stockoutHour={stockoutHour}
            partId={
              latestResponse.critical_part?.part_id ?? latestResponse.stockout.part_id
            }
            delayHours={latestResponse.event.delay_duration_hours}
            onSelectHour={handleSelectHour}
          />

          <TimelineScrubber />

          <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
            <div className="xl:col-span-5">
              <InterventionGauge intervention={latestResponse.intervention} />
            </div>
            <div className="xl:col-span-7">
              <AffectedOrdersTable
                simulation={latestResponse}
                graphNodes={graphNodes}
              />
            </div>
          </div>
        </div>
      )}

      {sessionRuns.length > 0 ? (
        <Card>
          <CardHeader
            title={`History (${sessionRuns.length})`}
            action={
              <button
                type="button"
                aria-expanded={showHistory}
                onClick={() => setShowHistory((prev) => !prev)}
                className={buttonClasses({ variant: "secondary", size: "sm" })}
              >
                {showHistory ? (
                  <>
                    Hide <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                  </>
                ) : (
                  <>
                    Show <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                  </>
                )}
              </button>
            }
          />
          {showHistory ? (
            <CardBody className="p-0">
              <TableContainer label="Session history" className="rounded-none border-0">
                <Table>
                  <TableHead>
                    <tr>
                      <TableHeaderCell>Supplier</TableHeaderCell>
                      <TableHeaderCell>Type</TableHeaderCell>
                      <TableHeaderCell align="right">Delay</TableHeaderCell>
                      <TableHeaderCell align="right">Stockout</TableHeaderCell>
                      <TableHeaderCell align="right">Additional Margin</TableHeaderCell>
                      <TableHeaderCell>Status</TableHeaderCell>
                      <TableHeaderCell align="right">Breached</TableHeaderCell>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {sessionRuns.map((run) => (
                      <TableRow key={run.event.event_id}>
                        <TableCell mono className="font-medium">
                          {run.event.supplier_id}
                        </TableCell>
                        <TableCell className="text-ink-secondary">
                          {run.event.disruption_type}
                        </TableCell>
                        <TableCell numeric>
                          {run.event.delay_duration_hours.toFixed(1)}h
                        </TableCell>
                        <TableCell numeric>
                          {run.stockout.stockout_hour !== null
                            ? `${formatNumber(run.stockout.stockout_hour)}h`
                            : "None"}
                        </TableCell>
                        <TableCell numeric>
                          {formatDeltaT(run.intervention.delta_t_hours)}
                        </TableCell>
                        <TableCell>
                          <Badge
                            tone={
                              run.intervention.status === "FEASIBLE"
                                ? "feasible"
                                : run.intervention.status === "CRITICAL"
                                  ? "critical"
                                  : "breached"
                            }
                          >
                            {run.intervention.status}
                          </Badge>
                        </TableCell>
                        <TableCell numeric>{run.stockout.total_breached}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
            </CardBody>
          ) : null}
        </Card>
      ) : null}
    </PageTransition>
  );
}
