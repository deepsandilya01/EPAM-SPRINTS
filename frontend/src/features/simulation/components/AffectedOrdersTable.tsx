"use client";

import { useMemo, useRef, useState, type KeyboardEvent } from "react";
import { PackageCheck } from "lucide-react";

import { simulationApi } from "@/features/simulation/services/simulationApi";
import { Badge } from "@/shared/components/Badge";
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
import type { GraphNode } from "@/shared/types/graph";
import type {
  OrderImpactCategory,
  SimulationResponse,
} from "@/shared/types/simulation";
import { cn } from "@/shared/utils/format";

interface AffectedOrdersTableProps {
  simulation: SimulationResponse | null;
  graphNodes: GraphNode[];
}

type OrderFilterTab = "ALL" | OrderImpactCategory;

export function AffectedOrdersTable({
  simulation,
  graphNodes,
}: AffectedOrdersTableProps) {
  const [filter, setFilter] = useState<OrderFilterTab>("ALL");
  const [query, setQuery] = useState("");
  const tabRefs = useRef<Record<string, HTMLButtonElement | null>>({});

  const orderImpacts = useMemo(
    () => simulationApi.deriveOrderImpacts(simulation, graphNodes),
    [simulation, graphNodes]
  );

  const failedCount = orderImpacts.filter((o) => o.category === "FAILED").length;
  const safeCount = orderImpacts.filter((o) => o.category === "SAFE").length;
  const unknownCount = orderImpacts.filter((o) => o.category === "UNKNOWN").length;

  const availableTabs: OrderFilterTab[] = useMemo(() => {
    const base: OrderFilterTab[] = ["ALL", "FAILED", "SAFE"];
    if (unknownCount > 0) base.push("UNKNOWN");
    return base;
  }, [unknownCount]);

  const activeFilter: OrderFilterTab = availableTabs.includes(filter) ? filter : "ALL";

  const visibleOrders = useMemo(() => {
    const byTab =
      activeFilter === "ALL"
        ? orderImpacts
        : orderImpacts.filter((o) => o.category === activeFilter);
    const q = query.trim().toLowerCase();
    if (!q) return byTab;
    return byTab.filter((o) =>
      [o.order_id, o.customer, o.product_id, o.reason]
        .filter(Boolean)
        .some((val) => String(val).toLowerCase().includes(q))
    );
  }, [activeFilter, orderImpacts, query]);

  const handleTabKeyDown = (
    e: KeyboardEvent<HTMLButtonElement>,
    index: number
  ) => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    e.preventDefault();
    const nextIndex =
      e.key === "ArrowRight"
        ? (index + 1) % availableTabs.length
        : (index - 1 + availableTabs.length) % availableTabs.length;
    const nextTab = availableTabs[nextIndex];
    if (nextTab) {
      setFilter(nextTab);
      tabRefs.current[nextTab]?.focus();
    }
  };

  return (
    <Card className="h-full">
      <CardHeader
        title="Affected Orders"
        action={
          simulation ? (
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone="breached">Failed: {failedCount}</Badge>
              <Badge tone="feasible">Safe: {safeCount}</Badge>
              {unknownCount > 0 ? (
                <Badge tone="neutral">Unknown: {unknownCount}</Badge>
              ) : null}
            </div>
          ) : null
        }
      />
      <CardBody>
        {!simulation ? (
          <EmptyState
            icon={<PackageCheck className="h-6 w-6" aria-hidden="true" />}
            title="No Order Data"
          />
        ) : orderImpacts.length === 0 ? (
          <EmptyState
            icon={<PackageCheck className="h-6 w-6" aria-hidden="true" />}
            title="Zero Affected Orders"
          />
        ) : (
          <div className="space-y-4">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
              <div
                className="flex items-center gap-1 overflow-x-auto border-b border-hairline"
                role="tablist"
                aria-label="Filter affected orders"
              >
                {availableTabs.map((tab, idx) => {
                  const count =
                    tab === "ALL"
                      ? orderImpacts.length
                      : tab === "FAILED"
                        ? failedCount
                        : tab === "SAFE"
                          ? safeCount
                          : unknownCount;
                  const isSelected = activeFilter === tab;

                  return (
                    <button
                      key={tab}
                      ref={(el) => {
                        tabRefs.current[tab] = el;
                      }}
                      type="button"
                      role="tab"
                      aria-selected={isSelected}
                      tabIndex={isSelected ? 0 : -1}
                      onClick={() => setFilter(tab)}
                      onKeyDown={(e) => handleTabKeyDown(e, idx)}
                      className={cn(
                        "relative shrink-0 px-3 py-2 text-xs font-medium transition-colors tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent",
                        isSelected
                          ? "text-accent after:absolute after:inset-x-0 after:bottom-0 after:border-b-2 after:border-accent"
                          : "text-ink-muted hover:text-ink"
                      )}
                    >
                      {tab} ({count})
                    </button>
                  );
                })}
              </div>

              <div className="w-full sm:w-48">
                <SearchInput
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                  placeholder="Filter orders…"
                  aria-label="Filter affected orders"
                />
              </div>
            </div>

            {visibleOrders.length === 0 ? (
              <EmptyState title="No matching orders" />
            ) : (
              <TableContainer label="Affected customer orders">
                <Table>
                  <TableHead>
                    <tr>
                      <TableHeaderCell>Order</TableHeaderCell>
                      <TableHeaderCell>Customer / Product</TableHeaderCell>
                      <TableHeaderCell>Deadline</TableHeaderCell>
                      <TableHeaderCell>Status</TableHeaderCell>
                      <TableHeaderCell>Reason</TableHeaderCell>
                    </tr>
                  </TableHead>
                  <TableBody>
                    {visibleOrders.map((order) => (
                      <TableRow key={order.order_id}>
                        <TableCell mono className="whitespace-nowrap font-medium">
                          {order.order_id}
                        </TableCell>
                        <TableCell className="text-ink-secondary">
                          {order.customer ? (
                            <span>
                              <span className="font-medium text-ink">
                                {order.customer}
                              </span>
                              {order.product_id ? ` · ${order.product_id}` : ""}
                              {order.quantity ? ` (${order.quantity}u)` : ""}
                            </span>
                          ) : (
                            "—"
                          )}
                        </TableCell>
                        <TableCell mono className="whitespace-nowrap">
                          {order.delivery_deadline_hours !== null
                            ? `${order.delivery_deadline_hours.toFixed(1)}h`
                            : "—"}
                        </TableCell>
                        <TableCell className="whitespace-nowrap">
                          {order.category === "FAILED" ? (
                            <Badge tone="breached">FAILED</Badge>
                          ) : order.category === "SAFE" ? (
                            <Badge tone="feasible">SAFE</Badge>
                          ) : (
                            <Badge tone="neutral">UNKNOWN</Badge>
                          )}
                        </TableCell>
                        <TableCell className="text-ink-muted">
                          {order.reason}
                        </TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </TableContainer>
            )}
          </div>
        )}
      </CardBody>
    </Card>
  );
}
