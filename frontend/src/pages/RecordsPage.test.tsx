import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { RecordsPage } from "./RecordsPage";

vi.mock("../api/client", () => ({
  api: {
    fields: vi.fn(),
    records: vi.fn(),
    restoreRecord: vi.fn(),
    softDeleteRecord: vi.fn(),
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
    values: { age: "30" },
  },
  {
    id: "record-43",
    record_identifier: "JHR-0043",
    pdf_status: pdfStatus,
    is_deleted: false,
    created_at: "2026-07-16T10:00:00Z",
    updated_at: "2026-07-16T10:00:00Z",
    values: { age: "40" },
  },
];

beforeEach(() => {
  vi.mocked(api.fields).mockReset();
  vi.mocked(api.records).mockReset();
  vi.mocked(api.extractionPrompt).mockReset();
  vi.mocked(api.softDeleteRecord).mockReset();
  vi.mocked(api.fields).mockResolvedValue([]);
  vi.mocked(api.records).mockResolvedValue({ items: [], total: 0, page: 1, page_size: 25 });
  vi.mocked(api.extractionPrompt).mockResolvedValue(generatedPrompt);
  vi.mocked(api.softDeleteRecord).mockResolvedValue({ ...records[0], is_deleted: true, deleted_at: "2026-07-16T11:00:00Z", version: 2 });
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
