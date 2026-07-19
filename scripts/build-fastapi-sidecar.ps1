param(
    [string]$Python = "python",
    [string]$OutputDirectory = "backend\dist"
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$repoRoot = Split-Path -Parent $PSScriptRoot
$backendRoot = Join-Path $repoRoot "backend"
$outputPath = Join-Path $repoRoot $OutputDirectory
$pythonCommand = $Python
if ($Python -match '[\\/]') {
    if ([System.IO.Path]::IsPathRooted($Python)) {
        $pythonCommand = $Python
    }
    else {
        $pythonCommand = Join-Path $repoRoot $Python
    }
}
if ($pythonCommand -match '[\\/]' -and -not (Test-Path -LiteralPath $pythonCommand)) {
    throw "Python executable not found at $pythonCommand"
}

Push-Location $backendRoot
try {
    & $pythonCommand -m pip install --upgrade pip
    & $pythonCommand -m pip install ".[release]"
    & $pythonCommand -m PyInstaller --clean --noconfirm lepto-api.spec
    New-Item -ItemType Directory -Force -Path $outputPath | Out-Null
    $sourceExe = Join-Path $backendRoot "dist\lepto-api.exe"
    $destinationExe = Join-Path $outputPath "lepto-api.exe"
    if ((Resolve-Path -LiteralPath $sourceExe).Path -ne (Resolve-Path -LiteralPath $destinationExe -ErrorAction SilentlyContinue).Path) {
        Copy-Item -LiteralPath $sourceExe -Destination $destinationExe -Force
    }
    Write-Host "FastAPI sidecar built at $outputPath\lepto-api.exe"
}
finally {
    Pop-Location
}
