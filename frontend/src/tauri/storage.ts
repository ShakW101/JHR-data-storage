import { invoke } from "@tauri-apps/api/core";

export function isTauriRuntime(): boolean {
  return typeof window !== "undefined" && "__TAURI_INTERNALS__" in window;
}

export async function choosePdfStorageDirectory(): Promise<string | null> {
  if (!isTauriRuntime()) return null;
  return invoke<string | null>("choose_pdf_storage_directory");
}

export async function chooseBackupDirectory(): Promise<string | null> {
  if (!isTauriRuntime()) return null;
  return invoke<string | null>("choose_backup_directory");
}
