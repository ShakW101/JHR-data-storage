export interface FieldValueInput {
  field_key: string;
  value: unknown;
}

export type RecordFilter =
  | {
      field_key: string;
      field_type: "text";
      operator: "contains";
      value: string;
    }
  | {
      field_key: string;
      field_type: "number";
      minimum: string;
      maximum: string;
    }
  | {
      field_key: string;
      field_type: "category";
      values: string[];
    }
  | {
      field_key: string;
      field_type: "boolean";
      value: boolean | null;
    };

export interface RecordListItem {
  id: string;
  record_identifier: string;
  pdf_status: PdfStatus;
  is_deleted: boolean;
  created_at: string;
  updated_at: string;
  values: Record<string, unknown>;
}

export interface RecordDetail extends RecordListItem {
  deleted_at?: string | null;
  version: number;
}

export interface RecordListResponse {
  items: RecordListItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface DeletedRecordListItem {
  id: string;
  record_identifier: string;
  pdf_status: PdfStatus;
  deleted_at: string;
  expires_at: string;
  days_remaining: number;
  is_expired: boolean;
  summary_values: Record<string, unknown>;
}

export interface DeletedRecordListResponse {
  items: DeletedRecordListItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface PermanentDeletionResult {
  record_identifier: string;
  deleted: boolean;
  pdf_deleted?: boolean;
  warning?: string | null;
}

export interface BulkPermanentDeletionResult {
  requested_count: number;
  deleted_count: number;
  failed_count: number;
  failures: Array<{ record_id?: string; error_code: string; message: string }>;
}

export interface AuditLog {
  id: string;
  record_id: string;
  field_definition_id?: string | null;
  action: string;
  old_value_json?: { value: unknown } | null;
  new_value_json?: { value: unknown } | null;
  changed_at: string;
  changed_by?: string | null;
  change_source: string;
}

export interface PdfStatus {
  status: "not_selected" | "available" | "missing" | "error";
  managed_filename?: string | null;
  original_filename?: string | null;
  stored_at?: string | null;
  file_size_bytes?: number | null;
  checksum_sha256?: string | null;
  exists: boolean;
  can_open_in_system_reader: boolean;
}

export interface PdfStorageSettings {
  pdf_storage_directory: string;
  max_pdf_size_bytes: number;
  status: string;
  message: string;
  stored_pdf_count: number;
  can_write: boolean;
  updated_at?: string | null;
}

export interface PdfStorageTestResult {
  status: string;
  canonical_path?: string | null;
  can_write: boolean;
  message: string;
}

export interface CsvBackupSettings {
  backup_directory: string;
  backup_frequency: "never" | "daily" | "every_3_days" | "weekly" | "monthly" | string;
  frequency_options: Record<string, string>;
  last_successful_backup_at?: string | null;
}

export interface CsvBackupTestResult {
  status: string;
  canonical_path?: string | null;
  can_write: boolean;
  message: string;
}

export interface CsvBackupRunResult {
  filename: string;
  path: string;
  destination_folder: string;
  created_at: string;
  record_count: number;
  field_count: number;
  trigger_type: string;
  settings: CsvBackupSettings;
}

export interface OpenAIStatus {
  configured: boolean;
  masked_key?: string | null;
  last_four?: string | null;
  configured_at?: string | null;
  last_replaced_at?: string | null;
  last_tested_at?: string | null;
  test_status: "not_configured" | "not_tested" | "success" | "failed" | "secure_storage_unavailable" | string;
  last_test_error?: string | null;
  last_test_error_code?: string | null;
  secure_storage_available: boolean;
  warning?: string | null;
}

export interface OpenAITestResult {
  success: boolean;
  tested_at: string;
  error_code?: string | null;
  message: string;
  status: OpenAIStatus;
}

export interface ExtractionPromptMetrics {
  character_count: number;
  byte_count: number;
  group_count: number;
  field_count: number;
  category_option_count: number;
}

export interface GeneratedExtractionPrompt {
  prompt: string;
  generated_at: string;
  metadata_revision: number;
  was_regenerated: boolean;
  is_cached: boolean;
  prompt_sha256: string;
  metrics: ExtractionPromptMetrics;
  custom_instructions_enabled?: boolean;
  custom_instructions_revision?: number | null;
  custom_instructions_sha256?: string | null;
}

export interface ExtractionFieldWarning {
  field_key?: string | null;
  code: string;
  message: string;
}

export interface ExtractionUsage {
  input_tokens?: number | null;
  cached_input_tokens?: number | null;
  output_tokens?: number | null;
  reasoning_tokens?: number | null;
  total_tokens?: number | null;
}

export interface RecordExtractionResult {
  status: "success" | "completed_with_warnings" | string;
  number_of_cases: number;
  cases: Record<string, unknown>[];
  warnings: ExtractionFieldWarning[];
  metadata_revision: number;
  prompt_sha256: string;
  model: string;
  reasoning_effort: string;
  usage?: ExtractionUsage | null;
}

export interface AIPromptCustomInstructions {
  custom_instructions?: string | null;
  enabled: boolean;
  updated_at?: string | null;
  max_length: number;
  custom_instructions_revision: number;
  custom_instructions_sha256?: string | null;
  prompt_regeneration_required: boolean;
}
