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
  FormControlLabel,
  IconButton,
  LinearProgress,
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
import TuneIcon from "@mui/icons-material/Tune";

import { api } from "../api/client";
import { metadataKeys, useDescriptionStatus, useFieldGroups } from "../api/queries";
import type { FieldGroup, FieldGroupPayload } from "../types/metadata";

const emptyGroup: FieldGroupPayload = {
  group_key: "",
  display_name: "",
  description: "",
  display_order: 0,
  is_active: true,
};

export function FieldGroupsPage() {
  const queryClient = useQueryClient();
  const groups = useFieldGroups();
  const descriptionStatus = useDescriptionStatus();
  const orderedGroups = useMemo(
    () => [...(groups.data ?? [])].sort((a, b) => a.display_order - b.display_order || a.display_name.localeCompare(b.display_name)),
    [groups.data],
  );
  const [editing, setEditing] = useState<FieldGroup | null>(null);
  const [creating, setCreating] = useState(false);
  const [deleteTarget, setDeleteTarget] = useState<FieldGroup | null>(null);
  const [deleteText, setDeleteText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [showNeedsDescriptions, setShowNeedsDescriptions] = useState(false);
  const groupsNeedingDescription = useMemo(
    () => new Set(descriptionStatus.data?.missing_group_descriptions.map((item) => item.id) ?? []),
    [descriptionStatus.data],
  );
  const groupsNeedingReview = useMemo(
    () =>
      new Set(
        descriptionStatus.data?.placeholder_descriptions
          .filter((item) => item.entity_type === "field_group")
          .map((item) => item.id) ?? [],
      ),
    [descriptionStatus.data],
  );
  const displayedGroups = useMemo(
    () =>
      orderedGroups.filter((group) => {
        if (!showNeedsDescriptions) return true;
        return groupsNeedingDescription.has(group.id) || groupsNeedingReview.has(group.id);
      }),
    [groupsNeedingDescription, groupsNeedingReview, orderedGroups, showNeedsDescriptions],
  );

  const saveGroup = useMutation({
    mutationFn: ({ id, payload }: { id?: string; payload: FieldGroupPayload | Partial<FieldGroupPayload> }) =>
      id ? api.updateFieldGroup(id, payload) : api.createFieldGroup(payload as FieldGroupPayload),
    onSuccess: () => {
      setCreating(false);
      setEditing(null);
      invalidateMetadata(queryClient);
    },
    onError: (err) => setError(errorMessage(err)),
  });
  const reorderGroups = useMutation({
    mutationFn: (nextGroups: FieldGroup[]) =>
      api.reorderFieldGroups(nextGroups.map((group, index) => ({ id: group.id, display_order: (index + 1) * 10 }))),
    onSuccess: () => invalidateMetadata(queryClient),
    onError: (err) => setError(errorMessage(err)),
  });
  const deleteGroup = useMutation({
    mutationFn: ({ group, confirmation }: { group: FieldGroup; confirmation: string }) => api.deleteFieldGroup(group.id, confirmation),
    onSuccess: () => {
      setDeleteTarget(null);
      setDeleteText("");
      invalidateMetadata(queryClient);
    },
    onError: (err) => setError(errorMessage(err)),
  });

  function moveGroup(index: number, direction: -1 | 1) {
    const target = index + direction;
    if (target < 0 || target >= orderedGroups.length) return;
    const next = [...orderedGroups];
    [next[index], next[target]] = [next[target], next[index]];
    reorderGroups.mutate(next);
  }

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }}>
        <Typography variant="h5" sx={{ flexGrow: 1 }}>
          Manage Field Groups
        </Typography>
        <Button component={RouterLink} to="/fields" startIcon={<TuneIcon />}>
          Fields
        </Button>
        <Button variant="contained" startIcon={<AddIcon />} onClick={() => setCreating(true)}>
          Add Group
        </Button>
      </Stack>
      {groups.isLoading && <LinearProgress />}
      {groups.error && <Alert severity="error">Field groups could not be loaded.</Alert>}
      {error && <Alert severity="error">{error}</Alert>}
      {descriptionStatus.data && !descriptionStatus.data.is_complete && (
        <Alert severity="warning">Some metadata descriptions are missing or require review before future AI-assisted extraction can be enabled.</Alert>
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
              <TableCell>Description</TableCell>
              <TableCell>Order</TableCell>
              <TableCell>Fields</TableCell>
              <TableCell>Active</TableCell>
              <TableCell align="right">Actions</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {displayedGroups.map((group) => {
              const fieldCount = group.field_count ?? 0;
              const orderIndex = orderedGroups.findIndex((item) => item.id === group.id);
              return (
                <TableRow key={group.id}>
                  <TableCell>
                    <Stack spacing={0.5}>
                      <span>{group.display_name}</span>
                      {groupsNeedingDescription.has(group.id) && <Typography variant="caption" color="error">Description missing</Typography>}
                      {groupsNeedingReview.has(group.id) && <Typography variant="caption" color="warning.main">Description requires review</Typography>}
                    </Stack>
                  </TableCell>
                  <TableCell>{group.group_key}</TableCell>
                  <TableCell>{group.description}</TableCell>
                  <TableCell>{group.display_order}</TableCell>
                  <TableCell>{fieldCount}</TableCell>
                  <TableCell>{group.is_active ? "Yes" : "No"}</TableCell>
                  <TableCell align="right">
                    <Tooltip title="Move up">
                      <span>
                        <IconButton aria-label="Move up" disabled={orderIndex === 0 || reorderGroups.isPending} onClick={() => moveGroup(orderIndex, -1)}>
                          <KeyboardArrowUpIcon />
                        </IconButton>
                      </span>
                    </Tooltip>
                    <Tooltip title="Move down">
                      <span>
                        <IconButton
                          aria-label="Move down"
                          disabled={orderIndex === orderedGroups.length - 1 || reorderGroups.isPending}
                          onClick={() => moveGroup(orderIndex, 1)}
                        >
                          <KeyboardArrowDownIcon />
                        </IconButton>
                      </span>
                    </Tooltip>
                    <Button onClick={() => setEditing(group)}>Edit</Button>
                    <Tooltip title={fieldCount > 0 ? "Move fields to another group before deleting." : "Permanently delete group"}>
                      <span>
                        <Button
                          color="error"
                          startIcon={<DeleteForeverIcon />}
                          disabled={fieldCount > 0}
                          onClick={() => {
                            setDeleteTarget(group);
                            setDeleteText("");
                          }}
                        >
                          Delete
                        </Button>
                      </span>
                    </Tooltip>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </Box>
      <GroupDialog
        open={creating || Boolean(editing)}
        group={editing}
        onClose={() => {
          setCreating(false);
          setEditing(null);
        }}
        onSave={(payload) => saveGroup.mutate({ id: editing?.id, payload })}
      />
      {deleteTarget && (
        <ConfirmationDialog
          open={Boolean(deleteTarget)}
          expected={deleteTarget.display_name}
          value={deleteText}
          onChange={setDeleteText}
          onClose={() => setDeleteTarget(null)}
          onConfirm={() => deleteGroup.mutate({ group: deleteTarget, confirmation: deleteText })}
        >
          <Typography>Type "{deleteTarget.display_name}" to permanently delete this group.</Typography>
          <Typography variant="body2">Key: {deleteTarget.group_key}</Typography>
          <Typography variant="body2">Fields using group: {deleteTarget.field_count ?? 0}</Typography>
          <Typography variant="body2">Display order: {deleteTarget.display_order}</Typography>
        </ConfirmationDialog>
      )}
    </Stack>
  );
}

function GroupDialog({
  open,
  group,
  onClose,
  onSave,
}: {
  open: boolean;
  group: FieldGroup | null;
  onClose: () => void;
  onSave: (payload: FieldGroupPayload | Partial<FieldGroupPayload>) => void;
}) {
  const [form, setForm] = useState<FieldGroupPayload>(emptyGroup);

  useEffect(() => {
    setForm(
      group
        ? {
            group_key: group.group_key,
            display_name: group.display_name,
            description: group.description ?? "",
            display_order: group.display_order,
            is_active: group.is_active,
          }
        : emptyGroup,
    );
  }, [group, open]);

  function update(key: keyof FieldGroupPayload, value: unknown) {
    setForm((current) => ({ ...current, [key]: value }));
  }

  function submit() {
    const payload = {
      ...form,
      group_key: form.group_key.trim(),
      display_name: form.display_name.trim(),
      description: form.description.trim(),
    };
    if (!payload.description) return;
    onSave(group ? { ...payload, group_key: undefined } : payload);
  }

  return (
    <Dialog open={open} onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>{group ? "Edit Group" : "Add Group"}</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          <TextField
            required
            label="Internal group key"
            value={form.group_key}
            disabled={Boolean(group)}
            onChange={(event) => update("group_key", event.target.value)}
          />
          <TextField required label="Display name" value={form.display_name} onChange={(event) => update("display_name", event.target.value)} />
          <TextField
            required
            label="Description"
            value={form.description ?? ""}
            multiline
            minRows={3}
            inputProps={{ maxLength: 2000 }}
            helperText={`${form.description.length}/2000 - Describe the broader research context shared by the fields in this group.`}
            onChange={(event) => update("description", event.target.value)}
          />
          <TextField
            label="Display order"
            type="number"
            value={form.display_order}
            onChange={(event) => update("display_order", Number(event.target.value))}
          />
          <FormControlLabel control={<Checkbox checked={form.is_active} onChange={(event) => update("is_active", event.target.checked)} />} label="Active" />
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button onClick={onClose}>Cancel</Button>
        <Button variant="contained" onClick={submit}>
          Save Group
        </Button>
      </DialogActions>
    </Dialog>
  );
}

function ConfirmationDialog({
  open,
  expected,
  value,
  children,
  onChange,
  onClose,
  onConfirm,
}: {
  open: boolean;
  expected: string;
  value: string;
  children: ReactNode;
  onChange: (value: string) => void;
  onClose: () => void;
  onConfirm: () => void;
}) {
  return (
    <Dialog open={open} onClose={onClose} maxWidth="sm" fullWidth>
      <DialogTitle>Permanently Delete Group</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          <Alert severity="error">This action is permanent. Groups containing fields cannot be deleted.</Alert>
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

function invalidateMetadata(queryClient: ReturnType<typeof useQueryClient>) {
  queryClient.invalidateQueries({ queryKey: metadataKeys.all });
  queryClient.invalidateQueries({ queryKey: ["metadata-audit"] });
  queryClient.invalidateQueries({ queryKey: ["records"] });
}

function errorMessage(error: unknown) {
  const detail = (error as { detail?: unknown }).detail;
  if (typeof detail === "string") return detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  return "The field group change could not be saved.";
}
