import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Alert, LinearProgress, Stack, Typography } from "@mui/material";

import { api } from "../api/client";
import { useFields } from "../api/queries";
import { DynamicRecordForm } from "../dynamic-fields/DynamicRecordForm";
import type { FieldValueInput } from "../types/records";

export function RecordCreatePage() {
  const navigate = useNavigate();
  const fieldsQuery = useFields(false);
  const mutation = useMutation({
    mutationFn: (values: FieldValueInput[]) => api.createRecord(values),
    onSuccess: (record) => navigate(`/records/${record.id}`),
  });

  return (
    <Stack spacing={2}>
      <Typography variant="h5">Create Record</Typography>
      {fieldsQuery.isLoading && <LinearProgress />}
      {fieldsQuery.error && <Alert severity="error">Metadata could not be loaded.</Alert>}
      {fieldsQuery.data && (
        <DynamicRecordForm
          fields={fieldsQuery.data}
          onSubmit={async (values) => {
            await mutation.mutateAsync(values);
          }}
        />
      )}
    </Stack>
  );
}
