import { useEffect, useState } from "react";
import { Alert, Button, Stack, Typography } from "@mui/material";
import DeleteOutlineIcon from "@mui/icons-material/DeleteOutline";
import FolderOpenIcon from "@mui/icons-material/FolderOpen";
import PictureAsPdfIcon from "@mui/icons-material/PictureAsPdf";

import { choosePdf, openPdf, pathExists } from "../tauri/pdf";

interface Props {
  path?: string | null;
  onChoose: (path: string) => Promise<void>;
  onClear: () => Promise<void>;
}

export function PdfControls({ path, onChoose, onClear }: Props) {
  const [exists, setExists] = useState<boolean | null>(null);

  useEffect(() => {
    if (!path) {
      setExists(null);
      return;
    }
    pathExists(path).then(setExists).catch(() => setExists(false));
  }, [path]);

  async function selectPdf() {
    const selected = await choosePdf();
    if (selected) await onChoose(selected);
  }

  return (
    <Stack spacing={1}>
      <Stack direction="row" spacing={1} alignItems="center" flexWrap="wrap">
        <Button variant="outlined" startIcon={<FolderOpenIcon />} onClick={selectPdf}>
          {path ? "Replace PDF" : "Choose PDF"}
        </Button>
        <Button variant="outlined" startIcon={<PictureAsPdfIcon />} disabled={!path || exists === false} onClick={() => path && openPdf(path)}>
          Open PDF
        </Button>
        <Button variant="text" color="error" startIcon={<DeleteOutlineIcon />} disabled={!path} onClick={onClear}>
          Clear
        </Button>
      </Stack>
      {path && <Typography variant="body2">{path}</Typography>}
      {path && exists === false && <Alert severity="warning">The saved PDF path is missing or inaccessible.</Alert>}
    </Stack>
  );
}
