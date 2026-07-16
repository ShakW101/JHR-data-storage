import type { FieldDefinition } from "../types/metadata";

export function formatValue(field: FieldDefinition, value: unknown): string {
  if (value === null || value === undefined || value === "") return "";
  if (Array.isArray(value)) return value.join(", ");
  if (field.field_type.storage_kind === "boolean") return value ? "True" : "False";
  if (field.field_type.storage_kind === "number") return formatNumberForDisplay(value);
  return String(value);
}

export function emptyValueForField(field: FieldDefinition): unknown {
  if (field.field_type.storage_kind === "boolean") return "";
  return "";
}

export function formatNumberForDisplay(value: unknown): string {
  const text = String(value).trim();
  if (!text) return "";
  if (!text.includes(".")) return text;

  const [integerPart, fractionalPart = ""] = text.split(".", 2);
  const trimmedFraction = fractionalPart.replace(/0+$/, "");
  return trimmedFraction ? `${integerPart}.${trimmedFraction}` : integerPart || "0";
}
