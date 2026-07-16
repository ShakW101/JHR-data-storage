import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { FieldDialog } from "./FieldsPage";
import type { FieldDefinition, FieldGroup, FieldType } from "../types/metadata";

vi.mock("../api/client", () => ({
  api: {
    createOption: vi.fn(),
    updateOption: vi.fn(),
    deleteOption: vi.fn(),
    descriptionStatus: vi.fn(),
    metadataAudit: vi.fn().mockResolvedValue([]),
  },
}));

const singleType: FieldType = {
  id: "category",
  type_key: "category",
  display_name: "Category",
  storage_kind: "category",
  supports_options: true,
  supports_min_max: false,
  supports_decimal_places: false,
  supports_multiple_values: false,
  is_active: true,
};

const numberType: FieldType = {
  id: "number",
  type_key: "number",
  display_name: "Number",
  storage_kind: "number",
  supports_options: false,
  supports_min_max: true,
  supports_decimal_places: false,
  supports_multiple_values: false,
  is_active: true,
};

const textType: FieldType = { ...numberType, id: "text", type_key: "text", display_name: "Text", storage_kind: "text", supports_min_max: false };
const dateType: FieldType = { ...numberType, id: "date", type_key: "date", display_name: "Date", storage_kind: "date", supports_min_max: false };
const booleanType: FieldType = { ...numberType, id: "boolean", type_key: "boolean", display_name: "True/False", storage_kind: "boolean", supports_min_max: false };

const groups: FieldGroup[] = [
  {
    id: "group",
    group_key: "general",
    display_name: "General",
    description: "General research metadata group.",
    display_order: 20,
    is_active: true,
    field_count: 1,
  },
];

beforeEach(() => {
  vi.mocked(api.createOption).mockReset();
  vi.mocked(api.updateOption).mockReset();
  vi.mocked(api.deleteOption).mockReset();
  vi.mocked(api.descriptionStatus).mockResolvedValue({
    is_complete: true,
    missing_group_descriptions: [],
    missing_field_descriptions: [],
    missing_option_descriptions: [],
    placeholder_descriptions: [],
  });
  vi.mocked(api.metadataAudit).mockResolvedValue([]);
});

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
  it("shows exactly the five supported field type labels", () => {
    renderDialog([textType, numberType, dateType, singleType, booleanType]);
    fireEvent.mouseDown(screen.getByLabelText("Field type"));
    expect(screen.getAllByText("Text").length).toBeGreaterThan(0);
    expect(screen.getByText("Number")).toBeInTheDocument();
    expect(screen.getByText("Date")).toBeInTheDocument();
    expect(screen.getByText("Category")).toBeInTheDocument();
    expect(screen.getByText("True/False")).toBeInTheDocument();
    expect(screen.queryByText("Single category")).not.toBeInTheDocument();
    expect(screen.queryByText("Multiple category")).not.toBeInTheDocument();
    expect(screen.queryByText("Integer")).not.toBeInTheDocument();
  });

  it("shows category editor for category fields", () => {
    renderDialog([singleType, numberType]);
    expect(screen.getByText("Category Options")).toBeInTheDocument();
  });

  it("does not show category editor for numeric fields", () => {
    renderDialog([numberType, singleType]);
    expect(screen.queryByText("Category Options")).not.toBeInTheDocument();
  });

  it("validates duplicate unsaved option values", () => {
    const { onSave } = renderDialog([singleType]);
    fireEvent.click(screen.getByText("Add Category"));
    fireEvent.click(screen.getByText("Add Category"));
    const values = screen.getAllByLabelText("Internal value");
    const labels = screen.getAllByLabelText("Display label");
    const descriptions = screen.getAllByLabelText(/Description/);
    fireEvent.change(descriptions[0], { target: { value: "Severity field description." } });
    fireEvent.change(values[0], { target: { value: "same" } });
    fireEvent.change(values[1], { target: { value: "same" } });
    fireEvent.change(labels[0], { target: { value: "One" } });
    fireEvent.change(labels[1], { target: { value: "Two" } });
    fireEvent.change(descriptions[1], { target: { value: "One means the first category." } });
    fireEvent.change(descriptions[2], { target: { value: "Two means the second category." } });
    fireEvent.click(screen.getByText("Save and Close"));
    expect(screen.getByText("Category option values must be unique.")).toBeInTheDocument();
    expect(onSave).not.toHaveBeenCalled();
  });

  it("displays usage counts and disables used option delete", async () => {
    renderDialog([singleType], existingField());
    expect(screen.getByText("18 records")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete" })).toBeDisabled();
  });

  it("shows a newly added existing-field category without reopening the dialog", async () => {
    vi.mocked(api.createOption).mockResolvedValue({
      id: "severe-option",
      field_definition_id: "field",
      option_value: "severe",
      display_label: "Severe",
      description: "Severe category description.",
      display_order: 2,
      is_active: true,
      usage_count: 0,
    });
    renderDialog([singleType], existingField({ options: [] }));

    fireEvent.change(screen.getByLabelText("Internal value"), { target: { value: "severe" } });
    fireEvent.change(screen.getByLabelText("Display label"), { target: { value: "Severe" } });
    const descriptions = screen.getAllByLabelText(/Description/);
    fireEvent.change(descriptions[descriptions.length - 1], { target: { value: "Severe category description." } });
    fireEvent.click(screen.getByRole("button", { name: "Add Category" }));

    expect(await screen.findByDisplayValue("Severe")).toBeInTheDocument();
  });

  it("removes a deleted existing-field category without reopening the dialog", async () => {
    vi.mocked(api.deleteOption).mockResolvedValue(undefined);
    renderDialog([singleType], existingField({ options: [{ ...existingField().options[0], usage_count: 0 }] }));

    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    fireEvent.change(screen.getByLabelText("Confirmation text"), { target: { value: "Moderate" } });
    fireEvent.click(screen.getByRole("button", { name: "Permanently Delete" }));

    await waitFor(() => expect(screen.queryByDisplayValue("Moderate")).not.toBeInTheDocument());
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
    description: "Severity field description.",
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
      description: "General research metadata group.",
      display_order: 0,
      is_active: true,
    },
    options: [
      {
        id: "option",
        field_definition_id: "field",
        option_value: "moderate",
        display_label: "Moderate",
        description: "Moderate category description.",
        display_order: 1,
        is_active: true,
        usage_count: 18,
      },
    ],
    usage_count: 0,
    ...overrides,
  };
}
