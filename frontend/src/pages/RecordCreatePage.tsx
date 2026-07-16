import { useNavigate } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import {
  Alert,
  Button,
  Chip,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  LinearProgress,
  Stack,
  Tooltip,
  Typography,
} from "@mui/material";
import AutoAwesomeIcon from "@mui/icons-material/AutoAwesome";
import { useRef, useState } from "react";

import { api } from "../api/client";
import { PdfControls } from "../components/PdfControls";
import { useDescriptionStatus, useFields } from "../api/queries";
import { DynamicRecordForm, type DynamicRecordFormHandle } from "../dynamic-fields/DynamicRecordForm";
import type { FieldValueInput, RecordExtractionResult } from "../types/records";

export function RecordCreatePage() {
  const navigate = useNavigate();
  const fieldsQuery = useFields(false);
  const descriptionStatus = useDescriptionStatus();
  const openAIStatus = useQuery({ queryKey: ["settings", "openai", "status"], queryFn: api.openAIStatus });
  const formRef = useRef<DynamicRecordFormHandle | null>(null);
  const [selectedPdf, setSelectedPdf] = useState<File | null>(null);
  const [extractionResult, setExtractionResult] = useState<RecordExtractionResult | null>(null);
  const [extractionError, setExtractionError] = useState<string | null>(null);
  const [appliedSummary, setAppliedSummary] = useState<string | null>(null);
  const [conflictValues, setConflictValues] = useState<Record<string, unknown> | null>(null);
  const [conflictCount, setConflictCount] = useState(0);
  const mutation = useMutation({
    mutationFn: (payload: {
      values: FieldValueInput[];
      aiContext?: { ai_prompt_sha256: string; ai_metadata_revision: number; ai_model: string };
    }) => api.createRecord(payload.values, payload.aiContext),
  });
  const extraction = useMutation({
    mutationFn: async (file: File) => api.extractRecordFromPdf(file, clientExtractionId()),
    onMutate: () => {
      setExtractionError(null);
      setAppliedSummary(null);
    },
    onSuccess: (result) => {
      setExtractionResult(result);
      applyExtractionResult(result.values, true);
    },
    onError: (error) => {
      setExtractionError(errorMessage(error));
    },
  });

  async function create(values: FieldValueInput[]) {
    const aiContext = extractionResult
      ? {
          ai_prompt_sha256: extractionResult.prompt_sha256,
          ai_metadata_revision: extractionResult.metadata_revision,
          ai_model: extractionResult.model,
        }
      : undefined;
    const record = await mutation.mutateAsync({ values, aiContext });
    if (selectedPdf) {
      try {
        await api.storePdf(record.id, selectedPdf);
      } catch {
        navigate(`/records/${record.id}`, {
          state: {
            pdfWarning:
              "The record was created, but the selected PDF could not be stored. You can choose it again from this page.",
          },
        });
        return;
      }
    }
    navigate(`/records/${record.id}`);
  }

  function selectPdf(file: File | null) {
    setSelectedPdf(file);
    setExtractionResult(null);
    setExtractionError(null);
    setAppliedSummary(null);
    setConflictValues(null);
    setConflictCount(0);
  }

  function applyExtractionResult(values: Record<string, unknown>, preserveDirty: boolean) {
    const applied = formRef.current?.applyFieldValues(values, { preserveDirty });
    const populated = Object.values(values).filter((value) => value !== null && value !== undefined && value !== "").length;
    if (preserveDirty && applied?.skipped.length) {
      setConflictValues(values);
      setConflictCount(applied.skipped.length);
    }
    setAppliedSummary(
      `AI suggestions applied for review. ${applied?.applied.length ?? populated} field values were inserted${
        applied?.skipped.length && preserveDirty ? ` and ${applied.skipped.length} manually edited values were preserved` : ""
      }.`,
    );
  }

  function replaceConflictValues() {
    if (conflictValues) {
      applyExtractionResult(conflictValues, false);
    }
    setConflictValues(null);
    setConflictCount(0);
  }

  const metadataIncomplete = descriptionStatus.data ? !descriptionStatus.data.is_complete : false;
  const extractionDisabledReason =
    !selectedPdf
      ? "Choose a PDF before using AI extraction."
      : openAIStatus.data && !openAIStatus.data.secure_storage_available
        ? "Secure credential storage is unavailable on this system."
        : openAIStatus.data && !openAIStatus.data.configured
          ? "Configure an OpenAI API key in Settings before using AI extraction."
          : metadataIncomplete
            ? "AI extraction is unavailable because some active metadata descriptions are incomplete."
            : mutation.isPending
              ? "Wait until the record has finished saving."
              : null;
  const canExtract = Boolean(selectedPdf) && !extractionDisabledReason && !extraction.isPending;

  return (
    <Stack spacing={2}>
      <Typography variant="h5">Create Record</Typography>
      <Stack spacing={1}>
        <PdfControls selectedFile={selectedPdf} onSelectedFileChange={selectPdf} selectedRemoveLabel="Remove PDF" />
        {selectedPdf && (
          <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
            <Typography variant="body2">Size: {formatBytes(selectedPdf.size)}</Typography>
            <Chip size="small" label="Ready for AI extraction" color="success" variant="outlined" />
          </Stack>
        )}
        {openAIStatus.data && !openAIStatus.data.configured && (
          <Alert severity="info">Configure an OpenAI API key in Settings before using AI extraction.</Alert>
        )}
        {metadataIncomplete && (
          <Alert severity="warning">AI extraction is unavailable because some active metadata descriptions are incomplete.</Alert>
        )}
        <Tooltip title={extractionDisabledReason ?? "Analyse the selected PDF and suggest values for this record."}>
          <span>
            <Button
              variant="contained"
              startIcon={<AutoAwesomeIcon />}
              disabled={!canExtract}
              onClick={() => selectedPdf && extraction.mutate(selectedPdf)}
            >
              {extraction.isPending ? "Extracting..." : "Extract Data with AI"}
            </Button>
          </span>
        </Tooltip>
        {extraction.isPending && <LinearProgress />}
        {appliedSummary && <Alert severity="success">{appliedSummary}</Alert>}
        {extractionResult?.warnings.length ? (
          <Alert severity="warning">
            AI extraction completed with {extractionResult.warnings.length} warning
            {extractionResult.warnings.length === 1 ? "" : "s"}. Review the suggested values before saving.
          </Alert>
        ) : null}
        {extractionError && <Alert severity="error">{extractionError}</Alert>}
      </Stack>
      {(fieldsQuery.isLoading || openAIStatus.isLoading || descriptionStatus.isLoading) && <LinearProgress />}
      {fieldsQuery.error && <Alert severity="error">Metadata could not be loaded.</Alert>}
      {fieldsQuery.data && (
        <DynamicRecordForm
          ref={formRef}
          fields={fieldsQuery.data}
          onSubmit={async (values) => {
            await create(values);
          }}
        />
      )}
      <Dialog open={Boolean(conflictValues)} onClose={() => setConflictValues(null)}>
        <DialogTitle>Review AI Suggestions</DialogTitle>
        <DialogContent>
          <Typography>
            AI extraction found values for {conflictCount} field{conflictCount === 1 ? "" : "s"} that already contain
            manually entered data. Current values were preserved.
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setConflictValues(null)}>Keep My Current Values</Button>
          <Button variant="contained" onClick={replaceConflictValues}>
            Replace with AI Suggestions
          </Button>
        </DialogActions>
      </Dialog>
    </Stack>
  );
}

function formatBytes(value: number) {
  if (value < 1024) return `${value} bytes`;
  if (value < 1024 * 1024) return `${Math.round(value / 1024)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function errorMessage(error: unknown) {
  const detail = (error as { detail?: unknown })?.detail;
  if (detail && typeof detail === "object" && "message" in detail) {
    return String((detail as { message: unknown }).message);
  }
  if (typeof detail === "string") return detail;
  return "AI extraction could not be completed safely.";
}

function clientExtractionId() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `extract-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}
