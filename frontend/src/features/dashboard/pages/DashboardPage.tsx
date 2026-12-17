"use client";

import Link from "next/link";
import {
  Activity,
  ArrowRight,
  Boxes,
  Clock,
  Factory,
  Gauge,
  Network,
  Package,
  Play,
  RotateCcw,
  ShieldCheck,
  ShoppingCart,
  Upload,
} from "lucide-react";

import {
  fetchBackendHealthThunk,
  fetchBackendReadinessThunk,
  fetchSupplyChainGraphThunk,
  resetGraphThunk,
} from "@/features/dashboard/slices/dashboardSlice";
import { Badge } from "@/shared/components/Badge";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import { EmptyState } from "@/shared/components/EmptyState";
import { formatDeltaT, formatNumber } from "@/shared/utils/format";
import { hasCanonicalBenchmarkInputs } from "@/shared/utils/suppliers";
import { InterventionGauge } from "@/features/simulation/components/InterventionGauge";
import {
  selectDeltaT,
  selectExecutionState,
  selectInterventionStatus,
  selectLatestResponse,
  selectSessionRuns,
  selectStockoutHour,
} from "@/features/simulation/slices/simulationSelectors";
import { runBenchmarkSimulationThunk } from "@/features/simulation/slices/simulationSlice";
import { Badge } from "@/shared/components/Badge";
import { Button, buttonClasses } from "@/shared/components/Button";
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
import { ErrorAlert, LoadingState } from "@/shared/components/LoadingState";
import { MetricStrip, type MetricItem } from "@/shared/components/MetricStrip";
import { PageHeader } from "@/shared/components/PageHeader";
import { StatusIndicator } from "@/shared/components/StatusIndicator";
import { formatDeltaT, formatNumber } from "@/shared/utils/format";
import { useAppDispatch, useAppSelector } from "@/store";

