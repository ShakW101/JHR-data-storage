import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { PdfControls } from "./PdfControls";

vi.mock("../tauri/pdf", () => ({
  choosePdf: vi.fn(),
  openPdf: vi.fn(),
  pathExists: vi.fn().mockResolvedValue(false),
}));

describe("PdfControls", () => {
  it("shows a missing PDF warning when the path cannot be reached", async () => {
    render(<PdfControls path="C:\\missing.pdf" onChoose={vi.fn()} onClear={vi.fn()} />);
    expect(await screen.findByText(/missing or inaccessible/i)).toBeInTheDocument();
  });
});
