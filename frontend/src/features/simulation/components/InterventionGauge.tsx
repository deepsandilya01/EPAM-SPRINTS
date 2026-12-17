"use client";

import { AlertTriangle, CheckCircle2, Gauge, XCircle } from "lucide-react";

import { Badge, type BadgeTone } from "@/shared/components/Badge";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import { EmptyState } from "@/shared/components/EmptyState";
import type { InterventionWindowResult } from "@/shared/types/simulation";
import { formatDeltaT, formatNumber } from "@/shared/utils/format";

interface InterventionGaugeProps {
  intervention: InterventionWindowResult | null;
}

function getStatusConfig(status: string): {
  tone: BadgeTone;
  panelClass: string;
  barClass: string;
  Icon: typeof CheckCircle2;
} {
  const normalized = status.toUpperCase();
  if (normalized === "FEASIBLE") {
    return {
      tone: "feasible",
      panelClass:
        "border-status-feasible-border bg-status-feasible-bg text-status-feasible",
      barClass: "bg-status-feasible",
      Icon: CheckCircle2,
    };
  }
  if (normalized === "CRITICAL") {
    return {
      tone: "critical",
      panelClass:
        "border-status-critical-border bg-status-critical-bg text-status-critical",
      barClass: "bg-signal-orange",
      Icon: AlertTriangle,
    };
  }
  return {
    tone: "breached",
    panelClass:
      "border-status-breached-border bg-status-breached-bg text-status-breached",
    barClass: "bg-status-danger",
    Icon: XCircle,
  };
}

export function InterventionGauge({ intervention }: InterventionGaugeProps) {
  if (!intervention) {
    return (
      <Card className="h-full">
        <CardHeader
          title="Intervention Window"
          helpText="ΔT = T_stockout − T_current − t_recovery"
        />
        <CardBody>
          <EmptyState
            icon={<Gauge className="h-6 w-6" aria-hidden="true" />}
            title="No Intervention Data"
          />
        </CardBody>
      </Card>
    );
  }

  const config = getStatusConfig(intervention.status);
  const StatusIcon = config.Icon;

  const stockoutVal = intervention.stockout_hour ?? 0;
  const recoveryVal = intervention.recovery_lead_time_hours;
  const maxAxis = Math.max(stockoutVal, recoveryVal, 1);
  const recoveryPct = Math.min(100, Math.max(0, (recoveryVal / maxAxis) * 100));
  const deltaPct =
    intervention.delta_t_hours !== null && intervention.delta_t_hours > 0
      ? Math.min(100 - recoveryPct, (intervention.delta_t_hours / maxAxis) * 100)
      : 0;

  return (
    <Card className="h-full">
      <CardHeader
        title="Intervention Window"
        helpText="ΔT = T_stockout − T_current − t_recovery"
        action={<Badge tone={config.tone}>{intervention.status}</Badge>}
      />
      <CardBody className="space-y-4">
        <div className={`rounded border p-3.5 ${config.panelClass}`}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <StatusIcon className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span className="text-xs font-semibold">
                {formatDeltaT(intervention.delta_t_hours)} Buffer ·{" "}
                {intervention.is_feasible ? "Feasible" : "Breached"}
              </span>
            </div>
            <span className="text-xl font-normal tracking-[-0.02em] tabular-nums">
              {formatDeltaT(intervention.delta_t_hours)}
            </span>
          </div>
        </div>

        <div className="rounded border border-hairline bg-canvas/70 p-3">
          <div className="mb-1.5 flex items-center justify-between text-[11px] text-ink-muted tabular-nums">
            <span>Now {formatNumber(intervention.current_hour)}h</span>
            <span>
              Stockout{" "}
              {intervention.stockout_hour !== null
                ? `${formatNumber(intervention.stockout_hour)}h`
                : "None"}
            </span>
          </div>

          <div
            className="flex h-3 w-full overflow-hidden rounded border border-hairline bg-surface"
            role="img"
            aria-label={`Intervention proportion bar: recovery lead time ${formatNumber(recoveryVal)}h, buffer ${formatDeltaT(intervention.delta_t_hours)}`}
          >
            <div
              className="h-full bg-ink"
              style={{ width: `${recoveryPct}%` }}
            />
            {deltaPct > 0 ? (
              <div
                className={`h-full ${config.barClass}`}
                style={{ width: `${deltaPct}%` }}
              />
            ) : null}
          </div>

          <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-[11px] text-ink-muted tabular-nums">
            <span className="inline-flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-sm bg-ink" />
              Lead {formatNumber(recoveryVal)}h
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className={`h-2 w-2 rounded-sm ${config.barClass}`} />
              Buffer {formatDeltaT(intervention.delta_t_hours)}
            </span>
          </div>
        </div>

        <dl className="grid grid-cols-2 gap-2.5 sm:grid-cols-4 xl:grid-cols-2">
          <div className="rounded border border-hairline bg-surface p-2.5">
            <dt className="text-[11px] text-ink-muted">Stockout</dt>
            <dd className="mt-0.5 text-sm font-medium text-ink tabular-nums">
              {intervention.stockout_hour !== null
                ? `${formatNumber(intervention.stockout_hour)}h`
                : "None"}
            </dd>
          </div>
          <div className="rounded border border-hairline bg-surface p-2.5">
            <dt className="text-[11px] text-ink-muted">Lead Time</dt>
            <dd className="mt-0.5 text-sm font-medium text-ink tabular-nums">
              {formatNumber(intervention.recovery_lead_time_hours)}h
            </dd>
          </div>
          <div className="col-span-2 rounded border border-hairline bg-surface p-2.5">
            <dt className="text-[11px] text-ink-muted">Breached Orders</dt>
            <dd className="mt-0.5 text-xs font-medium text-ink tabular-nums">
              {intervention.affected_order_ids.length > 0
                ? intervention.affected_order_ids.join(", ")
                : "None"}
            </dd>
          </div>
        </dl>
      </CardBody>
    </Card>
  );
}
