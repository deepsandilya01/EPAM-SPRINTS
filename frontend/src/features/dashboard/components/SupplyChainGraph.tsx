"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import * as d3 from "d3";
import {
  Focus,
  Maximize2,
  Network,
  Pause,
  Play,
  RotateCcw,
  ShieldCheck,
  Trash2,
  Undo2,
  X,
  ZoomIn,
  ZoomOut,
} from "lucide-react";

import { useAuth } from "@/features/auth/AuthProvider";
import { dashboardApi } from "@/features/dashboard/services/dashboardApi";
import {
  deleteGraphNodeThunk,
  resetGraphThunk,
  undoGraphThunk,
} from "@/features/dashboard/slices/dashboardSlice";
import { Badge } from "@/shared/components/Badge";
import { Button } from "@/shared/components/Button";
import { Card, CardBody } from "@/shared/components/Card";
import { ConfirmDialog } from "@/shared/components/Dialog";
import { Drawer } from "@/shared/components/Drawer";
import { EmptyState } from "@/shared/components/EmptyState";
import { ErrorAlert } from "@/shared/components/LoadingState";
import { Tooltip } from "@/shared/components/Tooltip";
import { useTheme } from "@/shared/theme/ThemeProvider";
import type { GraphEdge, GraphNode } from "@/shared/types/graph";
import type { SimulationResponse } from "@/shared/types/simulation";
import { useAppDispatch, useAppSelector } from "@/store";

interface SupplyChainGraphProps {
  nodes: GraphNode[];
  edges: GraphEdge[];
  simulation?: SimulationResponse | null;
  selectedNodeId?: string | null;
  onSelectedNodeChange?: (nodeId: string | null) => void;
  highlightedNodeIds?: Set<string> | null;
  filterActive?: boolean;
}

interface PositionedNode {
  node: GraphNode;
  tier: "supplier" | "part" | "product" | "order";
  x: number;
  y: number;
}

type GraphTier = "supplier" | "part" | "product" | "order";

function extractIdSortKey(id: string): number {
  const match = id.match(/(\d+)/);
  return match ? Number(match[1]) : Number.MAX_SAFE_INTEGER;
}

function compareNodeIds(a: GraphNode, b: GraphNode): number {
  const diff = extractIdSortKey(a.id) - extractIdSortKey(b.id);
  return diff !== 0 ? diff : a.id.localeCompare(b.id);
}

function getTierSubColumns(tier: GraphTier, count: number): number {
  if (count <= 0) return 1;
  if (tier === "order") {
    if (count <= 12) return 1;
    if (count <= 32) return 2;
    if (count <= 60) return 3;
    return 4;
  }
  if (tier === "part") {
    if (count <= 9) return 1;
    if (count <= 22) return 2;
    return 3;
  }
  if (count <= 10) return 1;
  if (count <= 24) return 2;
  return 3;
}

function getNodeHalfWidth(tier: GraphTier, compact: boolean): number {
  if (tier === "supplier") return compact ? 19 : 21;
  if (tier === "product") return compact ? 20 : 22;
  return compact ? 14 : 17;
}

interface HoverTooltipState {
  visible: boolean;
  x: number;
  y: number;
  node: GraphNode | null;
}

const TIER_LABELS = [
  "Tier 1 · Suppliers",
  "Tier 2 · BOM Parts",
  "Tier 3 · Products",
  "Tier 4 · Orders",
];

function getNodeTier(node: GraphNode): "supplier" | "part" | "product" | "order" {
  const raw = String(node.kind || node.tier || "").toLowerCase();
  if (raw === "supplier" || raw === "part" || raw === "product" || raw === "order") {
    return raw;
  }
  if (node.id.startsWith("SUP-")) return "supplier";
  if (node.id.startsWith("PART-") || node.id.startsWith("P-")) return "part";
  if (node.id.startsWith("PROD-")) return "product";
  return "order";
}

function formatCompactId(id: string): string {
  const compact = id
    .replace("PART-", "P")
    .replace("PROD-", "PR")
    .replace("ORD-", "O");
  return compact.length > 7 ? `${compact.slice(0, 6)}…` : compact;
}

