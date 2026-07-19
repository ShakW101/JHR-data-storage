param(
    [string]$Python = "python",
    [switch]$SkipPostgreSqlDownload,
    [switch]$InstallerOnly
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$repoRoot = Split-Path -Parent $PSScriptRoot
Push-Location $repoRoot
try {
    & "$PSScriptRoot\verify-version.ps1"
    & "$PSScriptRoot\build-fastapi-sidecar.ps1" -Python $Python
    & "$PSScriptRoot\prepare-tauri-sidecar.ps1"
    if (-not $SkipPostgreSqlDownload) {
        Write-Host "Skipping PostgreSQL bundling. Install and manage PostgreSQL separately, then set DATABASE_URL if needed."
    }
    npm.cmd --prefix frontend run build
    if ($InstallerOnly) {
        $installerOnlyConfig = Join-Path $env:TEMP "lepto-tauri-installer-only.json"
        '{"bundle":{"createUpdaterArtifacts":false}}' | Set-Content -LiteralPath $installerOnlyConfig -Encoding UTF8
        npm.cmd --prefix frontend exec tauri -- build --config $installerOnlyConfig
    }
    else {
        if (-not $env:TAURI_SIGNING_PRIVATE_KEY -or -not $env:TAURI_SIGNING_PRIVATE_KEY_PASSWORD) {
            throw "Full release builds require TAURI_SIGNING_PRIVATE_KEY and TAURI_SIGNING_PRIVATE_KEY_PASSWORD in the environment. Use -InstallerOnly for a local installer smoke build without updater artifacts."
        }
        npm.cmd --prefix frontend exec tauri -- build
    }
}
finally {
    Pop-Location
}
