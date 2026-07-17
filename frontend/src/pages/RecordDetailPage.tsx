import { useState } from "react";
import { Link as RouterLink, useLocation, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Box, Button, LinearProgress, Stack, Typography } from "@mui/material";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import EditIcon from "@mui/icons-material/Edit";
import HistoryIcon from "@mui/icons-material/History";
import PictureAsPdfIcon from "@mui/icons-material/PictureAsPdf";

import { api } from "../api/client";
import { useFields } from "../api/queries";
import { PdfControls } from "../components/PdfControls";
import { RecordDeleteConfirmDialog } from "../components/RecordDeleteConfirmDialog";
import { formatValue } from "../dynamic-fields/valueFormatting";
import type { FieldDefinition } from "../types/metadata";

export function RecordDetailPage() {
  const { id = "" } = useParams();
  const location = useLocation();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const fieldsQuery = useFields(true);
  const recordQuery = useQuery({ queryKey: ["record", id], queryFn: () => api.record(id), enabled: Boolean(id) });
  const updatePdf = useMutation({
    mutationFn: (file: File) => api.storePdf(id, file),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["record", id] }),
  });
  const clearPdf = useMutation({
    mutationFn: () => api.clearPdf(id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["record", id] }),
  });
  const deleteMutation = useMutation({
    mutationFn: () => api.softDeleteRecord(id),
    onSuccess: (deletedRecord) => {
      setDeleteDialogOpen(false);
      setDeleteError(null);
      queryClient.invalidateQueries({ queryKey: ["records"] });
      queryClient.invalidateQueries({ queryKey: ["record", id] });
      navigate("/records", {
        state: { message: `Record ${deletedRecord.record_identifier} removed from active records.` },
      });
    },
    onError: (error) => {
      setDeleteError(errorMessage(error, "The record could not be deleted. Please try again."));
    },
  });

  const record = recordQuery.data;
  const groupedFields = record ? groupFieldsForDetails(fieldsQuery.data ?? [], record.values) : [];
  const isTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
  const pdfWarning =
    location.state && typeof location.state === "object" && "pdfWarning" in location.state
      ? String((location.state as { pdfWarning?: unknown }).pdfWarning ?? "")
      : "";

  function openPdf() {
    if (!record) return;
    if (isTauri) {
      api.openPdfSystem(record.id).catch(() => window.open(api.openPdfContentUrl(record.id), "_blank", "noopener,noreferrer"));
      return;
    }
    window.open(api.openPdfContentUrl(record.id), "_blank", "noopener,noreferrer");
  }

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
            {!record.is_deleted && (
              <Button component={RouterLink} to={`/records/${record.id}/edit`} startIcon={<EditIcon />}>
                Edit
              </Button>
            )}
            <Button component={RouterLink} to={`/records/${record.id}/audit`} startIcon={<HistoryIcon />}>
              Audit
            </Button>
            {!record.is_deleted && (
              <Button
                color="error"
                startIcon={<DeleteOutlineIcon />}
                onClick={() => {
                  setDeleteError(null);
                  setDeleteDialogOpen(true);
                }}
              >
                Delete
              </Button>
            )}
          </Stack>
          {record.is_deleted ? (
            <Stack spacing={1}>
              <Alert severity="warning">Restore this record before editing it or changing its PDF.</Alert>
              {record.pdf_status.managed_filename ? (
                <Button variant="outlined" startIcon={<PictureAsPdfIcon />} disabled={!record.pdf_status.exists} onClick={openPdf}>
                  Open PDF
                </Button>
              ) : (
                <Typography variant="body2">No PDF attached</Typography>
              )}
            </Stack>
          ) : (
            <PdfControls
              recordIdentifier={record.record_identifier}
              status={record.pdf_status}
              onStore={(file) => updatePdf.mutateAsync(file).then(() => undefined)}
              onRemove={() => clearPdf.mutateAsync().then(() => undefined)}
              onOpen={openPdf}
            />
          )}
          {pdfWarning && <Alert severity="warning">{pdfWarning}</Alert>}
          {groupedFields.map((group) => (
            <Stack key={group.key} spacing={1}>
              <Typography variant="h6">{group.name}</Typography>
              <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(2, minmax(0, 1fr))" }, gap: 2 }}>
                {group.fields.map((field) => (
                  <Box key={field.id} sx={{ p: 1.5, bgcolor: "background.paper", border: "1px solid", borderColor: "divider" }}>
                    <Typography variant="subtitle2">
                      {field.display_name} {field.is_active ? "" : "(archived)"}
                    </Typography>
                    <Typography>{formatValue(field, record.values[field.field_key]) || "Blank"}</Typography>
                  </Box>
                ))}
              </Box>
            </Stack>
          ))}
          <RecordDeleteConfirmDialog
            open={deleteDialogOpen}
            recordIdentifier={record.record_identifier}
            isDeleting={deleteMutation.isPending}
            error={deleteError}
            onCancel={() => {
              if (deleteMutation.isPending) return;
              setDeleteDialogOpen(false);
              setDeleteError(null);
            }}
            onConfirm={() => {
              if (deleteMutation.isPending) return;
              deleteMutation.mutate();
            }}
          />
        </>
      )}
    </Stack>
  );
}

function groupFieldsForDetails(fields: FieldDefinition[], values: Record<string, unknown>) {
  const groups = new Map<string, { key: string; name: string; order: number; fields: FieldDefinition[] }>();
  for (const field of fields) {
    const hasValue = values[field.field_key] !== undefined && values[field.field_key] !== "";
    if (!field.is_active && !hasValue) continue;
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

function errorMessage(error: unknown, fallback: string) {
  const detail = (error as { detail?: unknown })?.detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  if (typeof detail === "string") return detail;
  return fallback;
}
