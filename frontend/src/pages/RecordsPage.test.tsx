import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { RecordsPage } from "./RecordsPage";

vi.mock("../api/client", () => ({
  api: {
    fields: vi.fn(),
    records: vi.fn(),
    deletedRecords: vi.fn(),
    deletedRecord: vi.fn(),
    record: vi.fn(),
    updateRecord: vi.fn(),
    restoreRecord: vi.fn(),
    softDeleteRecord: vi.fn(),
    storePdf: vi.fn(),
    clearPdf: vi.fn(),
    permanentlyDeleteRecord: vi.fn(),
    permanentlyDeleteAllDeletedRecords: vi.fn(),
    openPdfSystem: vi.fn(),
    openPdfContentUrl: vi.fn(() => "http://127.0.0.1:8000/records/record-42/pdf/content"),
    exportCsvUrl: vi.fn(() => "http://127.0.0.1:8000/csv/export"),
    extractionPrompt: vi.fn(),
  },
}));

const generatedPrompt = {
  prompt: "CANONICAL BACKEND PROMPT\n{\"age\": null}",
  generated_at: "2026-07-16T10:00:00Z",
  metadata_revision: 42,
  was_regenerated: false,
  is_cached: true,
  prompt_sha256: "abc123",
  metrics: {
    character_count: 38,
    byte_count: 38,
    group_count: 1,
    field_count: 1,
    category_option_count: 0,
  },
};

const pdfStatus = {
  status: "not_selected" as const,
  exists: false,
  can_open_in_system_reader: false,
};

const records = [
  {
    id: "record-42",
    record_identifier: "JHR-0042",
    pdf_status: pdfStatus,
    is_deleted: false,
    created_at: "2026-07-16T10:00:00Z",
    updated_at: "2026-07-16T10:00:00Z",
    values: { year: "2020", age: "30", sex: "Male" },
  },
  {
    id: "record-43",
    record_identifier: "JHR-0043",
    pdf_status: pdfStatus,
    is_deleted: false,
    created_at: "2026-07-16T10:00:00Z",
    updated_at: "2026-07-16T10:00:00Z",
    values: { year: "2021", age: "40", sex: "Female" },
  },
];

