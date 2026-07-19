param(
    [Parameter(Mandatory = $true)]
    [string]$Version
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

if ($Version -notmatch '^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$') {
    throw "Use semantic versioning, for example 1.0.1."
}

$repoRoot = Split-Path -Parent $PSScriptRoot

$packagePath = Join-Path $repoRoot "frontend\package.json"
$package = Get-Content -LiteralPath $packagePath -Raw | ConvertFrom-Json
$package.version = $Version
$package | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $packagePath -Encoding UTF8

$tauriPath = Join-Path $repoRoot "src-tauri\tauri.conf.json"
$tauri = Get-Content -LiteralPath $tauriPath -Raw | ConvertFrom-Json
$tauri.version = $Version
$tauri | ConvertTo-Json -Depth 20 | Set-Content -LiteralPath $tauriPath -Encoding UTF8

$cargoPath = Join-Path $repoRoot "src-tauri\Cargo.toml"
(Get-Content -LiteralPath $cargoPath -Raw) -replace 'version = "[^"]+"', "version = `"$Version`"" |
    Set-Content -LiteralPath $cargoPath -Encoding UTF8

$backendVersionPath = Join-Path $repoRoot "backend\app\core\version.py"
(Get-Content -LiteralPath $backendVersionPath -Raw) -replace 'APP_VERSION = "[^"]+"', "APP_VERSION = `"$Version`"" |
    Set-Content -LiteralPath $backendVersionPath -Encoding UTF8

Write-Host "Updated version to $Version. Run npm install if package-lock.json needs to be refreshed."
