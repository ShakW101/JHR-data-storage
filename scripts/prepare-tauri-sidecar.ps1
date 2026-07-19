param(
    [string]$SidecarSource = "backend\dist\lepto-api.exe",
    [string]$TargetTriple = "x86_64-pc-windows-msvc"
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$repoRoot = Split-Path -Parent $PSScriptRoot
$source = Join-Path $repoRoot $SidecarSource
if (-not (Test-Path -LiteralPath $source)) {
    throw "FastAPI sidecar not found at $source. Run scripts\build-fastapi-sidecar.ps1 first."
}

$binaryDir = Join-Path $repoRoot "src-tauri\binaries"
New-Item -ItemType Directory -Force -Path $binaryDir | Out-Null
$destination = Join-Path $binaryDir "lepto-api-$TargetTriple.exe"
Copy-Item -LiteralPath $source -Destination $destination -Force
Write-Host "Prepared Tauri sidecar at $destination"
