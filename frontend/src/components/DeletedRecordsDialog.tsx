import { useMemo, useState } from "react";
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
import ArrowBackIcon from "@mui/icons-material/ArrowBack";
import DeleteForeverIcon from "@mui/icons-material/DeleteForever";
import PictureAsPdfIcon from "@mui/icons-material/PictureAsPdf";
import RestoreIcon from "@mui/icons-material/Restore";
import VisibilityIcon from "@mui/icons-material/Visibility";

import { api } from "../api/client";
import { useFields } from "../api/queries";
import { formatValue } from "../dynamic-fields/valueFormatting";
import type { FieldDefinition } from "../types/metadata";
import type { DeletedRecordListItem, RecordDetail } from "../types/records";

type DialogView = { mode: "list" } | { mode: "details"; recordId: string };
type ConfirmState =
  | { type: "single"; record: DeletedRecordListItem | RecordDetail }
  | { type: "all"; total: number }
  | null;

export function DeletedRecordsDialog({
  open,
  onClose,
  onChanged,
}: {
  open: boolean;
  onClose: () => void;
  onChanged: (message: string) => void;
}) {
  const queryClient = useQueryClient();
  const fieldsQuery = useFields(true);
  const [view, setView] = useState<DialogView>({ mode: "list" });
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(10);
  const [search, setSearch] = useState("");
  const [sort, setSort] = useState("deleted_at");
  const [direction, setDirection] = useState<"asc" | "desc">("desc");
  const [confirm, setConfirm] = useState<ConfirmState>(null);
  const [error, setError] = useState<string | null>(null);

  const deletedQuery = useQuery({
    queryKey: ["records", "deleted", page, pageSize, search, sort, direction],
    queryFn: () => api.deletedRecords({ page: page + 1, pageSize, search, sort, direction }),
    enabled: open,
  });
  const detailsQuery = useQuery({
    queryKey: ["records", "deleted", view.mode === "details" ? view.recordId : ""],
    queryFn: () => api.deletedRecord(view.mode === "details" ? view.recordId : ""),
    enabled: open && view.mode === "details",
  });
  const restoreMutation = useMutation({
    mutationFn: (record: DeletedRecordListItem | RecordDetail) => api.restoreRecord(record.id),
    onSuccess: (restored) => {
      setError(null);
      setView({ mode: "list" });
      queryClient.invalidateQueries({ queryKey: ["records"] });
      queryClient.invalidateQueries({ queryKey: ["records", "deleted"] });
      onChanged(`Record ${restored.record_identifier} restored.`);
    },
    onError: (err) => setError(errorMessage(err, "The record could not be restored.")),
  });
  const permanentDeleteMutation = useMutation({
    mutationFn: (record: DeletedRecordListItem | RecordDetail) => api.permanentlyDeleteRecord(record.id),
    onSuccess: (result) => {
      setConfirm(null);
      setError(null);
      setView({ mode: "list" });
      queryClient.invalidateQueries({ queryKey: ["records"] });
      queryClient.invalidateQueries({ queryKey: ["records", "deleted"] });
      onChanged(`Record ${result.record_identifier} permanently deleted.`);
    },
    onError: (err) => setError(errorMessage(err, "The record could not be permanently deleted.")),
  });
  const deleteAllMutation = useMutation({
    mutationFn: () => api.permanentlyDeleteAllDeletedRecords(),
    onSuccess: (result) => {
      setConfirm(null);
      setError(null);
      setView({ mode: "list" });
      setPage(0);
      queryClient.invalidateQueries({ queryKey: ["records"] });
      queryClient.invalidateQueries({ queryKey: ["records", "deleted"] });
      onChanged(`${result.deleted_count} deleted record${result.deleted_count === 1 ? "" : "s"} permanently deleted.`);
    },
    onError: (err) => setError(errorMessage(err, "Deleted records could not be permanently deleted.")),
  });

  const total = deletedQuery.data?.total ?? 0;
  const busy = restoreMutation.isPending || permanentDeleteMutation.isPending || deleteAllMutation.isPending;

  function close() {
    if (busy) return;
    setView({ mode: "list" });
    setConfirm(null);
    setError(null);
    onClose();
  }

  return (
    <>
      <Dialog open={open} onClose={close} aria-labelledby="deleted-records-title" maxWidth="xl" fullWidth>
        <DialogTitle id="deleted-records-title">
          {view.mode === "list" ? "Deleted Records" : `Deleted Record: ${detailsQuery.data?.record_identifier ?? ""}`}
        </DialogTitle>
        <DialogContent dividers sx={{ minHeight: 520 }}>
          <Stack spacing={2}>
            {error && <Alert severity="error">{error}</Alert>}
            {view.mode === "list" ? (
              <DeletedRecordsList
                rows={deletedQuery.data?.items ?? []}
                total={total}
                page={page}
                pageSize={pageSize}
                search={search}
                sort={sort}
                direction={direction}
                loading={deletedQuery.isLoading}
                error={Boolean(deletedQuery.error)}
                busy={busy}
                onSearch={(value) => {
                  setSearch(value);
                  setPage(0);
                }}
                onSort={(field) => {
                  if (sort === field) setDirection(direction === "asc" ? "desc" : "asc");
                  else {
                    setSort(field);
                    setDirection("asc");
                  }
                }}
                onPageChange={setPage}
                onPageSizeChange={(value) => {
                  setPageSize(value);
                  setPage(0);
                }}
                onView={(record) => setView({ mode: "details", recordId: record.id })}
                onRestore={(record) => restoreMutation.mutate(record)}
                onDelete={(record) => setConfirm({ type: "single", record })}
                onDeleteAll={() => setConfirm({ type: "all", total })}
              />
            ) : (
              <DeletedRecordDetails
                record={detailsQuery.data}
                fields={fieldsQuery.data ?? []}
                loading={detailsQuery.isLoading || fieldsQuery.isLoading}
                error={Boolean(detailsQuery.error || fieldsQuery.error)}
                busy={busy}
                onBack={() => setView({ mode: "list" })}
                onRestore={(record) => restoreMutation.mutate(record)}
                onDelete={(record) => setConfirm({ type: "single", record })}
              />
            )}
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={close} disabled={busy}>
            Close
          </Button>
        </DialogActions>
      </Dialog>
      <PermanentDeleteConfirmDialog
        state={confirm}
        loading={permanentDeleteMutation.isPending || deleteAllMutation.isPending}
        onClose={() => {
          if (!busy) setConfirm(null);
        }}
        onConfirm={() => {
          if (!confirm || busy) return;
          if (confirm.type === "single") permanentDeleteMutation.mutate(confirm.record);
          else deleteAllMutation.mutate();
        }}
      />
    </>
  );
}

