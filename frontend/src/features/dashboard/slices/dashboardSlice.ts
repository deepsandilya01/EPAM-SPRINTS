import { createAsyncThunk, createSlice } from "@reduxjs/toolkit";

import { dashboardApi } from "@/features/dashboard/services/dashboardApi";
import { ApiClientError } from "@/shared/services/api/axiosInstance";
import type {
  DatabaseHealthResponse,
  GraphEdge,
  GraphNode,
  HealthResponse,
  ReadinessResponse,
} from "@/shared/types/graph";

export type BackendConnectionStatus =
  | "checking"
  | "connected"
  | "not_ready"
  | "disconnected";

export interface DashboardErrorDetails {
  code: string;
  message: string;
  statusCode: number | null;
  requestId?: string | null;
}

export interface DashboardState {
  connectionStatus: BackendConnectionStatus;
  health: HealthResponse | null;
  readiness: ReadinessResponse | null;
  dbHealth: DatabaseHealthResponse | null;
  nodes: GraphNode[];
  edges: GraphEdge[];
  hasLoadedGraph: boolean;
  graphLoading: boolean;
  graphError: string | null;
  graphErrorDetails: DashboardErrorDetails | null;
  undoDepth: number;
  canUndo: boolean;
  lastSyncedAt: string | null;
}

const initialState: DashboardState = {
  connectionStatus: "checking",
  health: null,
  readiness: null,
  dbHealth: null,
  nodes: [],
  edges: [],
  hasLoadedGraph: false,
  graphLoading: false,
  graphError: null,
  graphErrorDetails: null,
  undoDepth: 0,
  canUndo: false,
  lastSyncedAt: null,
};

function toDashboardError(err: unknown, fallback: string): DashboardErrorDetails {
  if (err instanceof ApiClientError) {
    return {
      code: err.code,
      message: err.message,
      statusCode: err.statusCode,
      requestId: err.requestId,
    };
  }
  return {
    code: "UNKNOWN_ERROR",
    message: err instanceof Error ? err.message : fallback,
    statusCode: null,
  };
}

export const fetchBackendHealthThunk = createAsyncThunk<
  HealthResponse,
  void,
  { rejectValue: DashboardErrorDetails }
>("dashboard/fetchHealth", async (_, { rejectWithValue }) => {
  try {
    return await dashboardApi.getHealth();
  } catch (err) {
    return rejectWithValue(
      toDashboardError(err, "Unable to reach FastAPI health endpoint.")
    );
  }
});

export const fetchBackendReadinessThunk = createAsyncThunk<
  ReadinessResponse,
  void,
  { rejectValue: DashboardErrorDetails }
>("dashboard/fetchReadiness", async (_, { rejectWithValue }) => {
  try {
    return await dashboardApi.getReadiness();
  } catch (err) {
    return rejectWithValue(
      toDashboardError(err, "Unable to verify backend readiness.")
    );
  }
});

export const fetchDatabaseHealthThunk = createAsyncThunk<
  DatabaseHealthResponse,
  void,
  { rejectValue: DashboardErrorDetails }
>("dashboard/fetchDbHealth", async (_, { rejectWithValue }) => {
  try {
    return await dashboardApi.getDatabaseHealth();
  } catch (err) {
    return rejectWithValue(
      toDashboardError(err, "Unable to verify PostgreSQL database health.")
    );
  }
});

export const fetchSupplyChainGraphThunk = createAsyncThunk<
  { nodes: GraphNode[]; edges: GraphEdge[] },
  void,
  { rejectValue: DashboardErrorDetails }
>("dashboard/fetchGraph", async (_, { rejectWithValue }) => {
  try {
    const graph = await dashboardApi.getGraph();
    return {
      nodes: graph.nodes,
      edges: graph.edges,
    };
  } catch (err) {
    return rejectWithValue(
      toDashboardError(err, "Unable to load supply-chain graph from FastAPI.")
    );
  }
});

export const deleteGraphNodeThunk = createAsyncThunk<
  { nodes: GraphNode[]; edges: GraphEdge[] },
  string,
  { rejectValue: string }
>("dashboard/deleteNode", async (nodeId, { rejectWithValue }) => {
  try {
    const res = await dashboardApi.deleteNode(nodeId);
    const graph = res.graph ?? (await dashboardApi.getGraph());
    return {
      nodes: graph.nodes,
      edges: graph.edges,
    };
  } catch (err) {
    if (err instanceof ApiClientError) {
      return rejectWithValue(err.message);
    }
    return rejectWithValue("Unable to delete node from supply-chain graph.");
  }
});

export const undoGraphThunk = createAsyncThunk<
  { nodes: GraphNode[]; edges: GraphEdge[] },
  void,
  { rejectValue: string }
>("dashboard/undoGraph", async (_, { rejectWithValue }) => {
  try {
    const res = await dashboardApi.undoGraph();
    const graph = res.graph ?? (await dashboardApi.getGraph());
    return {
      nodes: graph.nodes,
      edges: graph.edges,
    };
  } catch (err) {
    if (err instanceof ApiClientError) {
      return rejectWithValue(err.message);
    }
    return rejectWithValue("Unable to undo last graph operation.");
  }
});

export const resetGraphThunk = createAsyncThunk<
  { nodes: GraphNode[]; edges: GraphEdge[] },
  void,
  { rejectValue: string }
