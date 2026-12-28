"use client";

import { useCallback, useEffect } from "react";

import { useAuth } from "@/features/auth/AuthProvider";
import {
  fetchBackendHealthThunk,
  fetchBackendReadinessThunk,
  fetchSupplyChainGraphThunk,
} from "@/features/dashboard/slices/dashboardSlice";
import { useAppDispatch, useAppSelector } from "@/store";

export function useBackendSync() {
  const dispatch = useAppDispatch();
  const dashboard = useAppSelector((state) => state.dashboard);
  const { isAuthEnabled, loading: authLoading, session } = useAuth();
  const canSync = !isAuthEnabled || (!authLoading && Boolean(session));

  const refreshBackendData = useCallback(() => {
    if (!canSync) {
      return;
    }
    void dispatch(fetchBackendHealthThunk());
    void dispatch(fetchBackendReadinessThunk());
    void dispatch(fetchSupplyChainGraphThunk());
  }, [canSync, dispatch]);

  useEffect(() => {
    if (!canSync) {
      return;
    }
    if (!dashboard.hasLoadedGraph && !dashboard.graphLoading && !dashboard.graphError) {
      refreshBackendData();
    } else if (dashboard.connectionStatus === "checking" && !dashboard.health) {
      void dispatch(fetchBackendHealthThunk());
      void dispatch(fetchBackendReadinessThunk());
    }
  }, [
    canSync,
    dashboard.connectionStatus,
    dashboard.graphError,
    dashboard.graphLoading,
    dashboard.hasLoadedGraph,
    dashboard.health,
    dispatch,
    refreshBackendData,
  ]);

  return {
    ...dashboard,
    refreshBackendData,
  };
}

