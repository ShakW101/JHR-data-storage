import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Alert, Button, LinearProgress, Stack, TextField, Typography } from "@mui/material";
import FolderOpenIcon from "@mui/icons-material/FolderOpen";
import SaveIcon from "@mui/icons-material/Save";

import { api } from "../api/client";
import { choosePdfStorageDirectory, isTauriRuntime } from "../tauri/storage";

export function SettingsPage() {
  const queryClient = useQueryClient();
  const storageQuery = useQuery({ queryKey: ["settings", "pdf-storage"], queryFn: api.pdfStorageSettings });
  const [directory, setDirectory] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const canChooseFolder = isTauriRuntime();

  useEffect(() => {
    if (storageQuery.data) setDirectory(storageQuery.data.pdf_storage_directory);
  }, [storageQuery.data]);

  const saveStorage = useMutation({
    mutationFn: (path: string) => api.updatePdfStorageSettings(path),
    onSuccess: (settings) => {
      setMessage("PDF storage location saved.");
      setError(null);
      setDirectory(settings.pdf_storage_directory);
      queryClient.invalidateQueries({ queryKey: ["settings", "pdf-storage"] });
    },
    onError: (err) => {
      setMessage(null);
      setError(errorMessage(err));
    },
  });
  const testStorage = useMutation({
    mutationFn: (path: string) => api.testPdfStorageSettings(path),
    onSuccess: (result) => {
      setMessage(result.message);
      setError(result.status === "ok" ? null : result.message);
      if (result.canonical_path) setDirectory(result.canonical_path);
    },
    onError: (err) => {
      setMessage(null);
      setError(errorMessage(err));
    },
  });

  async function chooseFolder() {
    const selected = await choosePdfStorageDirectory();
    if (selected) setDirectory(selected);
  }

  return (
    <Stack spacing={3}>
      <Typography variant="h5">System Information</Typography>
      <Alert severity="info">
        Development workflow: PostgreSQL runs locally or through Docker, FastAPI runs separately, and Tauri hosts the React UI.
      </Alert>
      {storageQuery.isLoading && <LinearProgress />}
      {storageQuery.error && <Alert severity="error">PDF storage settings could not be loaded.</Alert>}
      {message && <Alert severity="success">{message}</Alert>}
      {error && <Alert severity="error">{error}</Alert>}
      {storageQuery.data && (
        <Stack spacing={2}>
          <Typography variant="h6">PDF Storage</Typography>
          <Alert severity={storageQuery.data.status === "ok" ? "info" : "warning"}>{storageQuery.data.message}</Alert>
          <Typography>Current PDF storage location: {storageQuery.data.pdf_storage_directory}</Typography>
          <Typography>Stored PDFs: {storageQuery.data.stored_pdf_count}</Typography>
          <Typography>
            This folder is on the computer running the FastAPI backend. Chrome cannot provide an absolute folder path through a file chooser, so type or paste the backend-local folder when using Chrome.
          </Typography>
          <TextField
            label="PDF storage location"
            value={directory}
            onChange={(event) => setDirectory(event.target.value)}
            fullWidth
          />
          <Stack direction="row" spacing={1} flexWrap="wrap">
            <Button onClick={() => setDirectory("D:\\Lepto Research PDFs")}>Use default location</Button>
            <Button startIcon={<FolderOpenIcon />} disabled={!canChooseFolder} onClick={chooseFolder}>
              Choose storage folder
            </Button>
            <Button onClick={() => testStorage.mutate(directory)}>Test location</Button>
            <Button variant="contained" startIcon={<SaveIcon />} disabled={saveStorage.isPending} onClick={() => saveStorage.mutate(directory)}>
              Save changes
            </Button>
          </Stack>
        </Stack>
      )}
    </Stack>
  );
}

function errorMessage(error: unknown) {
  const detail = (error as { detail?: unknown })?.detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  if (typeof detail === "string") return detail;
  return "PDF storage settings could not be saved.";
}
