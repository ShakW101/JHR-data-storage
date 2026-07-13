import { useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Alert, LinearProgress, Stack, Typography } from "@mui/material";

import { api } from "../api/client";
import { useFields } from "../api/queries";
import { DynamicRecordForm } from "../dynamic-fields/DynamicRecordForm";
import type { FieldValueInput } from "../types/records";

export function RecordEditPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const fieldsQuery = useFields(false);
  const recordQuery = useQuery({ queryKey: ["record", id], queryFn: () => api.record(id), enabled: Boolean(id) });
  const mutation = useMutation({
    mutationFn: (values: FieldValueInput[]) => api.updateRecord(id, values, recordQuery.data?.version ?? 0),
    onSuccess: (record) => navigate(`/records/${record.id}`),
  });

  return (
    <Stack spacing={2}>
      <Typography variant="h5">Edit Record</Typography>
      {(fieldsQuery.isLoading || recordQuery.isLoading) && <LinearProgress />}
      {(fieldsQuery.error || recordQuery.error) && <Alert severity="error">Record or metadata could not be loaded.</Alert>}
      {fieldsQuery.data && recordQuery.data && (
        <DynamicRecordForm
          fields={fieldsQuery.data}
          initialValues={recordQuery.data.values}
          onSubmit={async (values) => {
            await mutation.mutateAsync(values);
          }}
        />
      )}
    </Stack>
  );
}
