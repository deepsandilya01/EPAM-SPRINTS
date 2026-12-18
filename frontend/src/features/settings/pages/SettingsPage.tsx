"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import {
  AlertCircle,
  Check,
  ChevronDown,
  ChevronUp,
  RefreshCw,
  RotateCcw,
  Server,
  Terminal,
} from "lucide-react";

import {
  fetchDatabaseHealthThunk,
} from "@/features/dashboard/slices/dashboardSlice";
import { resetRecoveryState } from "@/features/recovery/slices/recoverySlice";
import { resetSimulationState } from "@/features/simulation/slices/simulationSlice";
import { Badge } from "@/shared/components/Badge";
import { Button } from "@/shared/components/Button";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import { FormField, Input } from "@/shared/components/FormControls";
import { MetricStrip } from "@/shared/components/MetricStrip";
import { PageTransition } from "@/shared/components/Motion";
import { PageHeader } from "@/shared/components/PageHeader";
import { HelpTip } from "@/shared/components/Tooltip";
import { useBackendSync } from "@/shared/hooks/useBackendSync";
import { getApiBaseUrl, setApiBaseUrl } from "@/shared/services/api/axiosInstance";
import { API_BASE_URL } from "@/shared/utils/constants";
import { useAppDispatch, useAppSelector } from "@/store";

function validateBackendUrl(rawValue: string): string | null {
  const trimmed = rawValue.trim();
  if (!trimmed) return null;
  try {
    const parsed = new URL(trimmed);
    if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
      return "URL must start with http:// or https://.";
    }
    return null;
  } catch {
    return "Enter a valid URL (for example http://localhost:5001) or leave blank.";
  }
}

