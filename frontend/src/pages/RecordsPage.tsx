import { useMemo, useState } from "react";
import { Link as RouterLink } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Alert,
  Box,
  Button,
  Checkbox,
  FormControlLabel,
  IconButton,
  LinearProgress,
  Stack,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TablePagination,
  TableRow,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import AddIcon from "@mui/icons-material/Add";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import EditIcon from "@mui/icons-material/Edit";
import RestoreIcon from "@mui/icons-material/Restore";
import VisibilityIcon from "@mui/icons-material/Visibility";
import DownloadIcon from "@mui/icons-material/Download";

import { api } from "../api/client";
import { useFields } from "../api/queries";
import { formatValue } from "../dynamic-fields/valueFormatting";

export function RecordsPage() {
  const queryClient = useQueryClient();
  const [page, setPage] = useState(0);
  const [pageSize, setPageSize] = useState(25);
  const [search, setSearch] = useState("");
  const [includeDeleted, setIncludeDeleted] = useState(false);
  const fieldsQuery = useFields(true);
  const recordsQuery = useQuery({
    queryKey: ["records", page, pageSize, search, includeDeleted],
    queryFn: () => api.records({ page: page + 1, pageSize, search, includeDeleted }),
  });
  const restoreMutation = useMutation({
    mutationFn: api.restoreRecord,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["records"] }),
  });
  const deleteMutation = useMutation({
    mutationFn: api.softDeleteRecord,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["records"] }),
  });

  const tableFields = useMemo(
    () => (fieldsQuery.data ?? []).filter((field) => field.is_active && field.show_in_table),
    [fieldsQuery.data],
  );

  return (
    <Stack spacing={2}>
      <Stack direction={{ xs: "column", md: "row" }} spacing={1} alignItems={{ md: "center" }}>
        <Typography variant="h5" sx={{ flexGrow: 1 }}>
          Research Records
        </Typography>
        <Button component={RouterLink} to="/records/new" variant="contained" startIcon={<AddIcon />}>
          Create Record
        </Button>
        <Button href={api.exportCsvUrl()} startIcon={<DownloadIcon />}>
          Export CSV
        </Button>
      </Stack>
      <Stack direction={{ xs: "column", md: "row" }} spacing={2}>
        <TextField label="Search" value={search} onChange={(event) => setSearch(event.target.value)} sx={{ maxWidth: 420 }} fullWidth />
        <FormControlLabel
          control={<Checkbox checked={includeDeleted} onChange={(event) => setIncludeDeleted(event.target.checked)} />}
          label="Show deleted"
        />
      </Stack>
      {(recordsQuery.isLoading || fieldsQuery.isLoading) && <LinearProgress />}
      {recordsQuery.error && <Alert severity="error">Records could not be loaded.</Alert>}
      <Box sx={{ overflowX: "auto", bgcolor: "background.paper", border: "1px solid", borderColor: "divider" }}>
        <Table size="small">
          <TableHead>
            <TableRow>
              <TableCell>Identifier</TableCell>
              <TableCell>PDF</TableCell>
              {tableFields.map((field) => (
                <TableCell key={field.id}>{field.display_name}</TableCell>
              ))}
              <TableCell align="right">Actions</TableCell>
            </TableRow>
          </TableHead>
          <TableBody>
            {recordsQuery.data?.items.map((record) => (
              <TableRow key={record.id} sx={{ opacity: record.is_deleted ? 0.58 : 1 }}>
                <TableCell>{record.record_identifier}</TableCell>
                <TableCell>{record.pdf_status.status === "available" ? "Available" : record.pdf_status.status === "missing" ? "Missing" : ""}</TableCell>
                {tableFields.map((field) => (
                  <TableCell key={field.id}>{formatValue(field, record.values[field.field_key])}</TableCell>
                ))}
                <TableCell align="right">
                  <Tooltip title="View">
                    <IconButton component={RouterLink} to={`/records/${record.id}`}>
                      <VisibilityIcon />
                    </IconButton>
                  </Tooltip>
                  <Tooltip title="Edit">
                    <IconButton component={RouterLink} to={`/records/${record.id}/edit`}>
                      <EditIcon />
                    </IconButton>
                  </Tooltip>
                  {record.is_deleted ? (
                    <Tooltip title="Restore">
                      <IconButton onClick={() => restoreMutation.mutate(record.id)}>
                        <RestoreIcon />
                      </IconButton>
                    </Tooltip>
                  ) : (
                    <Tooltip title="Soft delete">
                      <IconButton onClick={() => deleteMutation.mutate(record.id)}>
                        <DeleteOutlineIcon />
                      </IconButton>
                    </Tooltip>
                  )}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Box>
      <TablePagination
        component="div"
        count={recordsQuery.data?.total ?? 0}
        page={page}
        rowsPerPage={pageSize}
        onPageChange={(_, next) => setPage(next)}
        onRowsPerPageChange={(event) => {
          setPageSize(Number(event.target.value));
          setPage(0);
        }}
      />
    </Stack>
  );
}
