import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";
import { Link as RouterLink, useLocation, useNavigate, useParams } from "react-router-dom";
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
import DeleteForeverIcon from "@mui/icons-material/DeleteForever";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import EditIcon from "@mui/icons-material/Edit";
import VisibilityIcon from "@mui/icons-material/Visibility";
import DownloadIcon from "@mui/icons-material/Download";
import ContentCopyIcon from "@mui/icons-material/ContentCopy";

import { api } from "../api/client";
import { DeletedRecordsDialog } from "../components/DeletedRecordsDialog";
import { RecordDeleteConfirmDialog } from "../components/RecordDeleteConfirmDialog";
import { RecordWorkspacePanel, type RecordPanelMode } from "../components/RecordWorkspacePanel";
import { useFields } from "../api/queries";
import { formatValue } from "../dynamic-fields/valueFormatting";
import type { FieldDefinition } from "../types/metadata";
import type { GeneratedExtractionPrompt, RecordListItem } from "../types/records";

export function RecordsPage() {
  const queryClient = useQueryClient();
  const location = useLocation();
  const navigate = useNavigate();
  const { id: routeRecordId } = useParams();
  const tableScrollRef = useRef<HTMLDivElement | null>(null);
  const lastScrollTopRef = useRef(0);
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [search, setSearch] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [promptError, setPromptError] = useState<string | null>(null);
  const [promptPreview, setPromptPreview] = useState<GeneratedExtractionPrompt | null>(null);
  const [promptDialogOpen, setPromptDialogOpen] = useState(false);
  const [pendingDeleteRecord, setPendingDeleteRecord] = useState<RecordListItem | null>(null);
  const [deleteError, setDeleteError] = useState<string | null>(null);
  const [deletedDialogOpen, setDeletedDialogOpen] = useState(false);
  const [selectedRecordId, setSelectedRecordId] = useState<string | null>(null);
  const [panelMode, setPanelMode] = useState<RecordPanelMode>("view");
  const [isRecordEditDirty, setIsRecordEditDirty] = useState(false);
  const [pendingOpenRecord, setPendingOpenRecord] = useState<{ id: string; identifier: string } | null>(null);
  const fieldsQuery = useFields(true);
  const isSplitMode = Boolean(selectedRecordId);

  useEffect(() => {
    const state = location.state as { message?: unknown } | null;
    if (!state?.message) return;
    setMessage(String(state.message));
    navigate(`${location.pathname}${location.search}`, { replace: true, state: null });
  }, [location.pathname, location.search, location.state, navigate]);

  useEffect(() => {
    if (!routeRecordId) return;
    setSelectedRecordId(routeRecordId);
    setPanelMode(location.pathname.endsWith("/edit") ? "edit" : "view");
  }, [location.pathname, routeRecordId]);

  useEffect(() => {
    if (!isSplitMode) {
      window.requestAnimationFrame(() => {
        if (tableScrollRef.current) tableScrollRef.current.scrollTop = lastScrollTopRef.current;
      });
    }
  }, [isSplitMode]);

  const recordsQuery = useQuery({
    queryKey: ["records", page, pageSize, search],
    queryFn: () => api.records({ page: page + 1, pageSize, search }),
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
  const summaryFields = useMemo(() => {
    const fields = fieldsQuery.data ?? [];
    return {
      year: fields.find((field) => field.field_key === "year"),
      age: fields.find((field) => field.field_key === "age"),
      sex: fields.find((field) => field.field_key === "sex"),
    };
  }, [fieldsQuery.data]);

  function openRecord(record: RecordListItem, mode: RecordPanelMode) {
    lastScrollTopRef.current = tableScrollRef.current?.scrollTop ?? lastScrollTopRef.current;
    if (record.id === selectedRecordId && panelMode === mode) return;
    if (panelMode === "edit" && isRecordEditDirty && mode === "view") {
      setPendingOpenRecord({ id: record.id, identifier: record.record_identifier });
      return;
    }
    setSelectedRecordId(record.id);
    setPanelMode(mode);
    setIsRecordEditDirty(false);
    if (routeRecordId) navigate("/records", { replace: true });
  }

  function closePanel() {
    setSelectedRecordId(null);
    setIsRecordEditDirty(false);
    setPendingOpenRecord(null);
    if (routeRecordId) navigate("/records", { replace: true });
  }

  function discardAndOpenPendingRecord() {
    if (!pendingOpenRecord) return;
    setSelectedRecordId(pendingOpenRecord.id);
    setPanelMode("view");
    setIsRecordEditDirty(false);
    setPendingOpenRecord(null);
    if (routeRecordId) navigate("/records", { replace: true });
  }

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }}>
        <Typography variant="h5" sx={{ flexGrow: 1 }}>
          Research Records
        </Typography>
        {!isSplitMode && (
          <>
            <Button component={RouterLink} to="/records/new" variant="contained" startIcon={<AddIcon />}>
              Create Record
            </Button>
            <Button startIcon={<DeleteForeverIcon />} onClick={() => setDeletedDialogOpen(true)}>
              Deleted Records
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
          </>
        )}
      </Stack>
      {!isSplitMode && (
        <Stack direction={{ xs: "column", md: "row" }} spacing={2}>
          <TextField label="Search" value={search} onChange={(event) => setSearch(event.target.value)} sx={{ maxWidth: 420 }} fullWidth />
        </Stack>
      )}
      {(recordsQuery.isLoading || fieldsQuery.isLoading) && <LinearProgress />}
      {recordsQuery.error && <Alert severity="error">Records could not be loaded.</Alert>}
      {message && <Alert severity="success">{message}</Alert>}
      {promptError && <Alert severity="error">{promptError}</Alert>}
      <Box
        sx={{
          display: "grid",
          gridTemplateColumns: isSplitMode ? { xs: "1fr", lg: "minmax(260px, 1fr) minmax(0, 3fr)" } : "1fr",
          gap: 2,
          alignItems: "start",
        }}
      >
        <Box
          component="section"
          aria-label={isSplitMode ? "Condensed records list" : "Records list"}
          sx={{
            bgcolor: "background.paper",
            border: "1px solid",
            borderColor: "divider",
            minWidth: 0,
            display: "flex",
            flexDirection: "column",
            maxHeight: isSplitMode ? { lg: "calc(100vh - 210px)" } : undefined,
          }}
        >
          <Box
            ref={tableScrollRef}
            onScroll={(event) => {
              lastScrollTopRef.current = event.currentTarget.scrollTop;
            }}
            sx={{
              overflowX: "auto",
              overflowY: isSplitMode ? "auto" : undefined,
              minHeight: 0,
            }}
          >
            {isSplitMode ? (
              <CondensedRecordsTable
                records={recordsQuery.data?.items ?? []}
                selectedRecordId={selectedRecordId}
                summaryFields={summaryFields}
                onOpen={(record) => openRecord(record, "view")}
              />
            ) : (
              <FullRecordsTable
                records={recordsQuery.data?.items ?? []}
                tableFields={tableFields}
                onView={(record) => openRecord(record, "view")}
                onEdit={(record) => openRecord(record, "edit")}
                onDelete={(record) => {
                  setDeleteError(null);
                  setPendingDeleteRecord(record);
                }}
              />
            )}
          </Box>
          <RecordsPagination
            compact={isSplitMode}
            count={recordsQuery.data?.total ?? 0}
            page={page}
            pageSize={pageSize}
            onPageChange={setPage}
            onRowsPerPageChange={(nextPageSize) => {
              setPageSize(nextPageSize);
              setPage(0);
            }}
          />
        </Box>
        {selectedRecordId && (
          <RecordWorkspacePanel
            recordId={selectedRecordId}
            mode={panelMode}
            onModeChange={setPanelMode}
            onBack={closePanel}
            onDirtyChange={setIsRecordEditDirty}
            onSaved={(text) => {
              setMessage(text);
              queryClient.invalidateQueries({ queryKey: ["records"] });
            }}
            onDeleted={(text) => {
              setMessage(text);
              closePanel();
              queryClient.invalidateQueries({ queryKey: ["records"] });
            }}
          />
        )}
      </Box>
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
      <DeletedRecordsDialog
        open={deletedDialogOpen}
        onClose={() => setDeletedDialogOpen(false)}
        onChanged={(text) => {
          setMessage(text);
          queryClient.invalidateQueries({ queryKey: ["records"] });
        }}
      />
      <DiscardOpenRecordDialog
        open={Boolean(pendingOpenRecord)}
        recordIdentifier={pendingOpenRecord?.identifier}
        onKeepEditing={() => setPendingOpenRecord(null)}
        onDiscard={discardAndOpenPendingRecord}
      />
    </Stack>
  );
}

