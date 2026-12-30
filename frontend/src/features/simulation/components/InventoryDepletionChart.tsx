"use client";

import { useEffect, useRef, useState } from "react";
import * as d3 from "d3";
import { LineChart } from "lucide-react";

import { Badge } from "@/shared/components/Badge";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import { EmptyState } from "@/shared/components/EmptyState";
import { useTheme } from "@/shared/theme/ThemeProvider";
import type { HourlyStockPoint } from "@/shared/types/simulation";

interface InventoryDepletionChartProps {
  timeline: HourlyStockPoint[];
  selectedHour: number;
  stockoutHour: number | null;
  partId?: string;
  delayHours?: number;
  onSelectHour?: (hour: number) => void;
}

interface TooltipState {
  visible: boolean;
  x: number;
  y: number;
  point: HourlyStockPoint | null;
}

export function InventoryDepletionChart({
  timeline,
  selectedHour,
  stockoutHour,
  partId,
  delayHours,
  onSelectHour,
}: InventoryDepletionChartProps) {
  const { theme } = useTheme();
  const isDark = theme === "dark";
  const containerRef = useRef<HTMLDivElement | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);
  const [dimensions, setDimensions] = useState({ width: 760, height: 320 });
  const [tooltip, setTooltip] = useState<TooltipState>({
    visible: false,
    x: 0,
    y: 0,
    point: null,
  });

  const minHour =
    timeline.length > 0 ? Math.min(...timeline.map((p) => p.hour)) : 0;
  const maxHour =
    timeline.length > 0 ? Math.max(...timeline.map((p) => p.hour)) : 72;

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const updateSize = () => {
      const rect = el.getBoundingClientRect();
      if (rect.width > 0) {
        setDimensions({
          width: Math.max(240, Math.floor(rect.width)),
          height: rect.width < 520 ? 250 : 310,
        });
      }
    };

    updateSize();
    const observer = new ResizeObserver(updateSize);
    observer.observe(el);

    return () => observer.disconnect();
  }, [timeline.length]);

  useEffect(() => {
    const svgEl = svgRef.current;
    if (!svgEl) return;

    const svg = d3.select(svgEl);
    svg.selectAll("*").remove();

    if (timeline.length === 0) {
      return;
    }

    const margin = { top: 24, right: 24, bottom: 42, left: 56 };
    const innerWidth = Math.max(120, dimensions.width - margin.left - margin.right);
    const innerHeight = Math.max(120, dimensions.height - margin.top - margin.bottom);

    const maxStock = d3.max(timeline, (d) => d.stock_units) ?? 10;
    const yMax = maxStock > 0 ? maxStock * 1.15 : 10;

    const xDomainMax = Math.max(minHour + 1, maxHour);
    const xScale = d3.scaleLinear().domain([minHour, xDomainMax]).range([0, innerWidth]);
    const yScale = d3.scaleLinear().domain([0, yMax]).nice().range([innerHeight, 0]);

    const root = svg
      .attr("viewBox", `0 0 ${dimensions.width} ${dimensions.height}`)
      .attr("width", dimensions.width)
      .attr("height", dimensions.height)
      .append("g")
      .attr("transform", `translate(${margin.left},${margin.top})`);

    const axisStroke = isDark ? "rgba(255, 252, 247, 0.18)" : "rgba(0, 0, 0, 0.16)";
    const gridStroke = isDark ? "rgba(255, 252, 247, 0.09)" : "rgba(0, 0, 0, 0.08)";
    const textMuted = isDark ? "#A39C93" : "#777169";
    const lineColor = isDark ? "#F5F3F1" : "#000000";
    const blockedFill = isDark ? "rgba(255, 107, 53, 0.10)" : "rgba(255, 71, 4, 0.08)";
    const pointStroke = isDark ? "#0E0D0C" : "#FFFFFF";
    const cursorColor = isDark ? "#4D82FF" : "#0447FF";
    const stockoutColor = isDark ? "#FF6B35" : "#FF4704";

    root
      .append("g")
      .attr("class", "grid-y")
      .call(
        d3
          .axisLeft(yScale)
          .ticks(5)
          .tickSize(-innerWidth)
          .tickFormat(() => "")
      )
      .call((g) => g.select(".domain").remove())
      .call((g) =>
        g
          .selectAll("line")
          .attr("stroke", gridStroke)
          .attr("stroke-dasharray", "2,2")
      );

    if (typeof delayHours === "number" && delayHours > 0) {
      const clampedDelay = Math.min(xDomainMax, delayHours);
      root
        .append("rect")
        .attr("x", xScale(minHour))
        .attr("y", 0)
        .attr("width", Math.max(0, xScale(clampedDelay) - xScale(minHour)))
        .attr("height", innerHeight)
        .attr("fill", blockedFill)
        .attr("opacity", 0.95);

      const blockedLabelX = Math.max(
        78,
        Math.min(innerWidth - 78, xScale((minHour + clampedDelay) / 2))
      );
      root
        .append("text")
        .attr("x", blockedLabelX)
        .attr("y", 14)
        .attr("text-anchor", "middle")
        .attr("fill", textMuted)
        .attr("font-size", "10px")
        .attr("font-weight", "500")
        .attr("font-family", "var(--font-sans)")
        .style("font-variant-numeric", "tabular-nums")
        .text(`Supply Blocked (${minHour}–${clampedDelay.toFixed(0)}h)`);
    }

    const areaGenerator = d3
      .area<HourlyStockPoint>()
      .x((d) => xScale(d.hour))
      .y0(innerHeight)
      .y1((d) => yScale(d.stock_units))
      .curve(d3.curveMonotoneX);

    root
      .append("path")
      .datum(timeline)
      .attr("fill", lineColor)
      .attr("fill-opacity", isDark ? 0.09 : 0.05)
      .attr("d", areaGenerator);

    const lineGenerator = d3
      .line<HourlyStockPoint>()
      .x((d) => xScale(d.hour))
      .y((d) => yScale(d.stock_units))
      .curve(d3.curveMonotoneX);

    const curvePath = root
      .append("path")
      .datum(timeline)
      .attr("fill", "none")
      .attr("stroke", lineColor)
      .attr("stroke-width", 2.4)
      .attr("d", lineGenerator);

    const prefersReducedMotion =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const totalLength = curvePath.node()?.getTotalLength?.() ?? 0;
    if (!prefersReducedMotion && totalLength > 0) {
      curvePath
        .attr("stroke-dasharray", `${totalLength} ${totalLength}`)
        .attr("stroke-dashoffset", totalLength)
        .transition()
        .duration(480)
        .ease(d3.easeCubicOut)
        .attr("stroke-dashoffset", 0);
    }

    root
      .append("line")
      .attr("x1", 0)
      .attr("x2", innerWidth)
      .attr("y1", yScale(0))
      .attr("y2", yScale(0))
      .attr("stroke", axisStroke)
      .attr("stroke-width", 1);

    const tickStep = xDomainMax <= 72 ? 8 : Math.ceil(xDomainMax / 9);
    const xTicks: number[] = [];
    for (let h = minHour; h <= xDomainMax; h += tickStep) {
      xTicks.push(h);
    }
    if (xTicks[xTicks.length - 1] !== xDomainMax) {
      xTicks.push(xDomainMax);
    }

    root
      .append("g")
      .attr("transform", `translate(0,${innerHeight})`)
      .call(
        d3
          .axisBottom(xScale)
          .tickValues(xTicks)
          .tickFormat((d) => `${d}h`)
      )
      .call((g) => g.select(".domain").attr("stroke", axisStroke))
      .call((g) => g.selectAll("line").attr("stroke", axisStroke))
      .call((g) =>
        g
          .selectAll("text")
          .attr("fill", textMuted)
          .attr("font-size", "10px")
          .attr("font-family", "var(--font-sans)")
          .style("font-variant-numeric", "tabular-nums")
      );

    root
      .append("g")
      .call(d3.axisLeft(yScale).ticks(5))
      .call((g) => g.select(".domain").attr("stroke", axisStroke))
      .call((g) => g.selectAll("line").attr("stroke", axisStroke))
      .call((g) =>
        g
          .selectAll("text")
          .attr("fill", textMuted)
          .attr("font-size", "10px")
          .attr("font-family", "var(--font-sans)")
          .style("font-variant-numeric", "tabular-nums")
      );

    root
      .append("text")
      .attr("x", innerWidth / 2)
      .attr("y", innerHeight + 34)
      .attr("text-anchor", "middle")
      .attr("fill", textMuted)
      .attr("font-size", "11px")
      .attr("font-family", "var(--font-sans)")
      .text(`Simulation Horizon (Hours ${minHour}–${xDomainMax})`);

    root
      .append("text")
      .attr("transform", "rotate(-90)")
      .attr("x", -innerHeight / 2)
      .attr("y", -42)
      .attr("text-anchor", "middle")
      .attr("fill", textMuted)
      .attr("font-size", "11px")
      .attr("font-family", "var(--font-sans)")
      .text("Remaining Inventory (Units)");

    if (stockoutHour !== null && stockoutHour >= minHour && stockoutHour <= xDomainMax) {
      const sx = xScale(stockoutHour);
      root
        .append("line")
        .attr("x1", sx)
        .attr("x2", sx)
        .attr("y1", 0)
        .attr("y2", innerHeight)
        .attr("stroke", stockoutColor)
        .attr("stroke-width", 1.5)
        .attr("stroke-dasharray", "4,3");

      root
        .append("circle")
        .attr("cx", sx)
        .attr("cy", yScale(0))
        .attr("r", 4.5)
        .attr("fill", stockoutColor)
        .attr("stroke", pointStroke)
        .attr("stroke-width", 1.5);

      const labelAnchor = sx > innerWidth * 0.72 ? "end" : "start";
      const labelDx = sx > innerWidth * 0.72 ? -6 : 6;
      root
        .append("text")
        .attr("x", sx + labelDx)
        .attr("y", 28)
        .attr("text-anchor", labelAnchor)
        .attr("fill", stockoutColor)
        .attr("font-size", "10px")
        .attr("font-weight", "600")
        .attr("font-family", "var(--font-sans)")
        .style("font-variant-numeric", "tabular-nums")
        .text(`Stockout at Hour ${stockoutHour.toFixed(1)}`);
    }

    const selectedPoint =
      timeline.find((p) => p.hour === selectedHour) ??
      timeline[Math.min(Math.max(0, selectedHour), timeline.length - 1)];

    if (selectedPoint) {
      const cx = xScale(selectedPoint.hour);
      const cy = yScale(selectedPoint.stock_units);

      root
        .append("line")
        .attr("x1", cx)
        .attr("x2", cx)
        .attr("y1", 0)
        .attr("y2", innerHeight)
        .attr("stroke", cursorColor)
        .attr("stroke-width", 1.25);

      root
        .append("circle")
        .attr("cx", cx)
        .attr("cy", cy)
        .attr("r", 5)
        .attr("fill", cursorColor)
        .attr("stroke", pointStroke)
        .attr("stroke-width", 2);
    }

    root
      .append("rect")
      .attr("width", innerWidth)
      .attr("height", innerHeight)
      .attr("fill", "transparent")
      .style("cursor", "crosshair")
      .on("pointermove", (event: PointerEvent) => {
        const [mx] = d3.pointer(event);
        const hoveredHour = Math.max(
          minHour,
          Math.min(xDomainMax, Math.round(xScale.invert(mx)))
        );
        const point =
          timeline.find((p) => p.hour === hoveredHour) ??
          timeline[Math.min(hoveredHour, timeline.length - 1)] ??
          null;

        if (!point) return;

        const px = margin.left + xScale(point.hour);
        const py = margin.top + yScale(point.stock_units);

        setTooltip({
          visible: true,
          x: px,
          y: py,
          point,
        });
      })
      .on("pointerleave", () => {
        setTooltip((prev) => ({ ...prev, visible: false }));
      })
      .on("click", (event: MouseEvent) => {
        if (!onSelectHour) return;
        const [mx] = d3.pointer(event);
        const clickedHour = Math.max(
          minHour,
          Math.min(xDomainMax, Math.round(xScale.invert(mx)))
        );
        onSelectHour(clickedHour);
      });

    return () => {
      svg.selectAll("*").remove();
    };
  }, [
    delayHours,
    dimensions.height,
    dimensions.width,
    isDark,
    maxHour,
    minHour,
    onSelectHour,
    selectedHour,
    stockoutHour,
    timeline,
  ]);

  return (
    <Card>
      <CardHeader
        title={`Depletion Curve (${minHour}–${maxHour}h)`}
        action={
          <div className="flex flex-wrap items-center gap-2">
            {partId ? <Badge tone="neutral">{partId}</Badge> : null}
            {stockoutHour !== null ? (
              <Badge tone="breached">Stockout {stockoutHour.toFixed(1)}h</Badge>
            ) : timeline.length > 0 ? (
              <Badge tone="feasible">No Stockout</Badge>
            ) : null}
            <Badge tone="info">Hour {selectedHour}</Badge>
          </div>
        }
      />
      <CardBody>
        {timeline.length === 0 ? (
          <EmptyState
            icon={<LineChart className="h-7 w-7" aria-hidden="true" />}
            title="No Timeline Data"
          />
        ) : (
          <div ref={containerRef} className="relative w-full overflow-hidden">
            <svg
              ref={svgRef}
              role="img"
              aria-label={`Inventory depletion line chart for ${partId ?? "critical part"} across hours ${minHour} to ${maxHour}`}
              className="block h-auto w-full select-none"
            />

            {tooltip.visible && tooltip.point ? (
              <div
                className="pointer-events-none absolute z-20 rounded-xl border border-hairline-strong bg-carbon-950 px-3 py-2 text-[11px] text-carbon-ink shadow-card-hover tabular-nums"
                style={{
                  left: Math.min(dimensions.width - 180, Math.max(8, tooltip.x + 12)),
                  top: Math.max(8, tooltip.y - 54),
                }}
              >
                <div className="font-semibold">Hour {tooltip.point.hour}</div>
                <div className="mt-0.5 opacity-80">
                  Remaining Stock:{" "}
                  <span className="font-medium">
                    {tooltip.point.stock_units.toFixed(2)} units
                  </span>
                </div>
                <div className="mt-0.5 opacity-75">
                  Supply:{" "}
                  <span className="font-medium">
                    {tooltip.point.supply_blocked ? "Blocked" : "Resumed"}
                  </span>
                </div>
              </div>
            ) : null}

            <div className="mt-2.5 flex flex-wrap items-center gap-4 border-t border-hairline pt-2.5 text-[11px] text-ink-muted">
              <span className="inline-flex items-center gap-1.5">
                <span className="h-0.5 w-4 bg-ink" />
                Stock Level
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full bg-signal-blue" />
                Selected Hour
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="h-0.5 w-4 border-t-2 border-dashed border-signal-orange" />
                Stockout
              </span>
            </div>
          </div>
        )}
      </CardBody>
    </Card>
  );
}
