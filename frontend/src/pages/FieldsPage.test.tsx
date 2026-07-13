import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { FieldDialog } from "./FieldsPage";
import type { FieldDefinition, FieldType } from "../types/metadata";

vi.mock("../api/client", () => ({
  api: {
    metadataAudit: vi.fn().mockResolvedValue([]),
  },
}));

const singleType: FieldType = {
  id: "single",
  type_key: "single_category",
  display_name: "Single category",
  storage_kind: "single_option",
  supports_options: true,
  supports_min_max: false,
  supports_decimal_places: false,
  supports_multiple_values: false,
  is_active: true,
};

const multipleType: FieldType = {
  ...singleType,
  id: "multiple",
  type_key: "multiple_category",
  display_name: "Multiple category",
  storage_kind: "multiple_options",
  supports_multiple_values: true,
};

const integerType: FieldType = {
  id: "integer",
  type_key: "integer",
  display_name: "Integer",
  storage_kind: "integer",
  supports_options: false,
  supports_min_max: true,
  supports_decimal_places: false,
  supports_multiple_values: false,
  is_active: true,
};

const groups = [{ id: "group", display_name: "General" }];

function renderDialog(typeOptions: FieldType[], field: FieldDefinition | null = null, onSave = vi.fn()) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return {
    onSave,
    ...render(
      <QueryClientProvider client={client}>
        <FieldDialog open field={field} onClose={vi.fn()} onSave={onSave} typeOptions={typeOptions} groupOptions={groups} />
      </QueryClientProvider>,
    ),
  };
}

describe("FieldDialog category management", () => {
  it("shows category editor for single category fields", () => {
    renderDialog([singleType, integerType]);
    expect(screen.getByText("Category Options")).toBeInTheDocument();
  });

  it("shows category editor for multiple category fields", () => {
    renderDialog([multipleType, integerType]);
    expect(screen.getByText("Category Options")).toBeInTheDocument();
  });

  it("does not show category editor for numeric fields", () => {
    renderDialog([integerType, singleType]);
    expect(screen.queryByText("Category Options")).not.toBeInTheDocument();
  });

  it("validates duplicate unsaved option values", () => {
    const { onSave } = renderDialog([singleType]);
    fireEvent.click(screen.getByText("Add Category"));
    fireEvent.click(screen.getByText("Add Category"));
    const values = screen.getAllByLabelText("Internal value");
    const labels = screen.getAllByLabelText("Display label");
    fireEvent.change(values[0], { target: { value: "same" } });
    fireEvent.change(values[1], { target: { value: "same" } });
    fireEvent.change(labels[0], { target: { value: "One" } });
    fireEvent.change(labels[1], { target: { value: "Two" } });
    fireEvent.click(screen.getByText("Save"));
    expect(screen.getByText("Category option values must be unique.")).toBeInTheDocument();
    expect(onSave).not.toHaveBeenCalled();
  });

  it("displays usage counts and disables used option delete", async () => {
    vi.mocked(api.metadataAudit).mockResolvedValue([]);
    renderDialog([singleType], existingField());
    expect(screen.getByText("18 records")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete" })).toBeDisabled();
  });

  it("requires exact typed confirmation for field deletion", () => {
    renderDialog([singleType], existingField({ usage_count: 0, options: [] }));
    fireEvent.click(screen.getByText("Permanently Delete Field"));
    const deleteButton = screen.getByRole("button", { name: "Permanently Delete" });
    expect(deleteButton).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Confirmation text"), { target: { value: "Severity" } });
    expect(deleteButton).toBeEnabled();
  });
});

function existingField(overrides: Partial<FieldDefinition> = {}): FieldDefinition {
  return {
    id: "field",
    field_key: "severity",
    display_name: "Severity",
    field_type_id: singleType.id,
    field_group_id: groups[0].id,
    is_required: false,
    allow_null: true,
    is_active: true,
    display_order: 1,
    is_unique: false,
    show_in_table: false,
    is_searchable: false,
    is_filterable: true,
    field_type: singleType,
    field_group: {
      id: groups[0].id,
      group_key: "general",
      display_name: "General",
      display_order: 0,
      is_active: true,
    },
    options: [
      {
        id: "option",
        field_definition_id: "field",
        option_value: "moderate",
        display_label: "Moderate",
        display_order: 1,
        is_active: true,
        usage_count: 18,
      },
    ],
    usage_count: 0,
    ...overrides,
  };
}