function FullRecordsTable({
  records,
  tableFields,
  onView,
  onEdit,
  onDelete,
}: {
  records: RecordListItem[];
  tableFields: FieldDefinition[];
  onView: (record: RecordListItem) => void;
  onEdit: (record: RecordListItem) => void;
  onDelete: (record: RecordListItem) => void;
}) {
  return (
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
        {records.map((record) => (
          <TableRow key={record.id}>
            <TableCell>{record.record_identifier}</TableCell>
            <TableCell>{record.pdf_status.status === "available" ? "Available" : record.pdf_status.status === "missing" ? "Missing" : ""}</TableCell>
            {tableFields.map((field) => (
              <TableCell key={field.id}>{formatValue(field, record.values[field.field_key])}</TableCell>
            ))}
            <TableCell align="right">
              <Tooltip title="View">
                <IconButton aria-label={`View record ${record.record_identifier}`} onClick={() => onView(record)}>
                  <VisibilityIcon />
                </IconButton>
              </Tooltip>
              <Tooltip title="Edit">
                <IconButton aria-label={`Edit record ${record.record_identifier}`} onClick={() => onEdit(record)}>
                  <EditIcon />
                </IconButton>
              </Tooltip>
              <Tooltip title="Delete">
                <IconButton aria-label={`Delete record ${record.record_identifier}`} onClick={() => onDelete(record)}>
                  <DeleteOutlineIcon />
                </IconButton>
              </Tooltip>
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}

function CondensedRecordsTable({
  records,
  selectedRecordId,
  summaryFields,
  onOpen,
}: {
  records: RecordListItem[];
  selectedRecordId: string | null;
  summaryFields: { year?: FieldDefinition; age?: FieldDefinition; sex?: FieldDefinition };
  onOpen: (record: RecordListItem) => void;
}) {
  function activateRow(record: RecordListItem, event: MouseEvent | KeyboardEvent) {
    if (isInteractiveElement(event.target)) return;
    onOpen(record);
  }

  return (
    <Table size="small" aria-label="Condensed records table">
      <TableHead>
        <TableRow>
          <TableCell>Identifier</TableCell>
          <TableCell>Year</TableCell>
          <TableCell>Age</TableCell>
          <TableCell>Sex</TableCell>
        </TableRow>
      </TableHead>
      <TableBody>
        {records.map((record) => {
          const selected = record.id === selectedRecordId;
          return (
            <TableRow
              key={record.id}
              role="button"
              tabIndex={0}
              aria-label={`Open record ${record.record_identifier}`}
              selected={selected}
              aria-selected={selected}
              onClick={(event) => activateRow(record, event)}
              onKeyDown={(event) => {
                if (event.key !== "Enter" && event.key !== " ") return;
                event.preventDefault();
                activateRow(record, event);
              }}
              sx={{
                cursor: "pointer",
                borderLeft: selected ? "4px solid" : "4px solid transparent",
                borderLeftColor: selected ? "primary.main" : "transparent",
                "& td:first-of-type": { fontWeight: selected ? 700 : 400 },
                "&:hover": {
                  bgcolor: selected ? "action.selected" : "action.hover",
                },
                "&:focus-visible": {
                  outline: "2px solid",
                  outlineColor: "primary.main",
                  outlineOffset: "-2px",
                },
              }}
            >
              <TableCell>
                {record.record_identifier}
                {selected && (
                  <Box component="span" sx={{ ml: 0.5 }}>
                    (selected)
                  </Box>
                )}
              </TableCell>
              <TableCell>{formatSummary(summaryFields.year, record.values.year)}</TableCell>
              <TableCell>{formatSummary(summaryFields.age, record.values.age)}</TableCell>
              <TableCell>{formatSummary(summaryFields.sex, record.values.sex)}</TableCell>
            </TableRow>
          );
        })}
      </TableBody>
    </Table>
  );
}

function RecordsPagination({
  compact,
  count,
  page,
  pageSize,
  onPageChange,
  onRowsPerPageChange,
}: {
  compact: boolean;
  count: number;
  page: number;
  pageSize: number;
  onPageChange: (page: number) => void;
  onRowsPerPageChange: (pageSize: number) => void;
}) {
  return (
    <TablePagination
      component="div"
      count={count}
      page={page}
      rowsPerPage={pageSize}
      labelRowsPerPage={compact ? "Rows:" : "Rows per page:"}
      onPageChange={(_, next) => onPageChange(next)}
      onRowsPerPageChange={(event) => onRowsPerPageChange(Number(event.target.value))}
      sx={{
        borderTop: "1px solid",
        borderColor: "divider",
        overflow: "hidden",
        ...(compact
          ? {
              ".MuiToolbar-root": {
                px: 1,
                py: 0.5,
                minHeight: 48,
                gap: 0.5,
                flexWrap: "wrap",
                justifyContent: "flex-start",
              },
              ".MuiTablePagination-spacer": {
                display: "none",
              },
              ".MuiTablePagination-selectLabel, .MuiTablePagination-displayedRows": {
                m: 0,
                fontSize: 12,
              },
              ".MuiTablePagination-select": {
                fontSize: 12,
              },
              ".MuiTablePagination-actions": {
                ml: 0,
              },
            }
          : {}),
      }}
    />
  );
}

function DiscardOpenRecordDialog({
  open,
  recordIdentifier,
  onKeepEditing,
  onDiscard,
}: {
  open: boolean;
  recordIdentifier?: string;
  onKeepEditing: () => void;
  onDiscard: () => void;
}) {
  return (
    <Dialog open={open} onClose={onKeepEditing} maxWidth="sm" fullWidth>
      <DialogTitle>You have unsaved changes.</DialogTitle>
      <DialogContent>
        <DialogContentText>
          Discard them and open {recordIdentifier ? `record ${recordIdentifier}` : "the selected record"}?
        </DialogContentText>
      </DialogContent>
      <DialogActions>
        <Button autoFocus onClick={onKeepEditing}>
          Keep Editing
        </Button>
        <Button color="warning" variant="contained" onClick={onDiscard}>
          Discard and Open
        </Button>
      </DialogActions>
    </Dialog>
  );
}

function formatSummary(field: FieldDefinition | undefined, value: unknown) {
  if (!field) return value == null ? "" : String(value);
  return formatValue(field, value);
}

function isInteractiveElement(target: EventTarget | null) {
  if (!(target instanceof Element)) return false;
  const element = target.closest("button, a, input, select, textarea, [role='button'], [role='link'], [role='checkbox'], [role='menuitem']");
  return Boolean(element && element.tagName.toLowerCase() !== "tr");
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