export function SettingsPage() {
  const dispatch = useAppDispatch();
  const {
    connectionStatus,
    health,
    readiness,
    nodes,
    edges,
    hasLoadedGraph,
    graphLoading,
    graphError,
    refreshBackendData,
  } = useBackendSync();
  const dbHealth = useAppSelector((state) => state.dashboard.dbHealth);
  const simRunCount = useAppSelector((state) => state.simulation.sessionRuns.length);
  const hasActiveSim = useAppSelector((state) =>
    Boolean(state.simulation.latestResponse)
  );
  const recoveryPlanId = useAppSelector(
    (state) => state.recovery.result?.plan_id ?? null
  );
  const recoveryOptionsCount = useAppSelector(
    (state) => state.recovery.options.length
  );

  const [urlInput, setUrlInput] = useState(() => getApiBaseUrl());
  const [effectiveUrl, setEffectiveUrl] = useState(() => getApiBaseUrl());
  const [urlError, setUrlError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState(false);
  const [stateNotice, setStateNotice] = useState<string | null>(null);
  const [showAdvancedDebug, setShowAdvancedDebug] = useState(false);
  const noticeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const hasOverride = effectiveUrl !== API_BASE_URL;

  const triggerStateNotice = (message: string) => {
    setStateNotice(message);
    setTimeout(() => setStateNotice(null), 2500);
  };

  const handleResetEndpoint = () => {
    setApiBaseUrl(API_BASE_URL);
    setEffectiveUrl(API_BASE_URL);
    setUrlInput(API_BASE_URL);
    setUrlError(null);
    setSavedNotice(true);
    refreshBackendData();
    if (noticeTimerRef.current) {
      clearTimeout(noticeTimerRef.current);
    }
    noticeTimerRef.current = setTimeout(() => setSavedNotice(false), 2500);
    void dispatch(fetchDatabaseHealthThunk());
  };

  const handleSaveEndpoint = (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const validationError = validateBackendUrl(urlInput);
    if (validationError) {
      setUrlError(validationError);
      return;
    }

    const normalized = urlInput.trim().replace(/\/+$/, "");
    setApiBaseUrl(normalized);
    setEffectiveUrl(normalized);
    setUrlInput(normalized);
    setUrlError(null);
    setSavedNotice(true);
    refreshBackendData();
    if (noticeTimerRef.current) {
      clearTimeout(noticeTimerRef.current);
    }
    noticeTimerRef.current = setTimeout(() => setSavedNotice(false), 2500);
    void dispatch(fetchDatabaseHealthThunk());
  };

  useEffect(() => {
    void dispatch(fetchDatabaseHealthThunk());
    return () => {
      if (noticeTimerRef.current) {
        clearTimeout(noticeTimerRef.current);
      }
    };
  }, [dispatch]);

  return (
    <PageTransition className="space-y-6">
      <PageHeader
        title="Settings"
        actions={
          <Button
            type="button"
            variant="primary"
            size="sm"
            disabled={graphLoading}
            onClick={refreshBackendData}
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${graphLoading ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
            {graphLoading ? "Syncing…" : "Test & Sync"}
          </Button>
        }
      />

      {graphError ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded border border-status-critical-border bg-status-critical-bg px-4 py-3 text-xs text-status-critical"
        >
          <div className="flex items-center gap-2">
            <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{graphError}</span>
          </div>
          <Button
            type="button"
            variant="secondary"
            size="sm"
            disabled={graphLoading}
            onClick={refreshBackendData}
          >
            Retry
          </Button>
        </div>
      ) : null}

      <MetricStrip
        items={[
          {
            label: "Connection",
            value:
              connectionStatus === "connected"
                ? "Connected"
                : connectionStatus === "checking"
                  ? "Checking…"
                  : "Offline",
          },
          {
            label: "Version",
            value: health ? `v${health.version}` : "—",
          },
          {
            label: "Storage",
            value: health
              ? health.database_backed
                ? "PostgreSQL"
                : "JSON / Memory"
              : "Unknown",
          },
          {
            label: "Network",
            value: hasLoadedGraph ? `${nodes.length}N · ${edges.length}E` : "Not loaded",
          },
        ]}
      />

      <Card>
        <CardHeader
          title="Server Connection"
          action={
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
              {connectionStatus}
            </Badge>
          }
        />
        <CardBody>
          <form
            onSubmit={handleSaveEndpoint}
            noValidate
            className="flex flex-col gap-3 sm:flex-row sm:items-end"
          >
            <div className="flex-1">
              <FormField
                id="api-base-url"
                label="API URL"
                helpText="Optional http:// or https:// endpoint override for this browser session. Leave blank for same-origin routing."
                error={urlError}
              >
                <Input
                  id="api-base-url"
                  type="url"
                  placeholder="Same-origin or http://localhost:5001"
                  value={urlInput}
                  hasError={Boolean(urlError)}
                  aria-invalid={urlError ? "true" : "false"}
                  aria-describedby={urlError ? "api-base-url-error" : undefined}
                  onChange={(e) => {
                    setUrlInput(e.target.value);
                    if (urlError) setUrlError(null);
                  }}
                />
              </FormField>
            </div>

            <div className="flex items-center gap-2 sm:pb-[2px]">
              {hasOverride ? (
                <Button
                  type="button"
                  variant="secondary"
                  size="sm"
                  aria-label="Reset API URL to default"
                  onClick={handleResetEndpoint}
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  Reset
                </Button>
              ) : null}
              <Button type="submit" variant="primary" size="sm">
                {savedNotice ? (
                  <>
                    <Check className="h-3.5 w-3.5" aria-hidden="true" />
                    Saved
                  </>
                ) : (
                  <>
                    <Server className="h-3.5 w-3.5" aria-hidden="true" />
                    Save &amp; Test
                  </>
                )}
              </Button>
            </div>
          </form>
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title="Session Cache"
          helpText="Clears in-browser simulation or recovery results without altering saved network data."
        />
        <CardBody className="space-y-3">
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            <div className="flex items-center justify-between gap-3 rounded border border-hairline bg-canvas/50 px-3.5 py-2.5 text-xs">
              <div className="flex items-center gap-2">
                <span className="font-semibold text-ink">Simulation</span>
                <Badge tone={hasActiveSim ? "info" : "neutral"}>
                  {hasActiveSim
                    ? `${simRunCount} run${simRunCount === 1 ? "" : "s"}`
                    : "Empty"}
                </Badge>
              </div>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => {
                  dispatch(resetSimulationState());
                  triggerStateNotice("Simulation session cache cleared.");
                }}
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Reset
              </Button>
            </div>

            <div className="flex items-center justify-between gap-3 rounded border border-hairline bg-canvas/50 px-3.5 py-2.5 text-xs">
              <div className="flex items-center gap-2">
                <span className="font-semibold text-ink">Recovery</span>
                <Badge tone={recoveryPlanId ? "info" : "neutral"}>
                  {recoveryPlanId
                    ? `${recoveryOptionsCount} option${recoveryOptionsCount === 1 ? "" : "s"}`
                    : "Empty"}
                </Badge>
              </div>
              <Button
                type="button"
                variant="secondary"
                size="sm"
                onClick={() => {
                  dispatch(resetRecoveryState());
                  triggerStateNotice("Recovery session cache cleared.");
                }}
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                Reset
              </Button>
            </div>
          </div>

          {stateNotice ? (
            <p
              role="status"
              className="rounded border border-status-feasible-border bg-status-feasible-bg px-3.5 py-2 text-xs text-status-feasible"
            >
              {stateNotice}
            </p>
          ) : null}
        </CardBody>
      </Card>

      <div className="rounded border border-hairline bg-surface">
        <div className="flex items-center gap-2 px-4 py-3 transition-colors hover:bg-canvas">
          <button
            type="button"
            aria-expanded={showAdvancedDebug}
            onClick={() => setShowAdvancedDebug((prev) => !prev)}
            className="flex flex-1 items-center justify-between text-left text-xs font-medium text-ink-secondary transition-colors hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent"
          >
            <span className="inline-flex items-center gap-2">
              <Terminal className="h-3.5 w-3.5 text-ink-muted" aria-hidden="true" />
              <span>Advanced / Debug</span>
            </span>
            {showAdvancedDebug ? (
              <ChevronUp className="h-4 w-4 text-ink-muted" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-4 w-4 text-ink-muted" aria-hidden="true" />
            )}
          </button>
          <HelpTip content="Runtime diagnostics, effective endpoint URL, sync timestamps, and active API paths." />
        </div>

        {showAdvancedDebug ? (
          <div className="grid grid-cols-1 gap-3 border-t border-hairline p-4 sm:grid-cols-2 lg:grid-cols-3">
            <div className="rounded border border-hairline bg-canvas/60 p-3 text-xs">
              <span className="text-[11px] font-medium text-ink-muted">
                Effective Base URL
              </span>
              <p className="mt-1 break-all font-medium text-ink">
                {effectiveUrl || "Same-origin (/api/v1)"}
              </p>
            </div>
            <div className="rounded border border-hairline bg-canvas/60 p-3 text-xs">
              <span className="text-[11px] font-medium text-ink-muted">
                Build-Time URL
              </span>
              <p className="mt-1 break-all font-medium text-ink">
                {API_BASE_URL || "Same-origin"}
              </p>
            </div>
            <div className="rounded border border-hairline bg-canvas/60 p-3 text-xs">
              <span className="text-[11px] font-medium text-ink-muted">
                Service &amp; Source
              </span>
              <p className="mt-1 font-medium text-ink">
                {health
                  ? `${health.service} · ${health.data_source ?? health.status}`
                  : "Offline"}
              </p>
            </div>
            <div className="rounded-sm border border-hairline bg-canvas p-3">
              <span className="text-[11px] text-ink-muted">Backend Service &amp; Readiness</span>
              <p className="mt-1 font-mono text-xs font-semibold text-ink">
                {health
                  ? `v${health.version} · ${readiness?.status ?? health.status} (${health.data_source ?? "active"})`
                  : "Not connected"}
              </p>
              <p className="mt-1 text-[11px] text-ink-muted">
                {dbHealth
                  ? `DB Probe: ${dbHealth.connected ? "Connected" : dbHealth.error_code ?? "Unavailable"}`
                  : readiness
                    ? `DB Ready: ${readiness.database_connected ? "Yes" : readiness.error_code ?? "No"}`
                    : "DB status unchecked"}
              </p>
            </div>
          </div>
        ) : null}
      </div>
    </PageTransition>
  );
}
