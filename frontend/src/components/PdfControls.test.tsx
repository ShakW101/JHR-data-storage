import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { PdfControls } from "./PdfControls";

const availableStatus = {
  status: "available" as const,
  managed_filename: "JHR-0001.pdf",
  original_filename: "source.pdf",
  stored_at: "2026-07-15T12:00:00Z",
  file_size_bytes: 1024,
  checksum_sha256: "abc",
  exists: true,
  can_open_in_system_reader: true,
};

describe("PdfControls", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("uses an HTML file input and displays the selected filename", async () => {
    const user = userEvent.setup();
    const file = new File(["%PDF-1.7"], "article.pdf", { type: "application/pdf" });
    render(<PdfControls />);

    const input = screen.getByLabelText("Choose PDF file") as HTMLInputElement;
    expect(input.type).toBe("file");
    expect(input.accept).toBe("application/pdf,.pdf");

    await user.upload(input, file);
    expect(screen.getByText("Selected filename: article.pdf")).toBeInTheDocument();
  });

  it("stores a selected PDF automatically and uses storage wording", async () => {
    const user = userEvent.setup();
    const onStore = vi.fn().mockResolvedValue(undefined);
    const file = new File(["%PDF-1.7"], "article.pdf", { type: "application/pdf" });
    render(<PdfControls onStore={onStore} />);

    const input = screen.getByLabelText("Choose PDF file") as HTMLInputElement;
    await user.upload(input, file);

    await waitFor(() => expect(onStore).toHaveBeenCalledWith(file));
    expect(onStore).toHaveBeenCalledTimes(1);
    expect(await screen.findByText("PDF stored successfully.")).toBeInTheDocument();
    expect(input.value).toBe("");
    expect(screen.queryByRole("button", { name: /store selected pdf/i })).not.toBeInTheDocument();
  });

  it("does not call storage when the chooser is closed without a file", () => {
    const onStore = vi.fn().mockResolvedValue(undefined);
    render(<PdfControls onStore={onStore} />);

    fireEvent.change(screen.getByLabelText("Choose PDF file"), { target: { files: [] } });

    expect(onStore).not.toHaveBeenCalled();
    expect(screen.queryByText("PDF stored successfully.")).not.toBeInTheDocument();
  });

  it("shows progress and disables stored-PDF actions while storing", async () => {
    const user = userEvent.setup();
    vi.spyOn(window, "confirm").mockReturnValue(true);
    let resolveStore: () => void = () => undefined;
    const onStore = vi.fn(
      () =>
        new Promise<void>((resolve) => {
          resolveStore = resolve;
        }),
    );
    const file = new File(["%PDF-1.7"], "article.pdf", { type: "application/pdf" });
    render(<PdfControls status={availableStatus} onStore={onStore} onRemove={vi.fn()} onOpen={vi.fn()} />);

    await user.upload(screen.getByLabelText("Choose PDF file"), file);

    expect(await screen.findByRole("status")).toHaveTextContent("Storing PDF...");
    expect(screen.getByRole("button", { name: "Replace PDF" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Open PDF" })).toBeDisabled();
    expect(screen.getByRole("button", { name: "Remove PDF" })).toBeDisabled();

    resolveStore();
    await screen.findByText("PDF stored successfully.");
  });

  it("prevents duplicate storage requests while one is in progress", async () => {
    let resolveStore: () => void = () => undefined;
    const onStore = vi.fn(
      () =>
        new Promise<void>((resolve) => {
          resolveStore = resolve;
        }),
    );
    const file = new File(["%PDF-1.7"], "article.pdf", { type: "application/pdf" });
    render(<PdfControls onStore={onStore} />);

    const input = screen.getByLabelText("Choose PDF file");
    fireEvent.change(input, { target: { files: [file] } });
    fireEvent.change(input, { target: { files: [file] } });

    expect(onStore).toHaveBeenCalledTimes(1);
    resolveStore();
    await screen.findByText("PDF stored successfully.");
  });

  it("clears the file input and shows an error when automatic storage fails", async () => {
    const user = userEvent.setup();
    const onStore = vi.fn().mockRejectedValue({ detail: { message: "Storage location is unavailable." } });
    const file = new File(["%PDF-1.7"], "article.pdf", { type: "application/pdf" });
    render(<PdfControls onStore={onStore} />);

    const input = screen.getByLabelText("Choose PDF file") as HTMLInputElement;
    await user.upload(input, file);

    expect(await screen.findByText("Storage location is unavailable.")).toBeInTheDocument();
    expect(input.value).toBe("");
    expect(screen.queryByText("Selected filename: article.pdf")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /store selected pdf/i })).not.toBeInTheDocument();
  });

  it("can store the same source filename again after completion", async () => {
    const user = userEvent.setup();
    const onStore = vi.fn().mockResolvedValue(undefined);
    const file = new File(["%PDF-1.7"], "article.pdf", { type: "application/pdf" });
    render(<PdfControls onStore={onStore} />);

    const input = screen.getByLabelText("Choose PDF file") as HTMLInputElement;
    await user.upload(input, file);
    await screen.findByText("PDF stored successfully.");
    await user.upload(input, file);

    await waitFor(() => expect(onStore).toHaveBeenCalledTimes(2));
  });

  it("confirms replacement and then stores the replacement automatically", async () => {
    const user = userEvent.setup();
    const confirm = vi.spyOn(window, "confirm").mockReturnValue(true);
    const onStore = vi.fn().mockResolvedValue(undefined);
    const file = new File(["%PDF-1.7"], "replacement.pdf", { type: "application/pdf" });
    render(<PdfControls status={availableStatus} recordIdentifier="JHR-0001" onStore={onStore} />);

    await user.upload(screen.getByLabelText("Choose PDF file"), file);

    await waitFor(() => expect(onStore).toHaveBeenCalledWith(file));
    expect(confirm).toHaveBeenCalledWith(expect.stringContaining("Replace the stored PDF for JHR-0001?"));
    confirm.mockRestore();
  });

  it("shows a missing stored PDF warning", () => {
    render(<PdfControls status={{ ...availableStatus, status: "missing", exists: false }} />);
    expect(screen.getByText(/stored PDF could not be found/i)).toBeInTheDocument();
  });

  it("does not render prohibited PDF wording", () => {
    const { container } = render(<PdfControls status={availableStatus} />);
    expect(container.textContent?.toLowerCase()).not.toMatch(/upload|uploaded|uploading|download|downloaded/);
  });
});
