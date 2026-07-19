import { isTauriRuntime } from "./storage";

export interface UpdateStatus {
  status: "unavailable" | "idle" | "no_update" | "available" | "installed" | "error";
  version?: string;
  body?: string;
  message: string;
  install?: () => Promise<void>;
}

export async function checkForAppUpdate(): Promise<UpdateStatus> {
  if (!isTauriRuntime()) {
    return {
      status: "unavailable",
      message: "Desktop updates are available in the installed Tauri application.",
    };
  }
  try {
    const updater = await import("@tauri-apps/plugin-updater");
    const update = await updater.check();
    if (!update) {
      return { status: "no_update", message: "Lepto Research Manager is up to date." };
    }
    return {
      status: "available",
      version: update.version,
      body: update.body ?? "",
      message: `Update available: version ${update.version}`,
      install: async () => {
        await update.downloadAndInstall();
        const process = await import("@tauri-apps/plugin-process");
        await process.relaunch();
      },
    };
  } catch {
    return {
      status: "error",
      message: "The update check could not be completed. Try again later.",
    };
  }
}
