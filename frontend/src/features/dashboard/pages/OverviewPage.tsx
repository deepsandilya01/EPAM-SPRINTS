"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Activity, ChevronDown, ChevronUp, Network, RotateCcw, Upload, X } from "lucide-react";

import {
  fetchBackendHealthThunk,
  fetchBackendReadinessThunk,
  fetchSupplyChainGraphThunk,
  resetGraphThunk,
} from "@/features/dashboard/slices/dashboardSlice";
import { useAuth } from "@/features/auth/AuthProvider";
import { SupplyChainGraph } from "@/features/dashboard/components/SupplyChainGraph";
import {
  selectExecutionState,
  selectLatestResponse,
} from "@/features/simulation/slices/simulationSelectors";
import {
  resetSimulationState,
  runBenchmarkSimulationThunk,
  runDisruptionSimulationThunk,
} from "@/features/simulation/slices/simulationSlice";
import { hasCanonicalBenchmarkInputs } from "@/shared/utils/suppliers";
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
import { SearchInput } from "@/shared/components/FormControls";
import { ErrorAlert, GraphSkeleton } from "@/shared/components/LoadingState";
import { PageTransition } from "@/shared/components/Motion";
import { PageHeader } from "@/shared/components/PageHeader";
import { useAppDispatch, useAppSelector } from "@/store";

type TierFilter = "all" | "supplier" | "part" | "product" | "order";

