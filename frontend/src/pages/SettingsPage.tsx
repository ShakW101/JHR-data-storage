import { Alert, Stack, Typography } from "@mui/material";

export function SettingsPage() {
  return (
    <Stack spacing={2}>
      <Typography variant="h5">System Information</Typography>
      <Alert severity="info">
        Development workflow: PostgreSQL runs locally or through Docker, FastAPI runs separately, and Tauri hosts the React UI.
      </Alert>
    </Stack>
  );
}
