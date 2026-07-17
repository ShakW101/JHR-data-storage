import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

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
  number_of_cases: 1,
  cases: [
    {
      age: "30",
      sex: "M",
    },
  ],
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
  vi.useRealTimers();
  Object.defineProperty(window, "scrollTo", { value: vi.fn(), writable: true });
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

afterEach(() => {
  vi.useRealTimers();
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
    expect(screen.queryByText(/Case 1 of/i)).not.toBeInTheDocument();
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

  it("shows a zero-case dialog and keeps manual entry possible", async () => {
    const user = userEvent.setup();
    vi.mocked(api.extractRecordFromPdf).mockResolvedValue({
      ...extractionResult,
      number_of_cases: 0,
      cases: [],
    });
    renderPage();
    const file = new File(["%PDF-1.7\ncase"], "case.pdf", { type: "application/pdf" });

    await user.upload(await screen.findByLabelText(/choose pdf file/i), file);
    await user.type(await screen.findByLabelText("Age"), "45");
    await user.click(screen.getByRole("button", { name: /extract data with ai/i }));

    expect(await screen.findByRole("dialog", { name: "No cases found" })).toBeInTheDocument();
    expect(screen.getByDisplayValue("45")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Save and Next/i })).not.toBeInTheDocument();
    expect(screen.getByText(/Ready for AI extraction/i)).toBeInTheDocument();
  });

  it("reviews multiple cases one at a time with Save and Next and Discard and Next", async () => {
    const user = userEvent.setup();
    const file = new File(["%PDF-1.7\ncase"], "case.pdf", { type: "application/pdf" });
    const firstRecord = { ...createdRecord, id: "record-1", record_identifier: "JHR-0001" };
    const thirdRecord = { ...createdRecord, id: "record-3", record_identifier: "JHR-0002" };
    vi.mocked(api.createRecord).mockResolvedValueOnce(firstRecord).mockResolvedValueOnce(thirdRecord);
    vi.mocked(api.extractRecordFromPdf).mockResolvedValue({
      ...extractionResult,
      number_of_cases: 3,
      cases: [
        { age: "30", sex: "M" },
        { age: "40", sex: "M" },
        { age: "50", sex: "M" },
      ],
    });
    renderPage();

    await user.upload(await screen.findByLabelText(/choose pdf file/i), file);
    await user.click(screen.getByRole("button", { name: /extract data with ai/i }));

    expect(await screen.findByRole("dialog", { name: "Multiple cases found" })).toHaveTextContent("3 cases");
    expect(screen.queryByDisplayValue("30")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Continue" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Multiple cases found" })).not.toBeInTheDocument());

    expect(await screen.findByText("Case 1 of 3")).toBeInTheDocument();
    expect(screen.getByDisplayValue("30")).toBeInTheDocument();
    await user.clear(screen.getByLabelText("Age"));
    await user.type(screen.getByLabelText("Age"), "31");
    await user.click(screen.getByRole("button", { name: "Save and Next" }));

    await waitFor(() =>
      expect(api.createRecord).toHaveBeenCalledWith(
        expect.arrayContaining([expect.objectContaining({ field_key: "age", value: "31" })]),
        {
          ai_metadata_revision: 3,
          ai_model: "gpt-5.4",
          ai_prompt_sha256: "abc123",
        },
      ),
    );
    expect(api.storePdf).toHaveBeenCalledWith("record-1", file);
    expect(await screen.findByText("Case 2 of 3")).toBeInTheDocument();
    expect(screen.getByDisplayValue("40")).toBeInTheDocument();
    expect(screen.getByText("Case 1 saved")).toBeInTheDocument();
    expect(window.scrollTo).toHaveBeenCalledWith({ top: 0, behavior: "smooth" });

    await user.click(screen.getByRole("button", { name: "Discard and Next" }));
    expect(api.createRecord).toHaveBeenCalledTimes(1);
    expect(api.storePdf).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("Case 3 of 3")).toBeInTheDocument();
    expect(screen.getByDisplayValue("50")).toBeInTheDocument();
    expect(await screen.findByText("Case 2 discarded")).toBeInTheDocument();
    expect(window.scrollTo).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("button", { name: "Save and Next" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Discard and Next" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /^save$/i }));
    await waitFor(() => expect(api.createRecord).toHaveBeenCalledTimes(2));
    expect(api.storePdf).toHaveBeenLastCalledWith("record-3", file);
  });

  it("does not scroll or show a case-saved message when Save and Next fails", async () => {
    const user = userEvent.setup();
    const file = new File(["%PDF-1.7\ncase"], "case.pdf", { type: "application/pdf" });
    vi.mocked(api.createRecord).mockRejectedValue(new Error("save failed"));
    vi.mocked(api.extractRecordFromPdf).mockResolvedValue({
      ...extractionResult,
      number_of_cases: 2,
      cases: [
        { age: "30", sex: "M" },
        { age: "40", sex: "M" },
      ],
    });
    renderPage();

    await user.upload(await screen.findByLabelText(/choose pdf file/i), file);
    await user.click(screen.getByRole("button", { name: /extract data with ai/i }));
    await user.click(await screen.findByRole("button", { name: "Continue" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Multiple cases found" })).not.toBeInTheDocument());
    await screen.findByDisplayValue("30");

    await user.click(screen.getByRole("button", { name: "Save and Next" }));

    expect(await screen.findByText("The record could not be saved. Please try again.")).toBeInTheDocument();
    expect(screen.getByText("Case 1 of 2")).toBeInTheDocument();
    expect(screen.getByDisplayValue("30")).toBeInTheDocument();
    expect(screen.queryByText("Case 1 saved")).not.toBeInTheDocument();
    expect(window.scrollTo).not.toHaveBeenCalled();
  });

  it("keeps the next case usable while the discard notification is visible", async () => {
    const user = userEvent.setup();
    vi.mocked(api.extractRecordFromPdf).mockResolvedValue({
      ...extractionResult,
      number_of_cases: 2,
      cases: [
        { age: "30", sex: "M" },
        { age: "40", sex: "M" },
      ],
    });
    renderPage();
    const file = new File(["%PDF-1.7\ncase"], "case.pdf", { type: "application/pdf" });

    await user.upload(await screen.findByLabelText(/choose pdf file/i), file);
    await user.click(screen.getByRole("button", { name: /extract data with ai/i }));
    await user.click(await screen.findByRole("button", { name: "Continue" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Multiple cases found" })).not.toBeInTheDocument());
    await screen.findByDisplayValue("30");
    await user.click(screen.getByRole("button", { name: "Discard and Next" }));

    expect(await screen.findByText("Case 2 of 2")).toBeInTheDocument();
    expect(screen.getByText("Case 1 discarded")).toBeInTheDocument();
    expect(window.scrollTo).toHaveBeenCalledWith({ top: 0, behavior: "smooth" });

    const ageInput = screen.getByLabelText("Age");
    await user.clear(ageInput);
    await user.type(ageInput, "41");
    expect(screen.getByDisplayValue("41")).toBeInTheDocument();
  });

  it("automatically hides the case-advance notification", async () => {
    const user = userEvent.setup();
    vi.mocked(api.extractRecordFromPdf).mockResolvedValue({
      ...extractionResult,
      number_of_cases: 2,
      cases: [
        { age: "30", sex: "M" },
        { age: "40", sex: "M" },
      ],
    });
    renderPage();
    const file = new File(["%PDF-1.7\ncase"], "case.pdf", { type: "application/pdf" });

    await user.upload(await screen.findByLabelText(/choose pdf file/i), file);
    await user.click(screen.getByRole("button", { name: /extract data with ai/i }));
    await user.click(await screen.findByRole("button", { name: "Continue" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Multiple cases found" })).not.toBeInTheDocument());
    await screen.findByDisplayValue("30");
    await user.click(screen.getByRole("button", { name: "Discard and Next" }));

    expect(await screen.findByText("Case 1 discarded")).toBeInTheDocument();

    await waitFor(() => expect(screen.queryByText("Case 1 discarded")).not.toBeInTheDocument(), { timeout: 5000 });
  });

  it("removing a PDF preserves the extracted multi-case queue but later saves without a PDF", async () => {
    const user = userEvent.setup();
    vi.mocked(api.extractRecordFromPdf).mockResolvedValue({
      ...extractionResult,
      number_of_cases: 2,
      cases: [
        { age: "30", sex: "M" },
        { age: "40", sex: "M" },
      ],
    });
    renderPage();
    const file = new File(["%PDF-1.7\ncase"], "case.pdf", { type: "application/pdf" });

    await user.upload(await screen.findByLabelText(/choose pdf file/i), file);
    await user.click(screen.getByRole("button", { name: /extract data with ai/i }));
    await user.click(await screen.findByRole("button", { name: "Continue" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Multiple cases found" })).not.toBeInTheDocument());
    const removePdf = screen.getAllByRole("button", { name: "Remove PDF" }).find((button) => !button.hasAttribute("disabled"));
    expect(removePdf).toBeDefined();
    await user.click(removePdf!);

    expect(screen.getByText("Case 1 of 2")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Save and Next" }));

    await waitFor(() => expect(api.createRecord).toHaveBeenCalledTimes(1));
    expect(api.storePdf).not.toHaveBeenCalled();
    expect(await screen.findByText("Case 2 of 2")).toBeInTheDocument();
  });

  it("selecting a different PDF clears old extracted case data immediately", async () => {
    const user = userEvent.setup();
    vi.mocked(api.extractRecordFromPdf).mockResolvedValue({
      ...extractionResult,
      number_of_cases: 2,
      cases: [
        { age: "30", sex: "M" },
        { age: "40", sex: "M" },
      ],
    });
    renderPage();
    const firstFile = new File(["%PDF-1.7\ncase"], "case.pdf", { type: "application/pdf" });
    const secondFile = new File(["%PDF-1.7\nnew"], "new.pdf", { type: "application/pdf" });

    const input = await screen.findByLabelText(/choose pdf file/i);
    await user.upload(input, firstFile);
    await user.click(screen.getByRole("button", { name: /extract data with ai/i }));
    await user.click(await screen.findByRole("button", { name: "Continue" }));
    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Multiple cases found" })).not.toBeInTheDocument());
    expect(await screen.findByDisplayValue("30")).toBeInTheDocument();

    await user.upload(input, secondFile);

    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Multiple cases found" })).not.toBeInTheDocument());
    expect(screen.queryByText("Case 1 of 2")).not.toBeInTheDocument();
    expect(screen.queryByDisplayValue("30")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: /^save$/i })).toBeInTheDocument();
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
