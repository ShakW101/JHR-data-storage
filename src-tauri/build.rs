fn main() {
    ensure_debug_sidecar_placeholder();
    tauri_build::build()
}

fn ensure_debug_sidecar_placeholder() {
    let profile = std::env::var("PROFILE").unwrap_or_default();
    if profile == "release" {
        return;
    }
    let manifest_dir = std::path::PathBuf::from(std::env::var("CARGO_MANIFEST_DIR").unwrap());
    let sidecar = manifest_dir
        .join("binaries")
        .join("lepto-api-x86_64-pc-windows-msvc.exe");
    if sidecar.exists() {
        return;
    }
    if let Some(parent) = sidecar.parent() {
        std::fs::create_dir_all(parent).expect("failed to create debug sidecar directory");
    }
    std::fs::write(
        sidecar,
        b"Debug placeholder. Run scripts\\build-fastapi-sidecar.ps1 and scripts\\prepare-tauri-sidecar.ps1 for release builds.\r\n",
    )
    .expect("failed to write debug sidecar placeholder");
}
