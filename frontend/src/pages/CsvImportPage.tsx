import { Alert, Button, Stack, Typography } from "@mui/material";
import UploadFileIcon from "@mui/icons-material/UploadFile";

export function CsvImportPage() {
  return (
    <Stack spacing={2}>
      <Typography variant="h5">CSV Import</Typography>
      <Alert severity="info">
        Version 1 includes the idempotent seed importer and CSV export endpoint. The interactive mapping workflow is scaffolded here for the
        desktop UI and should be expanded before accepting arbitrary future imports.
      </Alert>
      <Button variant="outlined" startIcon={<UploadFileIcon />} disabled>
        Select CSV
      </Button>
    </Stack>
  );
}