>("dashboard/resetGraph", async (_, { rejectWithValue }) => {
  try {
    const res = await dashboardApi.resetGraph();
    const graph = res.graph ?? (await dashboardApi.getGraph());
    return {
      nodes: graph.nodes,
      edges: graph.edges,
    };
  } catch (err) {
    if (err instanceof ApiClientError) {
      return rejectWithValue(err.message);
    }
    return rejectWithValue("Unable to reset supply-chain graph.");
  }
});

const dashboardSlice = createSlice({
  name: "dashboard",
  initialState,
  reducers: {
    setConnectionChecking(state) {
      state.connectionStatus = "checking";
    },
  },
  extraReducers: (builder) => {
    builder
      .addCase(fetchBackendHealthThunk.pending, (state) => {
        state.connectionStatus = "checking";
      })
      .addCase(fetchBackendHealthThunk.fulfilled, (state, action) => {
        if (!state.readiness || state.readiness.status === "ready") {
          state.connectionStatus = "connected";
        }
        state.health = action.payload;
        state.lastSyncedAt = new Date().toISOString();
      })
      .addCase(fetchBackendHealthThunk.rejected, (state) => {
        state.connectionStatus = "disconnected";
        state.health = null;
      })
      .addCase(fetchBackendReadinessThunk.fulfilled, (state, action) => {
        state.readiness = action.payload;
        if (action.payload.status === "ready") {
          state.connectionStatus = "connected";
        } else {
          state.connectionStatus = "not_ready";
        }
        state.lastSyncedAt = new Date().toISOString();
      })
      .addCase(fetchBackendReadinessThunk.rejected, (state) => {
        state.readiness = null;
        if (state.connectionStatus !== "checking") {
          state.connectionStatus = "disconnected";
        }
      })
      .addCase(fetchDatabaseHealthThunk.fulfilled, (state, action) => {
        state.dbHealth = action.payload;
      })
      .addCase(fetchDatabaseHealthThunk.rejected, (state) => {
        state.dbHealth = null;
      })
      .addCase(fetchSupplyChainGraphThunk.pending, (state) => {
        state.graphLoading = true;
        state.graphError = null;
        state.graphErrorDetails = null;
      })
      .addCase(fetchSupplyChainGraphThunk.fulfilled, (state, action) => {
        state.graphLoading = false;
        state.hasLoadedGraph = true;
        state.nodes = action.payload.nodes;
        state.edges = action.payload.edges;
        state.graphError = null;
        state.graphErrorDetails = null;
        state.lastSyncedAt = new Date().toISOString();
      })
      .addCase(fetchSupplyChainGraphThunk.rejected, (state, action) => {
        state.graphLoading = false;
        state.hasLoadedGraph = true;
        state.graphErrorDetails = action.payload ?? null;
        state.graphError =
          action.payload?.message ?? "Failed to load graph topology.";
      })
      .addCase(deleteGraphNodeThunk.pending, (state) => {
        state.graphLoading = true;
        state.graphError = null;
      })
      .addCase(deleteGraphNodeThunk.fulfilled, (state, action) => {
        state.graphLoading = false;
        state.hasLoadedGraph = true;
        state.nodes = action.payload.nodes;
        state.edges = action.payload.edges;
        state.undoDepth += 1;
        state.canUndo = state.undoDepth > 0;
        if (state.health) {
          state.health.node_count = action.payload.nodes.length;
          state.health.edge_count = action.payload.edges.length;
        }
      })
      .addCase(deleteGraphNodeThunk.rejected, (state, action) => {
        state.graphLoading = false;
        state.graphError = action.payload ?? "Failed to delete node.";
      })
      .addCase(undoGraphThunk.pending, (state) => {
        state.graphLoading = true;
        state.graphError = null;
      })
      .addCase(undoGraphThunk.fulfilled, (state, action) => {
        state.graphLoading = false;
        state.hasLoadedGraph = true;
        state.nodes = action.payload.nodes;
        state.edges = action.payload.edges;
        state.graphError = null;
        state.undoDepth = Math.max(0, state.undoDepth - 1);
        state.canUndo = state.undoDepth > 0;
        if (state.health) {
          state.health.node_count = action.payload.nodes.length;
          state.health.edge_count = action.payload.edges.length;
        }
      })
      .addCase(undoGraphThunk.rejected, (state, action) => {
        state.graphLoading = false;
        state.graphError = action.payload ?? "Unable to undo last graph operation.";
      })
      .addCase(resetGraphThunk.pending, (state) => {
        state.graphLoading = true;
        state.graphError = null;
      })
      .addCase(resetGraphThunk.fulfilled, (state, action) => {
        state.graphLoading = false;
        state.hasLoadedGraph = true;
        state.nodes = action.payload.nodes;
        state.edges = action.payload.edges;
        state.graphError = null;
        state.undoDepth = 0;
        state.canUndo = false;
        state.lastSyncedAt = new Date().toISOString();
        if (state.health) {
          state.health.node_count = action.payload.nodes.length;
          state.health.edge_count = action.payload.edges.length;
        }
      })
      .addCase(resetGraphThunk.rejected, (state, action) => {
        state.graphLoading = false;
        state.graphError = action.payload ?? "Unable to reset supply-chain graph.";
      });
  },
});

export const { setConnectionChecking } = dashboardSlice.actions;
export default dashboardSlice.reducer;
