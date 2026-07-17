import { useEffect, useMemo, useRef, useState, type KeyboardEvent, type MouseEvent } from "react";
import { Link as RouterLink, useLocation, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Checkbox,
  Dialog,
  DialogActions,
  DialogContent,
  DialogContentText,
  DialogTitle,
  FormControl,
  FormControlLabel,
  FormLabel,
  IconButton,
  LinearProgress,
  Menu,
  MenuItem,
  Radio,
  RadioGroup,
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
import CloseIcon from "@mui/icons-material/Close";

import { api } from "../api/client";
import { DeletedRecordsDialog } from "../components/DeletedRecordsDialog";
import { RecordDeleteConfirmDialog } from "../components/RecordDeleteConfirmDialog";
import { RecordWorkspacePanel, type RecordPanelMode } from "../components/RecordWorkspacePanel";
import { useFields } from "../api/queries";
import { formatValue } from "../dynamic-fields/valueFormatting";
import type { FieldDefinition } from "../types/metadata";
import type { GeneratedExtractionPrompt, RecordFilter, RecordListItem } from "../types/records";

type ConfiguredRecordFilter =
  | { fieldKey: string; fieldType: "text"; value: string }
  | { fieldKey: string; fieldType: "number"; minimum: string; maximum: string }
  | { fieldKey: string; fieldType: "category"; values: string[] }
  | { fieldKey: string; fieldType: "boolean"; value: boolean | null };

const FILTER_DEBOUNCE_MS = 300;

export function RecordsPage() {
  const queryClient = useQueryClient();
  const location = useLocation();
  const navigate = useNavigate();
  const { id: routeRecordId } = useParams();
  const tableScrollRef = useRef<HTMLDivElement | null>(null);
  const lastScrollTopRef = useRef(0);
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [filtersOpen, setFiltersOpen] = useState(false);
  const [filterAnchorEl, setFilterAnchorEl] = useState<HTMLElement | null>(null);
  const [configuredFilters, setConfiguredFilters] = useState<ConfiguredRecordFilter[]>([]);
  const [debouncedFilters, setDebouncedFilters] = useState<RecordFilter[]>([]);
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
  const filterableFields = useMemo(
    () =>
      (fieldsQuery.data ?? [])
        .filter((field) => field.is_active && field.field_type.storage_kind !== "date" && !configuredFilters.some((filter) => filter.fieldKey === field.field_key))
        .sort((left, right) => {
          const groupOrder = (left.field_group?.display_order ?? 9999) - (right.field_group?.display_order ?? 9999);
          if (groupOrder !== 0) return groupOrder;
          const groupName = (left.field_group?.display_name ?? "").localeCompare(right.field_group?.display_name ?? "");
          if (groupName !== 0) return groupName;
          const fieldOrder = left.display_order - right.display_order;
          if (fieldOrder !== 0) return fieldOrder;
          return left.display_name.localeCompare(right.display_name);
        }),
    [configuredFilters, fieldsQuery.data],
  );
  const effectiveFilters = useMemo(() => buildEffectiveFilters(configuredFilters), [configuredFilters]);
  const effectiveFilterKey = useMemo(() => JSON.stringify(effectiveFilters), [effectiveFilters]);
  const debouncedFilterKey = useMemo(() => JSON.stringify(debouncedFilters), [debouncedFilters]);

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

  useEffect(() => {
    const handle = window.setTimeout(() => setDebouncedFilters(effectiveFilters), FILTER_DEBOUNCE_MS);
    return () => window.clearTimeout(handle);
  }, [effectiveFilters]);

  useEffect(() => {
    setPage(0);
  }, [effectiveFilterKey]);

  const recordsQuery = useQuery({
    queryKey: ["records", page, pageSize, debouncedFilterKey],
    queryFn: () => api.records({ page: page + 1, pageSize, filters: debouncedFilters }),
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
        <RecordsFilterPanel
          open={filtersOpen}
          anchorEl={filterAnchorEl}
          filters={configuredFilters}
          fields={fieldsQuery.data ?? []}
          filterableFields={filterableFields}
          onToggleOpen={() => setFiltersOpen((current) => !current)}
          onOpenMenu={(anchor) => setFilterAnchorEl(anchor)}
          onCloseMenu={() => setFilterAnchorEl(null)}
          onAddFilter={(field) => {
            setConfiguredFilters((current) => [...current, newConfiguredFilter(field)]);
            setFiltersOpen(true);
            setFilterAnchorEl(null);
          }}
          onChangeFilter={(nextFilter) => {
            setConfiguredFilters((current) =>
              current.map((filter) => (filter.fieldKey === nextFilter.fieldKey ? nextFilter : filter)),
            );
          }}
          onRemoveFilter={(fieldKey) => {
            setConfiguredFilters((current) => current.filter((filter) => filter.fieldKey !== fieldKey));
          }}
        />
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

function RecordsFilterPanel({
  open,
  anchorEl,
  filters,
  fields,
  filterableFields,
  onToggleOpen,
  onOpenMenu,
  onCloseMenu,
  onAddFilter,
  onChangeFilter,
  onRemoveFilter,
}: {
  open: boolean;
  anchorEl: HTMLElement | null;
  filters: ConfiguredRecordFilter[];
  fields: FieldDefinition[];
  filterableFields: FieldDefinition[];
  onToggleOpen: () => void;
  onOpenMenu: (anchor: HTMLElement) => void;
  onCloseMenu: () => void;
  onAddFilter: (field: FieldDefinition) => void;
  onChangeFilter: (filter: ConfiguredRecordFilter) => void;
  onRemoveFilter: (fieldKey: string) => void;
}) {
  const fieldByKey = useMemo(() => new Map(fields.map((field) => [field.field_key, field])), [fields]);
  const appliedCount = buildEffectiveFilters(filters).length;
  const summary = filterSummary(filters, fieldByKey);

  return (
    <Box
      component="section"
      aria-label="Record filters"
      sx={{
        border: "1px solid",
        borderColor: "divider",
        bgcolor: "background.paper",
        p: 1.5,
      }}
    >
      <Stack direction={{ xs: "column", md: "row" }} spacing={1.5} alignItems={{ md: "center" }}>
        <Button variant={open ? "outlined" : "contained"} onClick={onToggleOpen}>
          {open ? "Hide Filters" : filters.length > 0 ? "Edit Filters" : "Add Filters"}
        </Button>
        {!open && (
          <Typography variant="body2" color={filters.length > 0 ? "text.primary" : "text.secondary"}>
            {filters.length > 0 ? summary : "No filters set"}
          </Typography>
        )}
        {open && (
          <Button
            variant="outlined"
            onClick={(event) => onOpenMenu(event.currentTarget)}
            disabled={filterableFields.length === 0}
          >
            {filters.length > 0 ? "Add Another Filter" : "Set a Filter"}
          </Button>
        )}
      </Stack>

      {open && (
        <Stack spacing={1.25} sx={{ mt: 1.5, maxHeight: 320, overflowY: "auto", pr: 0.5 }}>
          {filters.length === 0 && <Typography variant="body2" color="text.secondary">No filters set.</Typography>}
          {filters.map((filter) => {
            const field = fieldByKey.get(filter.fieldKey);
            if (!field) return null;
            return (
              <RecordFilterRow
                key={filter.fieldKey}
                filter={filter}
                field={field}
                onChange={onChangeFilter}
                onRemove={() => onRemoveFilter(filter.fieldKey)}
              />
            );
          })}
          {filters.length > 0 && (
            <Typography variant="caption" color="text.secondary">
              {appliedCount} active {appliedCount === 1 ? "filter" : "filters"}. Filters are combined across fields.
            </Typography>
          )}
        </Stack>
      )}

      <Menu anchorEl={anchorEl} open={Boolean(anchorEl)} onClose={onCloseMenu}>
        {filterableFields.length === 0 ? (
          <MenuItem disabled>No more fields available</MenuItem>
        ) : (
          filterableFields.map((field) => (
            <MenuItem key={field.id} onClick={() => onAddFilter(field)}>
              <Stack spacing={0}>
                <Typography variant="body2">{field.display_name}</Typography>
                <Typography variant="caption" color="text.secondary">
                  {field.field_group?.display_name ?? "Ungrouped"} - {field.field_type.display_name}
                </Typography>
              </Stack>
            </MenuItem>
          ))
        )}
      </Menu>
    </Box>
  );
}

function RecordFilterRow({
  filter,
  field,
  onChange,
  onRemove,
}: {
  filter: ConfiguredRecordFilter;
  field: FieldDefinition;
  onChange: (filter: ConfiguredRecordFilter) => void;
  onRemove: () => void;
}) {
  const error = filterError(filter);
  return (
    <Box
      sx={{
        border: "1px solid",
        borderColor: error ? "error.main" : "divider",
        p: 1,
      }}
    >
      <Stack direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "flex-start" }}>
        <Box sx={{ minWidth: { md: 180 }, flexShrink: 0 }}>
          <Typography variant="subtitle2">{field.display_name}</Typography>
          <Typography variant="caption" color="text.secondary">
            {field.field_type.display_name}
          </Typography>
        </Box>
        <Box sx={{ flexGrow: 1 }}>
          {filter.fieldType === "text" && (
            <TextField
              size="small"
              label="Contains"
              value={filter.value}
              onChange={(event) => onChange({ ...filter, value: event.target.value })}
              fullWidth
            />
          )}
          {filter.fieldType === "number" && (
            <Stack direction={{ xs: "column", sm: "row" }} spacing={1}>
              <TextField
                size="small"
                label="Minimum"
                value={filter.minimum}
                error={Boolean(error)}
                onChange={(event) => onChange({ ...filter, minimum: event.target.value })}
                inputProps={{ inputMode: "decimal" }}
              />
              <TextField
                size="small"
                label="Maximum"
                value={filter.maximum}
                error={Boolean(error)}
                onChange={(event) => onChange({ ...filter, maximum: event.target.value })}
                inputProps={{ inputMode: "decimal" }}
              />
            </Stack>
          )}
          {filter.fieldType === "category" && (
            <Stack direction="row" flexWrap="wrap" gap={1}>
              {field.options
                .filter((option) => option.is_active)
                .sort((left, right) => left.display_order - right.display_order || left.display_label.localeCompare(right.display_label))
                .map((option) => (
                  <FormControlLabel
                    key={option.id}
                    control={
                      <Checkbox
                        size="small"
                        checked={filter.values.includes(option.option_value)}
                        onChange={(event) => {
                          const nextValues = event.target.checked
                            ? [...filter.values, option.option_value]
                            : filter.values.filter((value) => value !== option.option_value);
                          onChange({ ...filter, values: nextValues });
                        }}
                      />
                    }
                    label={option.display_label}
                  />
                ))}
            </Stack>
          )}
          {filter.fieldType === "boolean" && (
            <FormControl>
              <FormLabel>Value</FormLabel>
              <RadioGroup
                row
                value={filter.value === null ? "" : String(filter.value)}
                onChange={(event) => {
                  const next = event.target.value;
                  onChange({ ...filter, value: next === "" ? null : next === "true" });
                }}
              >
                <FormControlLabel value="" control={<Radio size="small" />} label="Any" />
                <FormControlLabel value="true" control={<Radio size="small" />} label="True" />
                <FormControlLabel value="false" control={<Radio size="small" />} label="False" />
              </RadioGroup>
            </FormControl>
          )}
          {error && (
            <Typography variant="caption" color="error" sx={{ display: "block", mt: 0.5 }}>
              {error}
            </Typography>
          )}
        </Box>
        <Tooltip title="Remove filter">
          <IconButton aria-label={`Remove ${field.display_name} filter`} onClick={onRemove}>
            <CloseIcon />
          </IconButton>
        </Tooltip>
      </Stack>
    </Box>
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

function newConfiguredFilter(field: FieldDefinition): ConfiguredRecordFilter {
  const kind = field.field_type.storage_kind;
  if (kind === "number") return { fieldKey: field.field_key, fieldType: "number", minimum: "", maximum: "" };
  if (kind === "category") return { fieldKey: field.field_key, fieldType: "category", values: [] };
  if (kind === "boolean") return { fieldKey: field.field_key, fieldType: "boolean", value: null };
  return { fieldKey: field.field_key, fieldType: "text", value: "" };
}

function buildEffectiveFilters(filters: ConfiguredRecordFilter[]): RecordFilter[] {
  const effective: RecordFilter[] = [];
  for (const filter of filters) {
    if (filter.fieldType === "text") {
      const value = filter.value.trim();
      if (value) effective.push({ field_key: filter.fieldKey, field_type: "text", operator: "contains", value });
      continue;
    }
    if (filter.fieldType === "number") {
      const minimum = filter.minimum.trim();
      const maximum = filter.maximum.trim();
      if (!minimum && !maximum) continue;
      if (filterError(filter)) continue;
      effective.push({ field_key: filter.fieldKey, field_type: "number", minimum, maximum });
      continue;
    }
    if (filter.fieldType === "category") {
      if (filter.values.length) effective.push({ field_key: filter.fieldKey, field_type: "category", values: filter.values });
      continue;
    }
    if (filter.fieldType === "boolean") {
      if (filter.value !== null) effective.push({ field_key: filter.fieldKey, field_type: "boolean", value: filter.value });
    }
  }
  return effective;
}

function filterSummary(filters: ConfiguredRecordFilter[], fieldByKey: Map<string, FieldDefinition>) {
  if (filters.length === 0) return "No filters set";
  const parts = filters.map((filter) => {
    const field = fieldByKey.get(filter.fieldKey);
    const name = field?.display_name ?? filter.fieldKey;
    if (filter.fieldType === "text") return filter.value.trim() ? `${name} contains "${filter.value.trim()}"` : `${name} is not set`;
    if (filter.fieldType === "number") {
      const range = [filter.minimum.trim() ? `min ${filter.minimum.trim()}` : "", filter.maximum.trim() ? `max ${filter.maximum.trim()}` : ""]
        .filter(Boolean)
        .join(", ");
      return range ? `${name}: ${range}` : `${name} is not set`;
    }
    if (filter.fieldType === "category") return filter.values.length ? `${name}: ${filter.values.join(" or ")}` : `${name} is not set`;
    if (filter.fieldType === "boolean") return filter.value === null ? `${name} is not set` : `${name}: ${filter.value ? "True" : "False"}`;
    return name;
  });
  return parts.join(" - ");
}

function filterError(filter: ConfiguredRecordFilter) {
  if (filter.fieldType !== "number") return null;
  const minimum = filter.minimum.trim();
  const maximum = filter.maximum.trim();
  if (minimum && !isDecimalInput(minimum)) return "Minimum must be a valid number.";
  if (maximum && !isDecimalInput(maximum)) return "Maximum must be a valid number.";
  if (minimum && maximum && decimalGreaterThan(minimum, maximum)) return "Minimum cannot be greater than maximum.";
  return null;
}

function isDecimalInput(value: string) {
  return /^-?(?:\d+|\d+\.\d+|\d+\.)$/.test(value);
}

function decimalGreaterThan(left: string, right: string) {
  const leftParts = decimalParts(left);
  const rightParts = decimalParts(right);
  if (leftParts.sign !== rightParts.sign) return leftParts.sign > rightParts.sign;
  const absCompare = compareAbsoluteDecimal(leftParts, rightParts);
  return leftParts.sign < 0 ? absCompare < 0 : absCompare > 0;
}

function decimalParts(value: string) {
  const sign = value.startsWith("-") ? -1 : 1;
  const unsigned = value.replace(/^-/, "");
  const [rawInteger, rawFraction = ""] = unsigned.split(".");
  const integer = rawInteger.replace(/^0+(?=\d)/, "") || "0";
  return { sign, integer, fraction: rawFraction };
}

function compareAbsoluteDecimal(left: ReturnType<typeof decimalParts>, right: ReturnType<typeof decimalParts>) {
  if (left.integer.length !== right.integer.length) return left.integer.length > right.integer.length ? 1 : -1;
  const integerCompare = left.integer.localeCompare(right.integer);
  if (integerCompare !== 0) return integerCompare > 0 ? 1 : -1;
  const maxFractionLength = Math.max(left.fraction.length, right.fraction.length);
  const leftFraction = left.fraction.padEnd(maxFractionLength, "0");
  const rightFraction = right.fraction.padEnd(maxFractionLength, "0");
  if (leftFraction === rightFraction) return 0;
  return leftFraction > rightFraction ? 1 : -1;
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
