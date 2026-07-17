use tauri_plugin_dialog::DialogExt;

#[tauri::command]
async fn choose_pdf_storage_directory(app: tauri::AppHandle) -> Result<Option<String>, String> {
    choose_directory(app).await
}

#[tauri::command]
async fn choose_backup_directory(app: tauri::AppHandle) -> Result<Option<String>, String> {
    choose_directory(app).await
}

async fn choose_directory(app: tauri::AppHandle) -> Result<Option<String>, String> {
    let folder = app
        .dialog()
        .file()
        .blocking_pick_folder();
    Ok(folder.map(|path| path.to_string()))
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .invoke_handler(tauri::generate_handler![choose_pdf_storage_directory, choose_backup_directory])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}
