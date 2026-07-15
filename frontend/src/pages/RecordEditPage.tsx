import { useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, LinearProgress, Stack, Typography } from "@mui/material";

import { api } from "../api/client";
import { PdfControls } from "../components/PdfControls";
import { useFields } from "../api/queries";
import { DynamicRecordForm } from "../dynamic-fields/DynamicRecordForm";
import type { FieldValueInput } from "../types/records";

export function RecordEditPage() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const fieldsQuery = useFields(false);
  const recordQuery = useQuery({ queryKey: ["record", id], queryFn: () => api.record(id), enabled: Boolean(id) });
  const mutation = useMutation({
    mutationFn: (values: FieldValueInput[]) => api.updateRecord(id, values, recordQuery.data?.version ?? 0),
    onSuccess: (record) => navigate(`/records/${record.id}`),
  });
  const storePdf = useMutation({
    mutationFn: (file: File) => api.storePdf(id, file),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["record", id] }),
  });
  const clearPdf = useMutation({
    mutationFn: () => api.clearPdf(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["record", id] }),
  });
  const isTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

  function openPdf() {
    if (!recordQuery.data) return;
    if (isTauri) {
      api.openPdfSystem(recordQuery.data.id).catch(() => window.open(api.openPdfContentUrl(recordQuery.data.id), "_blank", "noopener,noreferrer"));
      return;
    }
    window.open(api.openPdfContentUrl(recordQuery.data.id), "_blank", "noopener,noreferrer");
  }

  return (
    <Stack spacing={2}>
      <Typography variant="h5">Edit Record</Typography>
      {(fieldsQuery.isLoading || recordQuery.isLoading) && <LinearProgress />}
      {(fieldsQuery.error || recordQuery.error) && <Alert severity="error">Record or metadata could not be loaded.</Alert>}
      {fieldsQuery.data && recordQuery.data && (
        <>
          <PdfControls
            recordIdentifier={recordQuery.data.record_identifier}
            status={recordQuery.data.pdf_status}
            onStore={(file) => storePdf.mutateAsync(file).then(() => undefined)}
            onRemove={() => clearPdf.mutateAsync().then(() => undefined)}
            onOpen={openPdf}
          />
          <DynamicRecordForm
            fields={fieldsQuery.data}
            initialValues={recordQuery.data.values}
            onSubmit={async (values) => {
              await mutation.mutateAsync(values);
            }}
          />
        </>
      )}
    </Stack>
  );
}
