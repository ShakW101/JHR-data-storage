import { Controller, type Control } from "react-hook-form";
import { FormControl, FormHelperText, InputLabel, MenuItem, Select, TextField } from "@mui/material";

import type { FieldDefinition } from "../types/metadata";

interface Props {
  field: FieldDefinition;
  control: Control<Record<string, unknown>>;
  error?: string;
}

export function DynamicFieldControl({ field, control, error }: Props) {
  const name = field.field_key;
  const labelId = `${name}-label`;
  const common = {
    label: field.display_name,
    required: field.is_required,
    helperText: error ?? field.description ?? undefined,
    error: Boolean(error),
    fullWidth: true,
  };

  return (
    <Controller
      control={control}
      name={name}
      rules={{ required: field.is_required ? "A value is required." : false }}
      render={({ field: rhf }) => {
        switch (field.field_type.storage_kind) {
          case "number":
            return (
              <TextField
                {...common}
                {...rhf}
                type="text"
                inputProps={{
                  inputMode: "decimal",
                  step: field.decimal_places ? 1 / 10 ** field.decimal_places : "any",
                  min: field.minimum_value ?? undefined,
                  max: field.maximum_value ?? undefined,
                }}
                onChange={(event) => rhf.onChange(event.target.value)}
              />
            );
          case "date":
            return <TextField {...common} {...rhf} type="date" InputLabelProps={{ shrink: true }} />;
          case "boolean":
            return (
              <FormControl fullWidth error={Boolean(error)} required={field.is_required}>
                <InputLabel id={labelId}>{field.display_name}</InputLabel>
                <Select {...rhf} labelId={labelId} label={field.display_name}>
                  <MenuItem value="">Blank</MenuItem>
                  <MenuItem value="true">True</MenuItem>
                  <MenuItem value="false">False</MenuItem>
                </Select>
                <FormHelperText>{error ?? field.description}</FormHelperText>
              </FormControl>
            );
          case "category":
            return (
              <FormControl fullWidth error={Boolean(error)} required={field.is_required}>
                <InputLabel id={labelId}>{field.display_name}</InputLabel>
                <Select {...rhf} labelId={labelId} label={field.display_name}>
                  <MenuItem value="">Blank</MenuItem>
                  {field.options
                    .filter((option) => option.is_active)
                    .map((option) => (
                      <MenuItem key={option.id} value={option.option_value}>
                        {option.display_label}
                      </MenuItem>
                    ))}
                </Select>
                <FormHelperText>{error ?? field.description}</FormHelperText>
              </FormControl>
            );
          default:
            return (
              <TextField
                {...common}
                {...rhf}
                multiline={Boolean(field.help_text?.toLowerCase().includes("multiline"))}
                minRows={field.help_text?.toLowerCase().includes("multiline") ? 3 : undefined}
                placeholder={field.placeholder ?? undefined}
              />
            );
        }
      }}
    />
  );
}
