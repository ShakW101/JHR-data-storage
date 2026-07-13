import { useMemo, useState } from "react";
import { useForm } from "react-hook-form";
import { Alert, Box, Button, Divider, Stack, Typography } from "@mui/material";
import SaveIcon from "@mui/icons-material/Save";

import type { FieldDefinition } from "../types/metadata";
import type { FieldValueInput } from "../types/records";
import { DynamicFieldControl } from "./DynamicFieldControl";
import { emptyValueForField } from "./valueFormatting";

interface Props {
  fields: FieldDefinition[];
  initialValues?: Record<string, unknown>;
  onSubmit: (values: FieldValueInput[]) => Promise<void>;
}

export function DynamicRecordForm({ fields, initialValues = {}, onSubmit }: Props) {
  const [apiErrors, setApiErrors] = useState<Record<string, string>>({});
  const defaultValues = useMemo(() => {
    const result: Record<string, unknown> = {};
    fields
      .filter((field) => field.is_active)
      .forEach((field) => {
        result[field.field_key] = initialValues[field.field_key] ?? emptyValueForField(field);
      });
    return result;
  }, [fields, initialValues]);

  const { control, handleSubmit, formState } = useForm<Record<string, unknown>>({ defaultValues, values: defaultValues });
  const groups = groupFields(fields.filter((field) => field.is_active));

  async function submit(values: Record<string, unknown>) {
    setApiErrors({});
    try {
      await onSubmit(Object.entries(values).map(([field_key, value]) => ({ field_key, value })));
    } catch (error) {
      if (Array.isArray((error as { detail?: unknown }).detail)) {
        const next: Record<string, string> = {};
        for (const item of (error as { detail: Array<{ field_key: string; message: string }> }).detail) {
          next[item.field_key] = item.message;
        }
        setApiErrors(next);
        return;
      }
      throw error;
    }
  }

  return (
    <Box component="form" onSubmit={handleSubmit(submit)}>
      <Stack spacing={3}>
        {groups.map((group) => (
          <Stack key={group.key} spacing={2}>
            <Typography variant="h6">{group.name}</Typography>
            <Box
              sx={{
                display: "grid",
                gridTemplateColumns: { xs: "1fr", md: "repeat(2, minmax(0, 1fr))" },
                gap: 2,
              }}
            >
              {group.fields.map((field) => (
                <DynamicFieldControl key={field.id} field={field} control={control} error={apiErrors[field.field_key]} />
              ))}
            </Box>
            <Divider />
          </Stack>
        ))}
        {Object.keys(apiErrors).length > 0 && <Alert severity="error">Some values need attention before saving.</Alert>}
        <Box>
          <Button type="submit" variant="contained" startIcon={<SaveIcon />} disabled={formState.isSubmitting}>
            Save
          </Button>
        </Box>
      </Stack>
    </Box>
  );
}

function groupFields(fields: FieldDefinition[]) {
  const groups = new Map<
    string,
    {
      key: string;
      name: string;
      order: number;
      fields: FieldDefinition[];
    }
  >();
  for (const field of fields) {
    const group = field.field_group;
    const key = group?.id ?? "ungrouped";
    if (!groups.has(key)) {
      groups.set(key, {
        key,
        name: group?.display_name ?? "General",
        order: group?.display_order ?? Number.MAX_SAFE_INTEGER,
        fields: [],
      });
    }
    groups.get(key)?.fields.push(field);
  }
  return [...groups.values()]
    .map((group) => ({
      ...group,
      fields: [...group.fields].sort((a, b) => a.display_order - b.display_order || a.display_name.localeCompare(b.display_name)),
    }))
    .sort((a, b) => a.order - b.order || a.name.localeCompare(b.name));
}
