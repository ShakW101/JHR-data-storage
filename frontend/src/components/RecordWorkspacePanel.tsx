import { useEffect, useMemo, useRef, useState } from "react";
import { Link as RouterLink } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  LinearProgress,
  Stack,
  Typography,
} from "@mui/material";
import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import EditIcon from "@mui/icons-material/Edit";
import HistoryIcon from "@mui/icons-material/History";
import PictureAsPdfIcon from "@mui/icons-material/PictureAsPdf";
import SaveIcon from "@mui/icons-material/Save";

import { api } from "../api/client";
import { useFields } from "../api/queries";
import { DynamicRecordForm } from "../dynamic-fields/DynamicRecordForm";
import { formatValue } from "../dynamic-fields/valueFormatting";
import type { FieldDefinition } from "../types/metadata";
import type { FieldValueInput, RecordDetail } from "../types/records";
import { PdfControls } from "./PdfControls";
import { RecordDeleteConfirmDialog } from "./RecordDeleteConfirmDialog";

export type RecordPanelMode = "view" | "edit";

interface Props {
  recordId: string;
  mode: RecordPanelMode;
  onModeChange: (mode: RecordPanelMode) => void;
  onBack: () => void;
  onDirtyChange: (isDirty: boolean) => void;
  onSaved: (message: string) => void;
  onDeleted: (message: string) => void;
}

const formId = "record-workspace-edit-form";

export function RecordWorkspacePanel({
  recordId,
  mode,
  onModeChange,
  onBack,
  onDirtyChange,
  onSaved,
  onDeleted,
}: Props) {
  const queryClient = useQueryClient();
  const panelRef = useRef<HTMLDivElement | null>(null);
  const [deleteDialogOpen, setDeleteDialogOpen] = useState(false);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [cancelDialogOpen, setCancelDialogOpen] = useState(false);
  const [isDirty, setIsDirty] = useState(false);
  const fieldsQuery = useFields(true);
  const recordQuery = useQuery({ queryKey: ["record", recordId], queryFn: () => api.record(recordId), enabled: Boolean(recordId) });
  const record = recordQuery.data;

  useEffect(() => {
    panelRef.current?.focus();
    setIsDirty(false);
    onDirtyChange(false);
  }, [recordId, onDirtyChange]);

  useEffect(() => {
    if (mode !== "edit") {
      setIsDirty(false);
      onDirtyChange(false);
    }
  }, [mode, onDirtyChange]);

  const updatePdf = useMutation({
    mutationFn: (file: File) => api.storePdf(recordId, file),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["record", recordId] });
      queryClient.invalidateQueries({ queryKey: ["records"] });
    },
  });
  const clearPdf = useMutation({
    mutationFn: () => api.clearPdf(recordId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["record", recordId] });
      queryClient.invalidateQueries({ queryKey: ["records"] });
    },
  });
  const saveMutation = useMutation({
    mutationFn: (values: FieldValueInput[]) => api.updateRecord(recordId, values, record?.version ?? 0),
    onSuccess: async (savedRecord) => {
      queryClient.setQueryData(["record", recordId], savedRecord);
      await queryClient.invalidateQueries({ queryKey: ["records"] });
      await queryClient.invalidateQueries({ queryKey: ["record", recordId] });
      setIsDirty(false);
      onDirtyChange(false);
      onModeChange("view");
      onSaved("Record saved successfully.");
    },
  });
  const deleteMutation = useMutation({
    mutationFn: () => api.softDeleteRecord(recordId),
    onSuccess: (deletedRecord) => {
      setDeleteDialogOpen(false);
      setDeleteError(null);
      queryClient.invalidateQueries({ queryKey: ["records"] });
      queryClient.invalidateQueries({ queryKey: ["record", recordId] });
      onDeleted(`Record ${deletedRecord.record_identifier} removed from active records.`);
    },
    onError: (error) => {
      setDeleteError(errorMessage(error, "The record could not be deleted. Please try again."));
    },
  });

  useEffect(() => {
    if (!isDirty || mode !== "edit") return undefined;
    const handleBeforeUnload = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", handleBeforeUnload);
    return () => window.removeEventListener("beforeunload", handleBeforeUnload);
  }, [isDirty, mode]);

  const groupedFields = useMemo(
    () => (record ? groupFieldsForDetails(fieldsQuery.data ?? [], record.values) : []),
    [fieldsQuery.data, record],
  );
  const isTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;

  function openPdf() {
    if (!record) return;
    if (isTauri) {
      api.openPdfSystem(record.id).catch(() => window.open(api.openPdfContentUrl(record.id), "_blank", "noopener,noreferrer"));
      return;
    }
    window.open(api.openPdfContentUrl(record.id), "_blank", "noopener,noreferrer");
  }

  function handleCancelEdit() {
    if (isDirty) {
      setCancelDialogOpen(true);
      return;
    }
    onModeChange("view");
  }

  function discardEdit() {
    setCancelDialogOpen(false);
    setIsDirty(false);
    onDirtyChange(false);
    onModeChange("view");
  }

  return (
    <Box
      ref={panelRef}
      tabIndex={-1}
      component="section"
      aria-label={mode === "edit" ? "Edit selected record" : "Selected record details"}
      sx={{
        minWidth: 0,
        bgcolor: "background.paper",
        border: "1px solid",
        borderColor: "divider",
        p: 2,
        maxHeight: { lg: "calc(100vh - 150px)" },
        overflow: "auto",
      }}
    >
      {(fieldsQuery.isLoading || recordQuery.isLoading) && <LinearProgress />}
      {(fieldsQuery.error || recordQuery.error) && (
        <Stack spacing={2}>
          <Alert severity="error">Record details could not be loaded.</Alert>
          <Stack direction="row" spacing={1}>
            <Button onClick={() => recordQuery.refetch()}>Retry</Button>
            <Button onClick={onBack}>Back to Records</Button>
          </Stack>
        </Stack>
      )}
      {record && (
        <Stack spacing={2}>
          {mode === "view" ? (
            <RecordViewHeader
              record={record}
              onBack={onBack}
              onEdit={() => onModeChange("edit")}
              onDelete={() => {
                setDeleteError(null);
                setDeleteDialogOpen(true);
              }}
            />
          ) : (
            <RecordEditHeader
              record={record}
              isSaving={saveMutation.isPending}
              onCancel={handleCancelEdit}
            />
          )}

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

          {mode === "view" ? (
            <RecordValuesView groups={groupedFields} record={record} />
          ) : (
            <>
              {saveMutation.error && <Alert severity="error">{errorMessage(saveMutation.error, "The record could not be saved.")}</Alert>}
              {fieldsQuery.data && (
                <DynamicRecordForm
                  formId={formId}
                  fields={fieldsQuery.data}
                  initialValues={record.values}
                  showSubmitButton={false}
                  onDirtyChange={(dirty) => {
                    setIsDirty(dirty);
                    onDirtyChange(dirty);
                  }}
                  onSubmit={async (values) => {
                    await saveMutation.mutateAsync(values);
                  }}
                />
              )}
            </>
          )}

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
          <DiscardChangesDialog
            open={cancelDialogOpen}
            onKeepEditing={() => setCancelDialogOpen(false)}
            onDiscard={discardEdit}
          />
        </Stack>
      )}
    </Box>
  );
}

