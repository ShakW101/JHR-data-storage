import { useEffect, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  IconButton,
  InputAdornment,
  LinearProgress,
  Stack,
  TextField,
  Typography,
} from "@mui/material";
import FolderOpenIcon from "@mui/icons-material/FolderOpen";
import DeleteForeverIcon from "@mui/icons-material/DeleteForever";
import SaveIcon from "@mui/icons-material/Save";
import VisibilityIcon from "@mui/icons-material/Visibility";
import VisibilityOffIcon from "@mui/icons-material/VisibilityOff";

import { api } from "../api/client";
import { chooseBackupDirectory, choosePdfStorageDirectory, isTauriRuntime } from "../tauri/storage";
import { checkForAppUpdate, type UpdateStatus } from "../tauri/updater";

export function SettingsPage() {
  const queryClient = useQueryClient();
  const storageQuery = useQuery({ queryKey: ["settings", "pdf-storage"], queryFn: api.pdfStorageSettings });
  const csvBackupQuery = useQuery({ queryKey: ["settings", "csv-backup"], queryFn: api.csvBackupSettings });
  const openAIQuery = useQuery({ queryKey: ["settings", "openai"], queryFn: api.openAIStatus });
  const versionQuery = useQuery({ queryKey: ["system", "version"], queryFn: api.version });
  const customInstructionsQuery = useQuery({
    queryKey: ["settings", "ai-prompt", "custom-instructions"],
    queryFn: api.aiPromptCustomInstructions,
  });
  const [directory, setDirectory] = useState("");
  const [backupDirectory, setBackupDirectory] = useState("");
  const [backupFrequency, setBackupFrequency] = useState("never");
  const [apiKey, setApiKey] = useState("");
  const [customInstructions, setCustomInstructions] = useState("");
  const [savedCustomInstructions, setSavedCustomInstructions] = useState("");
  const [showApiKey, setShowApiKey] = useState(false);
  const [replaceMode, setReplaceMode] = useState(false);
  const [removeDialogOpen, setRemoveDialogOpen] = useState(false);
  const [clearInstructionsDialogOpen, setClearInstructionsDialogOpen] = useState(false);
  const [removeConfirm, setRemoveConfirm] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [updateStatus, setUpdateStatus] = useState<UpdateStatus | null>(null);
  const canChooseFolder = isTauriRuntime();

  useEffect(() => {
    if (storageQuery.data) setDirectory(storageQuery.data.pdf_storage_directory);
  }, [storageQuery.data]);

  useEffect(() => {
    if (csvBackupQuery.data) {
      setBackupDirectory(csvBackupQuery.data.backup_directory);
      setBackupFrequency(csvBackupQuery.data.backup_frequency);
    }
  }, [csvBackupQuery.data]);

  useEffect(() => {
    if (customInstructionsQuery.data) {
      const text = customInstructionsQuery.data.custom_instructions ?? "";
      setCustomInstructions(text);
      setSavedCustomInstructions(text);
    }
  }, [customInstructionsQuery.data]);

  useEffect(() => {
    const hasUnsaved = customInstructions !== savedCustomInstructions;
    if (!hasUnsaved) return;
    const listener = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = "";
    };
    window.addEventListener("beforeunload", listener);
    return () => window.removeEventListener("beforeunload", listener);
  }, [customInstructions, savedCustomInstructions]);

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
  const saveCsvBackupSettings = useMutation({
    mutationFn: () => api.updateCsvBackupSettings({ backup_directory: backupDirectory, backup_frequency: backupFrequency }),
    onSuccess: (settings) => {
      setMessage("CSV backup settings saved.");
      setError(null);
      setBackupDirectory(settings.backup_directory);
      setBackupFrequency(settings.backup_frequency);
      queryClient.invalidateQueries({ queryKey: ["settings", "csv-backup"] });
    },
    onError: (err) => {
      setMessage(null);
      setError(errorMessage(err, "CSV backup settings could not be saved."));
    },
  });
  const testCsvBackup = useMutation({
    mutationFn: (path: string) => api.testCsvBackupSettings(path),
    onSuccess: (result) => {
      setMessage(result.message);
      setError(result.status === "ok" ? null : result.message);
      if (result.canonical_path) setBackupDirectory(result.canonical_path);
    },
    onError: (err) => {
      setMessage(null);
      setError(errorMessage(err, "CSV backup location could not be tested."));
    },
  });
  const runCsvBackup = useMutation({
    mutationFn: () => api.runCsvBackup(),
    onSuccess: (result) => {
      setMessage(`Backup created successfully. ${result.filename}`);
      setError(null);
      setBackupDirectory(result.settings.backup_directory);
      setBackupFrequency(result.settings.backup_frequency);
      queryClient.invalidateQueries({ queryKey: ["settings", "csv-backup"] });
    },
    onError: (err) => {
      setMessage(null);
      setError(errorMessage(err, "CSV backup could not be created."));
      queryClient.invalidateQueries({ queryKey: ["settings", "csv-backup"] });
    },
  });
  const saveOpenAI = useMutation({
    mutationFn: (key: string) => api.saveOpenAIKey(key),
    onSuccess: (status) => {
      setMessage(status.last_replaced_at ? "OpenAI API key replaced successfully." : "OpenAI API key saved securely.");
      setError(null);
      setApiKey("");
      setShowApiKey(false);
      setReplaceMode(false);
      queryClient.invalidateQueries({ queryKey: ["settings", "openai"] });
    },
    onError: (err) => {
      setMessage(null);
      setApiKey("");
      setError(errorMessage(err, "OpenAI API key could not be saved."));
    },
  });
  const testOpenAI = useMutation({
    mutationFn: () => api.testOpenAIKey(),
    onSuccess: (result) => {
      setMessage(result.success ? "The OpenAI API key was authenticated successfully." : null);
      setError(result.success ? null : result.message);
      queryClient.invalidateQueries({ queryKey: ["settings", "openai"] });
    },
    onError: (err) => {
      setMessage(null);
      setError(errorMessage(err, "OpenAI API key test failed."));
      queryClient.invalidateQueries({ queryKey: ["settings", "openai"] });
    },
  });
  const removeOpenAI = useMutation({
    mutationFn: () => api.removeOpenAIKey(),
    onSuccess: () => {
      setMessage("OpenAI API key removed.");
      setError(null);
      setApiKey("");
      setReplaceMode(false);
      setRemoveDialogOpen(false);
      setRemoveConfirm("");
      queryClient.invalidateQueries({ queryKey: ["settings", "openai"] });
    },
    onError: (err) => {
      setMessage(null);
      setError(errorMessage(err, "OpenAI API key could not be removed."));
    },
  });
  const saveCustomInstructions = useMutation({
    mutationFn: (text: string) => api.saveAIPromptCustomInstructions(text),
    onSuccess: (result) => {
      const text = result.custom_instructions ?? "";
      setCustomInstructions(text);
      setSavedCustomInstructions(text);
      setMessage(
        result.enabled
          ? "Custom AI extraction instructions saved. The AI extraction prompt will be regenerated the next time it is copied or used for PDF extraction."
          : "Custom AI extraction instructions cleared.",
      );
      setError(null);
      queryClient.invalidateQueries({ queryKey: ["settings", "ai-prompt", "custom-instructions"] });
    },
    onError: (err) => {
      setMessage(null);
      setError(errorMessage(err, "Custom AI extraction instructions could not be saved."));
    },
  });
  const clearCustomInstructions = useMutation({
    mutationFn: () => api.clearAIPromptCustomInstructions(),
    onSuccess: (result) => {
      const text = result.custom_instructions ?? "";
      setCustomInstructions(text);
      setSavedCustomInstructions(text);
      setClearInstructionsDialogOpen(false);
      setMessage("Custom AI extraction instructions cleared.");
      setError(null);
      queryClient.invalidateQueries({ queryKey: ["settings", "ai-prompt", "custom-instructions"] });
    },
    onError: (err) => {
      setMessage(null);
      setError(errorMessage(err, "Custom AI extraction instructions could not be cleared."));
    },
  });
  const checkUpdates = useMutation({
    mutationFn: checkForAppUpdate,
    onSuccess: (result) => {
      setUpdateStatus(result);
      setMessage(result.status === "no_update" ? result.message : null);
      setError(result.status === "error" ? result.message : null);
    },
    onError: () => {
      setUpdateStatus({ status: "error", message: "The update check could not be completed. Try again later." });
      setMessage(null);
      setError("The update check could not be completed. Try again later.");
    },
  });
  const installUpdate = useMutation({
    mutationFn: async () => {
      if (!updateStatus?.install) throw new Error("No update is ready to install.");
      await updateStatus.install();
    },
    onError: () => {
      setError("The update could not be installed. Your current version is still available.");
    },
  });

  async function chooseFolder() {
    const selected = await choosePdfStorageDirectory();
    if (selected) setDirectory(selected);
  }

  async function chooseBackupFolder() {
    const selected = await chooseBackupDirectory();
    if (selected) setBackupDirectory(selected);
  }

  return (
    <Stack spacing={3}>
      <Typography variant="h5">System Information</Typography>
      <Alert severity="info">
        Development workflow: PostgreSQL runs locally or through Docker, FastAPI runs separately, and Tauri hosts the React UI.
      </Alert>
      {(storageQuery.isLoading || csvBackupQuery.isLoading || openAIQuery.isLoading || customInstructionsQuery.isLoading || versionQuery.isLoading) && <LinearProgress />}
      {versionQuery.data && (
        <Stack spacing={2}>
          <Typography variant="h6">Application Updates</Typography>
          <Typography>Current version: {versionQuery.data.version}</Typography>
          <Typography>
            Updates are downloaded from draft-tested GitHub Releases after they are published. Install updates only after saving any active record edits.
          </Typography>
          {updateStatus?.status === "available" && (
            <Alert severity="info">
              <Typography>{updateStatus.message}</Typography>
              {updateStatus.body && <Typography variant="body2">{updateStatus.body}</Typography>}
            </Alert>
          )}
          <Stack direction="row" spacing={1} flexWrap="wrap">
            <Button disabled={checkUpdates.isPending} onClick={() => checkUpdates.mutate()}>
              {checkUpdates.isPending ? "Checking..." : "Check for Updates"}
            </Button>
            {updateStatus?.status === "available" && (
              <Button variant="contained" disabled={installUpdate.isPending} onClick={() => installUpdate.mutate()}>
                {installUpdate.isPending ? "Installing..." : "Install Update"}
              </Button>
            )}
          </Stack>
        </Stack>
      )}
      {storageQuery.error && <Alert severity="error">PDF storage settings could not be loaded.</Alert>}
      {csvBackupQuery.error && <Alert severity="error">CSV backup settings could not be loaded.</Alert>}
      {openAIQuery.error && <Alert severity="error">OpenAI API settings could not be loaded.</Alert>}
      {customInstructionsQuery.error && <Alert severity="error">AI custom instructions could not be loaded.</Alert>}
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
      {csvBackupQuery.data && (
        <Stack spacing={2}>
          <Typography variant="h6">CSV Backups</Typography>
          <Typography>Backup location: {csvBackupQuery.data.backup_directory}</Typography>
          <Typography>Last backup: {formatLastBackup(csvBackupQuery.data.last_successful_backup_at)}</Typography>
          <Typography>
            Chrome cannot choose unrestricted local folders, so type or paste the backend-local folder when using Chrome.
          </Typography>
          <TextField
            label="Backup location"
            value={backupDirectory}
            onChange={(event) => setBackupDirectory(event.target.value)}
            fullWidth
          />
          <TextField
            select
            SelectProps={{ native: true }}
            label="Automatic backup frequency"
            value={backupFrequency}
            onChange={(event) => setBackupFrequency(event.target.value)}
            fullWidth
          >
            {Object.entries(csvBackupQuery.data.frequency_options).map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </TextField>
          <Stack direction="row" spacing={1} flexWrap="wrap">
            <Button onClick={() => setBackupDirectory("D:\\Lepto Research Backups")}>Use default location</Button>
            <Button startIcon={<FolderOpenIcon />} disabled={!canChooseFolder} onClick={chooseBackupFolder}>
              Choose Folder
            </Button>
            <Button onClick={() => testCsvBackup.mutate(backupDirectory)}>Test location</Button>
            <Button
              variant="contained"
              startIcon={<SaveIcon />}
              disabled={saveCsvBackupSettings.isPending}
              onClick={() => saveCsvBackupSettings.mutate()}
            >
              Save backup settings
            </Button>
            <Button variant="contained" disabled={runCsvBackup.isPending} onClick={() => runCsvBackup.mutate()}>
              {runCsvBackup.isPending ? "Backing up..." : "Back Up Now"}
            </Button>
          </Stack>
        </Stack>
      )}
      {openAIQuery.data && (
        <Stack spacing={2}>
          <Typography variant="h6">OpenAI API</Typography>
          <Alert severity="info">
            No PDF or record data is sent to OpenAI during API-key configuration or connection testing.
          </Alert>
          {!openAIQuery.data.secure_storage_available && (
            <Alert severity="warning">Secure credential storage is unavailable on this system.</Alert>
          )}
          {openAIQuery.data.warning && <Alert severity="warning">{openAIQuery.data.warning}</Alert>}
          <Typography>Status: {openAIQuery.data.configured ? "Configured" : "Not configured"}</Typography>
          {openAIQuery.data.configured && (
            <>
              <Typography>Key: {openAIQuery.data.masked_key}</Typography>
              <Typography>Last tested: {openAIQuery.data.last_tested_at ? new Date(openAIQuery.data.last_tested_at).toLocaleString() : "Not tested"}</Typography>
              <Typography>Test status: {testStatusLabel(openAIQuery.data.test_status)}</Typography>
              {openAIQuery.data.last_test_error && <Alert severity="warning">{openAIQuery.data.last_test_error}</Alert>}
            </>
          )}
          {(!openAIQuery.data.configured || replaceMode) && (
            <TextField
              label={openAIQuery.data.configured ? "Replacement API key" : "API key"}
              type={showApiKey ? "text" : "password"}
              value={apiKey}
              autoComplete="new-password"
              inputProps={{ autoComplete: "new-password", maxLength: 4096 }}
              helperText="The key is stored securely on this computer and is used only by the backend when communicating with OpenAI."
              onChange={(event) => setApiKey(event.target.value)}
              fullWidth
              InputProps={{
                endAdornment: (
                  <InputAdornment position="end">
                    <IconButton aria-label={showApiKey ? "Hide API key" : "Show API key"} onClick={() => setShowApiKey((current) => !current)} edge="end">
                      {showApiKey ? <VisibilityOffIcon /> : <VisibilityIcon />}
                    </IconButton>
                  </InputAdornment>
                ),
              }}
            />
          )}
          <Stack direction="row" spacing={1} flexWrap="wrap">
            {openAIQuery.data.configured && !replaceMode && (
              <Button onClick={() => setReplaceMode(true)}>Replace API key</Button>
            )}
            {(!openAIQuery.data.configured || replaceMode) && (
              <Button
                variant="contained"
                startIcon={<SaveIcon />}
                disabled={!openAIQuery.data.secure_storage_available || !apiKey.trim() || saveOpenAI.isPending}
                onClick={() => saveOpenAI.mutate(apiKey)}
              >
                {openAIQuery.data.configured ? "Save replacement key" : "Save API key"}
              </Button>
            )}
            {replaceMode && <Button onClick={() => { setReplaceMode(false); setApiKey(""); setShowApiKey(false); }}>Cancel replacement</Button>}
            <Button
              disabled={!openAIQuery.data.configured || testOpenAI.isPending}
              onClick={() => testOpenAI.mutate()}
            >
              Test connection
            </Button>
            {openAIQuery.data.configured && (
              <Button color="error" startIcon={<DeleteForeverIcon />} onClick={() => setRemoveDialogOpen(true)}>
                Remove API key
              </Button>
            )}
          </Stack>
        </Stack>
      )}
      {customInstructionsQuery.data && (
        <Stack spacing={2}>
          <Typography variant="h6">AI Extraction Custom Instructions</Typography>
          <Alert severity="info">
            These instructions are added near the end of the AI extraction prompt, after all fields and allowed values have been defined.
          </Alert>
          <Typography>Status: {customInstructionsQuery.data.enabled ? "Active" : "Not configured"}</Typography>
          <TextField
            label="Custom instructions"
            value={customInstructions}
            onChange={(event) => setCustomInstructions(event.target.value)}
            multiline
            minRows={8}
            fullWidth
            inputProps={{ maxLength: customInstructionsQuery.data.max_length }}
            helperText={`Add general extraction rules, cross-field relationships, or interpretation guidance that cannot be represented by a single field description. ${customInstructions.length}/${customInstructionsQuery.data.max_length} characters.`}
          />
          {customInstructions !== savedCustomInstructions && <Alert severity="warning">You have unsaved custom-instruction changes.</Alert>}
          <Stack direction="row" spacing={1} flexWrap="wrap">
            <Button
              variant="contained"
              startIcon={<SaveIcon />}
              disabled={
                saveCustomInstructions.isPending ||
                customInstructions.length > customInstructionsQuery.data.max_length ||
                customInstructions === savedCustomInstructions
              }
              onClick={() => saveCustomInstructions.mutate(customInstructions)}
            >
              Save instructions
            </Button>
            <Button
              color="error"
              disabled={clearCustomInstructions.isPending || (!customInstructionsQuery.data.enabled && !customInstructions.trim())}
              onClick={() => setClearInstructionsDialogOpen(true)}
            >
              Clear instructions
            </Button>
          </Stack>
        </Stack>
      )}
      <Dialog open={removeDialogOpen} onClose={() => setRemoveDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Remove OpenAI API key</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <Alert severity="warning">AI-assisted features will remain unavailable until another key is configured.</Alert>
            <Typography>Type REMOVE to remove the configured OpenAI API key.</Typography>
            <TextField label="Confirmation text" value={removeConfirm} onChange={(event) => setRemoveConfirm(event.target.value)} />
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setRemoveDialogOpen(false)}>Cancel</Button>
          <Button color="error" variant="contained" disabled={removeConfirm !== "REMOVE" || removeOpenAI.isPending} onClick={() => removeOpenAI.mutate()}>
            Remove API key
          </Button>
        </DialogActions>
      </Dialog>
      <Dialog open={clearInstructionsDialogOpen} onClose={() => setClearInstructionsDialogOpen(false)} maxWidth="sm" fullWidth>
        <DialogTitle>Clear custom instructions</DialogTitle>
        <DialogContent>
          <Stack spacing={2} sx={{ pt: 1 }}>
            <Alert severity="warning">The AI extraction prompt will omit the researcher-specific instructions section after this is cleared.</Alert>
            <Typography>Clear the saved custom AI extraction instructions?</Typography>
          </Stack>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setClearInstructionsDialogOpen(false)}>Cancel</Button>
          <Button color="error" variant="contained" disabled={clearCustomInstructions.isPending} onClick={() => clearCustomInstructions.mutate()}>
            Clear instructions
          </Button>
        </DialogActions>
      </Dialog>
    </Stack>
  );
}

function testStatusLabel(status: string) {
  if (status === "success") return "Successful";
  if (status === "failed") return "Failed";
  if (status === "not_tested") return "Not tested";
  if (status === "secure_storage_unavailable") return "Secure storage unavailable";
  return "Not configured";
}

function formatLastBackup(value?: string | null) {
  return value ? new Date(value).toLocaleString() : "Never";
}

function errorMessage(error: unknown, fallback = "PDF storage settings could not be saved.") {
  const detail = (error as { detail?: unknown })?.detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  if (typeof detail === "string") return detail;
  return fallback;
}
