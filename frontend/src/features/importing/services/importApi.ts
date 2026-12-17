import {
  axiosInstance,
  extractErrorMessage,
} from "@/shared/services/api/axiosInstance";
import type {
  ImportErrorsResponse,
  ImportExecuteRequest,
  ImportExecuteResponse,
  ImportHistoryResponse,
  ImportPreviewResponse,
  ImportUploadResponse,
  ImportValidateResponse,
} from "@/shared/types/importing";

export interface ImportTemplateDefinition {
  entityType: string;
  label: string;
  filename: string;
  headers: string[];
  sampleRow: string[];
}

export const IMPORT_TEMPLATES: ImportTemplateDefinition[] = [
  {
    entityType: "suppliers",
    label: "Suppliers",
    filename: "suppliers_template.csv",
    headers: ["supplier_id", "name", "location", "recovery_lead_time_hours"],
    sampleRow: ["SUP-01", "Apex Components", "Pune", "5.0"],
  },
  {
    entityType: "parts",
    label: "Parts / Materials",
    filename: "parts_template.csv",
    headers: ["part_id", "name", "initial_stock_units", "hourly_consumption_units", "unit_cost"],
    sampleRow: ["PART-05", "Power Regulator IC", "80", "10", "45.0"],
  },
  {
    entityType: "products",
    label: "Products",
    filename: "products_template.csv",
    headers: ["product_id", "name"],
    sampleRow: ["PROD-01", "Industrial Controller X1"],
  },
  {
    entityType: "bom",
    label: "BOM (Used In)",
    filename: "bom_template.csv",
    headers: ["part_id", "product_id", "quantity_per_unit"],
    sampleRow: ["PART-05", "PROD-01", "2"],
  },
  {
    entityType: "supplies",
    label: "Supplies Edges",
    filename: "supplies_template.csv",
    headers: ["supplier_id", "part_id", "lead_time_hours"],
    sampleRow: ["SUP-01", "PART-05", "4.0"],
  },
  {
    entityType: "orders",
    label: "Customer Orders",
    filename: "orders_template.csv",
    headers: ["order_id", "product_id", "customer", "quantity", "delivery_deadline_hours"],
    sampleRow: ["ORD-01", "PROD-01", "Apex Motors", "20", "10.0"],
  },
];

export function buildCsvTemplateContent(template: ImportTemplateDefinition): string {
  return `${template.headers.join(",")}\n${template.sampleRow.join(",")}\n`;
}

export const importApi = {
  async uploadFile(file: File, entityType?: string): Promise<ImportUploadResponse> {
    try {
      const formData = new FormData();
      formData.append("file", file);
      if (entityType && entityType.trim() !== "") {
        formData.append("entity_type", entityType.trim());
      }
      const response = await axiosInstance.post<ImportUploadResponse>(
        "/api/v1/import/upload",
        formData
      );
      return response.data;
    } catch (err) {
      throw extractErrorMessage(err);
    }
  },

  async validateImport(
    importId: string,
    strictWarnings = false
  ): Promise<ImportValidateResponse> {
    try {
      const response = await axiosInstance.post<ImportValidateResponse>(
        "/api/v1/import/validate",
        {
          import_id: importId,
          strict_warnings: strictWarnings,
        }
      );
      return response.data;
    } catch (err) {
      throw extractErrorMessage(err);
    }
  },

  async getPreview(importId: string): Promise<ImportPreviewResponse> {
    try {
      const response = await axiosInstance.get<ImportPreviewResponse>(
        `/api/v1/import/${encodeURIComponent(importId)}/preview`
      );
      return response.data;
    } catch (err) {
      throw extractErrorMessage(err);
    }
  },

  async executeImport(
    importId: string,
    payload: ImportExecuteRequest
  ): Promise<ImportExecuteResponse> {
    try {
      const response = await axiosInstance.post<ImportExecuteResponse>(
        `/api/v1/import/${encodeURIComponent(importId)}/execute`,
        payload
      );
      return response.data;
    } catch (err) {
      throw extractErrorMessage(err);
    }
  },

  async retryGraphRefresh(importId: string): Promise<ImportExecuteResponse> {
    try {
      const response = await axiosInstance.post<ImportExecuteResponse>(
        `/api/v1/import/${encodeURIComponent(importId)}/refresh`
      );
      return response.data;
    } catch (err) {
      throw extractErrorMessage(err);
    }
  },

  async getHistory(): Promise<ImportHistoryResponse> {
    try {
      const response = await axiosInstance.get<ImportHistoryResponse>(
        "/api/v1/import/history"
      );
      return response.data;
    } catch (err) {
      throw extractErrorMessage(err);
    }
  },

  async getErrors(importId: string): Promise<ImportErrorsResponse> {
    try {
      const response = await axiosInstance.get<ImportErrorsResponse>(
        `/api/v1/import/${encodeURIComponent(importId)}/errors`
      );
      return response.data;
    } catch (err) {
      throw extractErrorMessage(err);
    }
  },
};
