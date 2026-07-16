export type StorageKind =
  | "text"
  | "number"
  | "boolean"
  | "date"
  | "category";

export interface FieldType {
  id: string;
  type_key: string;
  display_name: string;
  storage_kind: StorageKind;
  supports_options: boolean;
  supports_min_max: boolean;
  supports_decimal_places: boolean;
  supports_multiple_values: boolean;
  is_active: boolean;
}

export interface FieldGroup {
  id: string;
  group_key: string;
  display_name: string;
  description: string;
  display_order: number;
  is_active: boolean;
  field_count?: number;
}

export interface FieldGroupPayload {
  group_key: string;
  display_name: string;
  description: string;
  display_order: number;
  is_active: boolean;
}

export interface FieldOption {
  id: string;
  field_definition_id: string;
  option_value: string;
  display_label: string;
  description: string;
  display_order: number;
  is_active: boolean;
  usage_count?: number;
}

export interface FieldDefinition {
  id: string;
  field_key: string;
  display_name: string;
  description: string;
  source_column_name?: string | null;
  field_type_id: string;
  field_group_id?: string | null;
  is_required: boolean;
  allow_null: boolean;
  is_active: boolean;
  display_order: number;
  default_value?: string | null;
  minimum_value?: string | null;
  maximum_value?: string | null;
  decimal_places?: number | null;
  unit?: string | null;
  placeholder?: string | null;
  help_text?: string | null;
  is_unique: boolean;
  show_in_table: boolean;
  is_searchable: boolean;
  is_filterable: boolean;
  field_type: FieldType;
  field_group?: FieldGroup | null;
  options: FieldOption[];
  usage_count?: number;
}

export interface FieldOptionPayload {
  option_value: string;
  display_label: string;
  description: string;
  display_order?: number | null;
  is_active: boolean;
}

export interface FieldCreateWithOptionsPayload {
  field: Partial<FieldDefinition>;
  options: FieldOptionPayload[];
}

export interface MetadataAudit {
  id: string;
  entity_type: string;
  entity_id?: string | null;
  entity_key?: string | null;
  action: string;
  old_value_json?: Record<string, unknown> | null;
  new_value_json?: Record<string, unknown> | null;
  changed_at: string;
  changed_by?: string | null;
  change_source: string;
}

export interface DescriptionStatus {
  is_complete: boolean;
  missing_group_descriptions: Array<{ id: string; group_key: string; display_name: string }>;
  missing_field_descriptions: Array<{ id: string; field_key: string; display_name: string }>;
  missing_option_descriptions: Array<{ id: string; field_key: string; option_value: string; display_label: string }>;
  placeholder_descriptions: Array<{
    entity_type: string;
    id: string;
    entity_key: string;
    display_name: string;
    description: string;
  }>;
}
