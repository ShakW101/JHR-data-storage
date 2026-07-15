import { useNavigate } from "react-router-dom";
import { useMutation } from "@tanstack/react-query";
import { Alert, LinearProgress, Stack, Typography } from "@mui/material";
import { useState } from "react";

import { api } from "../api/client";
import { PdfControls } from "../components/PdfControls";
import { useFields } from "../api/queries";
import { DynamicRecordForm } from "../dynamic-fields/DynamicRecordForm";
import type { FieldValueInput } from "../types/records";

export function RecordCreatePage() {
  const navigate = useNavigate();
  const fieldsQuery = useFields(false);
  const [selectedPdf, setSelectedPdf] = useState<File | null>(null);
  const mutation = useMutation({
    mutationFn: (values: FieldValueInput[]) => api.createRecord(values),
  });

  async function create(values: FieldValueInput[]) {
    const record = await mutation.mutateAsync(values);
    if (selectedPdf) {
      try {
        await api.storePdf(record.id, selectedPdf);
      } catch {
        navigate(`/records/${record.id}`, {
          state: {
            pdfWarning:
              "The record was created, but the selected PDF could not be stored. You can choose it again from this page.",
          },
        });
        return;
      }
    }
    navigate(`/records/${record.id}`);
  }

  return (
    <Stack spacing={2}>
      <Typography variant="h5">Create Record</Typography>
      <PdfControls selectedFile={selectedPdf} onSelectedFileChange={setSelectedPdf} />
      {fieldsQuery.isLoading && <LinearProgress />}
      {fieldsQuery.error && <Alert severity="error">Metadata could not be loaded.</Alert>}
      {fieldsQuery.data && (
        <DynamicRecordForm
          fields={fieldsQuery.data}
          onSubmit={async (values) => {
            await create(values);
          }}
        />
      )}
    </Stack>
  );
}
