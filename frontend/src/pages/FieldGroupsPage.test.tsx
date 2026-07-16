import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { api } from "../api/client";
import { FieldGroupsPage } from "./FieldGroupsPage";
import type { FieldGroup } from "../types/metadata";

vi.mock("../api/client", () => ({
  api: {
    fieldGroups: vi.fn(),
    createFieldGroup: vi.fn(),
    updateFieldGroup: vi.fn(),
    deleteFieldGroup: vi.fn(),
    reorderFieldGroups: vi.fn(),
    descriptionStatus: vi.fn(),
  },
}));

const groups: FieldGroup[] = [
  {
    id: "demographics",
    group_key: "patient_demographics",
    display_name: "Patient Demographics",
    description: "Patient fields",
    display_order: 10,
    is_active: true,
    field_count: 3,
  },
  {
    id: "unused",
    group_key: "unused_group",
    display_name: "Unused Group",
    description: "Unused group research context.",
    display_order: 20,
    is_active: true,
    field_count: 0,
  },
];

beforeEach(() => {
  vi.mocked(api.fieldGroups).mockResolvedValue(groups);
  vi.mocked(api.createFieldGroup).mockResolvedValue(groups[1]);
  vi.mocked(api.updateFieldGroup).mockResolvedValue(groups[1]);
  vi.mocked(api.deleteFieldGroup).mockResolvedValue(undefined);
  vi.mocked(api.reorderFieldGroups).mockResolvedValue(groups);
  vi.mocked(api.descriptionStatus).mockResolvedValue({
    is_complete: true,
    missing_group_descriptions: [],
    missing_field_descriptions: [],
    missing_option_descriptions: [],
    placeholder_descriptions: [],
  });
});

function renderPage() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter>
        <FieldGroupsPage />
      </MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("FieldGroupsPage", () => {
  it("lists groups with field counts and disables delete for used groups", async () => {
    renderPage();
    expect(await screen.findByText("Patient Demographics")).toBeInTheDocument();
    expect(screen.getByText("patient_demographics")).toBeInTheDocument();
    expect(screen.getByText("3")).toBeInTheDocument();
    const deleteButtons = screen.getAllByRole("button", { name: "Delete" });
    expect(deleteButtons[0]).toBeDisabled();
    expect(deleteButtons[1]).toBeEnabled();
  });

  it("creates a group from the add dialog", async () => {
    renderPage();
    fireEvent.click(await screen.findByRole("button", { name: "Add Group" }));
    fireEvent.change(await screen.findByLabelText(/Internal group key/), { target: { value: "new_group" } });
    fireEvent.change(screen.getByLabelText(/Display name/), { target: { value: "New Group" } });
    fireEvent.change(screen.getByLabelText(/Description/), { target: { value: "New group research context." } });
    fireEvent.change(screen.getByLabelText(/Display order/), { target: { value: "30" } });
    fireEvent.click(screen.getByRole("button", { name: "Save Group" }));
    await waitFor(() => expect(api.createFieldGroup).toHaveBeenCalledWith(expect.objectContaining({ group_key: "new_group", display_name: "New Group" })));
  });

  it("requires exact typed confirmation before deleting an unused group", async () => {
    renderPage();
    const deleteButtons = await screen.findAllByRole("button", { name: "Delete" });
    fireEvent.click(deleteButtons[1]);
    const confirm = screen.getByRole("button", { name: "Permanently Delete" });
    expect(confirm).toBeDisabled();
    fireEvent.change(screen.getByLabelText("Confirmation text"), { target: { value: "Unused Group" } });
    expect(confirm).toBeEnabled();
    fireEvent.click(confirm);
    await waitFor(() => expect(api.deleteFieldGroup).toHaveBeenCalledWith("unused", "Unused Group"));
  });

  it("persists group reordering with move controls", async () => {
    renderPage();
    const moveDown = await screen.findAllByRole("button", { name: "Move down" });
    fireEvent.click(moveDown[0]);
    await waitFor(() =>
      expect(api.reorderFieldGroups).toHaveBeenCalledWith([
        { id: "unused", display_order: 10 },
        { id: "demographics", display_order: 20 },
      ]),
    );
  });
});
