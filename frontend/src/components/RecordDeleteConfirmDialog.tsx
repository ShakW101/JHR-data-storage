import { Alert, Button, Dialog, DialogActions, DialogContent, DialogContentText, DialogTitle, Stack, Typography } from "@mui/material";

export function RecordDeleteConfirmDialog({
  open,
  recordIdentifier,
  isDeleting,
  error,
  onCancel,
  onConfirm,
}: {
  open: boolean;
  recordIdentifier?: string;
  isDeleting: boolean;
  error?: string | null;
  onCancel: () => void;
  onConfirm: () => void;
}) {
  const titleId = "delete-record-dialog-title";
  const descriptionId = "delete-record-dialog-description";

  return (
    <Dialog
      open={open}
      onClose={() => {
        if (!isDeleting) onCancel();
      }}
      aria-labelledby={titleId}
      aria-describedby={descriptionId}
      maxWidth="sm"
      fullWidth
    >
      <DialogTitle id={titleId}>Delete record?</DialogTitle>
      <DialogContent>
        <Stack spacing={2} sx={{ pt: 1 }}>
          <DialogContentText id={descriptionId}>
            Are you sure you want to delete record {recordIdentifier ?? "this record"}? The record will be removed from
            the active records list and can be restored from deleted records.
          </DialogContentText>
          <Typography variant="body2">
            Record: <strong>{recordIdentifier ?? "Unknown"}</strong>
          </Typography>
          {error && <Alert severity="error">{error}</Alert>}
        </Stack>
      </DialogContent>
      <DialogActions>
        <Button autoFocus disabled={isDeleting} onClick={onCancel}>
          Cancel
        </Button>
        <Button color="error" variant="contained" disabled={isDeleting} onClick={onConfirm}>
          {isDeleting ? "Deleting..." : "Delete record"}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