function DeletedRecordsList({
  rows,
  total,
  page,
  pageSize,
  search,
  sort,
  direction,
  loading,
  error,
  busy,
  onSearch,
  onSort,
  onPageChange,
  onPageSizeChange,
  onView,
  onRestore,
  onDelete,
  onDeleteAll,
}: {
  rows: DeletedRecordListItem[];
  total: number;
  page: number;
  pageSize: number;
  search: string;
  sort: string;
  direction: "asc" | "desc";
  loading: boolean;
  error: boolean;
  busy: boolean;
  onSearch: (value: string) => void;
  onSort: (field: string) => void;
  onPageChange: (page: number) => void;
  onPageSizeChange: (pageSize: number) => void;
  onView: (record: DeletedRecordListItem) => void;
  onRestore: (record: DeletedRecordListItem) => void;
  onDelete: (record: DeletedRecordListItem) => void;
  onDeleteAll: () => void;
}) {
  return (
    <Stack spacing={2}>
      <DialogContentText id="deleted-records-description">
        Deleted records are kept for 30 days before automatic permanent deletion.
      </DialogContentText>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }}>
        <TextField label="Search deleted records" value={search} onChange={(event) => onSearch(event.target.value)} sx={{ maxWidth: 420 }} fullWidth />
        <Button color="error" startIcon={<DeleteForeverIcon />} disabled={busy || total === 0} onClick={onDeleteAll}>
          Delete All
        </Button>
      </Stack>
      {loading && <LinearProgress />}
      {error && <Alert severity="error">Deleted records could not be loaded.</Alert>}
      {!loading && !error && total === 0 && (
        <Alert severity="info">
          <Typography variant="subtitle2">No deleted records</Typography>
          <Typography variant="body2">Deleted records will appear here until they are restored or permanently removed.</Typography>
        </Alert>
      )}
      {total > 0 && (
        <Box sx={{ maxHeight: 440, overflow: "auto", border: "1px solid", borderColor: "divider" }}>
          <Table size="small" stickyHeader aria-label="Deleted records">
            <TableHead>
              <TableRow>
                <TableCell>
                  <Button size="small" onClick={() => onSort("record_identifier")}>
                    Record identifier {sort === "record_identifier" ? directionLabel(direction) : ""}
                  </Button>
                </TableCell>
                <TableCell>
                  <Button size="small" onClick={() => onSort("deleted_at")}>
                    Deleted at {sort === "deleted_at" ? directionLabel(direction) : ""}
                  </Button>
                </TableCell>
                <TableCell>Days remaining</TableCell>
                <TableCell>Summary</TableCell>
                <TableCell>PDF</TableCell>
                <TableCell align="right">Actions</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {rows.map((record) => (
                <TableRow key={record.id}>
                  <TableCell>{record.record_identifier}</TableCell>
                  <TableCell>{formatDateTime(record.deleted_at)}</TableCell>
                  <TableCell>{daysRemainingLabel(record)}</TableCell>
                  <TableCell>{summaryText(record.summary_values)}</TableCell>
                  <TableCell>{record.pdf_status.managed_filename ? record.pdf_status.status : "No PDF"}</TableCell>
                  <TableCell align="right">
                    <Tooltip title="View deleted record">
                      <IconButton aria-label={`View deleted record ${record.record_identifier}`} onClick={() => onView(record)}>
                        <VisibilityIcon />
                      </IconButton>
                    </Tooltip>
                    <Tooltip title="Restore">
                      <IconButton aria-label={`Restore record ${record.record_identifier}`} disabled={busy} onClick={() => onRestore(record)}>
                        <RestoreIcon />
                      </IconButton>
                    </Tooltip>
                    <Tooltip title="Delete permanently">
                      <IconButton aria-label={`Permanently delete record ${record.record_identifier}`} disabled={busy} color="error" onClick={() => onDelete(record)}>
                        <DeleteForeverIcon />
                      </IconButton>
                    </Tooltip>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Box>
      )}
      <TablePagination
        component="div"
        count={total}
        page={page}
        rowsPerPage={pageSize}
        onPageChange={(_, next) => onPageChange(next)}
        onRowsPerPageChange={(event) => onPageSizeChange(Number(event.target.value))}
      />
    </Stack>
  );
}

function DeletedRecordDetails({
  record,
  fields,
  loading,
  error,
  busy,
  onBack,
  onRestore,
  onDelete,
}: {
  record?: RecordDetail;
  fields: FieldDefinition[];
  loading: boolean;
  error: boolean;
  busy: boolean;
  onBack: () => void;
  onRestore: (record: RecordDetail) => void;
  onDelete: (record: RecordDetail) => void;
}) {
  const groups = useMemo(() => (record ? groupFieldsForDetails(fields, record.values) : []), [fields, record]);
  const isTauri = typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
  function openPdf() {
    if (!record) return;
    if (isTauri) {
      api.openPdfSystem(record.id).catch(() => window.open(api.openPdfContentUrl(record.id), "_blank", "noopener,noreferrer"));
      return;
    }
    window.open(api.openPdfContentUrl(record.id), "_blank", "noopener,noreferrer");
  }

  if (loading) return <LinearProgress />;
  if (error || !record) return <Alert severity="error">This deleted record is no longer available.</Alert>;

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }}>
        <Button startIcon={<ArrowBackIcon />} onClick={onBack}>
          Back to Deleted Records
        </Button>
        <Typography variant="h6" sx={{ flexGrow: 1 }}>
          Deleted Record: {record.record_identifier}
        </Typography>
        <Button startIcon={<RestoreIcon />} disabled={busy} onClick={() => onRestore(record)}>
          Restore
        </Button>
        <Button color="error" startIcon={<DeleteForeverIcon />} disabled={busy} onClick={() => onDelete(record)}>
          Delete Permanently
        </Button>
      </Stack>
      <Alert severity="warning">Restore this record before editing it.</Alert>
      <Stack direction={{ xs: "column", md: "row" }} spacing={2}>
        <Typography variant="body2">Deleted: {record.deleted_at ? formatDateTime(record.deleted_at) : "Unknown"}</Typography>
        {record.pdf_status.managed_filename ? (
          <Button variant="outlined" startIcon={<PictureAsPdfIcon />} disabled={!record.pdf_status.exists} onClick={openPdf}>
            Open PDF
          </Button>
        ) : (
          <Typography variant="body2">No PDF attached</Typography>
        )}
      </Stack>
      {groups.map((group) => (
        <Stack key={group.key} spacing={1}>
          <Typography variant="subtitle1">{group.name}</Typography>
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", md: "repeat(3, minmax(0, 1fr))" }, gap: 1 }}>
            {group.fields.map((field) => (
              <Box key={field.id} sx={{ p: 1, borderBottom: "1px solid", borderColor: "divider" }}>
                <Typography variant="caption" color="text.secondary">
                  {field.display_name}
                </Typography>
                <Typography variant="body2">{formatValue(field, record.values[field.field_key]) || "-"}</Typography>
              </Box>
            ))}
          </Box>
        </Stack>
      ))}
    </Stack>
  );
}

