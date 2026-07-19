import type {
  FieldCreateWithOptionsPayload,
  FieldDefinition,
  DescriptionStatus,
  FieldGroup,
  FieldGroupPayload,
  FieldOption,
  FieldOptionPayload,
  FieldType,
  MetadataAudit,
} from "../types/metadata";
import type {
  AuditLog,
  AIPromptCustomInstructions,
  BulkPermanentDeletionResult,
  CsvBackupRunResult,
  CsvBackupSettings,
  CsvBackupTestResult,
  DeletedRecordListResponse,
  GeneratedExtractionPrompt,
  FieldValueInput,
  OpenAIStatus,
  OpenAITestResult,
  PdfStatus,
  PdfStorageSettings,
  PdfStorageTestResult,
  PermanentDeletionResult,
  RecordExtractionResult,
  RecordDetail,
  RecordFilter,
  RecordListResponse,
} from "../types/records";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL ??
  (import.meta.env.PROD ? "http://127.0.0.1:18765" : "http://127.0.0.1:8000");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = init?.body instanceof FormData;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: isFormData
      ? init?.headers
      : {
          "Content-Type": "application/json",
          ...(init?.headers ?? {}),
        },
  });
  if (!response.ok) {
    const detail = await response.json().catch(() => response.text());
    throw detail;
  }
  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}

