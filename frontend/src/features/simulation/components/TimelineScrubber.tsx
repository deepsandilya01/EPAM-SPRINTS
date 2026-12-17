"use client";

import type { CSSProperties } from "react";
import { Minus, Plus, RotateCcw } from "lucide-react";

import {
  selectDepletionTimeline,
  selectSelectedTimelineHour,
  selectSelectedTimelinePoint,
  selectStockoutHour,
} from "@/features/simulation/slices/simulationSelectors";
import { setSelectedTimelineHour } from "@/features/simulation/slices/simulationSlice";
import { Badge } from "@/shared/components/Badge";
import { Button } from "@/shared/components/Button";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import { TIMELINE_MAX_HOUR, TIMELINE_MIN_HOUR } from "@/shared/utils/constants";
import { useAppDispatch, useAppSelector } from "@/store";

export function TimelineScrubber() {
  const dispatch = useAppDispatch();
  const timeline = useAppSelector(selectDepletionTimeline);
  const selectedHour = useAppSelector(selectSelectedTimelineHour);
  const selectedPoint = useAppSelector(selectSelectedTimelinePoint);
  const stockoutHour = useAppSelector(selectStockoutHour);

  const hasTimeline = timeline.length > 0;
  const minHour = hasTimeline
    ? Math.min(...timeline.map((pt) => pt.hour))
    : TIMELINE_MIN_HOUR;
  const maxHour = hasTimeline
    ? Math.max(...timeline.map((pt) => pt.hour))
    : TIMELINE_MAX_HOUR;

  const updateHour = (hour: number) => {
    const clamped = Math.max(minHour, Math.min(maxHour, Math.round(hour)));
    dispatch(setSelectedTimelineHour(clamped));
  };

  const ticks = Array.from(new Set([0, 12, 24, 36, 48, 60, maxHour]))
    .filter((h) => h >= minHour && h <= maxHour)
    .sort((a, b) => a - b);

  const sliderStyle = {
    "--attr-min": String(minHour),
    "--attr-max": String(maxHour),
    "--control-value": String(selectedHour),
  } as CSSProperties;

  return (
    <Card>
      <CardHeader
        title={`Timeline (${minHour}–${maxHour}h)`}
        action={
          <div className="flex flex-wrap items-center gap-2">
            {stockoutHour !== null ? (
              <Button
                type="button"
                variant="secondary"
                size="sm"
                disabled={!hasTimeline}
                onClick={() => updateHour(Math.round(stockoutHour))}
                className="border-status-breached-border bg-status-breached-bg text-status-breached hover:bg-status-breached-bg/80 tabular-nums"
              >
                Stockout ({stockoutHour.toFixed(0)}h)
              </Button>
            ) : null}
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={!hasTimeline || selectedHour === minHour}
              onClick={() => updateHour(minHour)}
              className="tabular-nums"
            >
              <RotateCcw className="h-3 w-3" aria-hidden="true" />
              {minHour}h
            </Button>
          </div>
        }
      />
      <CardBody className="space-y-3.5">
        <div className="flex items-center gap-3">
          <Button
            type="button"
            variant="secondary"
            size="icon"
            disabled={!hasTimeline || selectedHour <= minHour}
            onClick={() => updateHour(selectedHour - 1)}
            aria-label="Previous hour"
          >
            <Minus className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>

          <div className="flex-1">
            <label htmlFor="hour-timeline-slider" className="sr-only">
              Timeline hour ({minHour} to {maxHour})
            </label>
            <input
              id="hour-timeline-slider"
              type="range"
              min={minHour}
              max={maxHour}
              step={1}
              disabled={!hasTimeline}
              value={selectedHour}
              onChange={(e) => updateHour(Number(e.target.value))}
              style={sliderStyle}
              aria-valuetext={`Hour ${selectedHour}${selectedPoint ? `, ${selectedPoint.stock_units.toFixed(2)} units remaining` : ""}`}
              className="reflow-slider disabled:cursor-not-allowed disabled:opacity-40"
            />
            <div className="flex justify-between text-[11px] text-ink-muted tabular-nums">
              {ticks.map((h) => (
                <span key={h}>{h}h</span>
              ))}
            </div>
          </div>

          <Button
            type="button"
            variant="secondary"
            size="icon"
            disabled={!hasTimeline || selectedHour >= maxHour}
            onClick={() => updateHour(selectedHour + 1)}
            aria-label="Next hour"
          >
            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-hairline pt-3 text-xs tabular-nums">
          <span className="font-medium text-ink">Hour {selectedHour}</span>
          <span className="font-medium text-ink">
            {selectedPoint ? `${selectedPoint.stock_units.toFixed(2)} units` : "—"}
          </span>
          {!selectedPoint ? (
            <Badge tone="neutral">No timeline</Badge>
          ) : selectedPoint.supply_blocked ? (
            <Badge tone="breached">Supply Blocked</Badge>
          ) : (
            <Badge tone="feasible">Resumed</Badge>
          )}
        </div>
      </CardBody>
    </Card>
  );
}
