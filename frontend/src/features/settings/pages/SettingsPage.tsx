"use client";

import { useEffect, useRef, useState, type FormEvent } from "react";
import { Check, RotateCcw, Server } from "lucide-react";

import {
  fetchDatabaseHealthThunk,
} from "@/features/dashboard/slices/dashboardSlice";
import { resetRecoveryState } from "@/features/recovery/slices/recoverySlice";
import { resetSimulationState } from "@/features/simulation/slices/simulationSlice";
import { Badge } from "@/shared/components/Badge";
import { Card, CardBody, CardHeader } from "@/shared/components/Card";
import { useBackendSync } from "@/shared/hooks/useBackendSync";
import {
  getApiBaseUrl,
  setApiBaseUrl,
} from "@/shared/services/api/axiosInstance";
import { API_BASE_URL } from "@/shared/utils/constants";
import { useAppDispatch, useAppSelector } from "@/store";

export function SettingsPage() {
  const dispatch = useAppDispatch();
  const { connectionStatus, health, readiness, refreshBackendData } =
    useBackendSync();
  const dbHealth = useAppSelector((state) => state.dashboard.dbHealth);
  const [urlInput, setUrlInput] = useState("");
  const [savedNotice, setSavedNotice] = useState(false);
  const [urlError, setUrlError] = useState<string | null>(null);
  const noticeTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    setUrlInput(getApiBaseUrl());
    return () => {
      if (noticeTimerRef.current) {
        clearTimeout(noticeTimerRef.current);
      }
    };
  }, []);

  const handleSaveEndpoint = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = urlInput.trim();
    if (trimmed !== "" && !/^https?:\/\/.+/i.test(trimmed)) {
      setUrlError("API Base URL must start with http:// or https://, or be left blank for same-origin.");
      return;
    }
    setUrlError(null);
    setApiBaseUrl(trimmed);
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
  }, [dispatch]);

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader
          title="FastAPI Backend Integration"
          subtitle="Configure the Axios base URL for RE:Flow REST API communication"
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
        <CardBody className="space-y-4">
          <form onSubmit={handleSaveEndpoint} className="flex flex-wrap items-end gap-3">
            <div className="min-w-[260px] flex-1">
              <label
                htmlFor="api-base-url"
                className="mb-1.5 block text-xs font-medium text-ink"
              >
                API Base URL (Default from NEXT_PUBLIC_API_BASE_URL:{" "}
                {API_BASE_URL || "same-origin proxy"})
              </label>
              <input
                id="api-base-url"
                type="text"
                placeholder="Leave blank for same-origin (/api/v1) or enter http(s)://host:port"
                value={urlInput}
                onChange={(e) => setUrlInput(e.target.value)}
                className="w-full rounded-sm border border-hairline bg-surface px-3 py-2 font-mono text-xs text-ink focus:border-carbon-950 focus:outline-none focus:ring-1 focus:ring-carbon-950"
              />
            </div>

            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-sm border border-carbon-950 bg-carbon-950 px-4 py-2 text-xs font-semibold text-white hover:bg-carbon-800"
            >
              {savedNotice ? (
                <>
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                  Applied &amp; Synced
                </>
              ) : (
                <>
                  <Server className="h-3.5 w-3.5" aria-hidden="true" />
                  Apply &amp; Test Connection
                </>
              )}
            </button>
          </form>

          {urlError ? (
            <p role="alert" className="text-xs text-status-breached">
              {urlError}
            </p>
          ) : null}

          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-sm border border-hairline bg-canvas p-3">
              <span className="text-[11px] text-ink-muted">Graph Endpoint</span>
              <p className="mt-1 font-mono text-xs font-semibold text-ink">
                GET /api/v1/graph
              </p>
            </div>
            <div className="rounded-sm border border-hairline bg-canvas p-3">
              <span className="text-[11px] text-ink-muted">Simulation Endpoint</span>
              <p className="mt-1 font-mono text-xs font-semibold text-ink">
                POST /api/v1/simulation/disrupt
              </p>
            </div>
            <div className="rounded-sm border border-hairline bg-canvas p-3">
              <span className="text-[11px] text-ink-muted">Recovery Endpoint</span>
              <p className="mt-1 font-mono text-xs font-semibold text-ink">
                POST /api/v1/recovery/recommend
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
        </CardBody>
      </Card>

      <Card>
        <CardHeader
          title="Client State Controls"
          subtitle="Clear Redux simulation and recovery state cached in this browser session"
        />
        <CardBody className="flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => dispatch(resetSimulationState())}
            className="inline-flex items-center gap-1.5 rounded-sm border border-hairline bg-surface px-3.5 py-2 text-xs font-medium text-ink hover:bg-canvas"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Reset Simulation State
          </button>
          <button
            type="button"
            onClick={() => dispatch(resetRecoveryState())}
            className="inline-flex items-center gap-1.5 rounded-sm border border-hairline bg-surface px-3.5 py-2 text-xs font-medium text-ink hover:bg-canvas"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Reset Recovery State
          </button>
        </CardBody>
      </Card>
    </div>
  );
}