function PermanentDeleteConfirmDialog({
  state,
  loading,
  onClose,
  onConfirm,
}: {
  state: ConfirmState;
  loading: boolean;
  onClose: () => void;
  onConfirm: () => void;
}) {
  const isAll = state?.type === "all";
  const title = isAll ? "Permanently delete all deleted records?" : "Permanently delete record?";
  const description = isAll
    ? `This will permanently remove all ${state.total} deleted records, including records not visible on the current page. This action cannot be undone.`
    : `Are you sure you want to permanently delete record ${state?.type === "single" ? state.record.record_identifier : ""}? This action cannot be undone.`;
  return (
    <Dialog open={Boolean(state)} onClose={loading ? undefined : onClose} aria-labelledby="permanent-delete-title" maxWidth="sm" fullWidth>
      <DialogTitle id="permanent-delete-title">{title}</DialogTitle>
      <DialogContent>
        <DialogContentText>{description}</DialogContentText>
      </DialogContent>
      <DialogActions>
        <Button autoFocus disabled={loading} onClick={onClose}>
          Cancel
        </Button>
        <Button color="error" variant="contained" disabled={loading} onClick={onConfirm}>
          {loading ? "Deleting..." : isAll ? "Delete All Permanently" : "Delete Permanently"}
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

function formatDateTime(value: string) {
  return new Date(value).toLocaleString();
}

function daysRemainingLabel(record: DeletedRecordListItem) {
  if (record.is_expired) return "Pending permanent deletion";
  if (record.days_remaining === 0) return "Expires today";
  if (record.days_remaining === 1) return "1 day remaining";
  return `${record.days_remaining} days remaining`;
}

function directionLabel(direction: "asc" | "desc") {
  return direction === "asc" ? "ascending" : "descending";
}

function summaryText(values: Record<string, unknown>) {
  const entries = Object.entries(values).filter(([, value]) => value !== null && value !== undefined && value !== "");
  if (!entries.length) return "-";
  return entries.map(([key, value]) => `${key}: ${String(value)}`).join("; ");
}

function errorMessage(error: unknown, fallback: string) {
  const detail = (error as { detail?: unknown })?.detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  if (typeof detail === "string") return detail;
  return fallback;
}
