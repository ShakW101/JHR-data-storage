import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { SettingsPage } from "./SettingsPage";
import type { AIPromptCustomInstructions, CsvBackupSettings, OpenAIStatus, PdfStorageSettings } from "../types/records";

vi.mock("../api/client", () => ({
  api: {
    pdfStorageSettings: vi.fn(),
    updatePdfStorageSettings: vi.fn(),
    testPdfStorageSettings: vi.fn(),
    csvBackupSettings: vi.fn(),
    updateCsvBackupSettings: vi.fn(),
    testCsvBackupSettings: vi.fn(),
    runCsvBackup: vi.fn(),
    version: vi.fn(),
    openAIStatus: vi.fn(),
    saveOpenAIKey: vi.fn(),
    removeOpenAIKey: vi.fn(),
    testOpenAIKey: vi.fn(),
    aiPromptCustomInstructions: vi.fn(),
    saveAIPromptCustomInstructions: vi.fn(),
    clearAIPromptCustomInstructions: vi.fn(),
  },
}));

vi.mock("../tauri/storage", () => ({
  chooseBackupDirectory: vi.fn(),
  choosePdfStorageDirectory: vi.fn(),
  isTauriRuntime: () => false,
}));

vi.mock("../tauri/updater", () => ({
  checkForAppUpdate: vi.fn(() =>
    Promise.resolve({
      status: "unavailable",
      message: "Desktop updates are available in the installed Tauri application.",
    }),
  ),
}));

const pdfStorage: PdfStorageSettings = {
  pdf_storage_directory: "D:\\Lepto Research PDFs",
  max_pdf_size_bytes: 52428800,
  status: "ok",
  message: "PDF storage is ready.",
  stored_pdf_count: 0,
  can_write: true,
};

