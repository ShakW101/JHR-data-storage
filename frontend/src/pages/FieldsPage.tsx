import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link as RouterLink } from "react-router-dom";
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
  Divider,
  FormControlLabel,
  IconButton,
  LinearProgress,
  MenuItem,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableRow,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import DeleteForeverIcon from "@mui/icons-material/DeleteForever";
import KeyboardArrowDownIcon from "@mui/icons-material/KeyboardArrowDown";
import KeyboardArrowUpIcon from "@mui/icons-material/KeyboardArrowUp";
import RefreshIcon from "@mui/icons-material/Refresh";
import SaveIcon from "@mui/icons-material/Save";

import { api } from "../api/client";
import { metadataKeys, useDescriptionStatus, useFieldGroups, useFieldTypes, useFields } from "../api/queries";
import type { FieldDefinition, FieldGroup, FieldOption, FieldOptionPayload, FieldType } from "../types/metadata";

interface OptionDraft extends FieldOptionPayload {
  client_id: string;
}

export function FieldsPage() {
  const queryClient = useQueryClient();
  const fieldsQuery = useFields(true);
  const typesQuery = useFieldTypes();
  const groupsQuery = useFieldGroups();
  const descriptionStatus = useDescriptionStatus();
  const [editing, setEditing] = useState<FieldDefinition | null>(null);
  const [creating, setCreating] = useState(false);
  const [showNeedsDescriptions, setShowNeedsDescriptions] = useState(false);

  const saveField = useMutation({
    mutationFn: ({ field, options, id }: { id?: string; field: Partial<FieldDefinition>; options: FieldOptionPayload[] }) =>
      id ? api.updateField(id, field) : api.createFieldWithOptions({ field, options }),
    onSuccess: () => {
      setEditing(null);
      setCreating(false);
      invalidateMetadata(queryClient);
    },
  });

  const ready = fieldsQuery.data && typesQuery.data && groupsQuery.data;
  const activeField = editing ? fieldsQuery.data?.find((field) => field.id === editing.id) ?? editing : null;
  const fieldsNeedingDescription = useMemo(
    () => new Set(descriptionStatus.data?.missing_field_descriptions.map((item) => item.id) ?? []),
    [descriptionStatus.data],
  );
  const fieldsNeedingReview = useMemo(
    () =>
      new Set(
        descriptionStatus.data?.placeholder_descriptions
          .filter((item) => item.entity_type === "field_definition")
          .map((item) => item.id) ?? [],
      ),
    [descriptionStatus.data],
  );
  const optionFieldsNeedingDescriptions = useMemo(
    () => new Set(descriptionStatus.data?.missing_option_descriptions.map((item) => item.field_key) ?? []),
    [descriptionStatus.data],
  );
  const displayedFields = useMemo(
    () =>
      (fieldsQuery.data ?? []).filter((field) => {
        if (!showNeedsDescriptions) return true;
        return fieldsNeedingDescription.has(field.id) || fieldsNeedingReview.has(field.id) || optionFieldsNeedingDescriptions.has(field.field_key);
      }),
    [fieldsQuery.data, fieldsNeedingDescription, fieldsNeedingReview, optionFieldsNeedingDescriptions, showNeedsDescriptions],
  );

  return (
    <Stack spacing={2}>
      <Stack direction="row" spacing={1} alignItems="center">
        <Typography variant="h5" sx={{ flexGrow: 1 }}>
          Manage Fields
        </Typography>
        <Button startIcon={<RefreshIcon />} onClick={() => invalidateMetadata(queryClient)}>
          Refresh Metadata
        </Button>
        <Button component={RouterLink} to="/field-groups">
          Groups
        </Button>
        <Button variant="contained" startIcon={<AddIcon />} onClick={() => setCreating(true)}>
          Create Field
        </Button>
      </Stack>
      {(fieldsQuery.isLoading || typesQuery.isLoading || groupsQuery.isLoading) && <LinearProgress />}
      {(fieldsQuery.error || typesQuery.error || groupsQuery.error) && <Alert severity="error">Metadata could not be loaded.</Alert>}
      {descriptionStatus.data && !descriptionStatus.data.is_complete && (
        <Alert severity="warning">
          Some metadata descriptions are missing or require review before future AI-assisted extraction can be enabled.
        </Alert>
      )}
      <FormControlLabel
        control={<Checkbox checked={showNeedsDescriptions} onChange={(event) => setShowNeedsDescriptions(event.target.checked)} />}
        label="Show metadata needing descriptions"
      />
      <Box sx={{ overflowX: "auto", bgcolor: "background.paper", border: "1px solid", borderColor: "divider" }}>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Display Name</TableCell>
              <TableCell>Key</TableCell>
              <TableCell>Type</TableCell>
              <TableCell>Group</TableCell>
              <TableCell>Records</TableCell>
              <TableCell>Options</TableCell>
              <TableCell>Table</TableCell>
              <TableCell>Active</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {displayedFields.map((field) => (
              <TableRow key={field.id} hover onClick={() => setEditing(field)} sx={{ cursor: "pointer" }}>
                <TableCell>
                  <Stack spacing={0.5}>
                    <span>{field.display_name}</span>
                    {fieldsNeedingDescription.has(field.id) && <Typography variant="caption" color="error">Description missing</Typography>}
                    {fieldsNeedingReview.has(field.id) && <Typography variant="caption" color="warning.main">Description requires review</Typography>}
                    {optionFieldsNeedingDescriptions.has(field.field_key) && <Typography variant="caption" color="warning.main">Category description missing</Typography>}
                  </Stack>
                </TableCell>
                <TableCell>{field.field_key}</TableCell>
                <TableCell>{field.field_type.display_name}</TableCell>
                <TableCell>{field.field_group?.display_name}</TableCell>
                <TableCell>{field.usage_count ?? 0}</TableCell>
                <TableCell>{field.options.length}</TableCell>
                <TableCell>{field.show_in_table ? "Yes" : ""}</TableCell>
                <TableCell>{field.is_active ? "Yes" : "No"}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Box>
      {ready && (
        <FieldDialog
          open={creating || Boolean(editing)}
          field={activeField}
          onClose={() => {
            setCreating(false);
            setEditing(null);
          }}
          onSave={(field, options) => saveField.mutate({ id: activeField?.id, field, options })}
          typeOptions={typesQuery.data}
          groupOptions={groupsQuery.data}
        />
      )}
    </Stack>
  );
}

export function FieldDialog({
  open,
  field,
  onClose,
  onSave,
  typeOptions,
  groupOptions,
}: {
  open: boolean;
  field: FieldDefinition | null;
  onClose: () => void;
  onSave: (field: Partial<FieldDefinition>, options: FieldOptionPayload[]) => void;
  typeOptions: FieldType[];
  groupOptions: FieldGroup[];
}) {
  const queryClient = useQueryClient();
  const [error, setError] = useState<string | null>(null);
  const [confirmFieldDelete, setConfirmFieldDelete] = useState(false);
  const [fieldDeleteText, setFieldDeleteText] = useState("");
  const [optionDeleteTarget, setOptionDeleteTarget] = useState<FieldOption | null>(null);
  const [optionDeleteText, setOptionDeleteText] = useState("");
  const [managedOptions, setManagedOptions] = useState<FieldOption[]>(field?.options ?? []);
  const initial = useMemo(
    () => ({
      field_key: field?.field_key ?? "",
      display_name: field?.display_name ?? "",
      field_type_id: field?.field_type_id ?? typeOptions[0]?.id,
      field_group_id: field?.field_group_id ?? groupOptions[0]?.id,
      display_order: field?.display_order ?? 0,
      description: field?.description ?? "",
      is_required: field?.is_required ?? false,
      allow_null: field?.allow_null ?? true,
      is_active: field?.is_active ?? true,
      show_in_table: field?.show_in_table ?? false,
      is_searchable: field?.is_searchable ?? false,
      is_filterable: field?.is_filterable ?? false,
    }),
    [field, typeOptions, groupOptions],
  );
  const [form, setForm] = useState(initial);
  const [draftOptions, setDraftOptions] = useState<OptionDraft[]>([]);
  const selectedType = typeOptions.find((type) => type.id === form.field_type_id);
  const supportsOptions = Boolean(selectedType?.supports_options);
  const selectableGroups = useMemo(
    () => groupOptions.filter((group) => group.is_active || group.id === field?.field_group_id),
    [groupOptions, field?.field_group_id],
  );
  const currentGroup = groupOptions.find((group) => group.id === form.field_group_id);
  const audit = useQuery({
    queryKey: ["metadata-audit", field?.id],
    queryFn: () => api.metadataAudit("field_definition", field?.id),
    enabled: Boolean(field?.id),
  });

  const optionMutation = useMutation({
    mutationFn: ({ optionId, payload }: { optionId?: string; payload: FieldOptionPayload | Partial<FieldOptionPayload> }) =>
      optionId && field ? api.updateOption(field.id, optionId, payload) : api.createOption(field?.id ?? "", payload as FieldOptionPayload),
    onSuccess: (savedOption) => {
      setManagedOptions((current) => sortOptions(upsertOption(current, savedOption)));
      invalidateMetadata(queryClient);
    },
    onError: (err) => setError(errorMessage(err)),
  });
  const deleteOptionMutation = useMutation({
    mutationFn: ({ option, confirmation }: { option: FieldOption; confirmation: string }) => api.deleteOption(field?.id ?? "", option.id, confirmation),
    onSuccess: (_result, variables) => {
      setManagedOptions((current) => current.filter((option) => option.id !== variables.option.id));
      setOptionDeleteTarget(null);
      setOptionDeleteText("");
      invalidateMetadata(queryClient);
    },
    onError: (err) => setError(errorMessage(err)),
  });
  const deleteFieldMutation = useMutation({
    mutationFn: () => api.deleteField(field?.id ?? "", fieldDeleteText),
    onSuccess: () => {
      setConfirmFieldDelete(false);
      invalidateMetadata(queryClient);
      onClose();
    },
    onError: (err) => setError(errorMessage(err)),
  });

  useEffect(() => {
    setForm(initial);
    setError(null);
    setDraftOptions([]);
    setFieldDeleteText("");
    setConfirmFieldDelete(false);
  }, [initial, open]);

  useEffect(() => {
    setManagedOptions(field?.options ?? []);
  }, [field?.id, field?.options]);

  function update(key: string, value: unknown) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function addDraftOption() {
    setDraftOptions((current) => [
      ...current,
      {
        client_id: crypto.randomUUID(),
        option_value: "",
        display_label: "",
        display_order: current.length + 1,
        description: "",
        is_active: true,
      },
    ]);
  }

  function updateDraftOption(id: string, patch: Partial<OptionDraft>) {
    setDraftOptions((current) => current.map((option) => (option.client_id === id ? { ...option, ...patch } : option)));
  }

  function moveDraftOption(index: number, direction: -1 | 1) {
    setDraftOptions((current) => {
      const next = [...current];
      const target = index + direction;
      if (target < 0 || target >= next.length) return current;
      [next[index], next[target]] = [next[target], next[index]];
      return next.map((option, order) => ({ ...option, display_order: order + 1 }));
    });
  }

  function submit() {
    setError(null);
    if (!String(form.description ?? "").trim()) {
      setError("A description is required for this field.");
      return;
    }
    const optionError = validateDraftOptions(supportsOptions, Boolean(form.is_active), draftOptions);
    if (!field && optionError) {
      setError(optionError);
      return;
    }
    onSave(form, supportsOptions ? normalizeDraftOptions(draftOptions) : []);
  }

  const fieldUsage = field?.usage_count ?? 0;
  const fieldOptionCount = field ? managedOptions.length : draftOptions.length;

  return (
    <Dialog open={open} onClose={onClose} maxWidth="lg" fullWidth>
      <DialogTitle>{field ? "Edit Field" : "Create Field"}</DialogTitle>
      <DialogContent>
        <Stack spacing={3} sx={{ pt: 1 }}>
          {error && <Alert severity="error">{error}</Alert>}
          <Stack spacing={2}>
            <Typography variant="h6">Field Information</Typography>
            <TextField label="Field key" value={form.field_key} disabled={Boolean(field)} onChange={(event) => update("field_key", event.target.value)} />
            <TextField label="Display name" value={form.display_name} onChange={(event) => update("display_name", event.target.value)} />
            <TextField select label="Field type" value={form.field_type_id} disabled={Boolean(field)} onChange={(event) => update("field_type_id", event.target.value)}>
              {typeOptions.map((type) => (
                <MenuItem key={type.id} value={type.id}>
                  {type.display_name}
                </MenuItem>
              ))}
            </TextField>
            {field && <Alert severity="info">Field type changes are blocked by the backend once values exist.</Alert>}
            <TextField select required label="Group" value={form.field_group_id ?? ""} onChange={(event) => update("field_group_id", event.target.value)}>
              {selectableGroups.map((group) => (
                <MenuItem key={group.id} value={group.id}>
                  {group.display_name}{group.is_active ? "" : " (inactive)"}
                </MenuItem>
              ))}
            </TextField>
            {currentGroup && !currentGroup.is_active && <Alert severity="warning">This field is assigned to an inactive group.</Alert>}
            <TextField label="Display order" type="number" value={form.display_order} onChange={(event) => update("display_order", Number(event.target.value))} />
            <TextField
              required
              label="Description"
              value={form.description}
              multiline
              minRows={3}
              inputProps={{ maxLength: 2000 }}
              helperText={`${String(form.description ?? "").length}/2000 - Explain what this field represents and how its value should be interpreted.`}
              onChange={(event) => update("description", event.target.value)}
            />
            <Stack direction="row" flexWrap="wrap">
              {["is_required", "allow_null", "is_active", "show_in_table", "is_searchable", "is_filterable"].map((key) => (
                <FormControlLabel
                  key={key}
                  control={<Checkbox checked={Boolean(form[key as keyof typeof form])} onChange={(event) => update(key, event.target.checked)} />}
                  label={key.replaceAll("_", " ")}
                />
              ))}
            </Stack>
          </Stack>

          {supportsOptions && !field && (
            <Stack spacing={1}>
              <Typography variant="h6">Category Options</Typography>
              <CategoryDraftEditor
                options={draftOptions}
                onAdd={addDraftOption}
                onChange={updateDraftOption}
                onRemove={(id) => setDraftOptions((current) => current.filter((option) => option.client_id !== id))}
                onMove={moveDraftOption}
              />
            </Stack>
          )}

          {supportsOptions && field && (
            <ExistingOptionsEditor
              field={{ ...field, options: managedOptions }}
              onAdd={(payload) => optionMutation.mutate({ payload })}
              onUpdate={(optionId, payload) => optionMutation.mutate({ optionId, payload })}
              onDelete={(option) => {
                setOptionDeleteTarget(option);
                setOptionDeleteText("");
              }}
            />
          )}

          {field && (
            <>
              <Divider />
              <Stack spacing={1}>
                <Typography variant="h6">Usage Information</Typography>
                <Typography variant="body2">
                  {fieldUsage} records use this field. {fieldOptionCount} category options are configured.
                </Typography>
              </Stack>
              <Stack spacing={1}>
                <Typography variant="h6">Metadata Audit</Typography>
                {audit.data?.slice(0, 5).map((item) => (
                  <Typography key={item.id} variant="body2">
                    {new Date(item.changed_at).toLocaleString()} · {item.action}
                  </Typography>
                ))}
              </Stack>
              <Divider />
              <Stack spacing={1}>
                <Typography variant="h6" color="error">
                  Danger Zone
                </Typography>
                <Alert severity={fieldUsage > 0 ? "warning" : "error"}>
                  Deactivation is reversible and preserves research data. Permanent deletion is only allowed when no records use this field.
                </Alert>
                <Button color="warning" variant="outlined" onClick={() => onSave({ ...form, is_active: false }, [])} disabled={!field.is_active}>
                  Deactivate Field
                </Button>
                <Button color="error" variant="outlined" startIcon={<DeleteForeverIcon />} onClick={() => setConfirmFieldDelete(true)}>
                  Permanently Delete Field
                </Button>
              </Stack>
            </>
          )}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button variant="contained" startIcon={<SaveIcon />} onClick={submit}>
          Save and Close
        </Button>
      </DialogActions>
      {field && (
        <ConfirmationDialog
          open={confirmFieldDelete}
          title="Permanently Delete Field"
          expected={field.display_name}
          value={fieldDeleteText}
          onChange={setFieldDeleteText}
          onClose={() => setConfirmFieldDelete(false)}
          onConfirm={() => deleteFieldMutation.mutate()}
        >
          <Stack spacing={1}>
            <Typography>Type "{field.display_name}" to permanently delete this field.</Typography>
            <Typography variant="body2">Key: {field.field_key}</Typography>
            <Typography variant="body2">Type: {field.field_type.display_name}</Typography>
            <Typography variant="body2">Records using field: {fieldUsage}</Typography>
            <Typography variant="body2">Category options: {fieldOptionCount}</Typography>
          </Stack>
        </ConfirmationDialog>
      )}
      {optionDeleteTarget && (
        <ConfirmationDialog
          open={Boolean(optionDeleteTarget)}
          title="Permanently Delete Category"
          expected={optionDeleteTarget.display_label}
          value={optionDeleteText}
          onChange={setOptionDeleteText}
          onClose={() => setOptionDeleteTarget(null)}
          onConfirm={() => deleteOptionMutation.mutate({ option: optionDeleteTarget, confirmation: optionDeleteText })}
        >
          <Typography>Type "{optionDeleteTarget.display_label}" to permanently delete this category.</Typography>
        </ConfirmationDialog>
      )}
    </Dialog>
  );
}

function CategoryDraftEditor({
  options,
  onAdd,
  onChange,
  onRemove,
  onMove,
}: {
  options: OptionDraft[];
  onAdd: () => void;
  onChange: (id: string, patch: Partial<OptionDraft>) => void;
  onRemove: (id: string) => void;
  onMove: (index: number, direction: -1 | 1) => void;
}) {
  return (
    <Stack spacing={1}>
      <Button startIcon={<AddIcon />} onClick={onAdd}>
        Add Category
      </Button>
      {options.map((option, index) => (
        <Stack key={option.client_id} direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }}>
          <TextField label="Internal value" value={option.option_value} onChange={(event) => onChange(option.client_id, { option_value: event.target.value })} />
          <TextField label="Display label" value={option.display_label} onChange={(event) => onChange(option.client_id, { display_label: event.target.value })} />
          <TextField
            required
            label="Description"
            value={option.description}
            multiline
            minRows={2}
            helperText="Explain what this category means specifically for this field."
            onChange={(event) => onChange(option.client_id, { description: event.target.value })}
          />
          <FormControlLabel
            control={<Checkbox checked={option.is_active} onChange={(event) => onChange(option.client_id, { is_active: event.target.checked })} />}
            label="Active"
          />
          <Tooltip title="Move up">
            <span>
              <IconButton disabled={index === 0} onClick={() => onMove(index, -1)}>
                <KeyboardArrowUpIcon />
              </IconButton>
            </span>
          </Tooltip>
          <Tooltip title="Move down">
            <span>
              <IconButton disabled={index === options.length - 1} onClick={() => onMove(index, 1)}>
                <KeyboardArrowDownIcon />
              </IconButton>
            </span>
          </Tooltip>
          <Button color="error" onClick={() => onRemove(option.client_id)}>
            Remove
          </Button>
        </Stack>
      ))}
    </Stack>
  );
}

function ExistingOptionsEditor({
  field,
  onAdd,
  onUpdate,
  onDelete,
}: {
  field: FieldDefinition;
  onAdd: (payload: FieldOptionPayload) => void;
  onUpdate: (optionId: string, payload: Partial<FieldOptionPayload>) => void;
  onDelete: (option: FieldOption) => void;
}) {
  const [newOption, setNewOption] = useState<FieldOptionPayload>({ option_value: "", display_label: "", description: "", display_order: null, is_active: true });
  const [optionError, setOptionError] = useState<string | null>(null);
  return (
    <Stack spacing={1}>
      <Typography variant="h6">Category Options</Typography>
      {optionError && <Alert severity="error">{optionError}</Alert>}
      <Stack direction={{ xs: "column", md: "row" }} spacing={1}>
        <TextField label="Internal value" value={newOption.option_value} onChange={(event) => setNewOption({ ...newOption, option_value: event.target.value })} />
        <TextField label="Display label" value={newOption.display_label} onChange={(event) => setNewOption({ ...newOption, display_label: event.target.value })} />
        <TextField
          required
          label="Description"
          value={newOption.description}
          multiline
          minRows={2}
          helperText="Explain what this category means specifically for this field."
          onChange={(event) => setNewOption({ ...newOption, description: event.target.value })}
        />
        <Button
          startIcon={<AddIcon />}
          onClick={() => {
            if (!newOption.option_value.trim() || !newOption.display_label.trim() || !newOption.description.trim()) {
              setOptionError("Category value, display label, and description are required.");
              return;
            }
            setOptionError(null);
            onAdd(newOption);
            setNewOption({ option_value: "", display_label: "", description: "", display_order: null, is_active: true });
          }}
        >
          Add Category
        </Button>
      </Stack>
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Value</TableCell>
            <TableCell>Label</TableCell>
            <TableCell>Description</TableCell>
            <TableCell>Order</TableCell>
            <TableCell>Active</TableCell>
            <TableCell>Usage</TableCell>
            <TableCell align="right">Actions</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {field.options.map((option) => (
            <OptionRow key={option.id} option={option} onUpdate={onUpdate} onDelete={onDelete} />
          ))}
        </TableBody>
      </Table>
    </Stack>
  );
}

function OptionRow({
  option,
  onUpdate,
  onDelete,
}: {
  option: FieldOption;
  onUpdate: (optionId: string, payload: Partial<FieldOptionPayload>) => void;
  onDelete: (option: FieldOption) => void;
}) {
  const [label, setLabel] = useState(option.display_label);
  const [description, setDescription] = useState(option.description);
  const [order, setOrder] = useState(option.display_order);
  const usage = option.usage_count ?? 0;

  useEffect(() => {
    setLabel(option.display_label);
    setDescription(option.description);
    setOrder(option.display_order);
  }, [option.display_label, option.description, option.display_order]);

  return (
    <TableRow>
      <TableCell>{option.option_value}</TableCell>
      <TableCell>
        <TextField size="small" value={label} onChange={(event) => setLabel(event.target.value)} />
      </TableCell>
      <TableCell>
        <TextField size="small" required multiline minRows={2} value={description} onChange={(event) => setDescription(event.target.value)} />
        {isPlaceholderDescription(description) && <Typography variant="caption" color="warning.main">Description requires review</Typography>}
      </TableCell>
      <TableCell>
        <TextField size="small" type="number" value={order} onChange={(event) => setOrder(Number(event.target.value))} sx={{ width: 96 }} />
      </TableCell>
      <TableCell>
        <Checkbox checked={option.is_active} onChange={(event) => onUpdate(option.id, { is_active: event.target.checked })} />
      </TableCell>
      <TableCell>{usage} records</TableCell>
      <TableCell align="right">
        <Button onClick={() => onUpdate(option.id, { display_label: label, description, display_order: order })}>Save</Button>
        <Button color="error" disabled={usage > 0} onClick={() => onDelete(option)}>
          Delete
        </Button>
      </TableCell>
    </TableRow>
  );
}

function ConfirmationDialog({
  open,
  title,
  expected,
  value,
  children,
  onChange,
  onClose,
  onConfirm,
}: {
  open: boolean;
  title: string;
  expected: string;
  value: string;
  children: ReactNode;
  onChange: (value: string) => void;
  onClose: () => void;
  onConfirm: () => void;
}) {
  return (
    <Dialog open={open} onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>{title}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          <Alert severity="error">This action is permanent. Deactivation is safer when historical data may matter.</Alert>
          {children}
          <TextField label="Confirmation text" value={value} onChange={(event) => onChange(event.target.value)} />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button color="error" variant="contained" disabled={value !== expected} onClick={onConfirm}>
          Permanently Delete
        </Button>
      </DialogActions>
    </Dialog>
  );
}

function validateDraftOptions(supportsOptions: boolean, fieldIsActive: boolean, options: OptionDraft[]) {
  if (!supportsOptions) return null;
  if (fieldIsActive && options.length === 0) return "At least one category option is required for an active categorical field.";
  const values = options.map((option) => option.option_value.trim());
  const labels = options.map((option) => option.display_label.trim());
  const descriptions = options.map((option) => option.description.trim());
  if (values.some((value) => !value)) return "Category option values cannot be blank.";
  if (labels.some((label) => !label)) return "Category display labels cannot be blank.";
  if (descriptions.some((description) => !description)) return "Category option descriptions cannot be blank.";
  if (new Set(values).size !== values.length) return "Category option values must be unique.";
  if (new Set(labels.map((label) => label.toLocaleLowerCase())).size !== labels.length) return "Category display labels must be unique.";
  return null;
}

function normalizeDraftOptions(options: OptionDraft[]): FieldOptionPayload[] {
  return options.map((option, index) => ({
    option_value: option.option_value.trim(),
    display_label: option.display_label.trim(),
    description: option.description.trim(),
    display_order: index + 1,
    is_active: option.is_active,
  }));
}

function isPlaceholderDescription(value: string) {
  return value.trim().toLocaleLowerCase().startsWith("todo:");
}

function upsertOption(options: FieldOption[], savedOption: FieldOption) {
  if (options.some((option) => option.id === savedOption.id)) {
    return options.map((option) => (option.id === savedOption.id ? savedOption : option));
  }
  return [...options, savedOption];
}

function sortOptions(options: FieldOption[]) {
  return [...options].sort((left, right) => left.display_order - right.display_order || left.display_label.localeCompare(right.display_label));
}

function errorMessage(error: unknown) {
  const detail = (error as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  return "The metadata change could not be saved.";
}

function invalidateMetadata(queryClient: ReturnType<typeof useQueryClient>) {
  queryClient.invalidateQueries({ queryKey: metadataKeys.all });
  queryClient.invalidateQueries({ queryKey: ["metadata-audit"] });
  queryClient.invalidateQueries({ queryKey: ["records"] });
}
