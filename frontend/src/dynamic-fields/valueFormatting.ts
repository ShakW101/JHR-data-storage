import type { FieldDefinition } from "../types/metadata";

export function formatValue(field: FieldDefinition, value: unknown): string {
  if (value === null || value === undefined || value === "") return "";
  if (Array.isArray(value)) return value.join(", ");
  if (field.field_type.storage_kind === "boolean") return value ? "Yes" : "No";
  return String(value);
}

export function emptyValueForField(field: FieldDefinition): unknown {
  if (field.field_type.storage_kind === "multiple_options") return [];
  if (field.field_type.storage_kind === "boolean") return "";
  return "";
}