const fieldDefinitions = [
  {
    id: "field-year",
    field_key: "year",
    display_name: "Year",
    description: "Publication year.",
    field_type_id: "type-text",
    field_type: {
      id: "type-text",
      type_key: "text",
      display_name: "Text",
      storage_kind: "text" as const,
      supports_options: false,
      supports_min_max: false,
      supports_decimal_places: false,
      supports_multiple_values: false,
      is_active: true,
    },
    field_group_id: "group-general",
    field_group: { id: "group-general", group_key: "general", display_name: "General", description: "General.", display_order: 20, is_active: true, field_count: 1 },
    is_required: false,
    allow_null: true,
    is_active: true,
    display_order: 1,
    is_unique: false,
    show_in_table: true,
    is_searchable: true,
    is_filterable: true,
    options: [],
  },
  {
    id: "field-age",
    field_key: "age",
    display_name: "Age",
    description: "Age description.",
    field_type_id: "type-number",
    field_type: {
      id: "type-number",
      type_key: "number",
      display_name: "Number",
      storage_kind: "number" as const,
      supports_options: false,
      supports_min_max: true,
      supports_decimal_places: true,
      supports_multiple_values: false,
      is_active: true,
    },
    field_group_id: "group-demo",
    field_group: { id: "group-demo", group_key: "patient_demographics", display_name: "Patient Demographics", description: "Demographics.", display_order: 10, is_active: true, field_count: 2 },
    is_required: false,
    allow_null: true,
    is_active: true,
    display_order: 1,
    is_unique: false,
    show_in_table: true,
    is_searchable: true,
    is_filterable: true,
    options: [],
  },
  {
    id: "field-sex",
    field_key: "sex",
    display_name: "Sex",
    description: "Sex description.",
    field_type_id: "type-category",
    field_type: {
      id: "type-category",
      type_key: "category",
      display_name: "Category",
      storage_kind: "category" as const,
      supports_options: true,
      supports_min_max: false,
      supports_decimal_places: false,
      supports_multiple_values: false,
      is_active: true,
    },
    field_group_id: "group-demo",
    field_group: { id: "group-demo", group_key: "patient_demographics", display_name: "Patient Demographics", description: "Demographics.", display_order: 10, is_active: true, field_count: 2 },
    is_required: false,
    allow_null: true,
    is_active: true,
    display_order: 2,
    is_unique: false,
    show_in_table: true,
    is_searchable: true,
    is_filterable: true,
    options: [
      { id: "opt-male", field_definition_id: "field-sex", option_value: "Male", display_label: "Male", description: "Male.", display_order: 1, is_active: true },
      { id: "opt-female", field_definition_id: "field-sex", option_value: "Female", display_label: "Female", description: "Female.", display_order: 2, is_active: true },
    ],
  },
  {
    id: "field-critical",
    field_key: "critical",
    display_name: "Critical",
    description: "Critical case flag.",
    field_type_id: "type-boolean",
    field_type: {
      id: "type-boolean",
      type_key: "boolean",
      display_name: "True/False",
      storage_kind: "boolean" as const,
      supports_options: false,
      supports_min_max: false,
      supports_decimal_places: false,
      supports_multiple_values: false,
      is_active: true,
    },
    field_group_id: "group-general",
    field_group: { id: "group-general", group_key: "general", display_name: "General", description: "General.", display_order: 20, is_active: true, field_count: 3 },
    is_required: false,
    allow_null: true,
    is_active: true,
    display_order: 3,
    is_unique: false,
    show_in_table: false,
    is_searchable: false,
    is_filterable: true,
    options: [],
  },
  {
    id: "field-admission-date",
    field_key: "admission_date",
    display_name: "Admission Date",
    description: "Admission date.",
    field_type_id: "type-date",
    field_type: {
      id: "type-date",
      type_key: "date",
      display_name: "Date",
      storage_kind: "date" as const,
      supports_options: false,
      supports_min_max: false,
      supports_decimal_places: false,
      supports_multiple_values: false,
      is_active: true,
    },
    field_group_id: "group-general",
    field_group: { id: "group-general", group_key: "general", display_name: "General", description: "General.", display_order: 20, is_active: true, field_count: 3 },
    is_required: false,
    allow_null: true,
    is_active: true,
    display_order: 4,
    is_unique: false,
    show_in_table: false,
    is_searchable: false,
    is_filterable: true,
    options: [],
  },
  {
    id: "field-inactive",
    field_key: "inactive_field",
    display_name: "Inactive Field",
    description: "Inactive field.",
    field_type_id: "type-text",
    field_type: {
      id: "type-text",
      type_key: "text",
      display_name: "Text",
      storage_kind: "text" as const,
      supports_options: false,
      supports_min_max: false,
      supports_decimal_places: false,
      supports_multiple_values: false,
      is_active: true,
    },
    field_group_id: "group-general",
    field_group: { id: "group-general", group_key: "general", display_name: "General", description: "General.", display_order: 20, is_active: true, field_count: 3 },
    is_required: false,
    allow_null: true,
    is_active: false,
    display_order: 5,
    is_unique: false,
    show_in_table: false,
    is_searchable: false,
    is_filterable: true,
    options: [],
  },
];

const recordDetails = {
  "record-42": { ...records[0], version: 1 },
  "record-43": { ...records[1], version: 1 },
};

const deletedRecord = {
  id: "deleted-42",
  record_identifier: "JHR-0042",
  pdf_status: { ...pdfStatus, status: "available" as const, managed_filename: "JHR-0042.pdf", exists: true },
  deleted_at: "2026-07-01T10:00:00Z",
  expires_at: "2026-07-31T10:00:00Z",
  days_remaining: 14,
  is_expired: false,
  summary_values: { age: "30" },
};

const deletedDetail = {
  ...records[0],
  id: "deleted-42",
  record_identifier: "JHR-0042",
  pdf_status: deletedRecord.pdf_status,
  is_deleted: true,
  deleted_at: "2026-07-01T10:00:00Z",
  version: 2,
  values: { age: "30" },
};

