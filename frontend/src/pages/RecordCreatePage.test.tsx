import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import type { FieldDefinition } from "../types/metadata";
import type { OpenAIStatus, RecordDetail, RecordExtractionResult } from "../types/records";
import { RecordCreatePage } from "./RecordCreatePage";

vi.mock("../api/client", () => ({
  api: {
    fields: vi.fn(),
    descriptionStatus: vi.fn(),
    openAIStatus: vi.fn(),
    extractRecordFromPdf: vi.fn(),
    createRecord: vi.fn(),
    storePdf: vi.fn(),
  },
}));

const baseOpenAIStatus: OpenAIStatus = {
  configured: true,
  masked_key: "••••••••••••ABCD",
  last_four: "ABCD",
  test_status: "success",
  secure_storage_available: true,
};

const fields: FieldDefinition[] = [
  {
    id: "field-age",
    field_key: "age",
    display_name: "Age",
    description: "Patient age in years.",
    field_type_id: "type-number",
    field_group_id: "group-1",
    is_required: false,
    allow_null: true,
    is_active: true,
    display_order: 1,
    is_unique: false,
    show_in_table: true,
    is_searchable: true,
    is_filterable: true,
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
    field_group: {
      id: "group-1",
      group_key: "general",
      display_name: "General",
      description: "General fields.",
      display_order: 1,
      is_active: true,
    },
    options: [],
  },
  {
    id: "field-sex",
    field_key: "sex",
    display_name: "Sex",
    description: "Reported sex.",
    field_type_id: "type-category",
    field_group_id: "group-1",
    is_required: false,
    allow_null: true,
    is_active: true,
    display_order: 2,
    is_unique: false,
    show_in_table: true,
    is_searchable: true,
    is_filterable: true,
    field_type: {
      id: "type-category",
      type_key: "category",
      display_name: "Category",
      storage_kind: "category",
      supports_options: true,
      supports_min_max: false,
      supports_decimal_places: false,
      supports_multiple_values: false,
      is_active: true,
    },
    field_group: {
      id: "group-1",
      group_key: "general",
      display_name: "General",
      description: "General fields.",
      display_order: 1,
      is_active: true,
    },
    options: [
      {
        id: "option-m",
        field_definition_id: "field-sex",
        option_value: "M",
        display_label: "M",
        description: "Male.",
        display_order: 1,
        is_active: true,
      },
    ],
  },
];

const extractionResult: RecordExtractionResult = {
  status: "success",
  values: {
    age: "30",
    sex: "M",
  },
  warnings: [],
  metadata_revision: 3,
  prompt_sha256: "abc123",
  model: "gpt-5.4",
  reasoning_effort: "medium",
};

const createdRecord: RecordDetail = {
  id: "record-1",
  record_identifier: "JHR-0001",
  pdf_status: {
    status: "not_selected",
    exists: false,
    can_open_in_system_reader: false,
  },
  is_deleted: false,
  created_at: "2026-07-16T00:00:00Z",
  updated_at: "2026-07-16T00:00:00Z",
  values: {},
  version: 1,
};

function renderPage() {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <RecordCreatePage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.fields).mockResolvedValue(fields);
  vi.mocked(api.descriptionStatus).mockResolvedValue({
    is_complete: true,
    missing_group_descriptions: [],
    missing_field_descriptions: [],
    missing_option_descriptions: [],
    placeholder_descriptions: [],
  });
  vi.mocked(api.openAIStatus).mockResolvedValue(baseOpenAIStatus);
  vi.mocked(api.extractRecordFromPdf).mockResolvedValue(extractionResult);
  vi.mocked(api.createRecord).mockResolvedValue(createdRecord);
  vi.mocked(api.storePdf).mockResolvedValue(createdRecord.pdf_status);
});

describe("RecordCreatePage AI extraction", () => {
  it("shows PDF chooser and keeps extraction disabled before PDF selection", async () => {
    renderPage();

    expect(await screen.findByLabelText(/choose pdf file/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /extract data with ai/i })).toBeDisabled();
  });

  it("sends only the selected PDF boundary data and populates unsaved form values", async () => {
    const user = userEvent.setup();
    renderPage();
    const file = new File(["%PDF-1.7\ncase"], "case.pdf", { type: "application/pdf" });

    await user.upload(await screen.findByLabelText(/choose pdf file/i), file);
    await user.click(screen.getByRole("button", { name: /extract data with ai/i }));

    await waitFor(() => expect(api.extractRecordFromPdf).toHaveBeenCalledTimes(1));
    expect(api.extractRecordFromPdf).toHaveBeenCalledWith(file, expect.any(String));
    expect(api.createRecord).not.toHaveBeenCalled();
    expect(api.storePdf).not.toHaveBeenCalled();
    expect(await screen.findByDisplayValue("30")).toBeInTheDocument();
    expect(screen.getByText(/AI suggestions applied for review/i)).toBeInTheDocument();
  });

  it("preserves number strings and stores the selected PDF only after save", async () => {
    const user = userEvent.setup();
    renderPage();
    const file = new File(["%PDF-1.7\ncase"], "case.pdf", { type: "application/pdf" });

    await user.upload(await screen.findByLabelText(/choose pdf file/i), file);
    await user.click(screen.getByRole("button", { name: /extract data with ai/i }));
    await screen.findByDisplayValue("30");
    await user.click(screen.getByRole("button", { name: /^save$/i }));

    await waitFor(() =>
      expect(api.createRecord).toHaveBeenCalledWith(
        expect.arrayContaining([expect.objectContaining({ field_key: "age", value: "30" })]),
        {
          ai_metadata_revision: 3,
          ai_model: "gpt-5.4",
          ai_prompt_sha256: "abc123",
        },
      ),
    );
    expect(api.storePdf).toHaveBeenCalledWith("record-1", file);
  });

  it("shows configuration guidance and does not call extraction without a key", async () => {
    vi.mocked(api.openAIStatus).mockResolvedValue({ ...baseOpenAIStatus, configured: false, test_status: "not_configured" });
    const user = userEvent.setup();
    renderPage();
    const file = new File(["%PDF-1.7\ncase"], "case.pdf", { type: "application/pdf" });

    await user.upload(await screen.findByLabelText(/choose pdf file/i), file);

    expect(await screen.findByText(/Configure an OpenAI API key/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /extract data with ai/i })).toBeDisabled();
    expect(api.extractRecordFromPdf).not.toHaveBeenCalled();
  });
});
