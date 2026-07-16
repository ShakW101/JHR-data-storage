import { ChangeEvent, useRef, useState } from "react";
import { Alert, Button, Stack, Typography } from "@mui/material";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import FolderOpenIcon from "@mui/icons-material/FolderOpen";
import PictureAsPdfIcon from "@mui/icons-material/PictureAsPdf";

import type { PdfStatus } from "../types/records";

interface Props {
  recordIdentifier?: string;
  status?: PdfStatus;
  selectedFile?: File | null;
  onSelectedFileChange?: (file: File | null) => void;
  onStore?: (file: File) => Promise<void>;
  onRemove?: () => Promise<void>;
  onOpen?: () => void;
  selectedRemoveLabel?: string;
}

export function PdfControls({
  recordIdentifier,
  status,
  selectedFile: controlledFile,
  onSelectedFileChange,
  onStore,
  onRemove,
  onOpen,
  selectedRemoveLabel = "Cancel selection",
}: Props) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const chooseButtonRef = useRef<HTMLButtonElement | null>(null);
  const storingRef = useRef(false);
  const [localFile, setLocalFile] = useState<File | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isStoring, setIsStoring] = useState(false);
  const selectedFile = controlledFile !== undefined ? controlledFile : localFile;
  const hasStoredPdf = Boolean(status?.managed_filename);
  const isMissing = status?.status === "missing" || (hasStoredPdf && !status?.exists);

  function setSelected(file: File | null, resetFeedback = true) {
    if (resetFeedback) {
      setMessage(null);
      setError(null);
    }
    if (controlledFile === undefined) setLocalFile(file);
    onSelectedFileChange?.(file);
  }

  async function handleFileChange(event: ChangeEvent<HTMLInputElement>) {
    const file = event.target.files?.[0] ?? null;
    if (!file) return;
    if (storingRef.current) {
      event.target.value = "";
      return;
    }
    if (!isPdfFile(file)) {
      setSelected(null);
      setError("Choose a PDF file.");
      event.target.value = "";
      chooseButtonRef.current?.focus();
      return;
    }
    setSelected(file);
    if (onStore) {
      await storeSelected(file);
    }
  }

  async function storeSelected(file: File) {
    if (!onStore || storingRef.current) return;
    if (hasStoredPdf) {
      const ok = window.confirm(
        `Replace the stored PDF${recordIdentifier ? ` for ${recordIdentifier}` : ""}?\n\nThe current stored copy will be replaced after the newly selected PDF is validated and stored successfully. The original source files will not be changed.`,
      );
      if (!ok) {
        clearSelectedFile();
        chooseButtonRef.current?.focus();
        return;
      }
    }
    storingRef.current = true;
    setIsStoring(true);
    setError(null);
    setMessage(null);
    try {
      await onStore(file);
      clearSelectedFile();
      setMessage("PDF stored successfully.");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      storingRef.current = false;
      setIsStoring(false);
      clearSelectedFile(false);
      chooseButtonRef.current?.focus();
    }
  }

  async function removeStored() {
    if (!onRemove || isStoring) return;
    const ok = window.confirm(
      `Remove the stored PDF${recordIdentifier ? ` for ${recordIdentifier}` : ""}?\n\nThis removes the managed copy stored by the application. It does not affect the original source file.`,
    );
    if (!ok) return;
    setError(null);
    setMessage(null);
    try {
      await onRemove();
      setMessage("Stored PDF removed.");
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  function clearSelectedFile(resetFeedback = true) {
    setSelected(null, resetFeedback);
    if (inputRef.current) inputRef.current.value = "";
  }

  return (
    <Stack spacing={1}>
      <input
        ref={inputRef}
        type="file"
        accept="application/pdf,.pdf"
        aria-label="Choose PDF file"
        disabled={isStoring}
        style={{ display: "none" }}
        onChange={handleFileChange}
      />
      <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
        <Button
          ref={chooseButtonRef}
          variant="outlined"
          startIcon={<FolderOpenIcon />}
          disabled={isStoring}
          onClick={() => inputRef.current?.click()}
        >
          {hasStoredPdf ? "Replace PDF" : "Choose PDF"}
        </Button>
        {selectedFile && !onStore && (
          <Button
            variant="text"
            onClick={() => {
              clearSelectedFile();
              chooseButtonRef.current?.focus();
            }}
          >
            {selectedRemoveLabel}
          </Button>
        )}
        <Button variant="outlined" startIcon={<PictureAsPdfIcon />} disabled={!hasStoredPdf || isMissing || isStoring} onClick={onOpen}>
          Open PDF
        </Button>
        <Button variant="text" color="error" startIcon={<DeleteOutlineIcon />} disabled={!hasStoredPdf || isStoring} onClick={removeStored}>
          Remove PDF
        </Button>
      </Stack>
      {selectedFile && <Typography variant="body2">Selected filename: {selectedFile.name}</Typography>}
      {isStoring && (
        <Alert severity="info" role="status" aria-live="polite">
          Storing PDF...
        </Alert>
      )}
      {status?.managed_filename && <Typography variant="body2">Stored filename: {status.managed_filename}</Typography>}
      {status?.original_filename && <Typography variant="body2">Original filename: {status.original_filename}</Typography>}
      {status?.stored_at && <Typography variant="body2">Date stored: {new Date(status.stored_at).toLocaleString()}</Typography>}
      {status?.file_size_bytes != null && <Typography variant="body2">File size: {formatBytes(status.file_size_bytes)}</Typography>}
      {isMissing && <Alert severity="warning">The stored PDF could not be found. Choose the PDF again to restore it.</Alert>}
      {message && <Alert severity="success">{message}</Alert>}
      {error && <Alert severity="error">{error}</Alert>}
    </Stack>
  );
}

function isPdfFile(file: File) {
  const hasPdfName = file.name.toLowerCase().endsWith(".pdf");
  const hasPdfType = !file.type || file.type === "application/pdf" || file.type === "application/x-pdf" || file.type === "application/octet-stream";
  return hasPdfName && hasPdfType;
}

function formatBytes(value: number) {
  if (value < 1024) return `${value} bytes`;
  if (value < 1024 * 1024) return `${Math.round(value / 1024)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function errorMessage(error: unknown) {
  const detail = (error as { detail?: unknown })?.detail;
  if (detail && typeof detail === "object" && "message" in detail) return String((detail as { message: unknown }).message);
  if (typeof detail === "string") return detail;
  return "The selected PDF could not be stored.";
}