beforeEach(() => {
  vi.mocked(api.fields).mockReset();
  vi.mocked(api.records).mockReset();
  vi.mocked(api.deletedRecords).mockReset();
  vi.mocked(api.deletedRecord).mockReset();
  vi.mocked(api.record).mockReset();
  vi.mocked(api.updateRecord).mockReset();
  vi.mocked(api.restoreRecord).mockReset();
  vi.mocked(api.extractionPrompt).mockReset();
  vi.mocked(api.softDeleteRecord).mockReset();
  vi.mocked(api.storePdf).mockReset();
  vi.mocked(api.clearPdf).mockReset();
  vi.mocked(api.permanentlyDeleteRecord).mockReset();
  vi.mocked(api.permanentlyDeleteAllDeletedRecords).mockReset();
  vi.mocked(api.fields).mockResolvedValue(fieldDefinitions);
  vi.mocked(api.records).mockResolvedValue({ items: [], total: 0, page: 1, page_size: 25 });
  vi.mocked(api.deletedRecords).mockResolvedValue({ items: [], total: 0, page: 1, page_size: 10 });
  vi.mocked(api.deletedRecord).mockResolvedValue(deletedDetail);
  vi.mocked(api.record).mockImplementation((id: string) => Promise.resolve(recordDetails[id as keyof typeof recordDetails]));
  vi.mocked(api.updateRecord).mockImplementation((id: string, values) => {
    const base = recordDetails[id as keyof typeof recordDetails];
    const nextValues = Object.fromEntries(values.map((item) => [item.field_key, item.value]));
    return Promise.resolve({ ...base, values: nextValues, version: base.version + 1 });
  });
  vi.mocked(api.restoreRecord).mockResolvedValue({ ...deletedDetail, is_deleted: false, deleted_at: null, version: 3 });
  vi.mocked(api.extractionPrompt).mockResolvedValue(generatedPrompt);
  vi.mocked(api.softDeleteRecord).mockResolvedValue({ ...records[0], is_deleted: true, deleted_at: "2026-07-16T11:00:00Z", version: 2 });
  vi.mocked(api.permanentlyDeleteRecord).mockResolvedValue({ record_identifier: "JHR-0042", deleted: true, pdf_deleted: true });
  vi.mocked(api.permanentlyDeleteAllDeletedRecords).mockResolvedValue({ requested_count: 1, deleted_count: 1, failed_count: 0, failures: [] });
  Object.assign(navigator, {
    clipboard: {
      writeText: vi.fn().mockResolvedValue(undefined),
    },
  });
  localStorage.clear();
  sessionStorage.clear();
});

