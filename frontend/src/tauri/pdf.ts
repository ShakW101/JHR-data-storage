import { invoke } from "@tauri-apps/api/core";

export async function choosePdf(): Promise<string | null> {
  return invoke<string | null>("choose_pdf");
}

export async function openPdf(path: string): Promise<void> {
  await invoke("open_pdf", { path });
}

export async function pathExists(path: string): Promise<boolean> {
  return invoke<boolean>("path_exists", { path });
}
