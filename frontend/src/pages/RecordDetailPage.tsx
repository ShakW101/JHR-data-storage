import { Link as RouterLink, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Box, Button, LinearProgress, Stack, Typography } from "@mui/material";
import EditIcon from "@mui/icons-material/Edit";
import HistoryIcon from "@mui/icons-material/History";

import { api } from "../api/client";
import { useFields } from "../api/queries";
import { PdfControls } from "../components/PdfControls";
import { formatValue } from "../dynamic-fields/valueFormatting";

export function RecordDetailPage() {
  const { id = "" } = useParams();
  const queryClient = useQueryClient();
  const fieldsQuery = useFields(true);
  const recordQuery = useQuery({ queryKey: ["record", id], queryFn: () => api.record(id), enabled: Boolean(id) });
  const updatePdf = useMutation({
    mutationFn: (path: string) => api.updatePdf(id, path),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["record", id] }),
  });
  const clearPdf = useMutation({
    mutationFn: () => api.clearPdf(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["record", id] }),
  });

  const record = recordQuery.data;

  return (
    <Stack spacing={2}>
      {(fieldsQuery.isLoading || recordQuery.isLoading) && <LinearProgress />}
      {(fieldsQuery.error || recordQuery.error) && <Alert severity="error">Record details could not be loaded.</Alert>}
      {record && (
        <>
          <Stack direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }}>
            <Typography variant="h5" sx={{ flexGrow: 1 }}>
              {record.record_identifier}
            </Typography>
            <Button component={RouterLink} to={`/records/${record.id}/edit`} startIcon={<EditIcon />}>
              Edit
            </Button>
            <Button component={RouterLink} to={`/records/${record.id}/audit`} startIcon={<HistoryIcon />}>
              Audit
            </Button>
          </Stack>
          <PdfControls
            path={record.pdf_path}
            onChoose={(path) => updatePdf.mutateAsync(path).then(() => undefined)}
            onClear={() => clearPdf.mutateAsync().then(() => undefined)}
          />
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(2, minmax(0, 1fr))" }, gap: 2 }}>
            {(fieldsQuery.data ?? []).map((field) => {
              const hasValue = record.values[field.field_key] !== undefined && record.values[field.field_key] !== "";
              if (!field.is_active && !hasValue) return null;
              return (
                <Box key={field.id} sx={{ p: 1.5, bgcolor: "background.paper", border: "1px solid", borderColor: "divider" }}>
                  <Typography variant="caption" color="text.secondary">
                    {field.field_group?.display_name ?? "General"} {field.is_active ? "" : "(archived)"}
                  </Typography>
                  <Typography variant="subtitle2">{field.display_name}</Typography>
                  <Typography>{formatValue(field, record.values[field.field_key]) || "Blank"}</Typography>
                </Box>
              );
            })}
          </Box>
        </>
      )}
    </Stack>
  );
}