function renderRecords() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter>
      <QueryClientProvider client={client}>
        <RecordsPage />
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe("RecordsPage Deleted Records workflow", () => {
  it("removes Show Deleted and opens a dedicated empty-state dialog", async () => {
    renderRecords();

    expect(await screen.findByRole("button", { name: "Deleted Records" })).toBeInTheDocument();
    expect(screen.queryByLabelText("Show deleted")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Deleted Records" }));

    expect(await screen.findByRole("dialog", { name: "Deleted Records" })).toBeInTheDocument();
    expect(await screen.findByText("No deleted records")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete All" })).toBeDisabled();
    expect(api.deletedRecords).toHaveBeenCalledWith({
      page: 1,
      pageSize: 10,
      search: "",
      sort: "deleted_at",
      direction: "desc",
    });
  });

  it("loads deleted records separately and opens read-only details inside the dialog", async () => {
    vi.mocked(api.deletedRecords).mockResolvedValue({ items: [deletedRecord], total: 1, page: 1, page_size: 10 });
    vi.mocked(api.fields).mockResolvedValue([
      {
        id: "field-age",
        field_key: "age",
        display_name: "Age",
        description: "Age description.",
        field_type_id: "type-number",
        field_type: {
          id: "type-number",
          type_key: "number",
          display_name: "Number",
          storage_kind: "number",
          supports_options: false,
          supports_min_max: true,
          supports_decimal_places: true,
          supports_multiple_values: false,
          is_active: true,
        },
        field_group_id: "group-demo",
        field_group: { id: "group-demo", group_key: "patient_demographics", display_name: "Patient Demographics", description: "Demographics.", display_order: 10, is_active: true, field_count: 1 },
        is_required: false,
        allow_null: true,
        is_active: true,
        display_order: 1,
        is_unique: false,
        show_in_table: true,
        is_searchable: true,
        is_filterable: true,
        options: [],
      },
    ]);
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Deleted Records" }));
    expect(await screen.findByText("JHR-0042")).toBeInTheDocument();
    expect(screen.getByText("14 days remaining")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "View deleted record JHR-0042" }));

    await waitFor(() => expect(screen.getAllByText("Deleted Record: JHR-0042").length).toBeGreaterThan(0));
    expect(screen.getByText("Restore this record before editing it.")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit" })).not.toBeInTheDocument();
    expect(screen.queryByText(/Replace PDF/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Remove PDF/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/Extract Data with AI/i)).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open PDF" })).toBeInTheDocument();
    expect(screen.getByText("Patient Demographics")).toBeInTheDocument();
    expect(screen.getAllByText("Age").length).toBeGreaterThan(0);
    expect(screen.getByText("30")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Back to Deleted Records" }));
    expect(await screen.findByRole("table", { name: "Deleted records" })).toBeInTheDocument();
  });

  it("restores a deleted record from the dialog", async () => {
    vi.mocked(api.deletedRecords).mockResolvedValue({ items: [deletedRecord], total: 1, page: 1, page_size: 10 });
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Deleted Records" }));
    fireEvent.click(await screen.findByRole("button", { name: "Restore record JHR-0042" }));

    await waitFor(() => expect(api.restoreRecord).toHaveBeenCalledWith("deleted-42"));
    expect(await screen.findByText("Record JHR-0042 restored.")).toBeInTheDocument();
  });

  it("requires confirmation before permanent deletion and Delete All", async () => {
    vi.mocked(api.deletedRecords).mockResolvedValue({ items: [deletedRecord], total: 1, page: 1, page_size: 10 });
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Deleted Records" }));
    fireEvent.click(await screen.findByRole("button", { name: "Permanently delete record JHR-0042" }));
    expect(screen.getByRole("dialog", { name: "Permanently delete record?" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Permanently delete record?" })).not.toBeInTheDocument());
    expect(api.permanentlyDeleteRecord).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole("button", { name: "Permanently delete record JHR-0042" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete Permanently" }));
    await waitFor(() => expect(api.permanentlyDeleteRecord).toHaveBeenCalledWith("deleted-42"));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Permanently delete record?" })).not.toBeInTheDocument());

    fireEvent.click(screen.getByRole("button", { name: "Delete All" }));
    expect(screen.getByText(/all 1 deleted records/i)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete All Permanently" }));
    await waitFor(() => expect(api.permanentlyDeleteAllDeletedRecords).toHaveBeenCalled());
  });
});

describe("RecordsPage metadata filters", () => {
  beforeEach(() => {
    vi.mocked(api.records).mockResolvedValue({ items: records, total: records.length, page: 1, page_size: 25 });
  });

  async function openFilterMenu() {
    fireEvent.click(await screen.findByRole("button", { name: "Add Filters" }));
    fireEvent.click(screen.getByRole("button", { name: "Set a Filter" }));
    return screen.getByRole("menu");
  }

  it("shows filterable active non-date fields from metadata", async () => {
    renderRecords();
    const menu = await openFilterMenu();

    expect(within(menu).getByText("Year")).toBeInTheDocument();
    expect(within(menu).getByText("Age")).toBeInTheDocument();
    expect(within(menu).getByText("Sex")).toBeInTheDocument();
    expect(within(menu).getByText("Critical")).toBeInTheDocument();
    expect(within(menu).queryByText("Admission Date")).not.toBeInTheDocument();
    expect(within(menu).queryByText("Inactive Field")).not.toBeInTheDocument();
  });

  it("sends a debounced text contains filter", async () => {
    renderRecords();
    await openFilterMenu();
    fireEvent.click(screen.getByRole("menuitem", { name: /Year/ }));

    fireEvent.change(screen.getByLabelText("Contains"), { target: { value: "2020" } });

    await waitFor(() =>
      expect(api.records).toHaveBeenLastCalledWith({
        page: 1,
        pageSize: 25,
        filters: [{ field_key: "year", field_type: "text", operator: "contains", value: "2020" }],
      }),
    );
  });

  it("sends inclusive number ranges without coercing input values", async () => {
    renderRecords();
    await openFilterMenu();
    fireEvent.click(screen.getByRole("menuitem", { name: /Age/ }));

    fireEvent.change(screen.getByLabelText("Minimum"), { target: { value: "30" } });
    fireEvent.change(screen.getByLabelText("Maximum"), { target: { value: "120" } });

    await waitFor(() =>
      expect(api.records).toHaveBeenLastCalledWith({
        page: 1,
        pageSize: 25,
        filters: [{ field_key: "age", field_type: "number", minimum: "30", maximum: "120" }],
      }),
    );
    expect(screen.getByLabelText("Minimum")).toHaveValue("30");
    expect(screen.getByLabelText("Maximum")).toHaveValue("120");
  });

  it("sends category checkbox filters as an OR list", async () => {
    renderRecords();
    await openFilterMenu();
    fireEvent.click(screen.getByRole("menuitem", { name: /Sex/ }));

    fireEvent.click(screen.getByLabelText("Male"));
    fireEvent.click(screen.getByLabelText("Female"));

    await waitFor(() =>
      expect(api.records).toHaveBeenLastCalledWith({
        page: 1,
        pageSize: 25,
        filters: [{ field_key: "sex", field_type: "category", values: ["Male", "Female"] }],
      }),
    );
  });

  it("sends true false filters and removes filters visually", async () => {
    renderRecords();
    await openFilterMenu();
    fireEvent.click(screen.getByRole("menuitem", { name: /Critical/ }));

    fireEvent.click(screen.getByLabelText("False"));

    await waitFor(() =>
      expect(api.records).toHaveBeenLastCalledWith({
        page: 1,
        pageSize: 25,
        filters: [{ field_key: "critical", field_type: "boolean", value: false }],
      }),
    );

    fireEvent.click(screen.getByRole("button", { name: "Remove Critical filter" }));
    expect(screen.queryByText("Critical")).not.toBeInTheDocument();
  });
});

describe("RecordsPage master-detail workspace", () => {
  beforeEach(() => {
    vi.mocked(api.records).mockResolvedValue({ items: records, total: records.length, page: 1, page_size: 25 });
  });

  it("opens View inside a split-screen workspace with a condensed table", async () => {
    renderRecords();

    expect(await screen.findByText("Create Record")).toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: "View record JHR-0042" }));

    expect(await screen.findByRole("region", { name: "Selected record details" })).toBeInTheDocument();
    expect(screen.getByRole("table", { name: "Condensed records table" })).toBeInTheDocument();
    expect(screen.getByText("Identifier")).toBeInTheDocument();
    expect(screen.getByText("Year")).toBeInTheDocument();
    expect(screen.getByText("Age")).toBeInTheDocument();
    expect(screen.getByText("Sex")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Filters/i })).not.toBeInTheDocument();
    expect(screen.queryByText("Create Record")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Deleted Records" })).not.toBeInTheDocument();
    expect(screen.queryByText("Export CSV")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit record JHR-0042" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete record JHR-0042" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "View record JHR-0042" })).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open record JHR-0042" })).toBeInTheDocument();
    expect(screen.getByText("JHR-0042")).toBeInTheDocument();
    expect(screen.getByText("(selected)")).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Back to Records" })).toBeInTheDocument();
    expect(api.record).toHaveBeenCalledWith("record-42");
  });

  it("opens records from clickable condensed rows with mouse and keyboard", async () => {
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "View record JHR-0042" }));
    await screen.findByRole("region", { name: "Selected record details" });
    const selectedRow = screen.getByRole("button", { name: "Open record JHR-0042" });
    fireEvent.click(selectedRow);
    await waitFor(() => expect(api.record).toHaveBeenCalledTimes(1));

    const nextRow = screen.getByRole("button", { name: "Open record JHR-0043" });
    fireEvent.click(nextRow);
    expect(await screen.findByRole("heading", { name: "JHR-0043" })).toBeInTheDocument();
    expect(screen.getByText("(selected)")).toBeInTheDocument();

    fireEvent.keyDown(screen.getByRole("button", { name: "Open record JHR-0042" }), { key: "Enter" });
    expect(await screen.findByRole("heading", { name: "JHR-0042" })).toBeInTheDocument();

    fireEvent.keyDown(screen.getByRole("button", { name: "Open record JHR-0043" }), { key: " " });
    expect(await screen.findByRole("heading", { name: "JHR-0043" })).toBeInTheDocument();
  });

  it("restores the full table and toolbar when Back to Records is clicked", async () => {
    renderRecords();

    expect(await screen.findByRole("button", { name: "Add Filters" })).toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: "View record JHR-0042" }));
    expect(screen.queryByRole("button", { name: /Filters/i })).not.toBeInTheDocument();
    fireEvent.click(await screen.findByRole("button", { name: "Back to Records" }));

    expect(await screen.findByText("Create Record")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Deleted Records" })).toBeInTheDocument();
    expect(screen.getByText("Export CSV")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Edit record JHR-0042" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete record JHR-0042" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Add Filters" })).toBeInTheDocument();
    expect(api.records).toHaveBeenCalledWith({ page: 1, pageSize: 25, filters: [] });
  });

  it("opens Edit inside the right panel, saves, and returns to View mode", async () => {
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Edit record JHR-0042" }));

    expect(await screen.findByRole("region", { name: "Edit selected record" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Back to Records" })).not.toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Save" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Cancel" })).toBeInTheDocument();

    const ageInput = screen.getByLabelText("Age") as HTMLInputElement;
    fireEvent.change(ageInput, { target: { value: "40" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));

    await waitFor(() => expect(api.updateRecord).toHaveBeenCalledTimes(1));
    expect(api.updateRecord).toHaveBeenCalledWith(
      "record-42",
      expect.arrayContaining([expect.objectContaining({ field_key: "age", value: "40" })]),
      1,
    );
    expect(await screen.findByText("Record saved successfully.")).toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "Selected record details" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Back to Records" })).toBeInTheDocument();
  });

  it("confirms dirty Cancel and commits no changes when discarded", async () => {
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Edit record JHR-0042" }));
    fireEvent.change(await screen.findByLabelText("Age"), { target: { value: "41" } });
    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    expect(screen.getByRole("dialog", { name: "Discard unsaved changes?" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Keep Editing" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Discard unsaved changes?" })).not.toBeInTheDocument());
    expect(screen.getByLabelText("Age")).toHaveValue("41");

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));
    fireEvent.click(screen.getByRole("button", { name: "Discard Changes" }));

    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Discard unsaved changes?" })).not.toBeInTheDocument());
    expect(api.updateRecord).not.toHaveBeenCalled();
    expect(screen.getByRole("region", { name: "Selected record details" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Back to Records" })).toBeInTheDocument();
  });

  it("guards switching records while dirty editing", async () => {
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Edit record JHR-0042" }));
    fireEvent.change(await screen.findByLabelText("Age"), { target: { value: "45" } });
    fireEvent.click(screen.getByRole("button", { name: "Open record JHR-0043" }));

    expect(screen.getByRole("dialog", { name: "You have unsaved changes." })).toBeInTheDocument();
    expect(api.record).not.toHaveBeenCalledWith("record-43");
    fireEvent.click(screen.getByRole("button", { name: "Keep Editing" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "You have unsaved changes." })).not.toBeInTheDocument());
    expect(screen.getByLabelText("Age")).toHaveValue("45");
    expect(screen.getByRole("region", { name: "Edit selected record" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Open record JHR-0043" }));
    fireEvent.click(screen.getByRole("button", { name: "Discard and Open" }));

    await waitFor(() => expect(api.record).toHaveBeenCalledWith("record-43"));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "You have unsaved changes." })).not.toBeInTheDocument());
    expect(api.updateRecord).not.toHaveBeenCalled();
    expect(await screen.findByRole("heading", { name: "JHR-0043" })).toBeInTheDocument();
    expect(await screen.findByRole("region", { name: "Selected record details" })).toBeInTheDocument();
    expect(await screen.findByRole("button", { name: "Back to Records" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Open record JHR-0043" })).toHaveAttribute("aria-selected", "true");
  });

  it("keeps pagination controls inside the records pane and preserves rows per page between modes", async () => {
    renderRecords();

    const recordsRegion = await screen.findByRole("region", { name: "Records list" });
    expect(within(recordsRegion).getByText("Rows per page:")).toBeInTheDocument();
    fireEvent.mouseDown(within(recordsRegion).getByRole("combobox", { name: "Rows per page:" }));
    fireEvent.click(await screen.findByRole("option", { name: "10" }));
    await waitFor(() => expect(api.records).toHaveBeenLastCalledWith({ page: 1, pageSize: 10, filters: [] }));

    fireEvent.click(await screen.findByRole("button", { name: "View record JHR-0042" }));
    const condensedRegion = await screen.findByRole("region", { name: "Condensed records list" });
    expect(within(condensedRegion).getByText("Rows:")).toBeInTheDocument();
    expect(within(condensedRegion).getByRole("combobox", { name: "Rows:" })).toHaveTextContent("10");
    expect(screen.queryByRole("button", { name: /Filters/i })).not.toBeInTheDocument();

    fireEvent.click(await screen.findByRole("button", { name: "Back to Records" }));
    const restoredRegion = await screen.findByRole("region", { name: "Records list" });
    expect(screen.getByRole("button", { name: "Add Filters" })).toBeInTheDocument();
    expect(within(restoredRegion).getByRole("combobox", { name: "Rows per page:" })).toHaveTextContent("10");
  });

  it("uses panel delete confirmation and closes the split workspace after deletion", async () => {
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "View record JHR-0042" }));
    fireEvent.click(await screen.findByRole("button", { name: "Delete" }));
    expect(screen.getByRole("dialog", { name: "Delete record?" })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete record" }));

    await waitFor(() => expect(api.softDeleteRecord).toHaveBeenCalledWith("record-42"));
    expect(await screen.findByText("Record JHR-0042 removed from active records.")).toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Selected record details" })).not.toBeInTheDocument();
    expect(screen.getByText("Create Record")).toBeInTheDocument();
  });
});

describe("RecordsPage record deletion confirmation", () => {
  beforeEach(() => {
    vi.mocked(api.records).mockResolvedValue({ items: records, total: records.length, page: 1, page_size: 25 });
  });

  it("opens confirmation without deleting and cancels safely", async () => {
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Delete record JHR-0042" }));

    expect(api.softDeleteRecord).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog", { name: "Delete record?" })).toBeInTheDocument();
    expect(screen.getByText(/Are you sure you want to delete record JHR-0042/i)).toBeInTheDocument();
    expect(screen.getByText(/Record:/)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Delete record?" })).not.toBeInTheDocument());
    expect(api.softDeleteRecord).not.toHaveBeenCalled();
    expect(screen.getByText("JHR-0042")).toBeInTheDocument();
  });

  it("closes with Escape without deleting", async () => {
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Delete record JHR-0042" }));
    fireEvent.keyDown(screen.getByRole("dialog", { name: "Delete record?" }), { key: "Escape" });

    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Delete record?" })).not.toBeInTheDocument());
    expect(api.softDeleteRecord).not.toHaveBeenCalled();
  });

  it("confirms deletion exactly once, shows loading, refreshes, and reports success", async () => {
    let resolveDelete: (value: Awaited<ReturnType<typeof api.softDeleteRecord>>) => void = () => undefined;
    vi.mocked(api.softDeleteRecord).mockReturnValue(
      new Promise((resolve) => {
        resolveDelete = resolve;
      }),
    );
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Delete record JHR-0042" }));
    const confirm = screen.getByRole("button", { name: "Delete record" });
    fireEvent.click(confirm);

    expect(await screen.findByRole("button", { name: "Deleting..." })).toBeDisabled();
    fireEvent.click(screen.getByRole("button", { name: "Deleting..." }));
    await waitFor(() => expect(api.softDeleteRecord).toHaveBeenCalledTimes(1));
    expect(api.softDeleteRecord).toHaveBeenCalledWith("record-42");
    resolveDelete({ ...records[0], is_deleted: true, deleted_at: "2026-07-16T11:00:00Z", version: 2 });

    expect(await screen.findByText("Record JHR-0042 removed from active records.")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Delete record?" })).not.toBeInTheDocument());
    await waitFor(() => expect(api.records).toHaveBeenCalledTimes(2));
  });

  it("keeps the dialog open and the record visible when deletion fails", async () => {
    vi.mocked(api.softDeleteRecord).mockRejectedValueOnce({ detail: { message: "The record could not be deleted." } });
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Delete record JHR-0042" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete record" }));

    expect(await screen.findByText("The record could not be deleted.")).toBeInTheDocument();
    expect(screen.getByRole("dialog", { name: "Delete record?" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete record" })).toBeEnabled();
    expect(screen.getAllByText("JHR-0042").length).toBeGreaterThan(0);
  });
});

describe("RecordsPage AI prompt actions", () => {
  it("shows Copy AI Prompt on Records and copies the exact backend prompt", async () => {
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Copy AI Prompt" }));

    await waitFor(() => expect(api.extractionPrompt).toHaveBeenCalledTimes(1));
    expect(navigator.clipboard.writeText).toHaveBeenCalledWith(generatedPrompt.prompt);
    expect(await screen.findByText("AI extraction prompt copied to the clipboard.")).toBeInTheDocument();
    expect(screen.queryByText(/Extract Data with AI/i)).not.toBeInTheDocument();
    expect(localStorage.getItem("ai_extraction_prompt")).toBeNull();
    expect(sessionStorage.getItem("ai_extraction_prompt")).toBeNull();
  });

  it("prevents duplicate clicks while prompt is loading", async () => {
    let resolvePrompt: (value: typeof generatedPrompt) => void = () => undefined;
    vi.mocked(api.extractionPrompt).mockReturnValue(new Promise((resolve) => { resolvePrompt = resolve; }));
    renderRecords();

    const button = await screen.findByRole("button", { name: "Copy AI Prompt" });
    fireEvent.click(button);
    expect(await screen.findByRole("button", { name: "Preparing prompt..." })).toBeDisabled();
    expect(api.extractionPrompt).toHaveBeenCalledTimes(1);
    resolvePrompt(generatedPrompt);
  });

  it("opens a read-only preview fallback when clipboard fails", async () => {
    vi.mocked(navigator.clipboard.writeText).mockRejectedValueOnce(new Error("blocked"));
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Copy AI Prompt" }));

    expect(await screen.findByText("AI Extraction Prompt Preview")).toBeInTheDocument();
    expect(screen.getByLabelText("Generated AI prompt")).toHaveValue(generatedPrompt.prompt);
    expect(screen.getByLabelText("Generated AI prompt")).toHaveAttribute("readonly");
    expect(screen.getByText("Checksum: abc123")).toBeInTheDocument();
    expect(screen.getByText(/Clipboard access was blocked/)).toBeInTheDocument();
  });

  it("previews the backend generated prompt without using clipboard first", async () => {
    renderRecords();

    fireEvent.click(await screen.findByRole("button", { name: "Preview AI Prompt" }));

    expect(await screen.findByText("AI Extraction Prompt Preview")).toBeInTheDocument();
    expect(navigator.clipboard.writeText).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Generated AI prompt")).toHaveValue(generatedPrompt.prompt);
  });
});
