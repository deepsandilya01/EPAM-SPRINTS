import axios from "axios";

import {
  ApiClientError,
  axiosInstance,
  extractErrorMessage,
  sanitizeClientErrorMessage,
} from "@/shared/services/api/axiosInstance";
import type {
  DatabaseHealthResponse,
  DownstreamResponse,
  GraphMutationResponse,
  GraphResponse,
  HealthResponse,
  ReadinessResponse,
  WarehouseRecord,
} from "@/shared/types/graph";

export const dashboardApi = {
  async getHealth(): Promise<HealthResponse> {
    try {
      const response = await axiosInstance.get<HealthResponse>("/api/v1/health");
      if (!response.data || typeof response.data.status !== "string") {
        throw new ApiClientError("Invalid health response.", "INVALID_RESPONSE");
      }
      return response.data;
    } catch (error) {
      throw extractErrorMessage(error);
    }
  },

  async getReadiness(): Promise<ReadinessResponse> {
    try {
      const response = await axiosInstance.get<ReadinessResponse>("/api/v1/health/ready");
      if (!response.data || typeof response.data.status !== "string") {
        throw new ApiClientError("Invalid readiness response.", "INVALID_RESPONSE");
      }
      return response.data;
    } catch (error) {
      if (
        axios.isAxiosError(error) &&
        error.response?.status === 503 &&
        error.response.data &&
        typeof error.response.data === "object" &&
        "status" in error.response.data
      ) {
        const raw = error.response.data as ReadinessResponse;
        return {
          ...raw,
          error: raw.error ? sanitizeClientErrorMessage(raw.error) : raw.error,
        };
      }
      throw extractErrorMessage(error);
    }
  },

  async getDatabaseHealth(): Promise<DatabaseHealthResponse> {
    try {
      const response = await axiosInstance.get<DatabaseHealthResponse>("/api/v1/health/db");
      return response.data;
    } catch (error) {
      if (
        axios.isAxiosError(error) &&
        error.response?.status === 503 &&
        error.response.data &&
        typeof error.response.data === "object" &&
        "status" in error.response.data
      ) {
        const raw = error.response.data as DatabaseHealthResponse;
        return {
          ...raw,
          error: raw.error ? sanitizeClientErrorMessage(raw.error) : raw.error,
        };
      }
      throw extractErrorMessage(error);
    }
  },

  async getGraph(): Promise<GraphResponse> {
    try {
      const response = await axiosInstance.get<GraphResponse>("/api/v1/graph");
      if (
        !response.data ||
        !Array.isArray(response.data.nodes) ||
        !Array.isArray(response.data.edges)
      ) {
        throw new ApiClientError("Invalid graph payload.", "INVALID_RESPONSE");
      }
      return response.data;
    } catch (error) {
      throw extractErrorMessage(error);
    }
  },

  async getDownstream(nodeId: string): Promise<DownstreamResponse> {
    try {
      const response = await axiosInstance.get<DownstreamResponse>(
        `/api/v1/downstream/${encodeURIComponent(nodeId)}`
      );
      return response.data;
    } catch (error) {
      throw extractErrorMessage(error);
    }
  },

  async deleteNode(nodeId: string): Promise<GraphMutationResponse> {
    try {
      const response = await axiosInstance.delete<GraphMutationResponse>(
        `/api/v1/node/${encodeURIComponent(nodeId)}`
      );
      return response.data;
    } catch (error) {
      throw extractErrorMessage(error);
    }
  },

  async undoGraph(): Promise<GraphMutationResponse> {
    try {
      const response = await axiosInstance.post<GraphMutationResponse>("/api/v1/undo");
      return response.data;
    } catch (error) {
      throw extractErrorMessage(error);
    }
  },

  async resetGraph(): Promise<GraphMutationResponse> {
    try {
      const response = await axiosInstance.post<GraphMutationResponse>("/api/v1/reset");
      return response.data;
    } catch (error) {
      throw extractErrorMessage(error);
    }
  },

  async getWarehouses(): Promise<WarehouseRecord[]> {
    try {
      const response = await axiosInstance.get<WarehouseRecord[]>("/api/v1/warehouses");
      return Array.isArray(response.data) ? response.data : [];
    } catch (error) {
      throw extractErrorMessage(error);
    }
  },
};

