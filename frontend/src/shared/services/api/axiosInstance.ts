import axios, { AxiosError, AxiosInstance } from "axios";

import { isSupabaseConfigured, supabase } from "@/shared/lib/supabaseClient";
import { resolveApiBaseUrl } from "@/shared/utils/constants";

export type ApiErrorCode =
  | "BACKEND_UNAVAILABLE"
  | "CONNECTION_REFUSED"
  | "TIMEOUT"
  | "DATABASE_CONFIG_ERROR"
  | "DATABASE_CONNECTION_ERROR"
  | "DATABASE_EMPTY"
  | "DATABASE_ERROR"
  | "GRAPH_REFRESH_FAILED"
  | "UNAUTHORIZED"
  | "FORBIDDEN"
  | "VALIDATION_ERROR"
  | "NOT_FOUND"
  | "CONFLICT"
  | "SERVER_ERROR"
  | "INVALID_RESPONSE"
  | "UNKNOWN_ERROR";

export interface ApiClientErrorMetadata {
  backendCode?: string | null;
  requestId?: string | null;
  committed?: boolean;
  rolledBack?: boolean;
  graphRefreshed?: boolean;
  retryAvailable?: boolean;
  importId?: string | null;
  details?: string;
}

const CREDENTIAL_URI_PATTERN =
  /(postgres(?:ql)?(?:\+\w+)?):\/\/([^/@\s]+@)?([^\s"']+)/gi;

export function sanitizeClientErrorMessage(message: string): string {
  if (!message) return "An unexpected error occurred.";
  return message.replace(CREDENTIAL_URI_PATTERN, "<redacted-database-url>");
}

export class ApiClientError extends Error {
  public readonly code: ApiErrorCode;
  public readonly statusCode: number | null;
  public readonly details?: string;
  public readonly backendCode: string | null;
  public readonly requestId: string | null;
  public readonly committed?: boolean;
  public readonly rolledBack?: boolean;
  public readonly graphRefreshed?: boolean;
  public readonly retryAvailable?: boolean;
  public readonly importId?: string | null;

  constructor(
    message: string,
    code: ApiErrorCode,
    statusCode: number | null = null,
    details?: string,
    meta?: ApiClientErrorMetadata
  ) {
    super(sanitizeClientErrorMessage(message));
    this.name = "ApiClientError";
    this.code = code;
    this.statusCode = statusCode;
    this.details = details ? sanitizeClientErrorMessage(details) : undefined;
    this.backendCode = meta?.backendCode ?? null;
    this.requestId = meta?.requestId ?? null;
    this.committed = meta?.committed;
    this.rolledBack = meta?.rolledBack;
    this.graphRefreshed = meta?.graphRefreshed;
    this.retryAvailable = meta?.retryAvailable;
    this.importId = meta?.importId ?? null;
  }
}

export function isServiceUnavailableCode(code: string | null | undefined): boolean {
  return (
    code === "BACKEND_UNAVAILABLE" ||
    code === "CONNECTION_REFUSED" ||
    code === "TIMEOUT" ||
    code === "DATABASE_CONFIG_ERROR" ||
    code === "DATABASE_CONNECTION_ERROR" ||
    code === "DATABASE_EMPTY" ||
    code === "DATABASE_ERROR" ||
    code === "GRAPH_REFRESH_FAILED"
  );
}

interface FastApiErrorPayload {
  detail?: string | Array<{ msg?: string; loc?: Array<string | number> }>;
  error?: string;
  error_code?: string;
  request_id?: string;
  committed?: boolean;
  rolled_back?: boolean;
  graph_refreshed?: boolean;
  retry_available?: boolean;
  import_id?: string | null;
}

const BACKEND_CODE_MAP: Record<string, ApiErrorCode> = {
  DATABASE_CONFIG_ERROR: "DATABASE_CONFIG_ERROR",
  DATABASE_CONNECTION_ERROR: "DATABASE_CONNECTION_ERROR",
  DATABASE_EMPTY: "DATABASE_EMPTY",
  DATABASE_ERROR: "DATABASE_ERROR",
  DB_REFRESH_ERROR: "DATABASE_ERROR",
  GRAPH_REFRESH_FAILED: "GRAPH_REFRESH_FAILED",
  ENTITY_NOT_FOUND: "NOT_FOUND",
  NODE_NOT_FOUND: "NOT_FOUND",
  DUPLICATE_ENTITY: "CONFLICT",
  FOREIGN_KEY_CONSTRAINT: "CONFLICT",
};

export function extractErrorMessage(error: unknown): ApiClientError {
  if (error instanceof ApiClientError) {
    return error;
  }

  if (axios.isAxiosError(error)) {
    const axiosErr = error as AxiosError<FastApiErrorPayload>;

    if (axiosErr.code === "ECONNABORTED" || axiosErr.message.toLowerCase().includes("timeout")) {
      return new ApiClientError(
        "Request timed out while waiting for the FastAPI backend.",
        "TIMEOUT",
        null,
        axiosErr.message
      );
    }

    if (!axiosErr.response) {
      const isRefused =
        axiosErr.code === "ECONNREFUSED" ||
        axiosErr.message.includes("Network Error");
      return new ApiClientError(
        `Backend unreachable at ${customBaseUrl ?? (resolveApiBaseUrl() || "same-origin /api proxy")}. Verify that the FastAPI server is running.`,
        isRefused ? "CONNECTION_REFUSED" : "BACKEND_UNAVAILABLE",
        null,
        axiosErr.message
      );
    }

    const { status, data, headers } = axiosErr.response;
    let detailMessage = "";
    let backendCode: string | null = null;
    let requestId: string | null =
      typeof headers?.["x-request-id"] === "string" ? headers["x-request-id"] : null;
    let meta: ApiClientErrorMetadata = { requestId };

    if (data && typeof data === "object") {
      if (typeof data.error_code === "string" && data.error_code) {
        backendCode = data.error_code;
      }
      if (typeof data.request_id === "string" && data.request_id) {
        requestId = data.request_id;
      }
      meta = {
        backendCode,
        requestId,
        committed: typeof data.committed === "boolean" ? data.committed : undefined,
        rolledBack: typeof data.rolled_back === "boolean" ? data.rolled_back : undefined,
        graphRefreshed:
          typeof data.graph_refreshed === "boolean" ? data.graph_refreshed : undefined,
        retryAvailable:
          typeof data.retry_available === "boolean" ? data.retry_available : undefined,
        importId: typeof data.import_id === "string" ? data.import_id : undefined,
      };

      if (typeof data.detail === "string") {
        detailMessage = data.detail;
      } else if (Array.isArray(data.detail)) {
        detailMessage = data.detail
          .map((item) => {
            const loc = item.loc ? item.loc.join(".") : "field";
            return `${loc}: ${item.msg ?? "invalid"}`;
          })
          .join("; ");
      } else if (typeof data.error === "string") {
        detailMessage = data.error;
      }
    }

    const mappedCode = backendCode ? BACKEND_CODE_MAP[backendCode] : undefined;
    if (mappedCode) {
      return new ApiClientError(
        detailMessage || `Backend reported ${backendCode}.`,
        mappedCode,
        status,
        detailMessage,
        meta
      );
    }

    if (status === 401) {
      return new ApiClientError(
        detailMessage || "Authentication required. Please sign in again.",
        "UNAUTHORIZED",
        status,
        detailMessage,
        meta
      );
    }

    if (status === 403) {
      return new ApiClientError(
        detailMessage || "You do not have permission to perform this action.",
        "FORBIDDEN",
        status,
        detailMessage,
        meta
      );
    }

    if (status === 404) {
      return new ApiClientError(
        detailMessage || "Requested resource was not found.",
        "NOT_FOUND",
        status,
        detailMessage,
        meta
      );
    }

    if (status === 409) {
      return new ApiClientError(
        detailMessage || "Operation conflicted with existing database state.",
        "CONFLICT",
        status,
        detailMessage,
        meta
      );
    }

    if (status === 422 || status === 400) {
      return new ApiClientError(
        detailMessage || "Validation rejected by backend.",
        "VALIDATION_ERROR",
        status,
        detailMessage,
        meta
      );
    }

    if (status === 503) {
      return new ApiClientError(
        detailMessage || "Database or backend service is temporarily unavailable.",
        "DATABASE_CONNECTION_ERROR",
        status,
        detailMessage,
        meta
      );
    }

    if (status >= 500) {
      return new ApiClientError(
        detailMessage || "Internal server error in simulation engine.",
        "SERVER_ERROR",
        status,
        detailMessage,
        meta
      );
    }

    return new ApiClientError(
      detailMessage || `Request failed with HTTP ${status}.`,
      "UNKNOWN_ERROR",
      status,
      detailMessage,
      meta
    );
  }

  if (error instanceof SyntaxError) {
    return new ApiClientError(
      "Received invalid JSON from backend.",
      "INVALID_RESPONSE",
      null,
      error.message
    );
  }

  if (error instanceof Error) {
    return new ApiClientError(error.message, "UNKNOWN_ERROR", null);
  }

  return new ApiClientError("Unexpected communication failure.", "UNKNOWN_ERROR", null);
}

let customBaseUrl: string | null = null;

export const axiosInstance: AxiosInstance = axios.create({
  baseURL: resolveApiBaseUrl(),
  timeout: 15000,
  headers: {
    "Content-Type": "application/json",
    Accept: "application/json",
  },
});

axiosInstance.interceptors.request.use(async (config) => {
  config.baseURL = customBaseUrl ?? resolveApiBaseUrl();
  if (typeof FormData !== "undefined" && config.data instanceof FormData && config.headers) {
    delete config.headers["Content-Type"];
  }
  if (supabase && config.headers) {
    try {
      const { data } = await supabase.auth.getSession();
      const accessToken = data.session?.access_token;
      if (accessToken) {
        config.headers.Authorization = `Bearer ${accessToken}`;
      }
    } catch {
      // Do not block public requests if session lookup fails.
    }
  }
  return config;
});

axiosInstance.interceptors.response.use(
  (response) => response,
  (error: AxiosError) => {
    const status = error.response?.status;
    if (status === 401 && isSupabaseConfigured && typeof window !== "undefined") {
      const path = window.location.pathname.replace(/\/+$/, "") || "/";
      if (path !== "/login" && path !== "/signup" && path !== "/" && path !== "/privacy") {
        window.location.replace("/login");
      }
    }
    return Promise.reject(error);
  }
);

export function setApiBaseUrl(url: string): void {
  const sanitized = url.trim().replace(/\/+$/, "");
  customBaseUrl = sanitized;
  axiosInstance.defaults.baseURL = sanitized;
}

export function getApiBaseUrl(): string {
  return customBaseUrl ?? resolveApiBaseUrl();
}

