import { Alert, Box, LinearProgress, Stack, Typography } from "@mui/material";

import { useFieldGroups } from "../api/queries";

export function FieldGroupsPage() {
  const groups = useFieldGroups();
  return (
    <Stack spacing={2}>
      <Typography variant="h5">Manage Field Groups</Typography>
      {groups.isLoading && <LinearProgress />}
      {groups.error && <Alert severity="error">Field groups could not be loaded.</Alert>}
      {groups.data?.map((group) => (
        <Box key={group.id} sx={{ p: 2, bgcolor: "background.paper", border: "1px solid", borderColor: "divider" }}>
          <Typography variant="subtitle1">{group.display_name}</Typography>
          <Typography variant="body2" color="text.secondary">
            {group.group_key} · order {group.display_order} · {group.is_active ? "active" : "inactive"}
          </Typography>
          {group.description && <Typography variant="body2">{group.description}</Typography>}
        </Box>
      ))}
    </Stack>
  );
}
