"use client";

import { useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  Network,
  Play,
  RotateCcw,
  Upload,
} from "lucide-react";

import { useAuth } from "@/features/auth/AuthProvider";
import { OperationalRadialGauge } from "@/features/dashboard/components/OperationalRadialGauge";
import { StockCoverageChart } from "@/features/dashboard/components/StockCoverageChart";
import {
  fetchBackendHealthThunk,
  fetchBackendReadinessThunk,
  fetchSupplyChainGraphThunk,
  resetGraphThunk,
} from "@/features/dashboard/slices/dashboardSlice";
import {
  selectDeltaT,
  selectExecutionState,
  selectInterventionStatus,
  selectLatestResponse,
  selectSessionRuns,
  selectStockoutHour,
} from "@/features/simulation/slices/simulationSelectors";
import {
  resetSimulationState,
  runBenchmarkSimulationThunk,
  runDisruptionSimulationThunk,
} from "@/features/simulation/slices/simulationSlice";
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
import {
  DashboardSkeleton,
  ErrorAlert,
} from "@/shared/components/LoadingState";
import {
  AnimatedNumber,
  PageTransition,
  StaggerGroup,
  StaggerItem,
} from "@/shared/components/Motion";
import { StatusIndicator } from "@/shared/components/StatusIndicator";
import { cn, formatDeltaT, formatNumber } from "@/shared/utils/format";
import {
  getPartDailyBurn,
  getPartDaysOfSupply,
  getPartStockUnits,
} from "@/shared/utils/inventory";
import { hasCanonicalBenchmarkInputs } from "@/shared/utils/suppliers";
import { useAppDispatch, useAppSelector } from "@/store";

function getGreeting(): string {
  const hour = new Date().getHours();
  if (hour < 12) return "Good morning";
  if (hour < 17) return "Good afternoon";
  return "Good evening";
}

