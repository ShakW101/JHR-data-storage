import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { SettingsPage } from "./SettingsPage";
import type { OpenAIStatus, PdfStorageSettings } from "../types/records";

vi.mock("../api/client", () => ({
  api: {
    pdfStorageSettings: vi.fn(),
    updatePdfStorageSettings: vi.fn(),
    testPdfStorageSettings: vi.fn(),
    openAIStatus: vi.fn(),
    saveOpenAIKey: vi.fn(),
    removeOpenAIKey: vi.fn(),
    testOpenAIKey: vi.fn(),
  },
}));

vi.mock("../tauri/storage", () => ({
  choosePdfStorageDirectory: vi.fn(),
  isTauriRuntime: () => false,
}));

const pdfStorage: PdfStorageSettings = {
  pdf_storage_directory: "D:\\Lepto Research PDFs",
  max_pdf_size_bytes: 52428800,
  status: "ok",
  message: "PDF storage is ready.",
  stored_pdf_count: 0,
  can_write: true,
};

const notConfigured: OpenAIStatus = {
  configured: false,
  test_status: "not_configured",
  secure_storage_available: true,
};

const configured: OpenAIStatus = {
  configured: true,
  masked_key: "••••••••••••ABCD",
  last_four: "ABCD",
  configured_at: "2026-07-16T12:00:00Z",
  last_tested_at: "2026-07-16T12:05:00Z",
  test_status: "success",
  secure_storage_available: true,
};

beforeEach(() => {
  vi.mocked(api.pdfStorageSettings).mockResolvedValue(pdfStorage);
  vi.mocked(api.openAIStatus).mockResolvedValue(notConfigured);
  vi.mocked(api.saveOpenAIKey).mockReset();
  vi.mocked(api.removeOpenAIKey).mockReset();
  vi.mocked(api.testOpenAIKey).mockReset();
  localStorage.clear();
  sessionStorage.clear();
});

function renderSettings() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <SettingsPage />
    </QueryClientProvider>,
  );
}

describe("SettingsPage OpenAI configuration", () => {
  it("shows not-configured state with password input and no extraction UI", async () => {
    renderSettings();

    expect(await screen.findByText("OpenAI API")).toBeInTheDocument();
    expect(screen.getByText("Status: Not configured")).toBeInTheDocument();
    expect(screen.getByLabelText("API key")).toHaveAttribute("type", "password");
    expect(screen.queryByText(/Extract Data with AI/i)).not.toBeInTheDocument();
  });

  it("saves a key, clears the input, and never stores it in browser storage", async () => {
    vi.mocked(api.saveOpenAIKey).mockResolvedValue(configured);
    renderSettings();

    const input = await screen.findByLabelText("API key");
    fireEvent.change(input, { target: { value: "full-secret-ABCD" } });
    fireEvent.click(screen.getByRole("button", { name: "Save API key" }));

    await waitFor(() => expect(api.saveOpenAIKey).toHaveBeenCalledWith("full-secret-ABCD"));
    await waitFor(() => expect(input).toHaveValue(""));
    expect(localStorage.getItem("openai_api_key")).toBeNull();
    expect(sessionStorage.getItem("openai_api_key")).toBeNull();
  });

  it("shows configured state with only the masked key and supports testing", async () => {
    vi.mocked(api.openAIStatus).mockResolvedValue(configured);
    vi.mocked(api.testOpenAIKey).mockResolvedValue({
      success: true,
      tested_at: "2026-07-16T12:06:00Z",
      message: "The OpenAI API key was authenticated successfully.",
      status: configured,
    });
    renderSettings();

    expect(await screen.findByText("Status: Configured")).toBeInTheDocument();
    expect(screen.getByText("Key: ••••••••••••ABCD")).toBeInTheDocument();
    expect(screen.queryByText("full-secret-ABCD")).not.toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Test connection" }));
    await waitFor(() => expect(api.testOpenAIKey).toHaveBeenCalled());
  });

  it("supports replace key flow without preloading the old key", async () => {
    vi.mocked(api.openAIStatus).mockResolvedValue(configured);
    vi.mocked(api.saveOpenAIKey).mockResolvedValue({ ...configured, last_replaced_at: "2026-07-16T12:10:00Z" });
    renderSettings();

    fireEvent.click(await screen.findByRole("button", { name: "Replace API key" }));
    const input = screen.getByLabelText("Replacement API key");
    expect(input).toHaveValue("");
    fireEvent.click(screen.getByLabelText("Show API key"));
    expect(input).toHaveAttribute("type", "text");
    fireEvent.change(input, { target: { value: "replacement-secret-WXYZ" } });
    fireEvent.click(screen.getByRole("button", { name: "Save replacement key" }));

    await waitFor(() => expect(api.saveOpenAIKey).toHaveBeenCalledWith("replacement-secret-WXYZ"));
  });

  it("requires REMOVE confirmation before removing a configured key", async () => {
    vi.mocked(api.openAIStatus).mockResolvedValue(configured);
    vi.mocked(api.removeOpenAIKey).mockResolvedValue(notConfigured);
    renderSettings();

    fireEvent.click(await screen.findByRole("button", { name: "Remove API key" }));
    const remove = screen.getByRole("button", { name: "Remove API key" });
    expect(remove).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Confirmation text"), { target: { value: "REMOVE" } });
    expect(remove).toBeEnabled();
    fireEvent.click(remove);

    await waitFor(() => expect(api.removeOpenAIKey).toHaveBeenCalled());
  });

  it("disables saving when secure credential storage is unavailable", async () => {
    vi.mocked(api.openAIStatus).mockResolvedValue({
      ...notConfigured,
      secure_storage_available: false,
      test_status: "secure_storage_unavailable",
    });
    renderSettings();

    expect(await screen.findByText("Secure credential storage is unavailable on this system.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("API key"), { target: { value: "secret-ABCD" } });
    expect(screen.getByRole("button", { name: "Save API key" })).toBeDisabled();
  });
});
