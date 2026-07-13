import { useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Alert, LinearProgress, Stack, Table, TableBody, TableCell, TableHead, TableRow, Typography } from "@mui/material";

import { api } from "../api/client";

export function AuditPage() {
  const { id = "" } = useParams();
  const audit = useQuery({ queryKey: ["audit", id], queryFn: () => api.audit(id), enabled: Boolean(id) });
  return (
    <Stack spacing={2}>
      <Typography variant="h5">Audit History</Typography>
      {audit.isLoading && <LinearProgress />}
      {audit.error && <Alert severity="error">Audit history could not be loaded.</Alert>}
      <Table size="small">
        <TableHead>
          <TableRow>
            <TableCell>Time</TableCell>
            <TableCell>Action</TableCell>
            <TableCell>Old</TableCell>
            <TableCell>New</TableCell>
            <TableCell>Source</TableCell>
          </TableRow>
        </TableHead>
        <TableBody>
          {audit.data?.map((item) => (
            <TableRow key={item.id}>
              <TableCell>{new Date(item.changed_at).toLocaleString()}</TableCell>
              <TableCell>{item.action}</TableCell>
              <TableCell>{JSON.stringify(item.old_value_json?.value ?? "")}</TableCell>
              <TableCell>{JSON.stringify(item.new_value_json?.value ?? "")}</TableCell>
              <TableCell>{item.change_source}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </Stack>
  );
}
