use std::path::Path;

use tauri_plugin_dialog::DialogExt;

#[tauri::command]
async fn choose_pdf(app: tauri::AppHandle) -> Result<Option<String>, String> {
    let file = app
        .dialog()
        .file()
        .add_filter("PDF files", &["pdf"])
        .blocking_pick_file();
    Ok(file.map(|path| path.to_string()))
}

#[tauri::command]
fn path_exists(path: String) -> bool {
    Path::new(&path).is_file()
}

#[tauri::command]
fn open_pdf(path: String) -> Result<(), String> {
    let path_ref = Path::new(&path);
    if !path_ref.is_file() {
        return Err("The saved PDF path is missing or inaccessible.".to_string());
    }
    tauri_plugin_opener::open_path(path, None::<&str>).map_err(|err| err.to_string())
}

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_dialog::init())
        .plugin(tauri_plugin_opener::init())
        .invoke_handler(tauri::generate_handler![choose_pdf, path_exists, open_pdf])
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}

fn main() {
    run();
}
