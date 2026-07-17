import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { RecordDetailPage } from "./RecordDetailPage";
import { RecordsPage } from "./RecordsPage";

vi.mock("../api/client", () => ({
  api: {
    fields: vi.fn(),
    record: vi.fn(),
    records: vi.fn(),
    storePdf: vi.fn(),
    clearPdf: vi.fn(),
    openPdfSystem: vi.fn(),
    openPdfContentUrl: vi.fn(() => "http://127.0.0.1:8000/records/record-42/pdf/content"),
    restoreRecord: vi.fn(),
    softDeleteRecord: vi.fn(),
    exportCsvUrl: vi.fn(() => "http://127.0.0.1:8000/csv/export"),
    extractionPrompt: vi.fn(),
  },
}));

const pdfStatus = {
  status: "not_selected" as const,
  exists: false,
  can_open_in_system_reader: false,
};

const record = {
  id: "record-42",
  record_identifier: "JHR-0042",
  pdf_status: pdfStatus,
  is_deleted: false,
  created_at: "2026-07-16T10:00:00Z",
  updated_at: "2026-07-16T10:00:00Z",
  deleted_at: null,
  version: 1,
  values: {},
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.fields).mockResolvedValue([]);
  vi.mocked(api.record).mockResolvedValue(record);
  vi.mocked(api.records).mockResolvedValue({ items: [], total: 0, page: 1, page_size: 25 });
  vi.mocked(api.softDeleteRecord).mockResolvedValue({ ...record, is_deleted: true, deleted_at: "2026-07-16T11:00:00Z", version: 2 });
  vi.mocked(api.extractionPrompt).mockResolvedValue({
    prompt: "prompt",
    generated_at: "2026-07-16T10:00:00Z",
    metadata_revision: 1,
    was_regenerated: false,
    is_cached: true,
    prompt_sha256: "hash",
    metrics: { character_count: 6, byte_count: 6, group_count: 1, field_count: 1, category_option_count: 0 },
  });
  Object.assign(navigator, {
    clipboard: {
      writeText: vi.fn().mockResolvedValue(undefined),
    },
  });
});

function renderDetail() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <MemoryRouter initialEntries={["/records/record-42"]}>
      <QueryClientProvider client={client}>
        <Routes>
          <Route path="/records" element={<RecordsPage />} />
          <Route path="/records/:id" element={<RecordDetailPage />} />
        </Routes>
      </QueryClientProvider>
    </MemoryRouter>,
  );
}

describe("RecordDetailPage record deletion confirmation", () => {
  it("opens confirmation and cancel does not delete", async () => {
    renderDetail();

    expect(await screen.findByText("JHR-0042")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));

    expect(api.softDeleteRecord).not.toHaveBeenCalled();
    expect(screen.getByRole("dialog", { name: "Delete record?" })).toBeInTheDocument();
    expect(screen.getByText(/Are you sure you want to delete record JHR-0042/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }));

    await waitFor(() => expect(screen.queryByRole("dialog", { name: "Delete record?" })).not.toBeInTheDocument());
    expect(api.softDeleteRecord).not.toHaveBeenCalled();
  });

  it("confirms soft deletion and navigates back to records with success message", async () => {
    renderDetail();

    expect(await screen.findByText("JHR-0042")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Delete" }));
    fireEvent.click(screen.getByRole("button", { name: "Delete record" }));

    await waitFor(() => expect(api.softDeleteRecord).toHaveBeenCalledWith("record-42"));
    expect(await screen.findByText("Research Records")).toBeInTheDocument();
    expect(await screen.findByText("Record JHR-0042 removed from active records.")).toBeInTheDocument();
  });
});