export function OverviewPage() {
  const dispatch = useAppDispatch();
  const { canPlan, role } = useAuth();
  const {
    nodes,
    edges,
    connectionStatus,
    hasLoadedGraph,
    graphLoading,
    graphError,
    graphErrorDetails,
  } = useAppSelector((state) => state.dashboard);
  const latestResponse = useAppSelector(selectLatestResponse);
  const simExecutionState = useAppSelector(selectExecutionState);
  const isSimulating =
    simExecutionState === "running" || simExecutionState === "validating";
  const canRunBenchmark = hasCanonicalBenchmarkInputs(nodes);
  const firstSupplierId =
    nodes.find((n) => n.kind === "supplier" || n.tier === "supplier")?.id ?? null;

  const handleToggleDisruptionPreview = () => {
    if (latestResponse) {
      dispatch(resetSimulationState());
      return;
    }
    if (canRunBenchmark) {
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

  const [tierFilter, setTierFilter] = useState<TierFilter>("all");
  const [searchQuery, setSearchQuery] = useState("");
  const [selectedNodeId, setSelectedNodeId] = useState<string | null>(null);
  const [showDirectory, setShowDirectory] = useState(false);

  const counts = useMemo(
    () => ({
      all: nodes.length,
      supplier: nodes.filter((n) => n.kind === "supplier" || n.tier === "supplier")
        .length,
      part: nodes.filter((n) => n.kind === "part" || n.tier === "part").length,
      product: nodes.filter((n) => n.kind === "product" || n.tier === "product")
        .length,
      order: nodes.filter((n) => n.kind === "order" || n.tier === "order").length,
    }),
    [nodes]
  );

  const filteredNodes = useMemo(() => {
    const byTier =
      tierFilter === "all"
        ? nodes
        : nodes.filter((n) => n.kind === tierFilter || n.tier === tierFilter);
    const q = searchQuery.trim().toLowerCase();
    if (!q) return byTier;
    return byTier.filter((n) => {
      const hay = [n.id, n.name, n.label, n.location, n.customer, n.product_id]
        .filter(Boolean)
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [nodes, searchQuery, tierFilter]);

  const highlightedNodeIds = useMemo(
    () => new Set(filteredNodes.map((n) => n.id)),
    [filteredNodes]
  );

  const hasSearchOrFilter = tierFilter !== "all" || searchQuery.trim() !== "";
  const isInitialLoading = graphLoading && !hasLoadedGraph;
  const isBackendOffline = connectionStatus === "disconnected" && nodes.length === 0;
  const isEmptyNetwork =
    hasLoadedGraph && connectionStatus === "connected" && nodes.length === 0;

  const handleClearFilters = () => {
    setTierFilter("all");
    setSearchQuery("");
  };

  const handleRetrySync = () => {
    void dispatch(fetchBackendHealthThunk());
    void dispatch(fetchBackendReadinessThunk());
    void dispatch(fetchSupplyChainGraphThunk());
  };

  const handleRestoreBaseline = () => {
    void dispatch(resetGraphThunk()).then(() => {
      void dispatch(fetchBackendHealthThunk());
    });
  };

  const tierTabs: Array<{ key: TierFilter; label: string; count: number }> = [
    { key: "all", label: "All", count: counts.all },
    { key: "supplier", label: "Suppliers", count: counts.supplier },
    { key: "part", label: "Parts", count: counts.part },
    { key: "product", label: "Products", count: counts.product },
    { key: "order", label: "Orders", count: counts.order },
  ];

  return (
    <PageTransition className="space-y-4">
      <PageHeader
        title="Supply Chain"
        meta={
          <span className="tabular-nums">
            {nodes.length} nodes · {edges.length} edges
          </span>
        }
        actions={
          <div className="flex flex-wrap items-center gap-2">
            {nodes.length > 0 && (canRunBenchmark || firstSupplierId) ? (
              <Button
                variant={latestResponse ? "secondary" : "primary"}
                size="sm"
                loading={isSimulating}
                disabled={!canPlan || isSimulating}
                title={!canPlan ? `Requires Planner or Admin role (current: ${role})` : undefined}
                onClick={handleToggleDisruptionPreview}
              >
                <Activity className="h-3.5 w-3.5" aria-hidden="true" />
                {latestResponse ? "Clear Disruption Overlay" : "Simulate Disruption Ripple"}
              </Button>
            ) : null}
            {nodes.length > 0 ? (
              <Button
                variant="secondary"
                size="sm"
                aria-expanded={showDirectory}
                onClick={() => setShowDirectory((prev) => !prev)}
              >
                Directory ({filteredNodes.length})
                {showDirectory ? (
                  <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                )}
              </Button>
            ) : null}
          </div>
        }
      />

      {graphError && nodes.length > 0 ? (
        <ErrorAlert
          title={
            graphErrorDetails?.code
              ? `Sync Warning (${graphErrorDetails.code})`
              : "Sync Warning"
          }
          message={`${graphError}${
            graphErrorDetails?.requestId ? ` · Req ${graphErrorDetails.requestId}` : ""
          }`}
          action={
            <Button variant="secondary" size="sm" onClick={handleRetrySync}>
              Retry Sync
            </Button>
          }
        />
      ) : null}

      {isInitialLoading ? (
        <GraphSkeleton label="Loading supply network graph…" />
      ) : isBackendOffline ? (
        <EmptyState
          icon={<Network className="h-7 w-7 text-status-danger" />}
          title="Backend Offline"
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
      ) : isEmptyNetwork ? (
        <EmptyState
          icon={<Network className="h-7 w-7" />}
          title="Empty Network"
          action={
            <div className="flex flex-wrap justify-center gap-2">
              <Link
                href="/import"
                className={buttonClasses({ variant: "primary", size: "sm" })}
              >
                <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                Import Data
              </Link>
              <Button
                variant="secondary"
                size="sm"
                disabled={!canPlan || graphLoading}
                title={!canPlan ? `Requires Planner or Admin role (current: ${role})` : undefined}
                onClick={handleRestoreBaseline}
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Restore Baseline
              </Button>
            </div>
          }
        />
      ) : (
        <>
          {/* Compact Inline Toolbar: Tier Filters + Search */}
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2.5">
              <div
                className="flex flex-wrap gap-1.5"
                role="group"
                aria-label="Filter graph nodes by tier"
              >
                {tierTabs.map((t) => (
                  <button
                    key={t.key}
                    type="button"
                    aria-pressed={tierFilter === t.key}
                    onClick={() => setTierFilter(t.key)}
                    className={`rounded-lg border px-2.5 py-1 text-xs font-medium tabular-nums transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                      tierFilter === t.key
                        ? "border-accent bg-accent text-accent-ink"
                        : "border-hairline bg-surface text-ink-secondary hover:bg-subtle hover:text-ink"
                    }`}
                  >
                    {t.label} ({t.count})
                  </button>
                ))}
              </div>

              <div className="flex min-w-[220px] flex-1 items-center gap-1.5 sm:max-w-xs">
                <SearchInput
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="Search entity…"
                  aria-label="Search supply chain entities"
                  wrapperClassName="flex-1"
                />
                {hasSearchOrFilter ? (
                  <Button
                    variant="tertiary"
                    size="sm"
                    onClick={handleClearFilters}
                    aria-label="Clear filters"
                  >
                    <X className="h-3.5 w-3.5" aria-hidden="true" />
                  </Button>
                ) : null}
              </div>
            </div>

            {searchQuery.trim() !== "" ? (
              <div className="flex flex-wrap items-center gap-1.5">
                {filteredNodes.length === 0 ? (
                  <p className="text-xs text-ink-muted">
                    No matches for &ldquo;{searchQuery.trim()}&rdquo;{" "}
                    <button
                      type="button"
                      onClick={handleClearFilters}
                      className="font-medium text-ink underline hover:opacity-80"
                    >
                      Clear
                    </button>
                  </p>
                ) : (
                  <>
                    <span className="mr-1 text-[11px] font-medium text-ink-muted">
                      Matches ({filteredNodes.length}):
                    </span>
                    {filteredNodes.slice(0, 8).map((node) => {
                      const isSelected = selectedNodeId === node.id;
                      const tier = node.kind || node.tier;
                      return (
                        <button
                          key={node.id}
                          type="button"
                          onClick={() => setSelectedNodeId(node.id)}
                          className={`inline-flex items-center gap-1.5 rounded border px-2 py-0.5 text-[11px] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                            isSelected
                              ? "border-accent bg-accent text-accent-ink"
                              : "border-hairline bg-surface text-ink hover:border-hairline-strong"
                          }`}
                        >
                          <span className="font-medium">{node.id}</span>
                          <span className={isSelected ? "text-accent-ink/80" : "text-ink-muted"}>
                            {node.name ?? node.label}
                          </span>
                          <span
                            className={`text-[10px] uppercase ${
                              isSelected ? "text-accent-ink/75" : "text-ink-subtle"
                            }`}
                          >
                            {tier}
                          </span>
                        </button>
                      );
                    })}
                    {filteredNodes.length > 8 ? (
                      <button
                        type="button"
                        onClick={() => setShowDirectory(true)}
                        className="text-[11px] font-medium text-ink underline"
                      >
                        +{filteredNodes.length - 8} more
                      </button>
                    ) : null}
                  </>
                )}
              </div>
            ) : null}
          </div>

          <SupplyChainGraph
            nodes={nodes}
            edges={edges}
            simulation={latestResponse}
            selectedNodeId={selectedNodeId}
            onSelectedNodeChange={setSelectedNodeId}
            highlightedNodeIds={highlightedNodeIds}
            filterActive={hasSearchOrFilter}
          />

          {showDirectory ? (
            <Card>
              <CardHeader
                title={`Entities (${filteredNodes.length})`}
                action={
                  <Badge tone="neutral">
                    {filteredNodes.length} of {nodes.length}
                  </Badge>
                }
              />
              <CardBody className="p-0">
                {filteredNodes.length === 0 ? (
                  <div className="p-5">
                    <EmptyState
                      icon={<Network className="h-6 w-6" />}
                      title="No Matching Entities"
                      action={
                        <Button variant="secondary" size="sm" onClick={handleClearFilters}>
                          Reset Filters
                        </Button>
                      }
                    />
                  </div>
                ) : (
                  <TableContainer label="Supply chain entity directory" className="rounded-none border-0">
                    <Table>
                      <TableHead>
                        <tr>
                          <TableHeaderCell>ID</TableHeaderCell>
                          <TableHeaderCell>Tier</TableHeaderCell>
                          <TableHeaderCell>Name</TableHeaderCell>
                          <TableHeaderCell>Parameters</TableHeaderCell>
                          <TableHeaderCell align="right">Inspect</TableHeaderCell>
                        </tr>
                      </TableHead>
                      <TableBody>
                        {filteredNodes.map((node) => {
                          const tier = node.kind || node.tier;
                          const isSelected = selectedNodeId === node.id;
                          return (
                            <TableRow key={node.id} selected={isSelected}>
                              <TableCell mono className="whitespace-nowrap font-medium">
                                {node.id}
                              </TableCell>
                              <TableCell className="whitespace-nowrap capitalize">
                                <Badge tone="neutral">{tier}</Badge>
                              </TableCell>
                              <TableCell>{node.name ?? node.label ?? "—"}</TableCell>
                              <TableCell className="text-ink-muted tabular-nums">
                                {tier === "supplier"
                                  ? `${node.location ?? "—"} · ${node.recovery_lead_time_hours ?? 0}h`
                                  : tier === "part"
                                    ? `${node.initial_stock_units ?? 0} units · ${node.hourly_consumption_units ?? 0}/hr`
                                    : tier === "product"
                                      ? node.parts_needed ?? "—"
                                      : `${node.customer ?? "—"} · ${node.quantity ?? 0}u · ${node.delivery_deadline_hours ?? 0}h`}
                              </TableCell>
                              <TableCell className="text-right">
                                <Button
                                  variant={isSelected ? "primary" : "secondary"}
                                  size="sm"
                                  onClick={() => setSelectedNodeId(node.id)}
                                >
                                  {isSelected ? "Selected" : "Inspect"}
                                </Button>
                              </TableCell>
                            </TableRow>
                          );
                        })}
                      </TableBody>
                    </Table>
                  </TableContainer>
                )}
              </CardBody>
            </Card>
          ) : null}
        </>
      )}
    </PageTransition>
  );
}
