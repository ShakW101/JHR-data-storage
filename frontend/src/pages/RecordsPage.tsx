import { useEffect, useMemo, useState } from "react";
import { Link as RouterLink, useLocation, useNavigate } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Checkbox,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  FormControlLabel,
  IconButton,
  LinearProgress,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TablePagination,
  TableRow,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import EditIcon from "@mui/icons-material/Edit";
import RestoreIcon from "@mui/icons-material/Restore";
import VisibilityIcon from "@mui/icons-material/Visibility";
import DownloadIcon from "@mui/icons-material/Download";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";

import { api } from "../api/client";
import { RecordDeleteConfirmDialog } from "../components/RecordDeleteConfirmDialog";
import { useFields } from "../api/queries";
import { formatValue } from "../dynamic-fields/valueFormatting";
import type { GeneratedExtractionPrompt, RecordListItem } from "../types/records";

export function RecordsPage() {
  const queryClient = useQueryClient();
  const location = useLocation();
  const navigate = useNavigate();
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [search, setSearch] = useState("");
  const [includeDeleted, setIncludeDeleted] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [promptError, setPromptError] = useState<string | null>(null);
  const [promptPreview, setPromptPreview] = useState<GeneratedExtractionPrompt | null>(null);
  const [promptDialogOpen, setPromptDialogOpen] = useState(false);
  const [pendingDeleteRecord, setPendingDeleteRecord] = useState<RecordListItem | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const fieldsQuery = useFields(true);

  useEffect(() => {
    const state = location.state as { message?: unknown } | null;
    if (!state?.message) return;
    setMessage(String(state.message));
    navigate(`${location.pathname}${location.search}`, { replace: true, state: null });
  }, [location.pathname, location.search, location.state, navigate]);

  const recordsQuery = useQuery({
    queryKey: ["records", page, pageSize, search, includeDeleted],
    queryFn: () => api.records({ page: page + 1, pageSize, search, includeDeleted }),
  });
  const restoreMutation = useMutation({
    mutationFn: api.restoreRecord,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["records"] }),
  });
  const deleteMutation = useMutation({
    mutationFn: (record: RecordListItem) => api.softDeleteRecord(record.id),
    onSuccess: (_record, deletedRecord) => {
      setMessage(`Record ${deletedRecord.record_identifier} removed from active records.`);
      setDeleteError(null);
      setPendingDeleteRecord(null);
      queryClient.invalidateQueries({ queryKey: ["records"] });
    },
    onError: (error) => {
      setDeleteError(errorMessage(error, "The record could not be deleted. Please try again."));
    },
  });
  const promptMutation = useMutation({
    mutationFn: api.extractionPrompt,
    onSuccess: async (result) => {
      setPromptPreview(result);
      setPromptError(null);
      try {
        await navigator.clipboard.writeText(result.prompt);
        setMessage(result.was_regenerated ? "AI extraction prompt regenerated and copied." : "AI extraction prompt copied to the clipboard.");
      } catch {
        setPromptDialogOpen(true);
        setMessage(null);
        setPromptError("Clipboard access was blocked. Use the prompt preview to copy it manually.");
      }
    },
    onError: (error) => {
      setMessage(null);
      setPromptError(errorMessage(error, "AI extraction prompt could not be prepared."));
    },
  });
  const previewMutation = useMutation({
    mutationFn: api.extractionPrompt,
    onSuccess: (result) => {
      setPromptPreview(result);
      setPromptDialogOpen(true);
      setPromptError(null);
    },
    onError: (error) => {
      setMessage(null);
      setPromptError(errorMessage(error, "AI extraction prompt could not be prepared."));
    },
  });

  const tableFields = useMemo(
    () => (fieldsQuery.data ?? []).filter((field) => field.is_active && field.show_in_table),
    [fieldsQuery.data],
  );

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }}>
        <Typography variant="h5" sx={{ flexGrow: 1 }}>
          Research Records
        </Typography>
        <Button component={RouterLink} to="/records/new" variant="contained" startIcon={<AddIcon />}>
          Create Record
        </Button>
        <Button href={api.exportCsvUrl()} startIcon={<DownloadIcon />}>
          Export CSV
        </Button>
        <Tooltip title="Generate the current AI extraction prompt and copy it to the clipboard.">
          <span>
            <Button
              startIcon={<ContentCopyIcon />}
              disabled={promptMutation.isPending || previewMutation.isPending}
              onClick={() => promptMutation.mutate()}
            >
              {promptMutation.isPending ? "Preparing prompt..." : "Copy AI Prompt"}
            </Button>
          </span>
        </Tooltip>
        <Button disabled={promptMutation.isPending || previewMutation.isPending} onClick={() => previewMutation.mutate()}>
          Preview AI Prompt
        </Button>
      </Stack>
      <Stack direction={{ xs: "column", md: "row" }} spacing={2}>
        <TextField label="Search" value={search} onChange={(event) => setSearch(event.target.value)} sx={{ maxWidth: 420 }} fullWidth />
        <FormControlLabel
          control={<Checkbox checked={includeDeleted} onChange={(event) => setIncludeDeleted(event.target.checked)} />}
          label="Show deleted"
        />
      </Stack>
      {(recordsQuery.isLoading || fieldsQuery.isLoading) && <LinearProgress />}
      {recordsQuery.error && <Alert severity="error">Records could not be loaded.</Alert>}
      {message && <Alert severity="success">{message}</Alert>}
      {promptError && <Alert severity="error">{promptError}</Alert>}
      <Box sx={{ overflowX: "auto", bgcolor: "background.paper", border: "1px solid", borderColor: "divider" }}>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Identifier</TableCell>
              <TableCell>PDF</TableCell>
              {tableFields.map((field) => (
                <TableCell key={field.id}>{field.display_name}</TableCell>
              ))}
              <TableCell align="right">Actions</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {recordsQuery.data?.items.map((record) => (
              <TableRow key={record.id} sx={{ opacity: record.is_deleted ? 0.58 : 1 }}>
                <TableCell>{record.record_identifier}</TableCell>
                <TableCell>{record.pdf_status.status === "available" ? "Available" : record.pdf_status.status === "missing" ? "Missing" : ""}</TableCell>
                {tableFields.map((field) => (
                  <TableCell key={field.id}>{formatValue(field, record.values[field.field_key])}</TableCell>
                ))}
                <TableCell align="right">
                  <Tooltip title="View">
                    <IconButton aria-label={`View record ${record.record_identifier}`} component={RouterLink} to={`/records/${record.id}`}>
                      <VisibilityIcon />
                    </IconButton>
                  </Tooltip>
                  <Tooltip title="Edit">
                    <IconButton aria-label={`Edit record ${record.record_identifier}`} component={RouterLink} to={`/records/${record.id}/edit`}>
                      <EditIcon />
                    </IconButton>
                  </Tooltip>
                  {record.is_deleted ? (
                    <Tooltip title="Restore">
                      <IconButton aria-label={`Restore record ${record.record_identifier}`} onClick={() => restoreMutation.mutate(record.id)}>
                        <RestoreIcon />
                      </IconButton>
                    </Tooltip>
                  ) : (
                    <Tooltip title="Delete">
                      <IconButton
                        aria-label={`Delete record ${record.record_identifier}`}
                        onClick={() => {
                          setDeleteError(null);
                          setPendingDeleteRecord(record);
                        }}
                      >
                        <DeleteOutlineIcon />
                      </IconButton>
                    </Tooltip>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Box>
      <TablePagination
        component="div"
        count={recordsQuery.data?.total ?? 0}
        page={page}
        rowsPerPage={pageSize}
        onPageChange={(_, next) => setPage(next)}
        onRowsPerPageChange={(event) => {
          setPageSize(Number(event.target.value));
          setPage(0);
        }}
      />
      <PromptPreviewDialog
        open={promptDialogOpen}
        prompt={promptPreview}
        onClose={() => setPromptDialogOpen(false)}
        onCopy={async () => {
          if (!promptPreview) return;
          await navigator.clipboard.writeText(promptPreview.prompt);
          setMessage("AI extraction prompt copied to the clipboard.");
          setPromptError(null);
        }}
      />
      <RecordDeleteConfirmDialog
        open={Boolean(pendingDeleteRecord)}
        recordIdentifier={pendingDeleteRecord?.record_identifier}
        isDeleting={deleteMutation.isPending}
        error={deleteError}
        onCancel={() => {
          if (deleteMutation.isPending) return;
          setPendingDeleteRecord(null);
          setDeleteError(null);
        }}
        onConfirm={() => {
          if (!pendingDeleteRecord || deleteMutation.isPending) return;
          deleteMutation.mutate(pendingDeleteRecord);
        }}
      />
    </Stack>
  );
}

function PromptPreviewDialog({
  open,
  prompt,
  onClose,
  onCopy,
}: {
  open: boolean;
  prompt: GeneratedExtractionPrompt | null;
  onClose: () => void;
  onCopy: () => Promise<void>;
}) {
  const textAreaId = "ai-prompt-preview";
  return (
    <Dialog open={open} onClose={onClose} maxWidth="lg" fullWidth>
      <DialogTitle>AI Extraction Prompt Preview</DialogTitle>
      <DialogContent>
        {prompt && (
          <Stack spacing={2} sx={{ pt: 1 }}>
            <Typography variant="body2">Generated: {new Date(prompt.generated_at).toLocaleString()}</Typography>
            <Typography variant="body2">Metadata revision: {prompt.metadata_revision}</Typography>
            <Typography variant="body2">Source: {prompt.is_cached ? "Cached" : "Regenerated"}</Typography>
            <Typography variant="body2">Checksum: {prompt.prompt_sha256}</Typography>
            <Typography variant="body2">
              Characters: {prompt.metrics.character_count}; groups: {prompt.metrics.group_count}; fields: {prompt.metrics.field_count}; category options: {prompt.metrics.category_option_count}
            </Typography>
            <TextField
              label="Generated AI prompt"
              id={textAreaId}
              value={prompt.prompt}
              multiline
              minRows={18}
              fullWidth
              InputProps={{ readOnly: true, sx: { fontFamily: "monospace", fontSize: 13 } }}
            />
          </Stack>
        )}
      </DialogContent>
      <DialogActions>
        <Button
          onClick={() => {
            const element = document.getElementById(textAreaId) as HTMLTextAreaElement | null;
            element?.select();
          }}
        >
          Select All
        </Button>
        <Button onClick={onCopy}>Copy</Button>
        <Button onClick={onClose}>Close</Button>
      </DialogActions>
    </Dialog>
  );
}

function errorMessage(error: unknown, fallback: string) {
  const detail = (error as { detail?: unknown })?.detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  if (typeof detail === "string") return detail;
  return fallback;
}
