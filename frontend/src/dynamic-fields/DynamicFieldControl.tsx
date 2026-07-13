import { Controller, type Control } from "react-hook-form";
import {
  Checkbox,
  FormControl,
  FormControlLabel,
  FormHelperText,
  InputLabel,
  ListItemText,
  MenuItem,
  Select,
  TextField,
} from "@mui/material";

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
    helperText: error ?? field.help_text ?? undefined,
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
          case "integer":
            return (
              <TextField
                {...common}
                {...rhf}
                type="number"
                inputProps={{ step: 1, min: field.minimum_value ?? undefined, max: field.maximum_value ?? undefined }}
                onChange={(event) => rhf.onChange(event.target.value)}
              />
            );
          case "decimal":
            return (
              <TextField
                {...common}
                {...rhf}
                type="number"
                inputProps={{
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
                  <MenuItem value="true">Yes</MenuItem>
                  <MenuItem value="false">No</MenuItem>
                </Select>
                <FormHelperText>{error ?? field.help_text}</FormHelperText>
              </FormControl>
            );
          case "single_option":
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
                <FormHelperText>{error ?? field.help_text}</FormHelperText>
              </FormControl>
            );
          case "multiple_options":
            return (
              <FormControl fullWidth error={Boolean(error)} required={field.is_required}>
                <InputLabel id={labelId}>{field.display_name}</InputLabel>
                <Select
                  multiple
                  labelId={labelId}
                  value={Array.isArray(rhf.value) ? rhf.value : []}
                  label={field.display_name}
                  renderValue={(selected) => (selected as string[]).join(", ")}
                  onChange={(event) => rhf.onChange(event.target.value)}
                >
                  {field.options
                    .filter((option) => option.is_active)
                    .map((option) => (
                      <MenuItem key={option.id} value={option.option_value}>
                        <Checkbox checked={Array.isArray(rhf.value) && rhf.value.includes(option.option_value)} />
                        <ListItemText primary={option.display_label} />
                      </MenuItem>
                    ))}
                </Select>
                <FormHelperText>{error ?? field.help_text}</FormHelperText>
              </FormControl>
            );
          default:
            return (
              <TextField
                {...common}
                {...rhf}
                multiline={field.field_type.type_key === "long_text"}
                minRows={field.field_type.type_key === "long_text" ? 3 : undefined}
                placeholder={field.placeholder ?? undefined}
              />
            );
        }
      }}
    />
  );
}
