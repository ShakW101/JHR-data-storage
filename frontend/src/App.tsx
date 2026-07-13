import { Link as RouterLink, Navigate, Route, Routes } from "react-router-dom";
import { AppBar, Box, Button, Container, Toolbar, Typography } from "@mui/material";
import TableRowsIcon from "@mui/icons-material/TableRows";
import TuneIcon from "@mui/icons-material/Tune";
import UploadFileIcon from "@mui/icons-material/UploadFile";
import SettingsIcon from "@mui/icons-material/Settings";

import { AuditPage } from "./pages/AuditPage";
import { CsvImportPage } from "./pages/CsvImportPage";
import { FieldGroupsPage } from "./pages/FieldGroupsPage";
import { FieldsPage } from "./pages/FieldsPage";
import { RecordCreatePage } from "./pages/RecordCreatePage";
import { RecordDetailPage } from "./pages/RecordDetailPage";
import { RecordEditPage } from "./pages/RecordEditPage";
import { RecordsPage } from "./pages/RecordsPage";
import { SettingsPage } from "./pages/SettingsPage";

export function App() {
  return (
    <Box>
      <AppBar position="sticky" color="default" elevation={1}>
        <Toolbar sx={{ gap: 1 }}>
          <Typography variant="h6" sx={{ flexGrow: 1 }}>
            JHR Record Manager
          </Typography>
          <Button component={RouterLink} to="/records" startIcon={<TableRowsIcon />}>
            Records
          </Button>
          <Button component={RouterLink} to="/fields" startIcon={<TuneIcon />}>
            Fields
          </Button>
          <Button component={RouterLink} to="/field-groups" startIcon={<TuneIcon />}>
            Groups
          </Button>
          <Button component={RouterLink} to="/csv-import" startIcon={<UploadFileIcon />}>
            CSV
          </Button>
          <Button component={RouterLink} to="/settings" startIcon={<SettingsIcon />}>
            Settings
          </Button>
        </Toolbar>
      </AppBar>
      <Container maxWidth="xl" sx={{ py: 3 }}>
        <Routes>
          <Route path="/" element={<Navigate to="/records" replace />} />
          <Route path="/records" element={<RecordsPage />} />
          <Route path="/records/new" element={<RecordCreatePage />} />
          <Route path="/records/:id" element={<RecordDetailPage />} />
          <Route path="/records/:id/edit" element={<RecordEditPage />} />
          <Route path="/records/:id/audit" element={<AuditPage />} />
          <Route path="/fields" element={<FieldsPage />} />
          <Route path="/field-groups" element={<FieldGroupsPage />} />
          <Route path="/csv-import" element={<CsvImportPage />} />
          <Route path="/settings" element={<SettingsPage />} />
        </Routes>
      </Container>
    </Box>
  );
}
