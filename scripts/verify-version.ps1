$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$repoRoot = Split-Path -Parent $PSScriptRoot
$expected = "1.0.0"
$packageJson = Get-Content -LiteralPath (Join-Path $repoRoot "frontend\package.json") -Raw | ConvertFrom-Json
$tauriJson = Get-Content -LiteralPath (Join-Path $repoRoot "src-tauri\tauri.conf.json") -Raw | ConvertFrom-Json
$cargoToml = Get-Content -LiteralPath (Join-Path $repoRoot "src-tauri\Cargo.toml") -Raw
$backendVersion = Get-Content -LiteralPath (Join-Path $repoRoot "backend\app\core\version.py") -Raw
$backendProject = Get-Content -LiteralPath (Join-Path $repoRoot "backend\pyproject.toml") -Raw

if ($packageJson.version -ne $expected) { throw "frontend/package.json version is $($packageJson.version), expected $expected." }
if ($tauriJson.version -ne $expected) { throw "src-tauri/tauri.conf.json version is $($tauriJson.version), expected $expected." }
if ($cargoToml -notmatch 'version\s*=\s*"1\.0\.0"') { throw "src-tauri/Cargo.toml is not version $expected." }
if ($backendVersion -notmatch 'APP_VERSION\s*=\s*"1\.0\.0"') { throw "backend version is not $expected." }
if ($backendProject -notmatch 'version\s*=\s*"1\.0\.0"') { throw "backend/pyproject.toml is not version $expected." }

Write-Host "Version consistency verified: $expected"