const csvBackupSettings: CsvBackupSettings = {
  backup_directory: "D:\\Lepto Research Backups",
  backup_frequency: "never",
  frequency_options: {
    never: "Never",
    daily: "Daily",
    every_3_days: "Every 3 days",
    weekly: "Weekly",
    monthly: "Monthly",
  },
  last_successful_backup_at: null,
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

const customInstructions: AIPromptCustomInstructions = {
  custom_instructions: null,
  enabled: false,
  updated_at: null,
  max_length: 10000,
  custom_instructions_revision: 1,
  custom_instructions_sha256: null,
  prompt_regeneration_required: false,
};

beforeEach(() => {
  vi.clearAllMocks();
  vi.mocked(api.pdfStorageSettings).mockResolvedValue(pdfStorage);
  vi.mocked(api.csvBackupSettings).mockResolvedValue(csvBackupSettings);
  vi.mocked(api.version).mockResolvedValue({
    application: "Lepto Research Manager",
    backend: "Lepto Research Manager API",
    version: "1.0.0",
    release_mode: false,
  });
  vi.mocked(api.openAIStatus).mockResolvedValue(notConfigured);
  vi.mocked(api.aiPromptCustomInstructions).mockResolvedValue(customInstructions);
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

    expect(await screen.findByText("Current version: 1.0.0")).toBeInTheDocument();
    expect(await screen.findByText("OpenAI API")).toBeInTheDocument();
    expect(screen.getAllByText("Status: Not configured").length).toBeGreaterThanOrEqual(1);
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

  it("shows custom-instructions editor with not-configured status and character count", async () => {
    renderSettings();

    expect(await screen.findByText("AI Extraction Custom Instructions")).toBeInTheDocument();
    expect(screen.getAllByText("Status: Not configured").length).toBeGreaterThanOrEqual(1);
    expect(screen.getByLabelText("Custom instructions")).toBeInTheDocument();
    expect(screen.getByText(/0\/10000 characters/i)).toBeInTheDocument();
  });

  it("saves custom instructions explicitly and never stores them in browser storage", async () => {
    vi.mocked(api.saveAIPromptCustomInstructions).mockResolvedValue({
      ...customInstructions,
      custom_instructions: "If both male and female patients are present, use FM.",
      enabled: true,
      custom_instructions_revision: 2,
      custom_instructions_sha256: "hash",
      prompt_regeneration_required: true,
    });
    renderSettings();

    const input = await screen.findByLabelText("Custom instructions");
    fireEvent.change(input, { target: { value: "If both male and female patients are present, use FM." } });
    fireEvent.click(screen.getByRole("button", { name: "Save instructions" }));

    await waitFor(() =>
      expect(api.saveAIPromptCustomInstructions).toHaveBeenCalledWith("If both male and female patients are present, use FM."),
    );
    expect(localStorage.getItem("custom_instructions")).toBeNull();
    expect(sessionStorage.getItem("custom_instructions")).toBeNull();
    expect(await screen.findByText(/Custom AI extraction instructions saved/i)).toBeInTheDocument();
  });

  it("clears custom instructions with confirmation", async () => {
    vi.mocked(api.aiPromptCustomInstructions).mockResolvedValue({
      ...customInstructions,
      custom_instructions: "Saved rule.",
      enabled: true,
      custom_instructions_revision: 2,
    });
    vi.mocked(api.clearAIPromptCustomInstructions).mockResolvedValue({
      ...customInstructions,
      prompt_regeneration_required: true,
      custom_instructions_revision: 3,
    });
    renderSettings();

    expect(await screen.findByDisplayValue("Saved rule.")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Clear instructions" }));
    expect(screen.getByText("Clear the saved custom AI extraction instructions?")).toBeInTheDocument();
    fireEvent.click(screen.getAllByRole("button", { name: "Clear instructions" }).at(-1)!);

    await waitFor(() => expect(api.clearAIPromptCustomInstructions).toHaveBeenCalled());
  });

  it("disables saving when custom instructions exceed the maximum length", async () => {
    vi.mocked(api.aiPromptCustomInstructions).mockResolvedValue({ ...customInstructions, max_length: 5 });
    renderSettings();

    fireEvent.change(await screen.findByLabelText("Custom instructions"), { target: { value: "123456" } });

    expect(screen.getByRole("button", { name: "Save instructions" })).toBeDisabled();
  });

  it("shows CSV backup settings with Never initially and runs a manual backup", async () => {
    vi.mocked(api.runCsvBackup).mockResolvedValue({
      filename: "jhr_records_backup_2026-07-17_18-45-30.csv",
      path: "D:\\Lepto Research Backups\\jhr_records_backup_2026-07-17_18-45-30.csv",
      destination_folder: "D:\\Lepto Research Backups",
      created_at: "2026-07-17T18:45:30Z",
      record_count: 2,
      field_count: 3,
      trigger_type: "manual",
      settings: {
        ...csvBackupSettings,
        last_successful_backup_at: "2026-07-17T18:45:30Z",
      },
    });
    renderSettings();

    expect(await screen.findByText("CSV Backups")).toBeInTheDocument();
    expect(screen.getByText("Last backup: Never")).toBeInTheDocument();
    expect(screen.getByLabelText("Automatic backup frequency")).toHaveTextContent("Never");

    fireEvent.click(screen.getByRole("button", { name: "Back Up Now" }));

    await waitFor(() => expect(api.runCsvBackup).toHaveBeenCalled());
    expect(await screen.findByText(/Backup created successfully/i)).toBeInTheDocument();
    expect(screen.getByText(/jhr_records_backup_2026-07-17_18-45-30.csv/i)).toBeInTheDocument();
  });

  it("persists the chosen CSV backup folder and frequency", async () => {
    vi.mocked(api.updateCsvBackupSettings).mockResolvedValue({
      ...csvBackupSettings,
      backup_directory: "D:\\Other Backups",
      backup_frequency: "weekly",
    });
    renderSettings();

    fireEvent.change(await screen.findByLabelText("Backup location"), { target: { value: "D:\\Other Backups" } });
    fireEvent.change(screen.getByLabelText("Automatic backup frequency"), { target: { value: "weekly" } });
    fireEvent.click(screen.getByRole("button", { name: "Save backup settings" }));

    await waitFor(() =>
      expect(api.updateCsvBackupSettings).toHaveBeenCalledWith({
        backup_directory: "D:\\Other Backups",
        backup_frequency: "weekly",
      }),
    );
  });
});
