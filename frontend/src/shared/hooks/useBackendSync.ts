"use client";

import { useCallback, useEffect } from "react";

import {
  fetchBackendHealthThunk,
  fetchBackendReadinessThunk,
  fetchSupplyChainGraphThunk,
} from "@/features/dashboard/slices/dashboardSlice";
import { useAppDispatch, useAppSelector } from "@/store";

export function useBackendSync() {
  const dispatch = useAppDispatch();
  const dashboard = useAppSelector((state) => state.dashboard);

  const refreshBackendData = useCallback(() => {
    void dispatch(fetchBackendHealthThunk());
    void dispatch(fetchBackendReadinessThunk());
    void dispatch(fetchSupplyChainGraphThunk());
  }, [dispatch]);

  useEffect(() => {
    if (!dashboard.hasLoadedGraph && !dashboard.graphLoading && !dashboard.graphError) {
      refreshBackendData();
    } else if (dashboard.connectionStatus === "checking" && !dashboard.health) {
      void dispatch(fetchBackendHealthThunk());
      void dispatch(fetchBackendReadinessThunk());
    }
  }, [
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

