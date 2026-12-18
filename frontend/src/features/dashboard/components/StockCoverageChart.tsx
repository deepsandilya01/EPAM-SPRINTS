"use client";

import { useMemo, useState } from "react";
import * as d3 from "d3";

import { useTheme } from "@/shared/theme/ThemeProvider";
import type { GraphNode } from "@/shared/types/graph";
import type { HourlyStockPoint } from "@/shared/types/simulation";
import { cn, formatNumber } from "@/shared/utils/format";
import {
  getPartDaysOfSupply,
  getPartStockUnits,
} from "@/shared/utils/inventory";

interface StockCoverageChartProps {
  partNodes: GraphNode[];
  depletionTimeline?: HourlyStockPoint[];
  criticalPartId?: string;
  stockoutHour?: number | null;
  filterTier?: "all" | "low" | "healthy";
}

interface CurvePoint {
  id: string;
  label: string;
  xLabel: string;
  value: number;
  stock: number;
}

export function StockCoverageChart({
  partNodes,
  depletionTimeline = [],
  criticalPartId,
  stockoutHour,
  filterTier = "all",
}: StockCoverageChartProps) {
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  const hasSimulationSeries = depletionTimeline.length > 0;
  const [mode, setMode] = useState<"depletion" | "coverage">(
    hasSimulationSeries ? "depletion" : "coverage"
  );

  const activeMode = hasSimulationSeries ? mode : "coverage";

  const width = 680;
  const height = 210;
  const pad = { top: 20, right: 24, bottom: 28, left: 42 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  const palette = useMemo(
    () => ({
      grid: isDark ? "rgba(255, 252, 247, 0.09)" : "rgba(0, 0, 0, 0.08)",
      text: isDark ? "#A39C93" : "#777169",
      copper: isDark ? "#F5F3F1" : "#000000",
      teal: isDark ? "#4ADE80" : "#15803D",
      amber: isDark ? "#FF6B35" : "#FF4704",
      coral: isDark ? "#F87171" : "#B91C1C",
      bgPill: isDark ? "#22201D" : "#F5F3F1",
    }),
    [isDark]
  );

  // Depletion area chart geometry
  const depletionGeo = useMemo(() => {
    if (depletionTimeline.length === 0) return null;
    const maxHour = Math.max(...depletionTimeline.map((p) => p.hour), 1);
    const maxUnits = Math.max(...depletionTimeline.map((p) => p.stock_units), 1);
    const xScale = d3.scaleLinear().domain([0, maxHour]).range([0, plotW]);
    const yScale = d3.scaleLinear().domain([0, maxUnits * 1.1]).range([plotH, 0]);

    const lineGen = d3
      .line<HourlyStockPoint>()
      .x((d) => xScale(d.hour))
      .y((d) => yScale(d.stock_units))
      .curve(d3.curveMonotoneX);

    const areaGen = d3
      .area<HourlyStockPoint>()
      .x((d) => xScale(d.hour))
      .y0(plotH)
      .y1((d) => yScale(d.stock_units))
      .curve(d3.curveMonotoneX);

    return {
      xScale,
      yScale,
      lineD: lineGen(depletionTimeline) ?? "",
      areaD: areaGen(depletionTimeline) ?? "",
      yTicks: yScale.ticks(4),
      xTicks: xScale.ticks(6),
    };
  }, [depletionTimeline, plotH, plotW]);

  // Smooth V40-style spline coverage curve across BOM parts
  const coverageSeries: CurvePoint[] = useMemo(() => {
    const filtered = partNodes.filter((p) => {
      const d = getPartDaysOfSupply(p);
      if (filterTier === "low") return d < 2;
      if (filterTier === "healthy") return d >= 2;
      return true;
    });
    return [...filtered]
      .sort((a, b) => getPartDaysOfSupply(a) - getPartDaysOfSupply(b))
      .map((p) => ({
        id: p.id,
        label: p.name ?? p.label ?? p.id,
        xLabel: filtered.length > 7 ? p.id.replace("PART-", "P") : p.id,
        value: getPartDaysOfSupply(p),
        stock: getPartStockUnits(p),
      }));
  }, [filterTier, partNodes]);

  const coverageGeo = useMemo(() => {
    if (coverageSeries.length === 0) return null;
    const maxDays = Math.max(...coverageSeries.map((c) => c.value), 2.5);
    const xScale = d3
      .scaleLinear()
      .domain([0, Math.max(1, coverageSeries.length - 1)])
      .range([10, plotW - 10]);
    const yScale = d3.scaleLinear().domain([0, maxDays * 1.15]).range([plotH, 0]);

    const lineGen = d3
      .line<CurvePoint>()
      .x((_, i) => xScale(i))
      .y((d) => yScale(d.value))
      .curve(d3.curveMonotoneX);

    const areaGen = d3
      .area<CurvePoint>()
      .x((_, i) => xScale(i))
      .y0(plotH)
      .y1((d) => yScale(d.value))
      .curve(d3.curveMonotoneX);

    return {
      xScale,
      yScale,
      lineD: lineGen(coverageSeries) ?? "",
      areaD: areaGen(coverageSeries) ?? "",
      yTicks: yScale.ticks(4),
    };
  }, [coverageSeries, plotH, plotW]);

  const hoveredSimPoint =
    activeMode === "depletion" &&
    hoverIdx !== null &&
    hoverIdx >= 0 &&
    hoverIdx < depletionTimeline.length
      ? depletionTimeline[hoverIdx]
      : null;

  const hoveredPart =
    activeMode === "coverage" &&
    hoverIdx !== null &&
    hoverIdx >= 0 &&
    hoverIdx < coverageSeries.length
      ? coverageSeries[hoverIdx]
      : null;

  return (
    <div className="space-y-2.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          {hasSimulationSeries ? (
            <button
              type="button"
              onClick={() => {
                setHoverIdx(null);
                setMode("depletion");
              }}
              className={cn(
                "rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors",
                activeMode === "depletion"
                  ? "border-accent bg-accent text-accent-ink"
                  : "border-hairline bg-elevated text-ink-secondary hover:text-ink"
              )}
            >
              72h Depletion Curve
            </button>
          ) : null}
          <button
            type="button"
            onClick={() => {
              setHoverIdx(null);
              setMode("coverage");
            }}
            className={cn(
              "rounded-full border px-2.5 py-0.5 text-[11px] font-medium transition-colors",
              activeMode === "coverage"
                ? "border-accent bg-accent text-accent-ink"
                : "border-hairline bg-elevated text-ink-secondary hover:text-ink"
            )}
          >
            BOM Coverage Curve
          </button>
        </div>

        <div className="font-mono text-[11px] text-ink-secondary tabular-nums">
          {hoveredSimPoint ? (
            <span>
              Hour <strong className="text-ink">{hoveredSimPoint.hour}</strong> ·{" "}
              <strong className="text-ink">
                {formatNumber(hoveredSimPoint.stock_units)} units
              </strong>
              {hoveredSimPoint.supply_blocked ? " · Supply Cut" : ""}
            </span>
          ) : hoveredPart ? (
            <span>
              <strong className="text-ink">{hoveredPart.id}</strong> (
              {hoveredPart.label}) ·{" "}
              <strong className="text-ink">{hoveredPart.value.toFixed(2)}d</strong>{" "}
              ({hoveredPart.stock}u)
            </span>
          ) : activeMode === "depletion" && criticalPartId ? (
            <span>
              Goal / Stockout: {criticalPartId} at{" "}
              {stockoutHour !== null && stockoutHour !== undefined
                ? `${formatNumber(stockoutHour)}h`
                : "Safe"}
            </span>
          ) : (
            <span>Safety Target: 2.0d minimum coverage</span>
          )}
        </div>
      </div>

      {activeMode === "depletion" && depletionGeo ? (
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-[210px] w-full select-none"
          role="img"
          aria-label="Hourly stock depletion chart"
        >
          <defs>
            <linearGradient id="v40CopperGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={palette.copper} stopOpacity="0.34" />
              <stop offset="100%" stopColor={palette.copper} stopOpacity="0.02" />
            </linearGradient>
          </defs>

          <g transform={`translate(${pad.left},${pad.top})`}>
            {depletionGeo.yTicks.map((tick) => {
              const y = depletionGeo.yScale(tick);
              return (
                <g key={tick}>
                  <line
                    x1={0}
                    x2={plotW}
                    y1={y}
                    y2={y}
                    stroke={palette.grid}
                    strokeDasharray="3 3"
                    strokeOpacity={0.65}
                  />
                  <text
                    x={-8}
                    y={y + 3.5}
                    textAnchor="end"
                    fill={palette.text}
                    fontSize="10"
                    fontFamily="var(--font-mono)"
                  >
                    {tick}
                  </text>
                </g>
              );
            })}

            {depletionGeo.xTicks.map((tick) => (
              <text
                key={tick}
                x={depletionGeo.xScale(tick)}
                y={plotH + 18}
                textAnchor="middle"
                fill={palette.text}
                fontSize="10"
                fontFamily="var(--font-mono)"
              >
                {tick}h
              </text>
            ))}

            <path d={depletionGeo.areaD} fill="url(#v40CopperGrad)" />
            <path
              d={depletionGeo.lineD}
              fill="none"
              stroke={palette.copper}
              strokeWidth={2.4}
              strokeLinecap="round"
            />

            {stockoutHour !== null && stockoutHour !== undefined ? (
              <g>
                <line
                  x1={depletionGeo.xScale(stockoutHour)}
                  x2={depletionGeo.xScale(stockoutHour)}
                  y1={0}
                  y2={plotH}
                  stroke={palette.coral}
                  strokeWidth={1.5}
                  strokeDasharray="4 4"
                />
                <circle
                  cx={depletionGeo.xScale(stockoutHour)}
                  cy={depletionGeo.yScale(0)}
                  r={4.5}
                  fill={palette.coral}
                />
              </g>
            ) : null}

            {depletionTimeline.map((pt, i) => {
              const cx = depletionGeo.xScale(pt.hour);
              const cy = depletionGeo.yScale(pt.stock_units);
              const active = hoverIdx === i;
              return (
                <g key={pt.hour}>
                  {active ? (
                    <circle
                      cx={cx}
                      cy={cy}
                      r={4.5}
                      fill={pt.supply_blocked ? palette.coral : palette.copper}
                      stroke={isDark ? "#151F2A" : "#FFFFFF"}
                      strokeWidth={2}
                    />
                  ) : null}
                  <rect
                    x={Math.max(0, cx - plotW / depletionTimeline.length / 2)}
                    y={0}
                    width={Math.max(6, plotW / depletionTimeline.length)}
                    height={plotH}
                    fill="transparent"
                    onMouseEnter={() => setHoverIdx(i)}
                    onMouseLeave={() => setHoverIdx(null)}
                  />
                </g>
              );
            })}
          </g>
        </svg>
      ) : coverageGeo ? (
        <svg
          viewBox={`0 0 ${width} ${height}`}
          className="h-[210px] w-full select-none"
          role="img"
          aria-label="BOM component days of supply smooth spline chart"
        >
          <defs>
            <linearGradient id="v40CoverageGrad" x1="0" y1="0" x2="0" y2="1">
              <stop offset="0%" stopColor={palette.copper} stopOpacity="0.34" />
              <stop offset="100%" stopColor={palette.copper} stopOpacity="0.02" />
            </linearGradient>
          </defs>

          <g transform={`translate(${pad.left},${pad.top})`}>
            {coverageGeo.yTicks.map((tick) => {
              const y = coverageGeo.yScale(tick);
              return (
                <g key={tick}>
                  <line
                    x1={0}
                    x2={plotW}
                    y1={y}
                    y2={y}
                    stroke={palette.grid}
                    strokeDasharray="3 3"
                    strokeOpacity={0.6}
                  />
                  <text
                    x={-8}
                    y={y + 3.5}
                    textAnchor="end"
                    fill={palette.text}
                    fontSize="10"
                    fontFamily="var(--font-mono)"
                  >
                    {tick}d
                  </text>
                </g>
              );
            })}

            {/* Goal / safety buffer dotted target line matching V40 */}
            <line
              x1={0}
              x2={plotW}
              y1={coverageGeo.yScale(2)}
              y2={coverageGeo.yScale(2)}
              stroke={palette.teal}
              strokeWidth={1.3}
              strokeDasharray="4 4"
            />
            <text
              x={plotW - 4}
              y={coverageGeo.yScale(2) - 5}
              textAnchor="end"
              fill={palette.teal}
              fontSize="10"
              fontWeight="600"
              fontFamily="var(--font-mono)"
            >
              Goal 2.0d
            </text>

            <path d={coverageGeo.areaD} fill="url(#v40CoverageGrad)" />
            <path
              d={coverageGeo.lineD}
              fill="none"
              stroke={palette.copper}
              strokeWidth={2.5}
              strokeLinecap="round"
            />

            {coverageSeries.map((pt, idx) => {
              const cx = coverageGeo.xScale(idx);
              const cy = coverageGeo.yScale(pt.value);
              const isHovered = hoverIdx === idx;
              const dotFill =
                pt.value < 1
                  ? palette.coral
                  : pt.value < 2
                    ? palette.amber
                    : palette.teal;
              return (
                <g
                  key={pt.id}
                  onMouseEnter={() => setHoverIdx(idx)}
                  onMouseLeave={() => setHoverIdx(null)}
                  className="cursor-pointer"
                >
                  <circle
                    cx={cx}
                    cy={cy}
                    r={isHovered ? 5.5 : 3.5}
                    fill={dotFill}
                    stroke={isDark ? "#182431" : "#FFFFFF"}
                    strokeWidth={1.5}
                  />
                  <text
                    x={cx}
                    y={plotH + 18}
                    textAnchor="middle"
                    fill={palette.text}
                    fontSize="10"
                    fontFamily="var(--font-mono)"
                  >
                    {pt.xLabel}
                  </text>
                  <rect
                    x={cx - plotW / Math.max(coverageSeries.length, 1) / 2}
                    y={0}
                    width={plotW / Math.max(coverageSeries.length, 1)}
                    height={plotH}
                    fill="transparent"
                  />
                </g>
              );
            })}
          </g>
        </svg>
      ) : (
        <div className="flex h-[210px] items-center justify-center rounded-xl border border-hairline bg-elevated text-xs text-ink-secondary">
          No matching BOM components in this filter.
        </div>
      )}
    </div>
  );
}
