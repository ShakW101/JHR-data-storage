$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$ServiceName = "LeptoResearchPostgreSQL"
$LogRoot = Join-Path $env:LOCALAPPDATA "Lepto Research Manager\logs"
$InstallLog = Join-Path $LogRoot "installer-runtime.log"
New-Item -ItemType Directory -Force -Path $LogRoot | Out-Null

function Write-ReleaseLog {
    param([string]$Message)
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -LiteralPath $InstallLog -Value "$timestamp $Message"
}

try {
    Write-ReleaseLog "Starting runtime uninstall cleanup. Research data directories are preserved."
    $service = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
    if ($service) {
        if ($service.Status -ne "Stopped") {
            Stop-Service -Name $ServiceName -ErrorAction SilentlyContinue
        }
        & sc.exe delete $ServiceName | Out-Null
        Write-ReleaseLog "Removed service registration for $ServiceName."
    }
    Write-ReleaseLog "Runtime uninstall cleanup completed. PostgreSQL data, PDFs, CSV backups, and settings were preserved."
}
catch {
    Write-ReleaseLog "Runtime uninstall cleanup failed: $($_.Exception.Message)"
    throw
}