export function DashboardPage() {
  const dispatch = useAppDispatch();
  const { canPlan, role, isAuthEnabled } = useAuth();
  const {
    nodes,
    edges,
    connectionStatus,
    hasLoadedGraph,
    graphLoading,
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

  const [chartFilter, setChartFilter] = useState<"all" | "low" | "healthy">("all");

  const supplierNodes = useMemo(
    () => nodes.filter((n) => n.kind === "supplier" || n.tier === "supplier"),
    [nodes]
  );
  const partNodes = useMemo(
    () => nodes.filter((n) => n.kind === "part" || n.tier === "part"),
    [nodes]
  );
  const productNodes = useMemo(
    () => nodes.filter((n) => n.kind === "product" || n.tier === "product"),
    [nodes]
  );
  const orderNodes = useMemo(
    () => nodes.filter((n) => n.kind === "order" || n.tier === "order"),
    [nodes]
  );

  const totalInventoryUnits = useMemo(
    () => partNodes.reduce((acc, p) => acc + getPartStockUnits(p), 0),
    [partNodes]
  );

  const lowStockParts = useMemo(
    () => partNodes.filter((p) => getPartDaysOfSupply(p) < 2.0),
    [partNodes]
  );

  const totalDailyBurn = useMemo(
    () => Math.round(partNodes.reduce((acc, p) => acc + getPartDailyBurn(p), 0)),
    [partNodes]
  );

  const totalOrderUnits = useMemo(
    () => orderNodes.reduce((acc, o) => acc + (Number(o.quantity) || 0), 0),
    [orderNodes]
  );

  const avgRecoveryHours = useMemo(() => {
    if (supplierNodes.length === 0) return 0;
    return (
      supplierNodes.reduce(
        (acc, s) => acc + (Number(s.recovery_lead_time_hours) || 0),
        0
      ) / supplierNodes.length
    );
  }, [supplierNodes]);

  const canonicalBenchmarkAvailable = hasCanonicalBenchmarkInputs(nodes);
  const latestRunIsBenchmark = useAppSelector(
    (state) => state.simulation.latestRunIsBenchmark
  );
  const firstSupplierId = supplierNodes[0]?.id ?? null;
  const isRunning = executionState === "running" || executionState === "validating";
  const isInitialLoading = graphLoading && !hasLoadedGraph;
  const isBackendOffline = connectionStatus === "disconnected" && nodes.length === 0;
  const isEmptyDataset =
    hasLoadedGraph && connectionStatus === "connected" && nodes.length === 0;

  const uppercaseDate = useMemo(
    () =>
      new Intl.DateTimeFormat("en-US", {
        weekday: "long",
        month: "long",
        day: "numeric",
      })
        .format(new Date())
        .toUpperCase(),
    []
  );

  const handleRestoreBaseline = () => {
    void dispatch(resetGraphThunk()).then(() => {
      void dispatch(fetchBackendHealthThunk());
    });
  };

  const handleRetrySync = () => {
    void dispatch(fetchBackendHealthThunk());
    void dispatch(fetchBackendReadinessThunk());
    void dispatch(fetchSupplyChainGraphThunk());
  };

  const handleTriggerOrClearSimulation = () => {
    if (latestResponse) {
      dispatch(resetSimulationState());
      return;
    }
    if (canonicalBenchmarkAvailable) {
      void dispatch(runBenchmarkSimulationThunk());
    } else if (firstSupplierId) {
      void dispatch(
        runDisruptionSimulationThunk({
          supplier_id: firstSupplierId,
          delay_duration_hours: 8,
          disruption_type: "SUPPLIER_DELAY",
        })
      );
    }
  };

  const gaugeData = useMemo(() => {
    if (latestResponse) {
      const margin = latestResponse.intervention.delta_t_hours ?? 0;
      const horizon = Math.max(
        latestResponse.intervention.stockout_hour ?? 0,
        latestResponse.intervention.recovery_lead_time_hours,
        1
      );
      const pct = latestResponse.intervention.is_feasible
        ? Math.min(100, Math.max(18, Math.round((margin / horizon) * 100 + 48)))
        : Math.max(
          8,
          Math.round(((latestResponse.intervention.stockout_hour ?? 0) / horizon) * 45)
        );
      const tone: "feasible" | "warning" | "danger" =
        interventionStatus === "BREACHED"
          ? "danger"
          : interventionStatus === "CRITICAL"
            ? "warning"
            : "feasible";
      return {
        percent: pct,
        headline: formatDeltaT(deltaT),
        sublabel: latestResponse.intervention.is_feasible
          ? "Action window open"
          : "Window breached",
        statusLabel: interventionStatus ?? "SIMULATION ACTIVE",
        tone,
        stats: [
          {
            label: "Recovery lead",
            value: `${formatNumber(latestResponse.intervention.recovery_lead_time_hours)}h`,
          },
          {
            label: "Stockout",
            value: stockoutHour !== null ? `${formatNumber(stockoutHour)}h` : "None",
          },
          {
            label: "Orders at risk",
            value: `${latestResponse.stockout.total_breached}/${orderNodes.length}`,
          },
        ],
      };
    }

    const healthyParts = Math.max(0, partNodes.length - lowStockParts.length);
    const pct =
      partNodes.length > 0 ? Math.round((healthyParts / partNodes.length) * 100) : 0;
    const minDays =
      partNodes.length > 0
        ? Math.min(...partNodes.map((p) => getPartDaysOfSupply(p)))
        : 0;
    const avgDays =
      partNodes.length > 0
        ? partNodes.reduce((a, p) => a + getPartDaysOfSupply(p), 0) /
        partNodes.length
        : 0;

    return {
      percent: pct,
      headline: `${pct}%`,
      sublabel: `${healthyParts} of ${partNodes.length} SKUs >= 2.0d target`,
      statusLabel: lowStockParts.length > 0 ? "WATCH BUFFER" : "NOMINAL",
      tone: (lowStockParts.length > 0 ? "warning" : "feasible") as
        | "feasible"
        | "warning",
      stats: [
        { label: "Min buffer", value: `${minDays.toFixed(2)}d` },
        { label: "Avg supply", value: `${avgDays.toFixed(1)}d` },
        { label: "Open demand", value: `${totalOrderUnits.toLocaleString()}u` },
      ],
    };
  }, [
    deltaT,
    interventionStatus,
    latestResponse,
    lowStockParts.length,
    orderNodes.length,
    partNodes,
    stockoutHour,
    totalOrderUnits,
  ]);

  const sparkPath = useMemo(() => {
    const vals =
      partNodes.length > 0
        ? partNodes.slice(0, 10).map((p) => Math.max(4, getPartDailyBurn(p)))
        : [10, 20, 15, 25];
    const maxV = Math.max(...vals, 1);
    const pts = vals.map((v, i) => {
      const x = (i / Math.max(1, vals.length - 1)) * 220;
      const y = 34 - (v / maxV) * 26;
      return `${i === 0 ? "M" : "L"}${x.toFixed(1)},${y.toFixed(1)}`;
    });
    return {
      line: pts.join(" "),
      area: `${pts.join(" ")} L220,38 L0,38 Z`,
    };
  }, [partNodes]);

  const orderSplit = useMemo(() => {
    const total = Math.max(orderNodes.length, 1);
    const breached = latestResponse?.stockout.total_breached ?? 0;
    const impactedOnly = Math.max(
      0,
      (latestResponse?.impact.affected_orders.length ?? 0) - breached
    );
    const safe = Math.max(0, orderNodes.length - breached - impactedOnly);
    return {
      safePct: Math.round((safe / total) * 100),
      impactPct: Math.round((impactedOnly / total) * 100),
      breachPct: Math.round((breached / total) * 100),
      breached,
      impactedOnly,
      safe,
    };
  }, [latestResponse, orderNodes.length]);

  const impactDistribution = useMemo(
    () =>
      latestResponse
        ? [
          {
            label: "Parts",
            affected: latestResponse.impact.affected_parts.length,
            breached: latestResponse.critical_part ? 1 : 0,
            total: Math.max(partNodes.length, latestResponse.impact.affected_parts.length, 1),
          },
          {
            label: "Products",
            affected: latestResponse.impact.affected_products.length,
            breached: 0,
            total: Math.max(
              productNodes.length,
              latestResponse.impact.affected_products.length,
              1
            ),
          },
          {
            label: "Orders",
            affected: latestResponse.impact.affected_orders.length,
            breached: latestResponse.stockout.total_breached,
            total: Math.max(orderNodes.length, latestResponse.impact.affected_orders.length, 1),
          },
        ]
        : [],
    [latestResponse, orderNodes.length, partNodes.length, productNodes.length]
  );

  const attentionItems = useMemo(() => {
    const items: Array<{
      id: string;
      tone: "danger" | "warning" | "feasible";
      tag: string;
      title: string;
      detail: string;
      href: string;
      actionLabel: string;
    }> = [];

    if (latestResponse) {
      if (latestResponse.stockout.stockout_hour !== null) {
        items.push({
          id: "stockout-risk",
          tone: latestResponse.intervention.is_feasible ? "warning" : "danger",
          tag: "STOCKOUT",
          title: `${latestResponse.critical_part?.part_id ?? latestResponse.stockout.part_id
            } · Stockout ${formatNumber(latestResponse.stockout.stockout_hour)}h`,
          detail: `${latestResponse.event.supplier_id} (${latestResponse.event.delay_duration_hours}h delay)`,
          href: "/simulation",
          actionLabel: "Timeline",
        });
      }

      if (latestResponse.stockout.total_breached > 0) {
        items.push({
          id: "breached-orders",
          tone: "danger",
          tag: "BREACHED",
          title: `${latestResponse.stockout.total_breached} Order${latestResponse.stockout.total_breached === 1 ? "" : "s"
            } Breached`,
          detail: latestResponse.stockout.breached_orders
            .map((o) => o.order_id)
            .join(", "),
          href: "/recovery",
          actionLabel: "Recover",
        });
      }
    }

    if (recoveryResult) {
      items.push({
        id: `recovery-${recoveryResult.plan_id}`,
        tone: recoveryResult.status === "SUCCESS" ? "feasible" : "warning",
        tag: "RECOVERY",
        title: `Plan ${recoveryResult.plan_id} (${recoveryResult.status})`,
        detail: `${recoveryResult.total_feasible_options} feasible CP-SAT option(s) ranked`,
        href: "/recovery",
        actionLabel: "View Plan",
      });
    }

    if (!latestResponse) {
      for (const part of lowStockParts.slice(0, 3)) {
        items.push({
          id: `low-${part.id}`,
          tone: getPartDaysOfSupply(part) < 1 ? "danger" : "warning",
          tag: "LOW BUFFER",
          title: `${part.id} · ${part.name ?? part.label}`,
          detail: `${getPartStockUnits(part)} units remaining · ${getPartDaysOfSupply(part).toFixed(2)}d coverage`,
          href: "/overview",
          actionLabel: "Inspect",
        });
      }
    }

    return items;
  }, [latestResponse, lowStockParts, recoveryResult]);

  return (
    <PageTransition className="space-y-4">
      {/* V40 Unboxed Welcome Header with Reference Provenance & Standard Scenario Action */}
      <div className="flex flex-col gap-3 pb-1 pt-1 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <span className="font-mono text-[10px] font-medium tracking-widest text-ink-secondary">
              {uppercaseDate}
            </span>
            {health?.data_source ? (
              <Badge tone={health.database_backed ? "feasible" : "neutral"}>
                Source: {health.data_source}
              </Badge>
            ) : null}
          </div>
          <h1 className="font-display mt-1 text-2xl font-bold tracking-tight text-ink sm:text-[28px]">
            {getGreeting()}, Operations Lead
          </h1>
          <p className="mt-1 text-xs text-ink-secondary">
            {latestResponse
              ? `${latestResponse.event.supplier_id} disruption (${latestResponse.event.delay_duration_hours}h): ${latestResponse.impact.affected_parts.length} parts affected, ${latestResponse.stockout.total_breached} of ${orderNodes.length} orders breached.`
              : `${nodes.length} supply nodes (${supplierNodes.length} suppliers · ${partNodes.length} parts · ${productNodes.length} products · ${orderNodes.length} orders).`}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {connectionStatus === "connected" && supplierNodes.length === 0 ? (
            <Button
              variant="secondary"
              size="sm"
              onClick={handleRestoreBaseline}
              disabled={!canPlan || graphLoading}
              title={!canPlan ? "Requires Planner or Admin role" : undefined}
              className="rounded-full"
            >
              <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
              Restore Baseline
            </Button>
          ) : null}

          <Link
            href="/overview"
            className={buttonClasses({
              variant: "secondary",
              size: "sm",
              className: "rounded-full px-3.5",
            })}
          >
            <Network className="h-3.5 w-3.5" aria-hidden="true" />
            Supply Chain Overview
          </Link>

          <Button
            variant="primary"
            size="sm"
            loading={isRunning}
            disabled={!canPlan || isRunning || connectionStatus !== "connected"}
            title={!canPlan ? `Requires Planner or Admin role (current: ${role})` : undefined}
            onClick={handleTriggerOrClearSimulation}
            className="rounded-full px-4"
          >
            <Play className="h-3.5 w-3.5" aria-hidden="true" />
            {latestResponse ? "Clear Scenario" : "Run Standard Scenario"}
          </Button>
        </div>
      </div>

      {graphError || connectionStatus === "not_ready" ? (
        <ErrorAlert
          title={
            connectionStatus === "not_ready"
              ? `Application Not Ready (${readiness?.error_code ?? "NOT_READY"})`
              : `Backend Error${graphErrorDetails?.code ? ` (${graphErrorDetails.code})` : ""}`
          }
          message={`${readiness?.status === "not_ready" && readiness.error
            ? readiness.error
            : graphError ?? "Database readiness check failed."
            }${graphErrorDetails?.requestId ? ` · Req ${graphErrorDetails.requestId}` : ""}`}
          action={
            <Button variant="secondary" size="sm" onClick={handleRetrySync}>
              Retry Sync
            </Button>
          }
        />
      ) : null}

      {simError ? (
        <ErrorAlert title="Simulation Failed" message={simError.message} />
      ) : null}

      {isInitialLoading ? (
        <DashboardSkeleton label="Loading supply network…" />
      ) : isBackendOffline ? (
        <EmptyState
          icon={<Network className="h-7 w-7 text-status-danger" />}
          title="Backend Unavailable"
          description="Verify PostgreSQL and FastAPI backend service in Settings or retry sync."
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <Button variant="primary" size="sm" onClick={handleRetrySync}>
                Retry Connection
              </Button>
              <Link
                href="/settings"
                className={buttonClasses({ variant: "secondary", size: "sm" })}
              >
                Settings
              </Link>
            </div>
          }
        />
      ) : isEmptyDataset ? (
        <EmptyState
          icon={<Upload className="h-7 w-7" />}
          title="No Supply Data Loaded"
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <Link
                href="/import"
                className={buttonClasses({ variant: "primary", size: "sm" })}
              >
                Data Import
              </Link>
              <Button
                variant="secondary"
                size="sm"
                onClick={handleRestoreBaseline}
                disabled={!canPlan || graphLoading}
                title={!canPlan ? `Requires Planner or Admin role (${isAuthEnabled ? role : "local"})` : undefined}
              >
                Restore Baseline
              </Button>
            </div>
          }
        />
      ) : (
        <>
          {/* V40 ROW 1: Hero Network Stock/Depletion Curve (8-Col) + Intervention Window Target (4-Col) */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <Card className="lg:col-span-8">
              <CardBody className="space-y-3.5 p-5">
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <p className="font-mono text-[10px] font-semibold uppercase tracking-wider text-ink-secondary">
                      {latestResponse
                        ? "Disruption Simulation · Depletion & Stockout"
                        : "Inventory Overview · Network Stock Coverage"}
                    </p>
                    <div className="mt-1 flex flex-wrap items-baseline gap-2.5">
                      <span className="font-display text-3xl font-bold tracking-tight text-ink">
                        {latestResponse ? (
                          stockoutHour !== null ? (
                            `Hour ${formatNumber(stockoutHour)}`
                          ) : (
                            "No Stockout"
                          )
                        ) : (
                          <AnimatedNumber value={totalInventoryUnits} suffix=" u" />
                        )}
                      </span>
                      {latestResponse ? (
                        <Badge tone="critical">
                          {latestResponse.critical_part?.part_id ??
                            latestResponse.stockout.part_id}{" "}
                          · {nodes.length} Nodes
                        </Badge>
                      ) : (
                        <Badge tone={lowStockParts.length > 0 ? "critical" : "feasible"}>
                          -{totalDailyBurn}u / day burn
                        </Badge>
                      )}
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center gap-1.5">
                    <Link
                      href="/simulation"
                      className={buttonClasses({
                        variant: "secondary",
                        size: "sm",
                        className: "rounded-full",
                      })}
                    >
                      Simulation
                    </Link>
                    <Link
                      href="/recovery"
                      className={buttonClasses({
                        variant: "secondary",
                        size: "sm",
                        className: "rounded-full",
                      })}
                    >
                      Recovery
                    </Link>
                    <Link
                      href="/import"
                      className={buttonClasses({
                        variant: "secondary",
                        size: "sm",
                        className: "rounded-full",
                      })}
                    >
                      Import
                    </Link>
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-1.5 border-b border-hairline pb-3">
                  {(
                    [
                      { id: "all", label: `All Parts (${partNodes.length})` },
                      { id: "low", label: `Low Buffer (${lowStockParts.length})` },
                      {
                        id: "healthy",
                        label: `Healthy (${partNodes.length - lowStockParts.length})`,
                      },
                    ] as const
                  ).map((chip) => (
                    <button
                      key={chip.id}
                      type="button"
                      onClick={() => setChartFilter(chip.id)}
                      className={cn(
                        "rounded-full border px-2.5 py-1 text-[11px] font-medium transition-colors",
                        chartFilter === chip.id
                          ? "border-hairline-strong bg-elevated text-ink shadow-sm"
                          : "border-transparent bg-transparent text-ink-secondary hover:bg-elevated/60 hover:text-ink"
                      )}
                    >
                      {chip.label}
                    </button>
                  ))}
                </div>

                <StockCoverageChart
                  partNodes={partNodes}
                  depletionTimeline={latestResponse?.depletion_timeline ?? []}
                  criticalPartId={
                    latestResponse?.critical_part?.part_id ??
                    latestResponse?.stockout.part_id
                  }
                  stockoutHour={stockoutHour}
                  filterTier={chartFilter}
                />
              </CardBody>
            </Card>

            <Card className="lg:col-span-4">
              <CardHeader
                title={latestResponse ? "Intervention Window" : "Buffer Target"}
                helpText="ΔT = T_stockout − T_current − t_recovery"
                action={
                  latestResponse ? (
                    <Badge tone="neutral">
                      {latestRunIsBenchmark ? "Standard Disruption Scenario" : "Custom"}
                    </Badge>
                  ) : null
                }
              />
              <CardBody className="flex h-[calc(100%-52px)] flex-col justify-between p-5">
                <OperationalRadialGauge
                  percent={gaugeData.percent}
                  headline={gaugeData.headline}
                  sublabel={gaugeData.sublabel}
                  statusLabel={gaugeData.statusLabel}
                  tone={gaugeData.tone}
                  stats={gaugeData.stats}
                />
              </CardBody>
            </Card>
          </div>

          {/* V40 ROW 2: 3 Essential Metric Cards (Low Stock / Impact Distribution / Orders at Risk) */}
          <StaggerGroup className="grid grid-cols-1 gap-4 md:grid-cols-3">
            <StaggerItem>
              <Link
                href="/overview"
                className="flex h-full flex-col justify-between rounded-xl border border-hairline bg-surface p-4 shadow-card transition-colors hover:border-hairline-strong"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-ink-secondary">
                    BOM Parts & Stock Buffer
                  </span>
                  <Badge tone={lowStockParts.length > 0 ? "critical" : "feasible"}>
                    {lowStockParts.length} low buffer
                  </Badge>
                </div>

                <div className="mt-2 font-display text-2xl font-bold text-ink">
                  <AnimatedNumber value={partNodes.length} />{" "}
                  <span className="text-xs font-normal text-ink-secondary">parts</span>
                </div>

                <svg viewBox="0 0 220 40" className="my-2 h-10 w-full overflow-visible" aria-hidden="true">
                  <defs>
                    <linearGradient id="sparkLowGrad" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor="var(--color-signal-orange)" stopOpacity="0.22" />
                      <stop offset="100%" stopColor="var(--color-signal-orange)" stopOpacity="0" />
                    </linearGradient>
                  </defs>
                  <path d={sparkPath.area} fill="url(#sparkLowGrad)" />
                  <path
                    d={sparkPath.line}
                    fill="none"
                    stroke="var(--color-signal-orange)"
                    strokeWidth="2"
                    strokeLinecap="round"
                  />
                </svg>

                <p className="text-[11px] text-ink-secondary">
                  {totalInventoryUnits.toLocaleString()}u on hand · Critical:{" "}
                  <span className="font-mono text-ink">{lowStockParts[0]?.id ?? "None"}</span>
                </p>
              </Link>
            </StaggerItem>

            <StaggerItem>
              <Link
                href="/simulation"
                className="flex h-full flex-col justify-between rounded-xl border border-hairline bg-surface p-4 shadow-card transition-colors hover:border-hairline-strong"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-ink-secondary">
                    {latestResponse ? "Impact Distribution" : "Network Structure"}
                  </span>
                  <Badge tone={latestResponse ? "critical" : "feasible"}>
                    {latestResponse
                      ? `${latestResponse.impact.total_affected_nodes} affected`
                      : `${nodes.length} nodes`}
                  </Badge>
                </div>

                {latestResponse ? (
                  <div className="my-2 space-y-2">
                    {impactDistribution.map((row) => {
                      const breachPct = Math.round((row.breached / row.total) * 100);
                      const warnPct = Math.round(
                        (Math.max(0, row.affected - row.breached) / row.total) * 100
                      );
                      return (
                        <div key={row.label} className="space-y-1">
                          <div className="flex justify-between font-mono text-[10px] text-ink-secondary">
                            <span className="font-medium text-ink">{row.label}</span>
                            <span>
                              {row.affected}/{row.total}
                              {row.breached > 0 ? ` (${row.breached} breached)` : ""}
                            </span>
                          </div>
                          <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-subtle">
                            {breachPct > 0 ? (
                              <div
                                className="h-full bg-status-danger"
                                style={{ width: `${breachPct}%` }}
                              />
                            ) : null}
                            {warnPct > 0 ? (
                              <div
                                className="h-full bg-signal-orange"
                                style={{ width: `${warnPct}%` }}
                              />
                            ) : null}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                ) : (
                  <>
                    <div className="mt-2 font-display text-2xl font-bold text-ink">
                      {supplierNodes.length}{" "}
                      <span className="text-xs font-normal text-ink-secondary">
                        suppliers · {edges.length} links
                      </span>
                    </div>
                    <div className="my-4 h-1.5 w-full overflow-hidden rounded-full bg-subtle">
                      <div className="h-full w-full rounded-full bg-status-feasible" />
                    </div>
                    <p className="text-[11px] text-ink-secondary">
                      {productNodes.length} finished products · Avg{" "}
                      <span className="font-mono text-ink">
                        {avgRecoveryHours.toFixed(1)}h
                      </span>{" "}
                      lead
                    </p>
                  </>
                )}
              </Link>
            </StaggerItem>

            <StaggerItem>
              <Link
                href="/recovery"
                className="flex h-full flex-col justify-between rounded-xl border border-hairline bg-surface p-4 shadow-card transition-colors hover:border-hairline-strong"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-xs font-medium text-ink-secondary">
                    Orders at Risk
                  </span>
                  <Badge tone={orderSplit.breached > 0 ? "breached" : "neutral"}>
                    {orderSplit.breached > 0
                      ? `${orderSplit.breached} breached`
                      : `${totalOrderUnits.toLocaleString()} units`}
                  </Badge>
                </div>

                <div className="mt-2 font-display text-2xl font-bold text-ink">
                  <span className="font-mono tabular-nums">
                    {latestResponse
                      ? `${orderSplit.breached} / ${orderNodes.length}`
                      : orderNodes.length}
                  </span>
                </div>

                <div className="my-4 flex h-2 w-full overflow-hidden rounded-full bg-subtle">
                  {orderSplit.safePct > 0 ? (
                    <div
                      className="h-full bg-status-feasible"
                      style={{ width: `${orderSplit.safePct}%` }}
                    />
                  ) : null}
                  {orderSplit.impactPct > 0 ? (
                    <div
                      className="h-full bg-signal-orange"
                      style={{ width: `${orderSplit.impactPct}%` }}
                    />
                  ) : null}
                  {orderSplit.breachPct > 0 ? (
                    <div
                      className="h-full bg-status-danger"
                      style={{ width: `${orderSplit.breachPct}%` }}
                    />
                  ) : null}
                </div>

                <p className="text-[11px] text-ink-secondary">
                  {orderSplit.safe} safe · {orderSplit.impactedOnly} downstream ·{" "}
                  {orderSplit.breached} breached
                </p>
              </Link>
            </StaggerItem>
          </StaggerGroup>

          {/* Operational Attention & Alerts */}
          <Card>
            <CardHeader
              title="Operational Attention"
              action={
                <Link
                  href="/simulation"
                  className="inline-flex items-center gap-1 text-xs font-medium text-ink hover:underline"
                >
                  Simulation Workbench
                  <ArrowRight className="h-3 w-3" aria-hidden="true" />
                </Link>
              }
            />
            <CardBody className="divide-y divide-hairline p-0">
              {attentionItems.length === 0 ? (
                <div className="px-4 py-5 text-xs text-ink-secondary">
                  No active stockout or order breach alerts.
                </div>
              ) : (
                attentionItems.map((item) => (
                  <div
                    key={item.id}
                    className="flex flex-wrap items-center justify-between gap-2 px-4 py-2.5 transition-colors hover:bg-subtle-hover/40"
                  >
                    <div className="min-w-0 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <StatusIndicator tone={item.tone} label={item.tag} />
                        <span className="text-xs font-semibold text-ink">
                          {item.title}
                        </span>
                      </div>
                      <p className="mt-0.5 truncate text-[11px] text-ink-secondary">
                        {item.detail}
                      </p>
                    </div>
                    <Link
                      href={item.href}
                      className={buttonClasses({
                        variant: "secondary",
                        size: "sm",
                        className: "rounded-full",
                      })}
                    >
                      {item.actionLabel}
                    </Link>
                  </div>
                ))
              )}
            </CardBody>
          </Card>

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
    </PageTransition>
  );
}
