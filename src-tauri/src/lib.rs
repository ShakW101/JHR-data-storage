use std::sync::Mutex;

use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};
use tauri_plugin_dialog::DialogExt;
use tauri_plugin_shell::process::CommandChild;

#[cfg(not(debug_assertions))]
use std::io::{Read, Write};
#[cfg(not(debug_assertions))]
use std::net::{TcpStream, ToSocketAddrs};
#[cfg(not(debug_assertions))]
use std::thread;
#[cfg(not(debug_assertions))]
use std::time::Duration;
#[cfg(not(debug_assertions))]
use tauri_plugin_shell::process::CommandEvent;
#[cfg(not(debug_assertions))]
use tauri_plugin_shell::ShellExt;
#[cfg(not(debug_assertions))]
use tauri_plugin_dialog::{MessageDialogButtons, MessageDialogKind};

#[cfg(not(debug_assertions))]
const BACKEND_HOST: &str = "127.0.0.1";
#[cfg(not(debug_assertions))]
const BACKEND_PORT: u16 = 18765;
#[cfg(not(debug_assertions))]
const BACKEND_HEALTH_PATH: &str = "/health";

struct BackendSidecar {
    child: Mutex<Option<CommandChild>>,
}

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
        .plugin(tauri_plugin_process::init())
        .plugin(tauri_plugin_shell::init())
        .plugin(tauri_plugin_updater::Builder::new().build())
        .plugin(tauri_plugin_single_instance::init(|app, _args, _cwd| {
            if let Some(window) = app.get_webview_window("main") {
                let _ = window.show();
                let _ = window.set_focus();
            }
        }))
        .manage(BackendSidecar {
            child: Mutex::new(None),
        })
        .setup(|app| {
            ensure_main_window(app.handle())?;
            #[cfg(not(debug_assertions))]
            {
                if let Err(error) = start_packaged_runtime(app.handle()) {
                    show_startup_error(app.handle(), &error.to_string());
                    show_main_window(app.handle())?;
                    return Ok(());
                }
            }
            show_main_window(app.handle())?;
            Ok(())
        })
        .invoke_handler(tauri::generate_handler![choose_pdf_storage_directory, choose_backup_directory])
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::Destroyed = event {
                if window.label() == "main" {
                    stop_backend_sidecar(window.app_handle());
                }
            }
        })
        .run(tauri::generate_context!())
        .expect("error while running tauri application");
}

#[cfg(not(debug_assertions))]
fn start_packaged_runtime(app: &tauri::AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    start_backend_sidecar(app)?;
    wait_for_backend_ready(Duration::from_secs(60))?;
    Ok(())
}

#[cfg(not(debug_assertions))]
fn show_startup_error(app: &tauri::AppHandle, message: &str) {
    let safe_message = format!(
        "Lepto Research Manager could not start its local backend service.\n\n{}\n\nCheck the diagnostic logs in %LOCALAPPDATA%\\Lepto Research Manager\\logs, then reinstall or contact support.",
        message
    );
    let _ = app
        .dialog()
        .message(safe_message)
        .title("Lepto Research Manager startup failed")
        .kind(MessageDialogKind::Error)
        .buttons(MessageDialogButtons::Ok)
        .blocking_show();
}

fn ensure_main_window(app: &tauri::AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    if app.get_webview_window("main").is_some() {
        return Ok(());
    }
    WebviewWindowBuilder::new(app, "main", WebviewUrl::App("index.html".into()))
        .title("Lepto Research Manager")
        .inner_size(1280.0, 820.0)
        .min_inner_size(960.0, 680.0)
        .visible(false)
        .build()?;
    Ok(())
}

fn show_main_window(app: &tauri::AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    if let Some(window) = app.get_webview_window("main") {
        window.show()?;
        window.set_focus()?;
    }
    Ok(())
}

#[cfg(not(debug_assertions))]
fn start_backend_sidecar(app: &tauri::AppHandle) -> Result<(), Box<dyn std::error::Error>> {
    if backend_responds(Duration::from_millis(250)) {
        return Ok(());
    }
    let command = app
        .shell()
        .sidecar("lepto-api")?
        .env("RELEASE_MODE", "true")
        .env("BACKEND_HOST", BACKEND_HOST)
        .env("BACKEND_PORT", BACKEND_PORT.to_string());
    let (mut rx, child) = command.spawn()?;
    let state = app.state::<BackendSidecar>();
    *state.child.lock().map_err(|_| "backend sidecar lock failed")? = Some(child);

    thread::spawn(move || {
        while let Some(event) = rx.blocking_recv() {
            match event {
                CommandEvent::Stdout(line) => {
                    eprintln!("lepto-api: {}", String::from_utf8_lossy(&line));
                }
                CommandEvent::Stderr(line) => {
                    eprintln!("lepto-api: {}", String::from_utf8_lossy(&line));
                }
                _ => {}
            }
        }
    });
    Ok(())
}

fn stop_backend_sidecar(app: &tauri::AppHandle) {
    let state = app.state::<BackendSidecar>();
    {
        let Ok(mut child) = state.child.lock() else {
            return;
        };
        if let Some(process) = child.take() {
            let _ = process.kill();
        }
    }
}

#[cfg(not(debug_assertions))]
fn wait_for_backend_ready(timeout: Duration) -> Result<(), Box<dyn std::error::Error>> {
    let started = std::time::Instant::now();
    while started.elapsed() < timeout {
        if backend_responds(Duration::from_secs(1)) {
            return Ok(());
        }
        thread::sleep(Duration::from_millis(500));
    }
    Err("Lepto Research Manager could not start the local application service.".into())
}

#[cfg(not(debug_assertions))]
fn backend_responds(timeout: Duration) -> bool {
    let address = format!("{BACKEND_HOST}:{BACKEND_PORT}");
    let Ok(mut addresses) = address.to_socket_addrs() else {
        return false;
    };
    let Some(address) = addresses.next() else {
        return false;
    };
    let Ok(mut stream) = TcpStream::connect_timeout(&address, timeout) else {
        return false;
    };
    let _ = stream.set_read_timeout(Some(timeout));
    let _ = stream.set_write_timeout(Some(timeout));
    let request = format!("GET {BACKEND_HEALTH_PATH} HTTP/1.1\r\nHost: {address}\r\nConnection: close\r\n\r\n");
    if stream.write_all(request.as_bytes()).is_err() {
        return false;
    }
    let mut response = String::new();
    stream.read_to_string(&mut response).is_ok()
        && response.starts_with("HTTP/1.1 200")
        && response.contains("\"status\":\"ok\"")
}