export function DashboardPage() {
  const dispatch = useAppDispatch();
  const {
    nodes,
    edges,
    connectionStatus,
    health,
    readiness,
    graphError,
    graphErrorDetails,
  } = useAppSelector((state) => state.dashboard);
  const latestResponse = useAppSelector(selectLatestResponse);
  const executionState = useAppSelector(selectExecutionState);
  const stockoutHour = useAppSelector(selectStockoutHour);
  const interventionStatus = useAppSelector(selectInterventionStatus);
  const deltaT = useAppSelector(selectDeltaT);
  const sessionRuns = useAppSelector(selectSessionRuns);
  const simError = useAppSelector((state) => state.simulation.error);
  const recoveryResult = useAppSelector((state) => state.recovery.result);

  const supplierCount = nodes.filter(
    (n) => n.kind === "supplier" || n.tier === "supplier"
  ).length;
  const canonicalBenchmarkAvailable = hasCanonicalBenchmarkInputs(nodes);
  const latestRunIsBenchmark = useAppSelector(
    (state) => state.simulation.latestRunIsBenchmark
  );

  const isRunning = executionState === "running" || executionState === "validating";
  const isInitialLoading = graphLoading && !hasLoadedGraph;
  const isBackendOffline = connectionStatus === "disconnected" && nodes.length === 0;
  const isEmptyDataset =
    hasLoadedGraph && connectionStatus === "connected" && nodes.length === 0;

  const handleRetrySync = () => {
    void dispatch(fetchBackendHealthThunk());
  };

  const handleRestoreBaseline = () => {
    void dispatch(resetGraphThunk()).then(() => {
      void dispatch(fetchBackendHealthThunk());
    });
  };

  const statusTone =
    interventionStatus === "FEASIBLE"
      ? "feasible"
      : interventionStatus === "CRITICAL"
        ? "critical"
        : interventionStatus === "BREACHED"
          ? "breached"
          : "neutral";

  const metrics = [
    {
      label: "Total Suppliers",
      value: nodes.length > 0 ? String(supplierCount) : "—",
      sub:
        nodes.length > 0
          ? `${nodes.length} nodes · ${edges.length} edges loaded`
          : "Awaiting backend graph",
      icon: Factory,
    },
    {
      label: "Affected Parts",
      value: latestResponse
        ? String(latestResponse.impact.affected_parts.length)
        : "—",
      sub: latestResponse
        ? `${latestResponse.impact.affected_parts.join(", ") || "None"}${
            latestResponse.critical_part
              ? ` · Critical: ${latestResponse.critical_part.part_id}`
              : ""
          }`
        : "Run simulation to compute",
      icon: Boxes,
    },
    {
      label: "Affected Products",
      value: latestResponse
        ? String(latestResponse.impact.affected_products.length)
        : "—",
      sub: latestResponse
        ? latestResponse.impact.affected_products.join(", ") || "None"
        : "Run simulation to compute",
      icon: Package,
    },
    {
      label: "Affected Orders",
      value: latestResponse
        ? String(latestResponse.stockout.total_breached)
        : "—",
      sub: latestResponse
        ? `${
            latestResponse.stockout.breached_orders
              .map((o) => o.order_id)
              .join(", ") || "None"
          } · ${latestResponse.impact.affected_orders.length} downstream`
        : "Run simulation to compute",
      icon: ShoppingCart,
    },
    {
      label: "Stockout Prediction",
      value: latestResponse
        ? stockoutHour !== null
          ? `Hour ${formatNumber(stockoutHour)}`
          : "No Stockout"
        : "—",
      sub: latestResponse?.critical_part
        ? `Critical part: ${latestResponse.critical_part.part_id}`
        : "72-hour horizon",
      icon: Clock,
    },
    {
      label: "Intervention Status",
      value: interventionStatus ?? "—",
      sub:
        deltaT !== null
          ? `ΔT = ${formatDeltaT(deltaT)}`
          : "ΔT = T_stockout − T_curr − t_rec",
      icon: Gauge,
    },
    {
      label: "Execution Time",
      value: executionTimeMs !== null ? `${executionTimeMs.toFixed(3)} ms` : "—",
      sub:
        executionTimeMs !== null
          ? executionTimeMs < 25
            ? "Within <25ms pipeline SLA"
            : "Exceeds 25ms SLA"
          : "Pipeline SLA target < 25ms",
      icon: Cpu,
    },
  ];

  return (
    <div className="space-y-6">
      <Card>
        <CardBody className="flex flex-wrap items-center justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="dark">RE:Flow · Team PHOTON</Badge>
              <Badge
                tone={
                  connectionStatus === "connected"
                    ? "feasible"
                    : connectionStatus === "not_ready"
                      ? "critical"
                      : connectionStatus === "disconnected"
                        ? "breached"
                        : "neutral"
                }
              >
                {connectionStatus === "connected"
                  ? `FastAPI v${health?.version ?? "2.0.0"} Ready`
                  : connectionStatus === "not_ready"
                    ? `Backend Not Ready (${readiness?.error_code ?? "DB_UNAVAILABLE"})`
                    : connectionStatus === "disconnected"
                      ? "FastAPI Offline"
                      : "Connecting..."}
              </Badge>
              {health?.data_source ? (
                <Badge tone={health.database_backed ? "feasible" : "neutral"}>
                  Source: {health.data_source}
                </Badge>
              ) : null}
            </span>
          ),
          detail: `${formatNumber(latestResponse.intervention.recovery_lead_time_hours)}h lead time`,
          icon: <Gauge className="h-3.5 w-3.5" aria-hidden="true" />,
        },
        {
          label: "Orders at Risk",
          value: `${latestResponse.stockout.total_breached} / ${orderCount}`,
          detail: `${latestResponse.impact.affected_orders.length} downstream`,
          icon: <ShoppingCart className="h-3.5 w-3.5" aria-hidden="true" />,
        },
      ]
    : [
        {
          label: "Suppliers",
          value: nodes.length > 0 ? supplierCount : "—",
          icon: <Factory className="h-3.5 w-3.5" aria-hidden="true" />,
        },
        {
          label: "Parts",
          value: nodes.length > 0 ? partCount : "—",
          icon: <Boxes className="h-3.5 w-3.5" aria-hidden="true" />,
        },
        {
          label: "Products",
          value: nodes.length > 0 ? productCount : "—",
          icon: <Package className="h-3.5 w-3.5" aria-hidden="true" />,
        },
        {
          label: "Orders",
          value: nodes.length > 0 ? orderCount : "—",
          icon: <ShoppingCart className="h-3.5 w-3.5" aria-hidden="true" />,
        },
      ];

  const attentionItems: Array<{
    id: string;
    tone: "danger" | "warning" | "feasible";
    label: string;
    entity: string;
    href: string;
    actionLabel: string;
  }> = [];

  if (latestResponse) {
    if (latestResponse.stockout.stockout_hour !== null) {
      attentionItems.push({
        id: "stockout-risk",
        tone: latestResponse.intervention.is_feasible ? "warning" : "danger",
        label: `${
          latestResponse.critical_part?.part_id ?? latestResponse.stockout.part_id
        } · Stockout ${formatNumber(latestResponse.stockout.stockout_hour)}h`,
        entity: `${latestResponse.event.supplier_id} (${latestResponse.event.delay_duration_hours}h)`,
        href: "/simulation",
        actionLabel: "Timeline",
      });
    }

    if (latestResponse.stockout.total_breached > 0) {
      attentionItems.push({
        id: "breached-orders",
        tone: "danger",
        label: `${latestResponse.stockout.total_breached} Order${
          latestResponse.stockout.total_breached === 1 ? "" : "s"
        } Breached`,
        entity: latestResponse.stockout.breached_orders
          .map((o) => o.order_id)
          .join(", "),
        href: "/recovery",
        actionLabel: "Recover",
      });
    } else if (latestResponse.stockout.no_stockout) {
      attentionItems.push({
        id: "no-stockout",
        tone: "feasible",
        label: "No Stockout",
        entity: latestResponse.event.supplier_id,
        href: "/overview",
        actionLabel: "Inspect",
      });
    }
  }

  // Timeline proportions strictly from backend values
  const timelineHorizon = latestResponse
    ? Math.max(
        latestResponse.intervention.stockout_hour ?? 0,
        latestResponse.intervention.recovery_lead_time_hours,
        latestResponse.event.delay_duration_hours,
        1
      )
    : 1;
  const recoveryBarPct = latestResponse
    ? Math.min(
        100,
        Math.max(
          0,
          (latestResponse.intervention.recovery_lead_time_hours / timelineHorizon) * 100
        )
      )
    : 0;
  const deltaBarPct =
    latestResponse &&
    latestResponse.intervention.delta_t_hours !== null &&
    latestResponse.intervention.delta_t_hours > 0
      ? Math.min(
          100 - recoveryBarPct,
          (latestResponse.intervention.delta_t_hours / timelineHorizon) * 100
        )
      : 0;

  const impactDistribution = latestResponse
    ? [
        {
          label: "Parts",
          affected: latestResponse.impact.affected_parts.length,
          critical: latestResponse.critical_part ? 1 : 0,
          total: Math.max(partCount, latestResponse.impact.affected_parts.length, 1),
        },
        {
          label: "Products",
          affected: latestResponse.impact.affected_products.length,
          critical: 0,
          total: Math.max(
            productCount,
            latestResponse.impact.affected_products.length,
            1
          ),
        },
        {
          label: "Orders",
          affected: latestResponse.impact.affected_orders.length,
          critical: latestResponse.stockout.total_breached,
          total: Math.max(orderCount, latestResponse.impact.affected_orders.length, 1),
        },
      ]
    : [];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Dashboard"
        actions={
          <>
            {connectionStatus === "connected" && supplierCount === 0 ? (
              <Button
                variant="secondary"
                size="sm"
                onClick={handleRestoreBaseline}
                disabled={graphLoading}
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Restore Baseline
              </Button>
            ) : null}

            <button
              type="button"
              disabled={
                isRunning ||
                connectionStatus !== "connected" ||
                !canonicalBenchmarkAvailable
              }
              title={
                canonicalBenchmarkAvailable
                  ? "Execute canonical 8-hour SUP-01 / PART-05 benchmark"
                  : "Canonical 8-hour benchmark requires SUP-01 and PART-05 in active PostgreSQL data"
              }
              onClick={() => void dispatch(runBenchmarkSimulationThunk())}
            >
              <Play className="h-3.5 w-3.5" aria-hidden="true" />
              Run Benchmark
            </Button>
          </>
        }
      />

      {graphError || connectionStatus === "not_ready" ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-sm border border-status-breached-border bg-status-breached-bg px-4 py-3 text-xs text-status-breached"
        >
          <div>
            <span className="font-semibold">
              {connectionStatus === "not_ready"
                ? `Application Not Ready (${readiness?.error_code ?? "NOT_READY"}): `
                : `Backend Error${graphErrorDetails?.code ? ` (${graphErrorDetails.code})` : ""}: `}
            </span>
            {readiness?.status === "not_ready" && readiness.error
              ? readiness.error
              : graphError}
            {graphErrorDetails?.requestId ? ` · Req ${graphErrorDetails.requestId}` : ""}
          </div>
          <button
            type="button"
            onClick={() => {
              void dispatch(fetchBackendHealthThunk());
              void dispatch(fetchBackendReadinessThunk());
              void dispatch(fetchSupplyChainGraphThunk());
            }}
            className="font-semibold underline hover:opacity-80"
          >
            Retry Sync
          </button>
        </div>
      ) : null}

      {simError ? (
        <ErrorAlert
          title="Simulation Failed"
          message={simError.message}
        />
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <div className="lg:col-span-6">
          <Card className="h-full">
            <CardHeader
              title="Simulation Overview"
              subtitle="Latest supplier disruption event & downstream ripple cascade"
              action={
                latestResponse ? (
                  <div className="flex items-center gap-1.5">
                    <Badge tone="neutral">
                      {latestRunIsBenchmark ? "Canonical 8h Benchmark" : "Standard Simulation"}
                    </Badge>
                    <Badge tone="dark">{latestResponse.event.supplier_id}</Badge>
                  </div>
                ) : null
              }
            />
            <CardBody>
              {!latestResponse ? (
                <EmptyState
                  icon={<Activity className="h-8 w-8" />}
                  title="No Simulation Executed Yet"
                  description="Trigger the canonical 8-hour benchmark above or open Disruption Simulation to inspect ripple impact, depletion curve, and order breaches."
                  action={
                    <Link
                      href="/simulation"
                      className="inline-flex items-center gap-1.5 rounded-sm border border-carbon-950 bg-carbon-950 px-3.5 py-2 text-xs font-medium text-white hover:bg-carbon-800"
                    >
                      Go to Simulation
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  }
                />
                <CardBody className="space-y-4">
                  <div className="flex items-baseline justify-between gap-2 tabular-nums">
                    <div>
                      <span className="text-2xl font-normal tracking-[-0.02em] text-ink">
                        {formatDeltaT(deltaT)}
                      </span>
                      <span className="ml-2 text-xs text-ink-muted">
                        {latestResponse.intervention.is_feasible
                          ? "Action Window Open"
                          : "Window Breached"}
                      </span>
                    </div>
                    <span className="text-xs text-ink-muted">
                      {latestResponse.event.supplier_id} ·{" "}
                      {latestResponse.event.delay_duration_hours}h delay
                    </span>
                  </div>

                  <div className="space-y-2">
                    <div className="flex justify-between text-[11px] text-ink-muted tabular-nums">
                      <span>Now ({formatNumber(latestResponse.intervention.current_hour)}h)</span>
                      <span>
                        Recovery ({formatNumber(latestResponse.intervention.recovery_lead_time_hours)}h)
                      </span>
                      <span>
                        {latestResponse.intervention.stockout_hour !== null
                          ? `Stockout (${formatNumber(latestResponse.intervention.stockout_hour)}h)`
                          : "No Stockout"}
                      </span>
                    </div>

                    <div
                      className="flex h-3.5 w-full overflow-hidden rounded border border-hairline bg-canvas"
                      role="img"
                      aria-label={`Intervention timeline showing ${formatNumber(latestResponse.intervention.recovery_lead_time_hours)}h recovery lead time and ${formatDeltaT(deltaT)} margin`}
                    >
                      <div
                        className="h-full bg-ink"
                        style={{ width: `${recoveryBarPct}%` }}
                      />
                      {deltaBarPct > 0 ? (
                        <div
                          className={`h-full ${
                            interventionStatus === "CRITICAL"
                              ? "bg-signal-orange"
                              : "bg-status-feasible"
                          }`}
                          style={{ width: `${deltaBarPct}%` }}
                        />
                      ) : null}
                    </div>

                    <div className="flex flex-wrap items-center gap-4 text-[11px] text-ink-muted tabular-nums">
                      <span className="inline-flex items-center gap-1.5">
                        <span className="h-2 w-2 rounded-sm bg-ink" />
                        Recovery Lead Time
                      </span>
                      <span className="inline-flex items-center gap-1.5">
                        <span
                          className={`h-2 w-2 rounded-sm ${
                            latestResponse.intervention.is_feasible
                              ? "bg-status-feasible"
                              : "bg-status-danger"
                          }`}
                        />
                        Margin (ΔT)
                      </span>
                    </div>
                  </div>
                </CardBody>
              </Card>

              {/* Visual Impact Distribution */}
              <Card className="lg:col-span-6">
                <CardHeader
                  title="Impact Distribution"
                  action={
                    <Link
                      href="/overview"
                      className="inline-flex items-center gap-1 text-xs font-medium text-ink hover:underline"
                    >
                      Network
                      <ArrowRight className="h-3 w-3" aria-hidden="true" />
                    </Link>
                  }
                />
                <CardBody className="space-y-3.5">
                  {impactDistribution.map((row) => {
                    const criticalPct = Math.round((row.critical / row.total) * 100);
                    const warningCount = Math.max(0, row.affected - row.critical);
                    const warningPct = Math.round((warningCount / row.total) * 100);
                    return (
                      <div key={row.label} className="space-y-1.5">
                        <div className="flex items-center justify-between text-xs tabular-nums">
                          <span className="font-medium text-ink">{row.label}</span>
                          <span className="text-ink-muted">
                            {row.affected} affected / {row.total} total
                            {row.critical > 0 ? ` (${row.critical} breached)` : ""}
                          </span>
                        </div>
                        <div className="flex h-2.5 w-full overflow-hidden rounded bg-subtle">
                          {criticalPct > 0 ? (
                            <div
                              className="h-full bg-status-danger"
                              style={{ width: `${criticalPct}%` }}
                            />
                          ) : null}
                          {warningPct > 0 ? (
                            <div
                              className="h-full bg-signal-orange"
                              style={{ width: `${warningPct}%` }}
                            />
                          ) : null}
                        </div>
                      </div>
                    );
                  })}
                  <div className="flex flex-wrap items-center gap-4 border-t border-hairline pt-2.5 text-[11px] text-ink-muted">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-sm bg-status-danger" />
                      Stockout / Breached
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-sm bg-signal-orange" />
                      Affected Downstream
                    </span>
                    <span className="inline-flex items-center gap-1.5">
                      <span className="h-2 w-2 rounded-sm bg-subtle border border-hairline" />
                      Unaffected
                    </span>
                  </div>
                </CardBody>
              </Card>
            </div>
          ) : (
            <EmptyState
              icon={<Activity className="h-6 w-6" />}
              title="No active simulation"
              action={
                <Link
                  href="/simulation"
                  className={buttonClasses({ variant: "secondary", size: "sm" })}
                >
                  Open Simulation
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </Link>
              }
            />
          )}

          {/* Scannable Operational Attention */}
          {attentionItems.length > 0 ? (
            <div className="divide-y divide-hairline overflow-hidden rounded-md border border-hairline bg-surface">
              {attentionItems.map((item) => (
                <div
                  key={item.id}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3"
                >
                  <div className="flex flex-wrap items-center gap-2.5">
                    <StatusIndicator tone={item.tone} label={item.label} />
                    <Badge tone="neutral">{item.entity}</Badge>
                  </div>
                  <Link
                    href={item.href}
                    className={buttonClasses({ variant: "secondary", size: "sm" })}
                  >
                    {item.actionLabel}
                    <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </div>
              ))}
            </div>
          ) : null}

          {/* Compact Navigation Bar */}
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {[
              { title: "Network", href: "/overview", icon: Network },
              { title: "Simulation", href: "/simulation", icon: Activity },
              {
                title: recoveryResult ? `Recovery (${recoveryResult.plan_id})` : "Recovery",
                href: "/recovery",
                icon: ShieldCheck,
              },
              { title: "Import", href: "/import", icon: Upload },
            ].map((item) => {
              const Icon = item.icon;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className="group flex items-center justify-between rounded-md border border-hairline bg-surface px-4 py-3 text-xs font-medium text-ink transition-colors hover:border-hairline-strong hover:bg-subtle/60 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                >
                  <span className="inline-flex items-center gap-2.5">
                    <Icon className="h-4 w-4 text-ink-secondary group-hover:text-ink" aria-hidden="true" />
                    <span className="truncate">{item.title}</span>
                  </span>
                  <ArrowRight
                    className="h-3.5 w-3.5 text-ink-subtle transition-transform group-hover:translate-x-0.5 group-hover:text-ink"
                    aria-hidden="true"
                  />
                </Link>
              );
            })}
          </div>

          {sessionRuns.length > 0 ? (
            <Card>
              <CardHeader title={`Session Runs (${sessionRuns.length})`} />
              <CardBody className="p-0">
                <TableContainer label="Session simulation log" className="rounded-none border-0">
                  <Table>
                    <TableHead>
                      <tr>
                        <TableHeaderCell>Supplier</TableHeaderCell>
                        <TableHeaderCell>Type</TableHeaderCell>
                        <TableHeaderCell align="right">Delay</TableHeaderCell>
                        <TableHeaderCell align="right">Stockout</TableHeaderCell>
                        <TableHeaderCell align="right">ΔT</TableHeaderCell>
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
                          <TableCell numeric>{run.event.delay_duration_hours}h</TableCell>
                          <TableCell numeric>
                            {run.stockout.stockout_hour !== null
                              ? `${run.stockout.stockout_hour}h`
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
            </Card>
          ) : null}
        </>
      )}
    </div>
  );
}