export const api = {
  fieldTypes: () => request<FieldType[]>("/metadata/field-types"),
  descriptionStatus: () => request<DescriptionStatus>("/metadata/description-status"),
  fieldGroups: () => request<FieldGroup[]>("/metadata/field-groups"),
  createFieldGroup: (payload: FieldGroupPayload) =>
    request<FieldGroup>("/metadata/field-groups", { method: "POST", body: JSON.stringify(payload) }),
  updateFieldGroup: (id: string, payload: Partial<FieldGroupPayload>) =>
    request<FieldGroup>(`/metadata/field-groups/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteFieldGroup: (id: string, confirmation_text: string) =>
    request<void>(`/metadata/field-groups/${id}`, { method: "DELETE", body: JSON.stringify({ confirmation_text }) }),
  reorderFieldGroups: (groups: Array<{ id: string; display_order: number }>) =>
    request<FieldGroup[]>("/metadata/field-groups/reorder", { method: "POST", body: JSON.stringify({ groups }) }),
  fields: (includeInactive = true) =>
    request<FieldDefinition[]>(`/metadata/fields?include_inactive=${includeInactive}`),
  createField: (payload: Partial<FieldDefinition>) =>
    request<FieldDefinition>("/metadata/fields", { method: "POST", body: JSON.stringify(payload) }),
  createFieldWithOptions: (payload: FieldCreateWithOptionsPayload) =>
    request<FieldDefinition>("/metadata/fields/with-options", { method: "POST", body: JSON.stringify(payload) }),
  updateField: (id: string, payload: Partial<FieldDefinition>) =>
    request<FieldDefinition>(`/metadata/fields/${id}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteField: (id: string, confirmation_text: string) =>
    request<void>(`/metadata/fields/${id}`, { method: "DELETE", body: JSON.stringify({ confirmation_text }) }),
  createOption: (fieldId: string, payload: FieldOptionPayload) =>
    request<FieldOption>(`/metadata/fields/${fieldId}/options`, { method: "POST", body: JSON.stringify(payload) }),
  updateOption: (fieldId: string, optionId: string, payload: Partial<FieldOptionPayload>) =>
    request<FieldOption>(`/metadata/fields/${fieldId}/options/${optionId}`, { method: "PATCH", body: JSON.stringify(payload) }),
  deleteOption: (fieldId: string, optionId: string, confirmation_text: string) =>
    request<void>(`/metadata/fields/${fieldId}/options/${optionId}`, { method: "DELETE", body: JSON.stringify({ confirmation_text }) }),
  metadataAudit: (entityType?: string, entityId?: string) => {
    const query = new URLSearchParams();
    if (entityType) query.set("entity_type", entityType);
    if (entityId) query.set("entity_id", entityId);
    return request<MetadataAudit[]>(`/metadata/audit?${query}`);
  },
  records: (params: { page: number; pageSize: number; filters?: RecordFilter[] }) => {
    const query = new URLSearchParams({
      page: String(params.page),
      page_size: String(params.pageSize),
    });
    if (params.filters && params.filters.length > 0) query.set("filters", JSON.stringify(params.filters));
    return request<RecordListResponse>(`/records?${query}`);
  },
  deletedRecords: (params: { page: number; pageSize: number; search?: string; sort?: string; direction?: "asc" | "desc" }) => {
    const query = new URLSearchParams({
      page: String(params.page),
      page_size: String(params.pageSize),
      sort: params.sort ?? "deleted_at",
      direction: params.direction ?? "desc",
    });
    if (params.search) query.set("search", params.search);
    return request<DeletedRecordListResponse>(`/records/deleted?${query}`);
  },
  deletedRecord: (id: string) => request<RecordDetail>(`/records/deleted/${id}`),
  record: (id: string) => request<RecordDetail>(`/records/${id}`),
  createRecord: (
    values: FieldValueInput[],
    aiContext?: { ai_prompt_sha256: string; ai_metadata_revision: number; ai_model: string },
  ) =>
    request<RecordDetail>("/records", {
      method: "POST",
      body: JSON.stringify({
        values,
        ...(aiContext
          ? {
              ai_assisted: true,
              ai_prompt_sha256: aiContext.ai_prompt_sha256,
              ai_metadata_revision: aiContext.ai_metadata_revision,
              ai_model: aiContext.ai_model,
            }
          : {}),
      }),
    }),
  updateRecord: (id: string, values: FieldValueInput[], version: number) =>
    request<RecordDetail>(`/records/${id}`, { method: "PATCH", body: JSON.stringify({ values, version }) }),
  softDeleteRecord: (id: string) => request<RecordDetail>(`/records/${id}/soft-delete`, { method: "POST" }),
  restoreRecord: (id: string) => request<RecordDetail>(`/records/${id}/restore`, { method: "POST" }),
  permanentlyDeleteRecord: (id: string) =>
    request<PermanentDeletionResult>(`/records/${id}/permanent`, { method: "DELETE" }),
  permanentlyDeleteAllDeletedRecords: () =>
    request<BulkPermanentDeletionResult>("/records/deleted", { method: "DELETE" }),
  storePdf: (id: string, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<PdfStatus>(`/records/${id}/pdf`, { method: "POST", body });
  },
  pdfStatus: (id: string) => request<PdfStatus>(`/records/${id}/pdf`),
  openPdfContentUrl: (id: string) => `${API_BASE_URL}/records/${id}/pdf/content`,
  openPdfSystem: (id: string) => request<void>(`/records/${id}/pdf/open-system`, { method: "POST" }),
  clearPdf: (id: string) => request<RecordDetail>(`/records/${id}/pdf`, { method: "DELETE" }),
  pdfStorageSettings: () => request<PdfStorageSettings>("/settings/pdf-storage"),
  updatePdfStorageSettings: (pdf_storage_directory: string) =>
    request<PdfStorageSettings>("/settings/pdf-storage", { method: "PUT", body: JSON.stringify({ pdf_storage_directory }) }),
  testPdfStorageSettings: (pdf_storage_directory: string) =>
    request<PdfStorageTestResult>("/settings/pdf-storage/test", { method: "POST", body: JSON.stringify({ pdf_storage_directory }) }),
  csvBackupSettings: () => request<CsvBackupSettings>("/settings/csv-backup"),
  updateCsvBackupSettings: (payload: { backup_directory?: string; backup_frequency?: string }) =>
    request<CsvBackupSettings>("/settings/csv-backup", { method: "PUT", body: JSON.stringify(payload) }),
  testCsvBackupSettings: (backup_directory: string) =>
    request<CsvBackupTestResult>("/settings/csv-backup/test", { method: "POST", body: JSON.stringify({ backup_directory }) }),
  runCsvBackup: () => request<CsvBackupRunResult>("/settings/csv-backup/run", { method: "POST" }),
  openAIStatus: () => request<OpenAIStatus>("/settings/openai/status"),
  saveOpenAIKey: (api_key: string) =>
    request<OpenAIStatus>("/settings/openai/api-key", { method: "PUT", body: JSON.stringify({ api_key }) }),
  removeOpenAIKey: () => request<OpenAIStatus>("/settings/openai/api-key", { method: "DELETE" }),
  testOpenAIKey: () => request<OpenAITestResult>("/settings/openai/test", { method: "POST" }),
  aiPromptCustomInstructions: () =>
    request<AIPromptCustomInstructions>("/settings/ai-prompt/custom-instructions"),
  saveAIPromptCustomInstructions: (custom_instructions: string) =>
    request<AIPromptCustomInstructions>("/settings/ai-prompt/custom-instructions", {
      method: "PUT",
      body: JSON.stringify({ custom_instructions }),
    }),
  clearAIPromptCustomInstructions: () =>
    request<AIPromptCustomInstructions>("/settings/ai-prompt/custom-instructions", { method: "DELETE" }),
  extractionPrompt: () => request<GeneratedExtractionPrompt>("/ai/extraction-prompt"),
  regenerateExtractionPrompt: () => request<GeneratedExtractionPrompt>("/ai/extraction-prompt/regenerate", { method: "POST" }),
  extractRecordFromPdf: (file: File, client_extraction_id: string) => {
    const body = new FormData();
    body.append("pdf", file);
    body.append("client_extraction_id", client_extraction_id);
    return request<RecordExtractionResult>("/ai/record-extractions", { method: "POST", body });
  },
  audit: (id: string) => request<AuditLog[]>(`/records/${id}/audit`),
  exportCsvUrl: () => `${API_BASE_URL}/csv/export`,
  health: () => request<HealthStatus>("/health"),
  version: () => request<VersionStatus>("/version"),
};

export interface HealthStatus {
  status: "ok" | "starting";
  backend: string;
  database: string;
  migrations: {
    current: string | null;
    expected: string | null;
    ok: boolean;
  };
  version: string;
}

export interface VersionStatus {
  application: string;
  backend: string;
  version: string;
  release_mode: boolean;
}
