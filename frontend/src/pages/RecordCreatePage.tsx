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
  Snackbar,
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

interface ExtractedCaseBatch {
  numberOfCases: number;
  cases: Record<string, unknown>[];
  currentCaseIndex: number;
}

interface CaseAdvanceNotice {
  id: number;
  message: string;
  severity: "success" | "info";
}

type CaseAdvanceNoticeInput = Omit<CaseAdvanceNotice, "id">;

export function RecordCreatePage() {
  const navigate = useNavigate();
  const fieldsQuery = useFields(false);
  const descriptionStatus = useDescriptionStatus();
  const openAIStatus = useQuery({ queryKey: ["settings", "openai", "status"], queryFn: api.openAIStatus });
  const formRef = useRef<DynamicRecordFormHandle | null>(null);
  const caseAdvanceNoticeIdRef = useRef(0);
  const [selectedPdf, setSelectedPdf] = useState<File | null>(null);
  const [extractionResult, setExtractionResult] = useState<RecordExtractionResult | null>(null);
  const [extractionError, setExtractionError] = useState<string | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [appliedSummary, setAppliedSummary] = useState<string | null>(null);
  const [conflictValues, setConflictValues] = useState<Record<string, unknown> | null>(null);
  const [conflictCount, setConflictCount] = useState(0);
  const [extractedBatch, setExtractedBatch] = useState<ExtractedCaseBatch | null>(null);
  const [multipleCasesDialogOpen, setMultipleCasesDialogOpen] = useState(false);
  const [zeroCasesDialogOpen, setZeroCasesDialogOpen] = useState(false);
  const [caseAdvanceNotice, setCaseAdvanceNotice] = useState<CaseAdvanceNotice | null>(null);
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
      setSaveError(null);
      setCaseAdvanceNotice(null);
      setAppliedSummary(null);
      setExtractedBatch(null);
      setMultipleCasesDialogOpen(false);
      setZeroCasesDialogOpen(false);
      setConflictValues(null);
      setConflictCount(0);
    },
    onSuccess: (result) => {
      setExtractionResult(result);
      if (result.number_of_cases === 0) {
        setExtractedBatch(null);
        setZeroCasesDialogOpen(true);
        setAppliedSummary(null);
        return;
      }
      if (result.number_of_cases === 1) {
        setExtractedBatch(null);
        loadExtractedCase(result.cases[0] ?? {}, { preserveDirty: true });
        return;
      }
      setExtractedBatch({
        numberOfCases: result.number_of_cases,
        cases: result.cases,
        currentCaseIndex: 0,
      });
      setMultipleCasesDialogOpen(true);
    },
    onError: (error) => {
      setExtractionError(errorMessage(error));
    },
  });

  const isMultiCaseReview = extractedBatch !== null && extractedBatch.numberOfCases > 1;
  const isLastExtractedCase = !isMultiCaseReview || extractedBatch.currentCaseIndex === extractedBatch.numberOfCases - 1;
  const currentCaseLabel = isMultiCaseReview
    ? `Case ${extractedBatch.currentCaseIndex + 1} of ${extractedBatch.numberOfCases}`
    : null;

  async function create(values: FieldValueInput[], options: { navigateAfterSave: boolean }) {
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
      } catch (error) {
        if (!options.navigateAfterSave) {
          throw error;
        }
        navigate(`/records/${record.id}`, {
          state: {
            pdfWarning:
              "The record was created, but the selected PDF could not be stored. You can choose it again from this page.",
          },
        });
        return;
      }
    }
    if (options.navigateAfterSave) {
      setExtractedBatch(null);
      navigate(`/records/${record.id}`);
    }
  }

  function selectPdf(file: File | null) {
    if (file) {
      resetAIExtractionWorkflowForNewPdf();
    }
    setSelectedPdf(file);
    if (file) {
      setExtractionError(null);
      setSaveError(null);
    }
  }

  function resetAIExtractionWorkflowForNewPdf() {
    setExtractionResult(null);
    setExtractedBatch(null);
    setMultipleCasesDialogOpen(false);
    setZeroCasesDialogOpen(false);
    setCaseAdvanceNotice(null);
    setAppliedSummary(null);
    setConflictValues(null);
    setConflictCount(0);
    formRef.current?.resetToValues();
  }

  function loadExtractedCase(values: Record<string, unknown>, options: { preserveDirty: boolean }) {
    if (options.preserveDirty) {
      applyExtractionResult(values, true);
      return;
    }
    formRef.current?.resetToValues(values);
    setConflictValues(null);
    setConflictCount(0);
    const populated = Object.values(values).filter((value) => value !== null && value !== undefined && value !== "").length;
    setAppliedSummary(`AI suggestions applied for review. ${populated} field values were inserted.`);
  }

  function loadFirstExtractedCase() {
    if (!extractedBatch) return;
    setMultipleCasesDialogOpen(false);
    loadExtractedCase(extractedBatch.cases[0] ?? {}, { preserveDirty: false });
  }

  function advanceToNextCase(notice?: CaseAdvanceNoticeInput) {
    if (!extractedBatch) return false;
    const nextIndex = extractedBatch.currentCaseIndex + 1;
    if (nextIndex >= extractedBatch.numberOfCases) return false;
    const nextBatch = { ...extractedBatch, currentCaseIndex: nextIndex };
    setExtractedBatch(nextBatch);
    setSaveError(null);
    setExtractionError(null);
    loadExtractedCase(nextBatch.cases[nextIndex] ?? {}, { preserveDirty: false });
    scrollCreateRecordToTop();
    if (notice) {
      caseAdvanceNoticeIdRef.current += 1;
      setCaseAdvanceNotice({ ...notice, id: caseAdvanceNoticeIdRef.current });
    }
    return true;
  }

  async function handleSubmit(values: FieldValueInput[]) {
    setSaveError(null);
    try {
      if (isMultiCaseReview && !isLastExtractedCase) {
        const savedCaseNumber = extractedBatch.currentCaseIndex + 1;
        await create(values, { navigateAfterSave: false });
        advanceToNextCase({ message: `Case ${savedCaseNumber} saved`, severity: "success" });
        return;
      }
      await create(values, { navigateAfterSave: true });
    } catch (error) {
      if (Array.isArray((error as { detail?: unknown }).detail)) {
        throw error;
      }
      setSaveError(errorMessage(error, "The record could not be saved. Please try again."));
    }
  }

  function discardAndNext() {
    if (!extractedBatch) return;
    const discardedCaseNumber = extractedBatch.currentCaseIndex + 1;
    advanceToNextCase({ message: `Case ${discardedCaseNumber} discarded`, severity: "info" });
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
        {currentCaseLabel && <Chip size="small" label={currentCaseLabel} color="primary" variant="outlined" />}
        {appliedSummary && <Alert severity="success">{appliedSummary}</Alert>}
        {extractionResult?.warnings.length ? (
          <Alert severity="warning">
            AI extraction completed with {extractionResult.warnings.length} warning
            {extractionResult.warnings.length === 1 ? "" : "s"}. Review the suggested values before saving.
          </Alert>
        ) : null}
        {extractionError && <Alert severity="error">{extractionError}</Alert>}
        {saveError && <Alert severity="error">{saveError}</Alert>}
      </Stack>
      {(fieldsQuery.isLoading || openAIStatus.isLoading || descriptionStatus.isLoading) && <LinearProgress />}
      {fieldsQuery.error && <Alert severity="error">Metadata could not be loaded.</Alert>}
      {fieldsQuery.data && (
        <DynamicRecordForm
          ref={formRef}
          fields={fieldsQuery.data}
          submitLabel={isMultiCaseReview && !isLastExtractedCase ? "Save and Next" : "Save"}
          onSubmit={handleSubmit}
        />
      )}
      {isMultiCaseReview && !isLastExtractedCase && (
        <Button color="warning" variant="outlined" disabled={mutation.isPending} onClick={discardAndNext} sx={{ alignSelf: "flex-start" }}>
          Discard and Next
        </Button>
      )}
      <Dialog open={zeroCasesDialogOpen} onClose={() => setZeroCasesDialogOpen(false)}>
        <DialogTitle>No cases found</DialogTitle>
        <DialogContent>
          <Typography>No patient cases were found in this source. Please confirm that the correct PDF was selected.</Typography>
        </DialogContent>
        <DialogActions>
          <Button variant="contained" onClick={() => setZeroCasesDialogOpen(false)}>
            Close
          </Button>
        </DialogActions>
      </Dialog>
      <Dialog open={multipleCasesDialogOpen} onClose={loadFirstExtractedCase}>
        <DialogTitle>Multiple cases found</DialogTitle>
        <DialogContent>
          <Typography>
            {extractedBatch?.numberOfCases ?? 0} cases were found in this source. Please review them separately before saving.
          </Typography>
        </DialogContent>
        <DialogActions>
          <Button variant="contained" onClick={loadFirstExtractedCase}>
            Continue
          </Button>
        </DialogActions>
      </Dialog>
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
      <Snackbar
        key={caseAdvanceNotice?.id ?? "case-advance-notice"}
        open={Boolean(caseAdvanceNotice)}
        autoHideDuration={3000}
        onClose={(_, reason) => {
          if (reason === "clickaway") return;
          setCaseAdvanceNotice(null);
        }}
        anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
        message={caseAdvanceNotice?.message}
        ContentProps={{
          role: "status",
          "aria-live": "polite",
          sx: { bgcolor: caseAdvanceNotice?.severity === "success" ? "success.main" : "info.main" },
        }}
      />
    </Stack>
  );
}

function formatBytes(value: number) {
  if (value < 1024) return `${value} bytes`;
  if (value < 1024 * 1024) return `${Math.round(value / 1024)} KB`;
  return `${(value / (1024 * 1024)).toFixed(1)} MB`;
}

function errorMessage(error: unknown, fallback = "AI extraction could not be completed safely.") {
  const detail = (error as { detail?: unknown })?.detail;
  if (detail && typeof detail === "object" && "message" in detail) {
    return String((detail as { message: unknown }).message);
  }
  if (typeof detail === "string") return detail;
  return fallback;
}

function clientExtractionId() {
  return typeof crypto !== "undefined" && "randomUUID" in crypto
    ? crypto.randomUUID()
    : `extract-${Date.now()}-${Math.random().toString(16).slice(2)}`;
}

function scrollCreateRecordToTop() {
  window.scrollTo({ top: 0, behavior: "smooth" });
}
