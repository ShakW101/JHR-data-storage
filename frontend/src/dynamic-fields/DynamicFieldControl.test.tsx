import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { useForm } from "react-hook-form";
import { describe, expect, it, vi } from "vitest";

import { DynamicFieldControl } from "./DynamicFieldControl";
import { DynamicRecordForm } from "./DynamicRecordForm";
import { formatNumberForDisplay } from "./valueFormatting";
import type { FieldDefinition } from "../types/metadata";

function baseField(overrides: Partial<FieldDefinition>): FieldDefinition {
  const storage = overrides.field_type?.storage_kind ?? "number";
  return {
    id: "field-1",
    field_key: "age",
    display_name: "Age",
    description: "The age of the patient, expressed in years.",
    field_type_id: "type-1",
    is_required: false,
    allow_null: true,
    is_active: true,
    display_order: 1,
    is_unique: false,
    show_in_table: true,
    is_searchable: false,
    is_filterable: false,
    field_type: {
      id: "type-1",
      type_key: storage,
      display_name: storage === "boolean" ? "True/False" : storage[0].toUpperCase() + storage.slice(1),
      storage_kind: storage,
      supports_options: false,
      supports_min_max: true,
      supports_decimal_places: false,
      supports_multiple_values: false,
      is_active: true,
    },
    options: [],
    ...overrides,
  };
}

function Harness({ field }: { field: FieldDefinition }) {
  const { control } = useForm<Record<string, unknown>>({ defaultValues: { [field.field_key]: "" } });
  return <DynamicFieldControl field={field} control={control} />;
}

describe("DynamicFieldControl", () => {
  it("renders number inputs from metadata", () => {
    render(<Harness field={baseField({})} />);
    expect(screen.getByLabelText("Age")).toHaveAttribute("type", "text");
    expect(screen.getByLabelText("Age")).toHaveAttribute("inputmode", "decimal");
  });

  it("renders text inputs from metadata", () => {
    render(<Harness field={baseField({ field_type: { ...baseField({}).field_type, type_key: "text", storage_kind: "text" } })} />);
    expect(screen.getByLabelText("Age")).toHaveAttribute("type", "text");
  });

  it("renders date inputs from metadata", () => {
    render(<Harness field={baseField({ field_type: { ...baseField({}).field_type, type_key: "date", storage_kind: "date" } })} />);
    expect(screen.getByLabelText("Age")).toHaveAttribute("type", "date");
  });

  it("renders category dropdowns from options", () => {
    const field = baseField({
      field_key: "sex",
      display_name: "Sex",
      field_type: {
        id: "type-2",
        type_key: "category",
        display_name: "Category",
        storage_kind: "category",
        supports_options: true,
        supports_min_max: false,
        supports_decimal_places: false,
        supports_multiple_values: false,
        is_active: true,
      },
      options: [
        {
          id: "m",
          field_definition_id: "field-1",
          option_value: "M",
          display_label: "M",
          description: "The patient sex was reported as male.",
          display_order: 1,
          is_active: true,
        },
      ],
    });
    render(<Harness field={field} />);
    expect(screen.getByLabelText("Sex")).toBeInTheDocument();
  });

  it("renders true false controls from metadata", () => {
    render(<Harness field={baseField({ field_type: { ...baseField({}).field_type, type_key: "boolean", storage_kind: "boolean" } })} />);
    expect(screen.getByLabelText("Age")).toBeInTheDocument();
  });

  it("marks required fields", () => {
    render(<Harness field={baseField({ is_required: true })} />);
    expect(screen.getByLabelText(/Age/)).toBeRequired();
  });

  it.each(["30", "40", "100", "120", "30.00", "30.05", "0", "-30.50"])(
    "submits Number value %s without stripping integer zeros",
    async (value) => {
      const user = userEvent.setup();
      const onSubmit = vi.fn().mockResolvedValue(undefined);
      render(<DynamicRecordForm fields={[baseField({})]} onSubmit={onSubmit} />);

      await user.type(screen.getByLabelText("Age"), value);
      await user.click(screen.getByRole("button", { name: "Save" }));

      expect(onSubmit).toHaveBeenCalledWith([{ field_key: "age", value }]);
    },
  );

  it("displays existing Number values without corrupting integer zeros", () => {
    render(<DynamicRecordForm fields={[baseField({})]} initialValues={{ age: "30" }} onSubmit={vi.fn()} />);
    expect(screen.getByLabelText("Age")).toHaveValue("30");
  });

  it("formats Number values by trimming only fractional trailing zeros", () => {
    expect(formatNumberForDisplay("30")).toBe("30");
    expect(formatNumberForDisplay("40")).toBe("40");
    expect(formatNumberForDisplay("100")).toBe("100");
    expect(formatNumberForDisplay("120")).toBe("120");
    expect(formatNumberForDisplay("30.00")).toBe("30");
    expect(formatNumberForDisplay("30.05")).toBe("30.05");
    expect(formatNumberForDisplay("0.50")).toBe("0.5");
    expect(formatNumberForDisplay("0.05")).toBe("0.05");
    expect(formatNumberForDisplay("100.10")).toBe("100.1");
    expect(formatNumberForDisplay("100.01")).toBe("100.01");
    expect(formatNumberForDisplay("-30.50")).toBe("-30.5");
  });
});