function RecordViewHeader({
  record,
  onBack,
  onEdit,
  onDelete,
}: {
  record: RecordDetail;
  onBack: () => void;
  onEdit: () => void;
  onDelete: () => void;
}) {
  return (
    <Stack direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }}>
      <Button startIcon={<ArrowBackIcon />} onClick={onBack} aria-label="Back to Records">
        Back to Records
      </Button>
      <Typography variant="h5" sx={{ flexGrow: 1 }}>
        {record.record_identifier}
      </Typography>
      {!record.is_deleted && (
        <Button startIcon={<EditIcon />} onClick={onEdit}>
          Edit
        </Button>
      )}
      <Button component={RouterLink} to={`/records/${record.id}/audit`} startIcon={<HistoryIcon />}>
        Audit
      </Button>
      {!record.is_deleted && (
        <Button color="error" startIcon={<DeleteOutlineIcon />} onClick={onDelete}>
          Delete
        </Button>
      )}
    </Stack>
  );
}

function RecordEditHeader({ record, isSaving, onCancel }: { record: RecordDetail; isSaving: boolean; onCancel: () => void }) {
  return (
    <Stack direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }}>
      <Typography variant="h5" sx={{ flexGrow: 1 }}>
        Edit {record.record_identifier}
      </Typography>
      <Button disabled={isSaving} onClick={onCancel}>
        Cancel
      </Button>
      <Button type="submit" form={formId} variant="contained" startIcon={<SaveIcon />} disabled={isSaving}>
        {isSaving ? "Saving..." : "Save"}
      </Button>
    </Stack>
  );
}

function RecordValuesView({
  groups,
  record,
}: {
  groups: Array<{ key: string; name: string; fields: FieldDefinition[] }>;
  record: RecordDetail;
}) {
  return (
    <>
      {groups.map((group) => (
        <Stack key={group.key} spacing={1}>
          <Typography variant="h6">{group.name}</Typography>
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(2, minmax(0, 1fr))" }, gap: 2 }}>
            {group.fields.map((field) => (
              <Box key={field.id} sx={{ p: 1.5, bgcolor: "background.default", border: "1px solid", borderColor: "divider" }}>
                <Typography variant="subtitle2">
                  {field.display_name} {field.is_active ? "" : "(archived)"}
                </Typography>
                <Typography>{formatValue(field, record.values[field.field_key]) || "Blank"}</Typography>
              </Box>
            ))}
          </Box>
        </Stack>
      ))}
    </>
  );
}

function DiscardChangesDialog({
  open,
  onKeepEditing,
  onDiscard,
}: {
  open: boolean;
  onKeepEditing: () => void;
  onDiscard: () => void;
}) {
  return (
    <Dialog open={open} onClose={onKeepEditing} maxWidth="sm" fullWidth>
      <DialogTitle>Discard unsaved changes?</DialogTitle>
      <DialogContent>
        <DialogContentText>Your changes have not been saved. Discard them and return to the record view?</DialogContentText>
      </DialogContent>
      <DialogActions>
        <Button autoFocus onClick={onKeepEditing}>
          Keep Editing
        </Button>
        <Button color="warning" variant="contained" onClick={onDiscard}>
          Discard Changes
        </Button>
      </DialogActions>
    </Dialog>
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
