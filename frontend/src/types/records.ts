export interface FieldValueInput {
  field_key: string;
  value: unknown;
}

export interface RecordListItem {
  id: string;
  record_identifier: string;
  pdf_path?: string | null;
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