export function SupplyChainGraph({
  nodes,
  edges,
  simulation = null,
  selectedNodeId: controlledSelectedId,
  onSelectedNodeChange,
  highlightedNodeIds = null,
  filterActive = false,
}: SupplyChainGraphProps) {
  const dispatch = useAppDispatch();
  const { canPlan, role } = useAuth();
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const { canUndo, graphLoading, connectionStatus, graphError } = useAppSelector(
    (state) => state.dashboard
  );
  const recoveryResult = useAppSelector((state) => state.recovery.result);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);
  const zoomBehaviorRef = useRef<d3.ZoomBehavior<SVGSVGElement, unknown> | null>(null);
  const zoomTransformRef = useRef<d3.ZoomTransform>(d3.zoomIdentity);
  const prevAutoFitCountRef = useRef<number>(0);

  const [dimensions, setDimensions] = useState({ width: 920, height: 480 });
  const [internalSelectedId, setInternalSelectedId] = useState<string | null>(null);
  const [downstreamIds, setDownstreamIds] = useState<string[]>([]);
  const [loadingDownstream, setLoadingDownstream] = useState(false);
  const [downstreamError, setDownstreamError] = useState<string | null>(null);
  const [confirmDeleteOpen, setConfirmDeleteOpen] = useState(false);
  const [confirmResetOpen, setConfirmResetOpen] = useState(false);
  const [operationNotice, setOperationNotice] = useState<{
    tone: "feasible" | "neutral";
    message: string;
    canQuickUndo?: boolean;
  } | null>(null);
  const [isXlDesktop, setIsXlDesktop] = useState(true);
  const [replayCounter, setReplayCounter] = useState(0);
  const [ripplePaused, setRipplePaused] = useState(false);
  const [showRecoveryOverlay, setShowRecoveryOverlay] = useState(true);
  const [tooltip, setTooltip] = useState<HoverTooltipState>({
    visible: false,
    x: 0,
    y: 0,
    node: null,
  });

  const activeSelectedId =
    controlledSelectedId !== undefined ? controlledSelectedId : internalSelectedId;

  const setSelectedId = useCallback(
    (nextId: string | null) => {
      if (controlledSelectedId === undefined) {
        setInternalSelectedId(nextId);
      }
      onSelectedNodeChange?.(nextId);
    },
    [controlledSelectedId, onSelectedNodeChange]
  );

  const selectedNode = useMemo(
    () => (activeSelectedId ? nodes.find((n) => n.id === activeSelectedId) ?? null : null),
    [activeSelectedId, nodes]
  );

  useEffect(() => {
    if (typeof window === "undefined") return;
    const mq = window.matchMedia("(min-width: 1280px)");
    const sync = () => setIsXlDesktop(mq.matches);
    sync();
    mq.addEventListener("change", sync);
    return () => mq.removeEventListener("change", sync);
  }, []);

  // Fetch downstream reachable nodes whenever selected node changes
  useEffect(() => {
    let cancelled = false;
    if (!activeSelectedId || !nodes.some((n) => n.id === activeSelectedId)) {
      setDownstreamIds([]);
      setDownstreamError(null);
      setLoadingDownstream(false);
      return;
    }

    setLoadingDownstream(true);
    setDownstreamError(null);
    void dashboardApi
      .getDownstream(activeSelectedId)
      .then((res) => {
        if (!cancelled) {
          setDownstreamIds(res.downstream ?? []);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setDownstreamIds([]);
          setDownstreamError(
            err instanceof Error ? err.message : "Unable to trace downstream dependencies."
          );
        }
      })
      .finally(() => {
        if (!cancelled) {
          setLoadingDownstream(false);
        }
      });

    return () => {
      cancelled = true;
    };
  }, [activeSelectedId, nodes]);

  const upstreamIds = useMemo(() => {
    if (!selectedNode) return [];
    const ids = new Set<string>();
    for (const edge of edges) {
      if (edge.target === selectedNode.id) {
        ids.add(edge.source);
      }
    }
    return Array.from(ids).sort();
  }, [edges, selectedNode]);

  const simulationOverlay = useMemo(() => {
    if (!simulation) {
      return {
        active: false,
        disruptedSupplier: null as string | null,
        affectedParts: new Set<string>(),
        affectedProducts: new Set<string>(),
        affectedOrders: new Set<string>(),
        breachedOrders: new Set<string>(),
        criticalPart: null as string | null,
        impactedNodes: new Set<string>(),
      };
    }

    const breachedOrders = new Set(
      simulation.stockout.breached_orders.map((b) => b.order_id)
    );
    const criticalPart =
      simulation.critical_part?.part_id ?? simulation.stockout.part_id ?? null;
    const affectedParts = new Set(simulation.impact.affected_parts);
    const affectedProducts = new Set(simulation.impact.affected_products);
    const affectedOrders = new Set(simulation.impact.affected_orders);
    const impactedNodes = new Set<string>([
      simulation.impact.disrupted_supplier,
      ...simulation.impact.affected_parts,
      ...simulation.impact.affected_products,
      ...simulation.impact.affected_orders,
    ]);

    return {
      active: true,
      disruptedSupplier: simulation.impact.disrupted_supplier,
      affectedParts,
      affectedProducts,
      affectedOrders,
      breachedOrders,
      criticalPart,
      impactedNodes,
    };
  }, [simulation]);

  const tierDistribution = useMemo(() => {
    const counts: Record<GraphTier, number> = {
      supplier: 0,
      part: 0,
      product: 0,
      order: 0,
    };
    for (const n of nodes) {
      counts[getNodeTier(n)] += 1;
    }
    const maxRowsInSubCol = Math.max(
      Math.ceil(counts.supplier / getTierSubColumns("supplier", counts.supplier)),
      Math.ceil(counts.part / getTierSubColumns("part", counts.part)),
      Math.ceil(counts.product / getTierSubColumns("product", counts.product)),
      Math.ceil(counts.order / getTierSubColumns("order", counts.order)),
      1
    );
    const totalSubCols =
      getTierSubColumns("supplier", counts.supplier) +
      getTierSubColumns("part", counts.part) +
      getTierSubColumns("product", counts.product) +
      getTierSubColumns("order", counts.order);
    return { counts, maxRowsInSubCol, totalSubCols };
  }, [nodes]);

  const compactNodes = tierDistribution.maxRowsInSubCol > 10 || nodes.length > 40;

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const updateSize = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0) {
        const minDesktop = rect.width < 640 ? 440 : 540;
        const desiredPitch = compactNodes ? 40 : 52;
        const dynamicHeight = Math.min(
          610,
          Math.max(minDesktop, tierDistribution.maxRowsInSubCol * desiredPitch + 84)
        );
        setDimensions({
          width: Math.max(360, Math.floor(rect.width)),
          height: dynamicHeight,
        });
      }
    };

    updateSize();
    const observer = new ResizeObserver(updateSize);
    observer.observe(el);
    return () => observer.disconnect();
  }, [compactNodes, tierDistribution.maxRowsInSubCol]);

  const layout = useMemo(() => {
    const groups: Record<GraphTier, GraphNode[]> = {
      supplier: [],
      part: [],
      product: [],
      order: [],
    };
    for (const n of nodes) {
      groups[getNodeTier(n)].push(n);
    }

    // Topological parent-barycenter ordering minimizes edge crossings across tiers
    groups.supplier.sort(compareNodeIds);
    const rankMap = new Map<string, number>();
    groups.supplier.forEach((n, idx) => rankMap.set(n.id, idx));

    const parentMap = new Map<string, string[]>();
    for (const edge of edges) {
      const list = parentMap.get(edge.target);
      if (list) list.push(edge.source);
      else parentMap.set(edge.target, [edge.source]);
    }

    const sortByParentBarycenter = (list: GraphNode[]) => {
      list.sort((a, b) => {
        const aParents = (parentMap.get(a.id) ?? [])
          .map((pid) => rankMap.get(pid))
          .filter((v): v is number => typeof v === "number");
        const bParents = (parentMap.get(b.id) ?? [])
          .map((pid) => rankMap.get(pid))
          .filter((v): v is number => typeof v === "number");
        const aRank =
          aParents.length > 0
            ? aParents.reduce((sum, v) => sum + v, 0) / aParents.length
            : Number.MAX_SAFE_INTEGER;
        const bRank =
          bParents.length > 0
            ? bParents.reduce((sum, v) => sum + v, 0) / bParents.length
            : Number.MAX_SAFE_INTEGER;
        if (Math.abs(aRank - bRank) > 0.01) return aRank - bRank;
        return compareNodeIds(a, b);
      });
      list.forEach((n, idx) => rankMap.set(n.id, idx));
    };

    sortByParentBarycenter(groups.part);
    sortByParentBarycenter(groups.product);
    sortByParentBarycenter(groups.order);

    const tiers: GraphTier[] = ["supplier", "part", "product", "order"];
    const subColCounts: Record<GraphTier, number> = {
      supplier: getTierSubColumns("supplier", groups.supplier.length),
      part: getTierSubColumns("part", groups.part.length),
      product: getTierSubColumns("product", groups.product.length),
      order: getTierSubColumns("order", groups.order.length),
    };

    const pad = { top: 54, bottom: 32, left: 48, right: 86 };
    const subColMinWidth: Record<GraphTier, number> = {
      supplier: 82,
      part: 96,
      product: 90,
      order: 112,
    };

    const tierDesiredWidth = tiers.map(
      (tier) => Math.max(1, subColCounts[tier]) * subColMinWidth[tier] + 44
    );
    const totalDesiredWidth = tierDesiredWidth.reduce((s, w) => s + w, 0);
    const usableW = Math.max(
      totalDesiredWidth,
      dimensions.width - pad.left - pad.right
    );
    const usableH = Math.max(280, dimensions.height - pad.top - pad.bottom);

    const positions = new Map<string, PositionedNode>();
    const tierHeaders: Array<{ label: string; centerX: number; dividerX: number | null }> =
      [];

    let cursorX = pad.left;
    tiers.forEach((tier, tierIdx) => {
      const desiredW = tierDesiredWidth[tierIdx] ?? 120;
      const bandWidth = (desiredW / totalDesiredWidth) * usableW;
      const bandCenter = cursorX + bandWidth / 2;
      const subCols = subColCounts[tier];
      const list = groups[tier];
      const rowsPerCol = Math.max(1, Math.ceil(list.length / subCols));

      const subColSpan =
        subCols === 1 ? 0 : Math.min(bandWidth * 0.72, (subCols - 1) * subColMinWidth[tier]);
      const firstSubX = bandCenter - subColSpan / 2 - (tier === "order" ? 16 : 0);
      const subStepX = subCols > 1 ? subColSpan / (subCols - 1) : 0;

      list.forEach((node, idx) => {
        const subColIdx = Math.floor(idx / rowsPerCol);
        const rowIdx = idx % rowsPerCol;
        const rowsInThisCol =
          subColIdx === subCols - 1
            ? list.length - subColIdx * rowsPerCol
            : rowsPerCol;
        const colPitchY = usableH / (Math.max(rowsPerCol, rowsInThisCol) + 1);
        // Gentle half-row stagger on multi-column tiers keeps cross-column curves clear of nodes
        const staggerY =
          subCols > 1 && subColIdx % 2 === 1 ? Math.min(18, colPitchY * 0.38) : 0;
        const x = firstSubX + subColIdx * subStepX;
        const y = pad.top + colPitchY * (rowIdx + 1) + staggerY;

        positions.set(node.id, { node, tier, x, y });
      });

      tierHeaders.push({
        label: TIER_LABELS[tierIdx] ?? "",
        centerX: bandCenter,
        dividerX: tierIdx < 3 ? cursorX + bandWidth : null,
      });

      cursorX += bandWidth;
    });

    return {
      positions,
      tierHeaders,
      virtualWidth: Math.max(dimensions.width, cursorX + pad.right),
    };
  }, [dimensions.height, dimensions.width, edges, nodes]);

  const positions = layout.positions;

  const handleSelectNodeById = useCallback(
    (nodeId: string | null) => {
      setSelectedId(nodeId);
    },
    [setSelectedId]
  );

  // D3 rendering & zoom/pan
  useEffect(() => {
    const svgEl = svgRef.current;
    if (!svgEl) return;

    const svg = d3.select(svgEl);
    svg.selectAll("*").remove();

    if (nodes.length === 0) return;

    const { width, height } = dimensions;
    svg
      .attr("viewBox", `0 0 ${width} ${height}`)
      .attr("width", width)
      .attr("height", height);

    const palette = {
      headerText: isDark ? "#A39C93" : "#777169",
      dividerStroke: isDark ? "rgba(255, 252, 247, 0.09)" : "rgba(0, 0, 0, 0.08)",
      defaultEdge: isDark ? "rgba(255, 252, 247, 0.24)" : "rgba(0, 0, 0, 0.22)",
      dimEdge: isDark ? "rgba(255, 252, 247, 0.08)" : "rgba(0, 0, 0, 0.08)",
      selectedEdge: isDark ? "#4D82FF" : "#0447FF",
      affectedEdge: isDark ? "#FF6B35" : "#FF4704",
      breachedEdge: isDark ? "#F87171" : "#B91C1C",
      healthyEdge: isDark ? "#4ADE80" : "#15803D",
      recoveryEdge: isDark ? "#5BC489" : "#22C55E",
      outerLabel: isDark ? "#A39C93" : "#44403B",
    };

    const defs = svg.append("defs");
    const addMarker = (id: string, color: string) => {
      defs
        .append("marker")
        .attr("id", id)
        .attr("viewBox", "0 0 10 10")
        .attr("refX", 9)
        .attr("refY", 5)
        .attr("markerWidth", 5.5)
        .attr("markerHeight", 5.5)
        .attr("orient", "auto")
        .append("path")
        .attr("d", "M0,1.5 L9.5,5 L0,8.5 Z")
        .attr("fill", color);
    };

    addMarker("arrow-default", palette.defaultEdge);
    addMarker("arrow-selected", palette.selectedEdge);
    addMarker("arrow-affected", palette.affectedEdge);
    addMarker("arrow-breached", palette.breachedEdge);
    addMarker("arrow-recovery", palette.recoveryEdge);

    const viewport = svg.append("g").attr("class", "zoom-viewport");

    const zoom = d3
      .zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.35, 2.5])
      .on("zoom", (event: d3.D3ZoomEvent<SVGSVGElement, unknown>) => {
        zoomTransformRef.current = event.transform;
        viewport.attr("transform", event.transform.toString());
      });

    zoomBehaviorRef.current = zoom;
    svg.call(zoom).call(zoom.transform, zoomTransformRef.current);

    // Tier swimlane headers & subtle dividers
    const headerGroup = viewport.append("g").attr("class", "tier-headers");

    layout.tierHeaders.forEach(({ label, centerX, dividerX }) => {
      headerGroup
        .append("text")
        .attr("x", centerX)
        .attr("y", 24)
        .attr("text-anchor", "middle")
        .attr("fill", palette.headerText)
        .attr("font-size", "10px")
        .attr("font-weight", "600")
        .attr("font-family", "var(--font-sans)")
        .text(label);

      if (dividerX !== null) {
        headerGroup
          .append("line")
          .attr("x1", dividerX)
          .attr("x2", dividerX)
          .attr("y1", 36)
          .attr("y2", height - 16)
          .attr("stroke", palette.dividerStroke)
          .attr("stroke-dasharray", "3,3");
      }
    });

    const selectionSet = selectedNode
      ? new Set([selectedNode.id, ...downstreamIds, ...upstreamIds])
      : null;

    const activeHighlightSet = selectionSet
      ? selectionSet
      : filterActive && highlightedNodeIds
        ? highlightedNodeIds
        : simulationOverlay.active
          ? simulationOverlay.impactedNodes
          : null;

    const prefersReducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

    const buildEdgePath = (e: GraphEdge): string => {
      const s = positions.get(e.source);
      const t = positions.get(e.target);
      if (!s || !t) return "";
      const sx = s.x + getNodeHalfWidth(s.tier, compactNodes);
      const tx = t.x - getNodeHalfWidth(t.tier, compactNodes);
      const dx = Math.max(36, tx - sx);
      const verticalDelta = t.y - s.y;
      const arcBias = Math.abs(verticalDelta) < 8 ? -10 : 0;
      const ctrl = Math.min(dx * 0.5, 132);
      return `M${sx},${s.y} C${sx + ctrl},${s.y + arcBias} ${tx - ctrl},${t.y + arcBias} ${tx},${t.y}`;
    };

    const isDirectBlockedEdge = (e: GraphEdge): boolean =>
      Boolean(
        simulationOverlay.active &&
          !selectedNode &&
          e.source === simulationOverlay.disruptedSupplier
      );

    const isBreachedEdge = (e: GraphEdge): boolean =>
      Boolean(
        simulationOverlay.active &&
          !selectedNode &&
          (isDirectBlockedEdge(e) ||
            e.source === simulationOverlay.criticalPart ||
            simulationOverlay.breachedOrders.has(e.target))
      );

    const isEdgeHighlighted = (e: GraphEdge): boolean =>
      Boolean(
        activeHighlightSet &&
          activeHighlightSet.has(e.source) &&
          activeHighlightSet.has(e.target)
      );

    const isHealthyLiveEdge = (e: GraphEdge): boolean =>
      Boolean(
        simulationOverlay.active &&
          !selectedNode &&
          !filterActive &&
          !isBreachedEdge(e) &&
          !isEdgeHighlighted(e)
      );

    const getEdgeColor = (e: GraphEdge): string => {
      if (isBreachedEdge(e)) return palette.breachedEdge;
      if (selectionSet) {
        return selectionSet.has(e.source) && selectionSet.has(e.target)
          ? palette.selectedEdge
          : palette.dimEdge;
      }
      if (activeHighlightSet) {
        if (isEdgeHighlighted(e)) {
          return simulationOverlay.active && !filterActive
            ? palette.affectedEdge
            : palette.selectedEdge;
        }
        return simulationOverlay.active && !filterActive
          ? isDark
            ? "rgba(66, 169, 151, 0.62)"
            : "rgba(36, 126, 112, 0.56)"
          : palette.dimEdge;
      }
      return palette.defaultEdge;
    };

    const edgeLayer = viewport.append("g").attr("class", "edges");

    // Soft thermal hazard glow behind blocked & critical disruption paths
    if (simulationOverlay.active && !selectedNode) {
      edgeLayer
        .selectAll("path.edge-glow")
        .data(edges.filter((e) => isBreachedEdge(e) || isEdgeHighlighted(e)))
        .enter()
        .append("path")
        .attr("class", "edge-glow")
        .attr("fill", "none")
        .attr("pointer-events", "none")
        .attr("d", buildEdgePath)
        .attr("stroke", (e) =>
          isBreachedEdge(e) ? palette.breachedEdge : palette.affectedEdge
        )
        .attr("stroke-width", (e) => (isDirectBlockedEdge(e) ? 7.5 : 5.5))
        .attr("opacity", (e) => (isDirectBlockedEdge(e) ? 0.2 : 0.14));
    }

    const baseEdges = edgeLayer
      .selectAll("path.edge-base")
      .data(edges)
      .enter()
      .append("path")
      .attr("class", "edge-base")
      .attr("fill", "none")
      .attr("d", buildEdgePath)
      .attr("stroke", getEdgeColor)
      .attr("stroke-width", (e) => {
        if (!activeHighlightSet) return edges.length > 35 ? 1.2 : 1.6;
        if (isDirectBlockedEdge(e)) return 2.6;
        if (isEdgeHighlighted(e) || isBreachedEdge(e)) return 2.25;
        return isHealthyLiveEdge(e) ? 1.55 : 0.9;
      })
      .attr("opacity", (e) => {
        if (!activeHighlightSet) return edges.length > 35 ? 0.62 : 0.9;
        if (isEdgeHighlighted(e) || isBreachedEdge(e)) return 1;
        return isHealthyLiveEdge(e) ? 0.78 : 0.25;
      })
      .attr("marker-end", (e) => {
        if (isBreachedEdge(e)) return "url(#arrow-breached)";
        if (isEdgeHighlighted(e)) {
          return simulationOverlay.active && !selectedNode && !filterActive
            ? "url(#arrow-affected)"
            : "url(#arrow-selected)";
        }
        return "url(#arrow-default)";
      });

    if (!prefersReducedMotion) {
      baseEdges.each(function (e) {
        const pathEl = this as SVGPathElement;
        const totalLength = pathEl.getTotalLength?.() ?? 0;
        if (totalLength <= 0) return;
        const srcTier = positions.get(e.source)?.tier ?? "supplier";
        const tierDelay =
          srcTier === "supplier" ? 0 : srcTier === "part" ? 130 : srcTier === "product" ? 260 : 380;
        d3.select(pathEl)
          .attr("stroke-dasharray", `${totalLength} ${totalLength}`)
          .attr("stroke-dashoffset", totalLength)
          .transition()
          .delay(tierDelay)
          .duration(420)
          .ease(d3.easeCubicOut)
          .attr("stroke-dashoffset", 0)
          .on("end", () => {
            d3.select(pathEl)
              .attr("stroke-dasharray", isDirectBlockedEdge(e) ? "7 5" : null)
              .attr("stroke-dashoffset", null);
          });
      });

      // Animated directional flow overlay along active/highlighted/disrupted/healthy paths
      const flowEdges = edges.filter(
        (e) =>
          isBreachedEdge(e) ||
          isEdgeHighlighted(e) ||
          isHealthyLiveEdge(e) ||
          (!activeHighlightSet && edges.length <= 45)
      );
      edgeLayer
        .selectAll("path.edge-flow")
        .data(flowEdges)
        .enter()
        .append("path")
        .attr("class", "edge-flow reflow-edge-flow")
        .attr("fill", "none")
        .attr("pointer-events", "none")
        .attr("d", buildEdgePath)
        .attr("stroke", (e) => {
          if (isBreachedEdge(e)) return palette.breachedEdge;
          if (isEdgeHighlighted(e)) {
            return simulationOverlay.active && !selectedNode && !filterActive
              ? palette.affectedEdge
              : palette.selectedEdge;
          }
          if (isHealthyLiveEdge(e)) return palette.healthyEdge;
          return palette.selectedEdge;
        })
        .attr("stroke-width", (e) =>
          isBreachedEdge(e) || isEdgeHighlighted(e) ? 2.2 : isHealthyLiveEdge(e) ? 1.55 : 1.15
        )
        .attr("opacity", (e) =>
          isBreachedEdge(e) || isEdgeHighlighted(e) ? 0.78 : isHealthyLiveEdge(e) ? 0.65 : 0.34
        );

      // Travelling directional particles along Bezier curves (halting at blockade on disrupted source edges)
      if (edges.length <= 48) {
        const particleLayer = edgeLayer.append("g").attr("class", "edge-particles").attr("pointer-events", "none");
        flowEdges.forEach((e, idx) => {
          const dStr = buildEdgePath(e);
          if (!dStr) return;
          const blocked = isDirectBlockedEdge(e);
          const breached = isBreachedEdge(e);
          const affected = isEdgeHighlighted(e) && simulationOverlay.active && !filterActive;
          const healthy = isHealthyLiveEdge(e);

          const dotColor = blocked || breached
            ? palette.breachedEdge
            : affected
              ? palette.affectedEdge
              : healthy
                ? palette.healthyEdge
                : palette.selectedEdge;

          const durSec = blocked ? "1.9s" : breached || affected ? "2.1s" : "2.8s";
          // Negative offset starts every particle smoothly along its curve on mount (never stationary at 0,0)
          const beginOffset = `-${((idx % 5) * 0.42).toFixed(2)}s`;
          const peakOpacity = blocked || breached || affected || healthy ? 0.95 : 0.72;

          const particle = particleLayer
            .append("circle")
            .attr("r", blocked || breached ? 3.2 : 2.5)
            .attr("fill", dotColor)
            .attr("opacity", 0);

          const anim = particle
            .append("animateMotion")
            .attr("path", dStr)
            .attr("dur", durSec)
            .attr("begin", beginOffset)
            .attr("repeatCount", "indefinite")
            .attr("calcMode", "linear");

          if (blocked) {
            // Packet travels cleanly from disrupted supplier and stalls at the midpoint blockade
            anim.attr("keyPoints", "0;0.45;0.45").attr("keyTimes", "0;0.65;1");
          }

          particle
            .append("animate")
            .attr("attributeName", "opacity")
            .attr("values", `0;${peakOpacity};${peakOpacity};0`)
            .attr("keyTimes", blocked ? "0;0.1;0.68;1" : "0;0.08;0.92;1")
            .attr("dur", durSec)
            .attr("begin", beginOffset)
            .attr("repeatCount", "indefinite");
        });
      }
    } else {
      baseEdges.attr("stroke-dasharray", (e) => (isDirectBlockedEdge(e) ? "7 5" : null));
    }

    // Realistic supply blockade markers (red × cut badges) on disrupted supplier outbound paths
    if (simulationOverlay.active && !selectedNode) {
      const blockLayer = edgeLayer.append("g").attr("class", "block-markers").attr("pointer-events", "none");
      baseEdges.each(function (e) {
        if (!isDirectBlockedEdge(e)) return;
        const pathEl = this as SVGPathElement;
        const totalLength = pathEl.getTotalLength?.() ?? 0;
        if (totalLength <= 0 || typeof pathEl.getPointAtLength !== "function") return;
        const midPt = pathEl.getPointAtLength(totalLength * 0.5);
        const markerG = blockLayer
          .append("g")
          .attr("transform", `translate(${midPt.x},${midPt.y})`);

        if (!prefersReducedMotion) {
          markerG
            .append("circle")
            .attr("r", 10)
            .attr("fill", "none")
            .attr("stroke", palette.breachedEdge)
            .attr("stroke-width", 1.5)
            .attr("class", "reflow-node-pulse");
        }

        markerG
          .append("circle")
          .attr("r", 7.5)
          .attr("fill", isDark ? "#191815" : "#FFFFFF")
          .attr("stroke", palette.breachedEdge)
          .attr("stroke-width", 2);

        markerG
          .append("path")
          .attr("d", "M-2.8,-2.8 L2.8,2.8 M2.8,-2.8 L-2.8,2.8")
          .attr("stroke", palette.breachedEdge)
          .attr("stroke-width", 1.8)
          .attr("stroke-linecap", "round");
      });
    }

    // Recovery Emerald (#5BC489 / #22C55E) animated alternate route overlay when optimization plan exists
    const recommendedOpt = recoveryResult?.options?.[0];
    if (
      showRecoveryOverlay &&
      recommendedOpt &&
      recoveryResult?.part_id &&
      !selectedNode
    ) {
      const altPos = positions.get(recommendedOpt.supplier_id);
      const partPos = positions.get(recoveryResult.part_id);
      if (altPos && partPos) {
        const sx = altPos.x + getNodeHalfWidth(altPos.tier, compactNodes);
        const tx = partPos.x - getNodeHalfWidth(partPos.tier, compactNodes);
        const ctrl = Math.min(Math.max(40, tx - sx) * 0.5, 132);
        const recoveryPathD = `M${sx},${altPos.y} C${sx + ctrl},${altPos.y} ${tx - ctrl},${partPos.y} ${tx},${partPos.y}`;
        const recGroup = edgeLayer.append("g").attr("class", "recovery-overlay").attr("pointer-events", "none");
        recGroup
          .append("path")
          .attr("d", recoveryPathD)
          .attr("fill", "none")
          .attr("stroke", palette.recoveryEdge)
          .attr("stroke-width", 6.5)
          .attr("opacity", 0.22);
        recGroup
          .append("path")
          .attr("d", recoveryPathD)
          .attr("fill", "none")
          .attr("stroke", palette.recoveryEdge)
          .attr("stroke-width", 2.4)
          .attr("stroke-dasharray", "6 4")
          .attr("marker-end", "url(#arrow-recovery)")
          .attr("class", "reflow-edge-flow");

        if (!prefersReducedMotion) {
          const recParticle = recGroup
            .append("circle")
            .attr("r", 3.4)
            .attr("fill", palette.recoveryEdge)
            .attr("opacity", 0);
          recParticle
            .append("animateMotion")
            .attr("path", recoveryPathD)
            .attr("dur", "1.6s")
            .attr("begin", "0s")
            .attr("repeatCount", "indefinite")
            .attr("calcMode", "linear");
          recParticle
            .append("animate")
            .attr("attributeName", "opacity")
            .attr("values", "0;1;1;0")
            .attr("keyTimes", "0;0.1;0.9;1")
            .attr("dur", "1.6s")
            .attr("begin", "0s")
            .attr("repeatCount", "indefinite");
        }
      }
    }

    const nodeLayer = viewport.append("g").attr("class", "nodes");
    const nodeGroups = nodeLayer
      .selectAll("g")
      .data(Array.from(positions.values()))
      .enter()
      .append("g")
      .attr("transform", (d) => `translate(${d.x},${d.y})`)
      .attr("role", "button")
      .attr("tabindex", "0")
      .attr("aria-pressed", (d) => (selectedNode?.id === d.node.id ? "true" : "false"))
      .attr(
        "aria-label",
        (d) => `${d.node.id} ${d.node.name ?? d.node.label ?? ""}, ${d.tier}`
      )
      .style("cursor", "pointer")
      .style("outline", "none");

    nodeGroups.each(function (d) {
      const targetOpacity = !activeHighlightSet || activeHighlightSet.has(d.node.id) ? 1 : 0.24;
      if (prefersReducedMotion) {
        d3.select(this).attr("opacity", targetOpacity);
      } else {
        const tierDelay =
          d.tier === "supplier" ? 0 : d.tier === "part" ? 65 : d.tier === "product" ? 130 : 195;
        d3.select(this)
          .attr("opacity", 0)
          .transition()
          .delay(tierDelay)
          .duration(220)
          .ease(d3.easeCubicOut)
          .attr("opacity", targetOpacity);
      }
    });

    const getNodeFill = (d: PositionedNode): string => {
      if (selectedNode?.id === d.node.id) return palette.selectedEdge;
      if (
        simulationOverlay.active &&
        d.node.id === simulationOverlay.disruptedSupplier
      ) {
        return palette.affectedEdge;
      }
      if (
        simulationOverlay.active &&
        (simulationOverlay.breachedOrders.has(d.node.id) ||
          d.node.id === simulationOverlay.criticalPart)
      ) {
        return isDark ? "rgba(248, 113, 113, 0.20)" : "#FEF2F2";
      }
      if (
        simulationOverlay.active &&
        d.node.id !== simulationOverlay.disruptedSupplier &&
        simulationOverlay.impactedNodes.has(d.node.id)
      ) {
        if (d.tier === "product") {
          return isDark ? "rgba(255, 107, 53, 0.28)" : "#FF4704";
        }
        return isDark ? "rgba(255, 107, 53, 0.16)" : "#FFF5F0";
      }
      if (isDark) {
        if (d.tier === "supplier") return "#F5F3F1";
        if (d.tier === "part") return "#252320";
        if (d.tier === "product") return "#44403B";
        return "#161513";
      }
      if (d.tier === "supplier") return "#000000";
      if (d.tier === "part") return "#F5F3F1";
      if (d.tier === "product") return "#44403B";
      return "#FFFFFF";
    };

    const getNodeStroke = (d: PositionedNode): string => {
      if (selectedNode?.id === d.node.id) return isDark ? "#93B4FF" : "#052F70";
      if (
        simulationOverlay.active &&
        d.node.id === simulationOverlay.disruptedSupplier
      ) {
        return palette.affectedEdge;
      }
      if (
        simulationOverlay.active &&
        (simulationOverlay.breachedOrders.has(d.node.id) ||
          d.node.id === simulationOverlay.criticalPart)
      ) {
        return palette.breachedEdge;
      }
      if (
        simulationOverlay.active &&
        simulationOverlay.impactedNodes.has(d.node.id)
      ) {
        return palette.affectedEdge;
      }
      if (selectionSet && selectionSet.has(d.node.id)) return palette.selectedEdge;
      if (isDark) {
        if (d.tier === "supplier") return "#F5F3F1";
        if (d.tier === "order") return "#4ADE80";
        return "rgba(255, 252, 247, 0.24)";
      }
      if (d.tier === "supplier") return "#000000";
      if (d.tier === "order") return "#15803D";
      return "rgba(0, 0, 0, 0.22)";
    };

    const getNodeStrokeWidth = (d: PositionedNode): number => {
      if (selectedNode?.id === d.node.id) return 2.6;
      if (
        simulationOverlay.active &&
        (d.node.id === simulationOverlay.disruptedSupplier ||
          d.node.id === simulationOverlay.criticalPart ||
          simulationOverlay.breachedOrders.has(d.node.id))
      ) {
        return 2.3;
      }
      if (selectionSet && selectionSet.has(d.node.id)) return 2;
      return 1.5;
    };

    // Distinct shape encoding + critical/selected pulse halos
    nodeGroups.each(function (d) {
      const g = d3.select(this);
      const fill = getNodeFill(d);
      const stroke = getNodeStroke(d);
      const strokeWidth = getNodeStrokeWidth(d);

      const isCriticalPulse =
        simulationOverlay.active &&
        (d.node.id === simulationOverlay.disruptedSupplier ||
          d.node.id === simulationOverlay.criticalPart ||
          simulationOverlay.breachedOrders.has(d.node.id));
      const isSelected = selectedNode?.id === d.node.id;

      if ((isCriticalPulse || isSelected) && !prefersReducedMotion) {
        g.append("circle")
          .attr("r", compactNodes ? 20 : 24)
          .attr("fill", "none")
          .attr("stroke", isSelected ? palette.selectedEdge : palette.breachedEdge)
          .attr("stroke-width", 1.8)
          .attr("class", "reflow-node-pulse");
      }

      if (d.tier === "supplier") {
        const w = compactNodes ? 38 : 42;
        const h = compactNodes ? 30 : 34;
        g.append("rect")
          .attr("x", -w / 2)
          .attr("y", -h / 2)
          .attr("width", w)
          .attr("height", h)
          .attr("rx", 7)
          .attr("fill", fill)
          .attr("stroke", stroke)
          .attr("stroke-width", strokeWidth);
      } else if (d.tier === "product") {
        const w = compactNodes ? 40 : 44;
        const h = compactNodes ? 28 : 32;
        g.append("rect")
          .attr("x", -w / 2)
          .attr("y", -h / 2)
          .attr("width", w)
          .attr("height", h)
          .attr("rx", h / 2)
          .attr("fill", fill)
          .attr("stroke", stroke)
          .attr("stroke-width", strokeWidth);
      } else {
        g.append("circle")
          .attr("r", compactNodes ? 14 : 17)
          .attr("fill", fill)
          .attr("stroke", stroke)
          .attr("stroke-width", strokeWidth);
      }

      // Meaningful operational corner symbol badge when simulation or recovery active:
      // × failed origin, ! critical/breached, ✓ healthy/recovered
      if (simulationOverlay.active) {
        const isOriginFail = d.node.id === simulationOverlay.disruptedSupplier;
        const isRecoveredNode =
          showRecoveryOverlay &&
          recommendedOpt &&
          (d.node.id === recommendedOpt.supplier_id || d.node.id === recoveryResult?.part_id);
        const isBreachedOrCrit =
          d.node.id === simulationOverlay.criticalPart ||
          simulationOverlay.breachedOrders.has(d.node.id);
        const isImpacted = simulationOverlay.impactedNodes.has(d.node.id);

        const badgeColor = isRecoveredNode
          ? palette.recoveryEdge
          : isOriginFail || isBreachedOrCrit
            ? palette.breachedEdge
            : isImpacted
              ? palette.affectedEdge
              : palette.healthyEdge;

        const symbol = isRecoveredNode
          ? "✓"
          : isOriginFail
            ? "×"
            : isBreachedOrCrit || isImpacted
              ? "!"
              : "✓";

        const bx = d.tier === "order" ? (compactNodes ? 11 : 13) : (compactNodes ? 15 : 18);
        const by = compactNodes ? -12 : -14;
        const bg = g
          .append("g")
          .attr("transform", `translate(${bx},${by})`)
          .attr("pointer-events", "none");

        bg.append("circle")
          .attr("r", compactNodes ? 5.8 : 6.8)
          .attr("fill", badgeColor)
          .attr("stroke", isDark ? "#0E0D0C" : "#FFFFFF")
          .attr("stroke-width", 1.3);

        bg.append("text")
          .attr("dy", "0.34em")
          .attr("text-anchor", "middle")
          .attr("font-family", "var(--font-sans)")
          .attr("font-size", compactNodes ? "7.5px" : "8.5px")
          .attr("font-weight", "700")
          .attr("fill", "#FFFFFF")
          .text(symbol);
      }
    });

    nodeGroups
      .append("text")
      .attr("dy", "0.35em")
      .attr("text-anchor", "middle")
      .attr("font-family", "var(--font-sans)")
      .attr("font-size", compactNodes ? "8px" : "9px")
      .attr("font-weight", "600")
      .attr("fill", (d) => {
        if (selectedNode?.id === d.node.id) return "#FFFFFF";
        if (
          simulationOverlay.active &&
          d.node.id === simulationOverlay.disruptedSupplier
        ) {
          return "#FFFFFF";
        }
        if (
          simulationOverlay.active &&
          (simulationOverlay.breachedOrders.has(d.node.id) ||
            d.node.id === simulationOverlay.criticalPart)
        ) {
          return isDark ? "#F5F3F1" : "#B91C1C";
        }
        if (
          simulationOverlay.active &&
          d.node.id !== simulationOverlay.disruptedSupplier &&
          simulationOverlay.impactedNodes.has(d.node.id)
        ) {
          if (isDark) return "#F5F3F1";
          return d.tier === "product" ? "#FFFFFF" : "#C93600";
        }
        if (isDark) {
          return d.tier === "supplier" ? "#0E0D0C" : "#F5F3F1";
        }
        return d.tier === "supplier" || d.tier === "product" ? "#FFFFFF" : "#000000";
      })
      .text((d) => formatCompactId(d.node.id));

    nodeGroups
      .append("text")
      .attr("y", (d) => (d.tier === "order" ? 3.5 : compactNodes ? 23 : 29))
      .attr("x", (d) => (d.tier === "order" ? (compactNodes ? 19 : 24) : 0))
      .attr("text-anchor", (d) => (d.tier === "order" ? "start" : "middle"))
      .attr("font-family", "var(--font-sans)")
      .attr("font-size", compactNodes ? "8px" : "9px")
      .attr("font-weight", "500")
      .attr("fill", palette.outerLabel)
      .text((d) => d.node.id);

    nodeGroups
      .on("mouseenter", (event: MouseEvent, d) => {
        const rect = containerRef.current?.getBoundingClientRect();
        if (!rect) return;
        setTooltip({
          visible: true,
          x: event.clientX - rect.left,
          y: event.clientY - rect.top,
          node: d.node,
        });
      })
      .on("mousemove", (event: MouseEvent) => {
        const rect = containerRef.current?.getBoundingClientRect();
        if (!rect) return;
        setTooltip((prev) => ({
          ...prev,
          x: event.clientX - rect.left,
          y: event.clientY - rect.top,
        }));
      })
      .on("mouseleave", () => {
        setTooltip((prev) => ({ ...prev, visible: false }));
      })
      .on("click", (event: MouseEvent, d) => {
        event.stopPropagation();
        handleSelectNodeById(d.node.id);
      })
      .on("keydown", (event: KeyboardEvent, d) => {
        if (event.key === "Enter") {
          event.preventDefault();
          handleSelectNodeById(d.node.id);
        } else if (event.key === " ") {
          event.preventDefault();
        }
      })
      .on("keyup", (event: KeyboardEvent, d) => {
        if (event.key === " ") {
          event.preventDefault();
          handleSelectNodeById(d.node.id);
        }
      });

    svg.on("click", (event: MouseEvent) => {
      if (event.defaultPrevented) return;
      handleSelectNodeById(null);
    });

    // Auto-fit when graph density/dimensions require scaling or node count changes
    if (
      positions.size > 0 &&
      (layout.virtualWidth > width + 8 || prevAutoFitCountRef.current !== nodes.length)
    ) {
      prevAutoFitCountRef.current = nodes.length;
      const coords = Array.from(positions.values());
      const minX = Math.min(...coords.map((c) => c.x)) - 44;
      const maxX = Math.max(...coords.map((c) => c.x)) + 78;
      const minY = Math.min(8, Math.min(...coords.map((c) => c.y)) - 44);
      const maxY = Math.max(...coords.map((c) => c.y)) + 44;
      const boundsW = Math.max(1, maxX - minX);
      const boundsH = Math.max(1, maxY - minY);
      const scale = Math.min(
        1.05,
        Math.max(0.35, 0.92 * Math.min(width / boundsW, height / boundsH))
      );
      const tx = width / 2 - scale * ((minX + maxX) / 2);
      const ty = height / 2 - scale * ((minY + maxY) / 2);
      const fitTransform = d3.zoomIdentity.translate(tx, ty).scale(scale);
      zoomTransformRef.current = fitTransform;
      svg.call(zoom.transform, fitTransform);
    }

    return () => {
      svg.selectAll("*").remove();
    };
  }, [
    compactNodes,
    dimensions,
    downstreamIds,
    edges,
    filterActive,
    handleSelectNodeById,
    highlightedNodeIds,
    isDark,
    layout.tierHeaders,
    layout.virtualWidth,
    nodes.length,
    positions,
    recoveryResult,
    replayCounter,
    selectedNode,
    showRecoveryOverlay,
    simulationOverlay,
    upstreamIds,
  ]);

  useEffect(() => {
    const svgEl = svgRef.current as (SVGSVGElement & {
      pauseAnimations?: () => void;
      unpauseAnimations?: () => void;
    }) | null;
    if (!svgEl) return;
    if (ripplePaused) {
      svgEl.pauseAnimations?.();
    } else {
      svgEl.unpauseAnimations?.();
    }
  }, [ripplePaused, replayCounter]);

  const handleZoomIn = () => {
    const svgEl = svgRef.current;
    const zoom = zoomBehaviorRef.current;
    if (!svgEl || !zoom) return;
    d3.select(svgEl).transition().duration(180).call(zoom.scaleBy, 1.25);
  };

  const handleZoomOut = () => {
    const svgEl = svgRef.current;
    const zoom = zoomBehaviorRef.current;
    if (!svgEl || !zoom) return;
    d3.select(svgEl).transition().duration(180).call(zoom.scaleBy, 0.8);
  };

  const handleResetView = () => {
    const svgEl = svgRef.current;
    const zoom = zoomBehaviorRef.current;
    if (!svgEl || !zoom) return;
    zoomTransformRef.current = d3.zoomIdentity;
    d3.select(svgEl).transition().duration(180).call(zoom.transform, d3.zoomIdentity);
  };

  const handleFitToScreen = () => {
    const svgEl = svgRef.current;
    const zoom = zoomBehaviorRef.current;
    if (!svgEl || !zoom || positions.size === 0) return;

    const coords = Array.from(positions.values());
    const minX = Math.min(...coords.map((c) => c.x)) - 44;
    const maxX = Math.max(...coords.map((c) => c.x)) + 74;
    const minY = Math.min(8, Math.min(...coords.map((c) => c.y)) - 44);
    const maxY = Math.max(...coords.map((c) => c.y)) + 44;

    const boundsW = Math.max(1, maxX - minX);
    const boundsH = Math.max(1, maxY - minY);
    const scale = Math.min(
      1.15,
      Math.max(0.35, 0.9 * Math.min(dimensions.width / boundsW, dimensions.height / boundsH))
    );
    const tx = dimensions.width / 2 - scale * ((minX + maxX) / 2);
    const ty = dimensions.height / 2 - scale * ((minY + maxY) / 2);
    const transform = d3.zoomIdentity.translate(tx, ty).scale(scale);
    zoomTransformRef.current = transform;
    d3.select(svgEl).transition().duration(180).call(zoom.transform, transform);
  };

  const handleConfirmDelete = async () => {
    if (!selectedNode) return;
    const deletedId = selectedNode.id;
    const cascadeCount = downstreamIds.length;
    const result = await dispatch(deleteGraphNodeThunk(deletedId));
    setConfirmDeleteOpen(false);
    if (deleteGraphNodeThunk.fulfilled.match(result)) {
      setSelectedId(null);
      setDownstreamIds([]);
      setOperationNotice({
        tone: "neutral",
        message: `Removed ${deletedId}${
          cascadeCount > 0 ? ` and ${cascadeCount} downstream node(s)` : ""
        } from active graph.`,
        canQuickUndo: true,
      });
    }
  };

  const handleUndo = async () => {
    const result = await dispatch(undoGraphThunk());
    if (undoGraphThunk.fulfilled.match(result)) {
      setSelectedId(null);
      setDownstreamIds([]);
      setOperationNotice({
        tone: "feasible",
        message: "Restored previous graph snapshot.",
      });
    }
  };

  const handleConfirmReset = async () => {
    const result = await dispatch(resetGraphThunk());
    setConfirmResetOpen(false);
    if (resetGraphThunk.fulfilled.match(result)) {
      setSelectedId(null);
      setDownstreamIds([]);
      handleResetView();
      setOperationNotice({
        tone: "feasible",
        message: "Graph restored to baseline state.",
      });
    }
  };

  const renderInspectorBody = (node: GraphNode) => {
    const tier = getNodeTier(node);
    const isDisrupted =
      simulationOverlay.active && node.id === simulationOverlay.disruptedSupplier;
    const isCritical =
      simulationOverlay.active &&
      (node.id === simulationOverlay.criticalPart ||
        simulationOverlay.breachedOrders.has(node.id));
    const isDownstreamAffected =
      simulationOverlay.active &&
      !isDisrupted &&
      !isCritical &&
      simulationOverlay.impactedNodes.has(node.id);

    return (
      <div className="flex h-full flex-col justify-between gap-4">
        <div className="space-y-4">
          <div className="flex items-start justify-between gap-2">
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-1.5">
                <Badge tone="dark">{tier}</Badge>
                {isDisrupted ? <Badge tone="breached">× Origin Disrupted</Badge> : null}
                {isCritical ? <Badge tone="breached">! Critical / Breached</Badge> : null}
                {isDownstreamAffected ? <Badge tone="critical">! Impacted</Badge> : null}
                {simulationOverlay.active && !isDisrupted && !isCritical && !isDownstreamAffected ? (
                  <Badge tone="feasible">✓ Nominal</Badge>
                ) : null}
              </div>
              <h3 className="mt-2 font-mono text-sm font-semibold text-ink">
                {node.id}
              </h3>
              <p className="text-xs text-ink-muted">{node.name ?? node.label}</p>
              {simulationOverlay.active && (isDisrupted || isCritical || isDownstreamAffected) ? (
                <p className="mt-1 font-mono text-[11px] text-status-warning">
                  Source: {simulationOverlay.disruptedSupplier} ({simulation?.event.delay_duration_hours}h)
                </p>
              ) : null}
              {recoveryResult?.options?.[0] &&
              (recoveryResult.part_id === node.id ||
                recoveryResult.options[0].supplier_id === node.id) ? (
                <p className="mt-1 font-mono text-[11px] text-status-feasible">
                  Recovery: {recoveryResult.options[0].supplier_id} ({recoveryResult.options[0].transport_mode})
                </p>
              ) : null}
            </div>
            {isXlDesktop ? (
              <button
                type="button"
                onClick={() => handleSelectNodeById(null)}
                aria-label="Close node inspector"
                className="rounded p-1 text-ink-muted hover:bg-subtle hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            ) : null}
          </div>

          <div className="space-y-1.5 rounded border border-hairline bg-canvas p-3 text-xs">
            <p className="text-[11px] font-medium text-ink-muted">
              Upstream ({upstreamIds.length})
            </p>
            {upstreamIds.length === 0 ? (
              <p className="text-[11px] text-ink-subtle">None</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {upstreamIds.map((id) => (
                  <button
                    key={id}
                    type="button"
                    onClick={() => handleSelectNodeById(id)}
                    className="rounded border border-hairline bg-surface px-2 py-0.5 text-[11px] font-medium text-ink hover:border-accent focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                  >
                    {id}
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="space-y-1.5 rounded border border-hairline bg-canvas p-3 text-xs">
            <p className="text-[11px] font-medium text-ink-muted">
              Downstream ({loadingDownstream ? "…" : downstreamIds.length})
            </p>
            {downstreamError ? (
              <p className="text-[11px] text-status-danger">{downstreamError}</p>
            ) : loadingDownstream ? (
              <p className="text-[11px] text-ink-muted">Loading…</p>
            ) : downstreamIds.length === 0 ? (
              <p className="text-[11px] text-ink-subtle">None</p>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {downstreamIds.map((id) => {
                  const breached =
                    simulationOverlay.breachedOrders.has(id) ||
                    id === simulationOverlay.criticalPart;
                  return (
                    <button
                      key={id}
                      type="button"
                      onClick={() => handleSelectNodeById(id)}
                      className={`rounded border px-2 py-0.5 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent ${
                        breached
                          ? "border-status-danger-border bg-status-danger-bg text-status-danger"
                          : "border-hairline bg-surface text-ink hover:border-accent"
                      }`}
                    >
                      {id}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <dl className="divide-y divide-hairline rounded border border-hairline bg-surface px-3 text-xs">
            {node.location ? (
              <div className="flex justify-between gap-3 py-2">
                <dt className="text-ink-muted">Location</dt>
                <dd className="font-medium text-ink">{node.location}</dd>
              </div>
            ) : null}
            {typeof node.recovery_lead_time_hours === "number" ? (
              <div className="flex justify-between gap-3 py-2">
                <dt className="text-ink-muted">Recovery Lead Time</dt>
                <dd className="font-mono font-medium tabular-nums">
                  {node.recovery_lead_time_hours}h
                </dd>
              </div>
            ) : null}
            {typeof node.initial_stock_units === "number" ? (
              <div className="flex justify-between gap-3 py-2">
                <dt className="text-ink-muted">Initial Stock</dt>
                <dd className="font-mono font-medium tabular-nums">
                  {node.initial_stock_units} units
                </dd>
              </div>
            ) : null}
            {typeof node.hourly_consumption_units === "number" ? (
              <div className="flex justify-between gap-3 py-2">
                <dt className="text-ink-muted">Hourly Burn</dt>
                <dd className="font-mono font-medium tabular-nums">
                  {node.hourly_consumption_units}/hr
                </dd>
              </div>
            ) : null}
            {typeof node.days_of_supply === "number" ? (
              <div className="flex justify-between gap-3 py-2">
                <dt className="text-ink-muted">Days of Supply</dt>
                <dd className="font-mono font-medium tabular-nums">
                  {node.days_of_supply}d
                </dd>
              </div>
            ) : null}
            {node.parts_needed ? (
              <div className="flex justify-between gap-3 py-2">
                <dt className="text-ink-muted">BOM Components</dt>
                <dd className="text-right font-mono text-[11px] font-medium">
                  {node.parts_needed}
                </dd>
              </div>
            ) : null}
            {node.customer ? (
              <div className="flex justify-between gap-3 py-2">
                <dt className="text-ink-muted">Customer</dt>
                <dd className="font-medium text-ink">{node.customer}</dd>
              </div>
            ) : null}
            {node.product_id && tier === "order" ? (
              <div className="flex justify-between gap-3 py-2">
                <dt className="text-ink-muted">Product</dt>
                <dd className="font-mono font-medium">{node.product_id}</dd>
              </div>
            ) : null}
            {typeof node.quantity === "number" ? (
              <div className="flex justify-between gap-3 py-2">
                <dt className="text-ink-muted">Order Quantity</dt>
                <dd className="font-mono font-medium tabular-nums">{node.quantity}</dd>
              </div>
            ) : null}
            {typeof node.delivery_deadline_hours === "number" ? (
              <div className="flex justify-between gap-3 py-2">
                <dt className="text-ink-muted">Delivery Deadline</dt>
                <dd className="font-mono font-medium tabular-nums">
                  Hour {node.delivery_deadline_hours}
                </dd>
              </div>
            ) : null}
            {node.note ? (
              <div className="py-2">
                <dt className="text-ink-muted">Note</dt>
                <dd className="mt-0.5 text-ink">{node.note}</dd>
              </div>
            ) : null}
          </dl>
        </div>

        <div className="border-t border-hairline pt-3">
          <Button
            variant="destructive"
            size="sm"
            disabled={!canPlan || graphLoading || loadingDownstream}
            title={!canPlan ? `Requires Planner or Admin role (current: ${role})` : undefined}
            onClick={() => setConfirmDeleteOpen(true)}
            className="w-full"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            Cascade Delete {node.id}
          </Button>
        </div>
      </div>
    );
  };

  return (
    <>
      <Card>
        <CardBody className="space-y-3 p-3.5 sm:p-4">
          {operationNotice ? (
            <div
              role="status"
              className="flex flex-wrap items-center justify-between gap-2 rounded border border-hairline bg-canvas px-3.5 py-2 text-xs text-ink"
            >
              <span>{operationNotice.message}</span>
              <div className="flex items-center gap-2">
                {operationNotice.canQuickUndo && canUndo ? (
                  <Button
                    variant="secondary"
                    size="sm"
                    disabled={graphLoading}
                    onClick={() => void handleUndo()}
                  >
                    <Undo2 className="h-3 w-3" aria-hidden="true" />
                    Undo
                  </Button>
                ) : null}
                <button
                  type="button"
                  onClick={() => setOperationNotice(null)}
                  aria-label="Dismiss notification"
                  className="rounded p-1 text-ink-muted hover:bg-subtle hover:text-ink"
                >
                  <X className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>
          ) : null}

          {graphError ? (
            <ErrorAlert
              title="Operation Failed"
              message={graphError}
            />
          ) : null}

          {nodes.length === 0 ? (
            <EmptyState
              icon={<Network className="h-7 w-7" />}
              title={
                connectionStatus === "connected"
                  ? "0 Nodes Remaining"
                  : "Graph Unavailable"
              }
              action={
                connectionStatus === "connected" ? (
                  <Button
                    variant="primary"
                    size="sm"
                    disabled={!canPlan || graphLoading}
                    title={!canPlan ? `Requires Planner or Admin role (current: ${role})` : undefined}
                    onClick={() => setConfirmResetOpen(true)}
                  >
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    Restore Baseline
                  </Button>
                ) : undefined
              }
            />
          ) : (
            <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
              <div
                ref={containerRef}
                className={`relative min-h-[440px] sm:min-h-[580px] overflow-hidden rounded border border-hairline bg-canvas/60 ${
                  selectedNode && isXlDesktop ? "xl:col-span-8" : "xl:col-span-12"
                }`}
              >
                {/* Floating Bottom-Left Status HUD with Pause, Replay & Recovery Route Controls */}
                {simulationOverlay.active ? (
                  <div className="glass-surface absolute bottom-3 left-3 z-10 flex flex-wrap items-center gap-2 rounded-lg border border-hairline-strong px-2.5 py-1.5 shadow-card">
                    <Badge tone="breached">
                      Blocked Origin: {simulationOverlay.disruptedSupplier}
                    </Badge>
                    <Badge tone="critical">
                      {simulationOverlay.affectedParts.size} Parts ·{" "}
                      {simulationOverlay.breachedOrders.size} Breached
                    </Badge>
                    <button
                      type="button"
                      onClick={() => setRipplePaused((p) => !p)}
                      className="inline-flex items-center gap-1 rounded-md border border-hairline bg-elevated px-2 py-0.5 text-[11px] font-medium text-ink transition-colors hover:border-accent hover:text-accent-label focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                    >
                      {ripplePaused ? (
                        <Play className="h-3 w-3" aria-hidden="true" />
                      ) : (
                        <Pause className="h-3 w-3" aria-hidden="true" />
                      )}
                      {ripplePaused ? "Resume" : "Pause"}
                    </button>
                    <button
                      type="button"
                      onClick={() => {
                        setRipplePaused(false);
                        setReplayCounter((c) => c + 1);
                      }}
                      className="inline-flex items-center gap-1 rounded-md border border-hairline bg-elevated px-2 py-0.5 text-[11px] font-medium text-ink transition-colors hover:border-accent hover:text-accent-label focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
                    >
                      <RotateCcw className="h-3 w-3" aria-hidden="true" />
                      Replay Ripple
                    </button>
                    {recoveryResult?.options?.[0] ? (
                      <button
                        type="button"
                        onClick={() => setShowRecoveryOverlay((v) => !v)}
                        className={`inline-flex items-center gap-1 rounded-md border px-2 py-0.5 text-[11px] font-medium transition-colors ${
                          showRecoveryOverlay
                            ? "border-status-feasible-border bg-status-feasible-bg text-status-feasible"
                            : "border-hairline bg-elevated text-ink-secondary hover:text-ink"
                        }`}
                      >
                        <ShieldCheck className="h-3 w-3" aria-hidden="true" />
                        Alt: {recoveryResult.options[0].supplier_id}
                      </button>
                    ) : null}
                  </div>
                ) : null}

                {/* Floating Graph Controls Toolbar (bottom-right avoids Tier 4 header overlap) */}
                <div
                  role="toolbar"
                  aria-label="Graph controls"
                  className="glass-surface absolute bottom-3 right-3 z-10 flex flex-wrap items-center gap-1 rounded-xl border border-hairline-strong p-1 shadow-card"
                >
                  <Tooltip content="Zoom in">
                    <Button
                      variant="tertiary"
                      size="icon"
                      disabled={nodes.length === 0}
                      onClick={handleZoomIn}
                      aria-label="Zoom in"
                    >
                      <ZoomIn className="h-3.5 w-3.5" aria-hidden="true" />
                    </Button>
                  </Tooltip>
                  <Tooltip content="Zoom out">
                    <Button
                      variant="tertiary"
                      size="icon"
                      disabled={nodes.length === 0}
                      onClick={handleZoomOut}
                      aria-label="Zoom out"
                    >
                      <ZoomOut className="h-3.5 w-3.5" aria-hidden="true" />
                    </Button>
                  </Tooltip>
                  <Tooltip content="Fit to view">
                    <Button
                      variant="tertiary"
                      size="icon"
                      disabled={nodes.length === 0}
                      onClick={handleFitToScreen}
                      aria-label="Fit to view"
                    >
                      <Maximize2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </Button>
                  </Tooltip>
                  <Tooltip content="Reset view">
                    <Button
                      variant="tertiary"
                      size="icon"
                      disabled={nodes.length === 0}
                      onClick={handleResetView}
                      aria-label="Reset view"
                    >
                      <Focus className="h-3.5 w-3.5" aria-hidden="true" />
                    </Button>
                  </Tooltip>

                  <span className="mx-0.5 h-4 w-px bg-hairline" aria-hidden="true" />

                  <Tooltip content={canPlan ? "Undo last deletion" : "Requires Planner role"}>
                    <Button
                      variant="tertiary"
                      size="icon"
                      disabled={!canPlan || !canUndo || graphLoading}
                      onClick={() => void handleUndo()}
                      aria-label="Undo"
                    >
                      <Undo2 className="h-3.5 w-3.5" aria-hidden="true" />
                    </Button>
                  </Tooltip>
                  <Tooltip content={canPlan ? "Reset graph data" : "Requires Planner role"}>
                    <Button
                      variant="tertiary"
                      size="icon"
                      disabled={!canPlan || graphLoading}
                      onClick={() => setConfirmResetOpen(true)}
                      aria-label="Reset graph"
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    </Button>
                  </Tooltip>
                </div>

                <svg
                  ref={svgRef}
                  role="region"
                  aria-label="Supply chain dependency graph"
                  className="block h-auto w-full select-none"
                />

                {tooltip.visible && tooltip.node ? (
                  <div
                    className="glass-surface pointer-events-none absolute z-20 max-w-[250px] rounded-xl border border-hairline-strong px-3 py-2 text-[11px] text-ink shadow-card-hover"
                    style={{
                      left: Math.min(dimensions.width - 256, Math.max(8, tooltip.x + 14)),
                      top: Math.max(8, tooltip.y - 12),
                    }}
                  >
                    <p className="font-semibold text-ink">{tooltip.node.id}</p>
                    <p className="mt-0.5 text-ink-secondary">
                      {tooltip.node.name ?? tooltip.node.label}
                    </p>
                    <p className="mt-0.5 text-[10px] font-semibold uppercase tracking-wider text-accent-label">
                      {getNodeTier(tooltip.node)}
                    </p>
                    {simulationOverlay.active ? (
                      <p
                        className={`mt-1.5 border-t border-hairline pt-1 text-[10px] font-semibold ${
                          tooltip.node.id === simulationOverlay.disruptedSupplier ||
                          tooltip.node.id === simulationOverlay.criticalPart ||
                          simulationOverlay.breachedOrders.has(tooltip.node.id)
                            ? "text-status-danger"
                            : simulationOverlay.impactedNodes.has(tooltip.node.id)
                              ? "text-status-warning"
                              : "text-status-feasible"
                        }`}
                      >
                        {tooltip.node.id === simulationOverlay.disruptedSupplier
                          ? "BLOCKED ORIGIN · Outbound supply halted"
                          : tooltip.node.id === simulationOverlay.criticalPart
                            ? "CRITICAL STOCKOUT · Buffer depleted"
                            : simulationOverlay.breachedOrders.has(tooltip.node.id)
                              ? "ORDER BREACHED · Delivery deadline missed"
                              : simulationOverlay.impactedNodes.has(tooltip.node.id)
                                ? "DOWNSTREAM IMPACT · Flow disrupted"
                                : "OPERATIONAL · Healthy uninterrupted flow"}
                      </p>
                    ) : null}
                  </div>
                ) : null}
              </div>

              {selectedNode && isXlDesktop ? (
                <aside
                  aria-label={`Entity inspector for ${selectedNode.id}`}
                  className="rounded border border-hairline bg-surface p-4 xl:col-span-4"
                >
                  {renderInspectorBody(selectedNode)}
                </aside>
              ) : null}
            </div>
          )}

          <div className="flex flex-wrap items-center gap-4 border-t border-hairline pt-2.5 text-[11px] text-ink-muted">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-3 rounded-sm border border-hairline-strong bg-accent" />
              Supplier
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full border border-hairline-strong bg-subtle" />
              Part
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-3.5 rounded-full bg-carbon-800" />
              Product
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full border border-status-feasible bg-surface" />
              Order
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2.5 w-2.5 rounded-full bg-signal-blue" />
              Selected Trace
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-flex h-3.5 w-3.5 items-center justify-center rounded-full bg-signal-orange text-[9px] font-bold text-white">
                !
              </span>
              Disruption / Ripple
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-flex h-3.5 w-3.5 items-center justify-center rounded-full border border-status-danger text-[9px] font-bold text-status-danger">
                ×
              </span>
              Blocked / Breached
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="inline-flex h-3.5 w-3.5 items-center justify-center rounded-full bg-status-feasible text-[9px] font-bold text-white">
                ✓
              </span>
              Healthy / Recovered
            </span>
          </div>
        </CardBody>
      </Card>

      {selectedNode && !isXlDesktop ? (
        <Drawer
          open={Boolean(selectedNode)}
          onClose={() => handleSelectNodeById(null)}
          title={`${selectedNode.id} — ${selectedNode.name ?? selectedNode.label ?? ""}`}
          subtitle={`Tier: ${getNodeTier(selectedNode)}`}
        >
          {renderInspectorBody(selectedNode)}
        </Drawer>
      ) : null}

      <ConfirmDialog
        open={confirmDeleteOpen}
        onClose={() => setConfirmDeleteOpen(false)}
        onConfirm={() => void handleConfirmDelete()}
        destructive
        loading={graphLoading}
        title={`Cascade Delete ${selectedNode?.id ?? ""}?`}
        description="Removes this entity and all downstream dependencies."
        confirmLabel="Confirm Cascade Delete"
      >
        {selectedNode ? (
          <div className="space-y-2.5">
            <p className="text-xs text-ink-secondary">
              Entity:{" "}
              <span className="font-semibold text-ink">
                {selectedNode.id}
              </span>{" "}
              ({selectedNode.name ?? selectedNode.label})
            </p>
            <div className="rounded border border-status-danger-border bg-status-danger-bg p-3 text-status-danger">
              <p className="font-semibold">
                {downstreamIds.length === 0
                  ? "0 downstream entities affected."
                  : `${downstreamIds.length} downstream entities will also be deleted:`}
              </p>
              {downstreamIds.length > 0 ? (
                <p className="mt-1 text-[11px] leading-relaxed">
                  {downstreamIds.join(", ")}
                </p>
              ) : null}
            </div>
          </div>
        ) : null}
      </ConfirmDialog>

      <ConfirmDialog
        open={confirmResetOpen}
        onClose={() => setConfirmResetOpen(false)}
        onConfirm={() => void handleConfirmReset()}
        loading={graphLoading}
        title="Reset Graph?"
        description="Restores the baseline supply network and clears undo history."
        confirmLabel="Reset Graph"
      />
    </>
  );
}
