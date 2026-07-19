param(
    [Parameter(Mandatory = $true)]
    [string]$DumpPath,
    [string]$ServiceName = "LeptoResearchPostgreSQL",
    [string]$DatabaseName = "lepto_research",
    [string]$DatabaseUser = "lepto_app",
    [int]$Port = 55432,
    [string]$PostgresBin = "",
    [string]$BackupDirectory = ""
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

if (-not (Test-Path -LiteralPath $DumpPath)) {
    throw "Dump file not found: $DumpPath"
}
$DumpPath = (Resolve-Path -LiteralPath $DumpPath).Path

if (-not $BackupDirectory) {
    $BackupDirectory = Join-Path $env:ProgramData "Lepto Research Manager\DatabaseBackups"
}
New-Item -ItemType Directory -Force -Path $BackupDirectory | Out-Null

function Find-PostgresBin {
    param([string]$Requested)
    $candidates = @()
    if ($Requested) { $candidates += $Requested }
    $candidates += Join-Path $env:ProgramFiles "Lepto Research Manager\PostgreSQL\bin"
    $candidates += Join-Path $env:ProgramFiles "PostgreSQL\16\bin"
    foreach ($candidate in $candidates) {
        if ((Test-Path -LiteralPath (Join-Path $candidate "pg_restore.exe")) -and
            (Test-Path -LiteralPath (Join-Path $candidate "pg_dump.exe")) -and
            (Test-Path -LiteralPath (Join-Path $candidate "psql.exe"))) {
            return $candidate
        }
    }
    throw "PostgreSQL tools were not found. Pass -PostgresBin with the folder containing pg_restore.exe."
}

function Get-PackagedDatabasePassword {
    $credentialFile = Join-Path $env:ProgramData "Lepto Research Manager\secure\postgres_password.dpapi"
    if (-not (Test-Path -LiteralPath $credentialFile)) {
        throw "Packaged database credential file not found: $credentialFile"
    }
    Add-Type -AssemblyName System.Security
    $encrypted = [Convert]::FromBase64String((Get-Content -LiteralPath $credentialFile -Raw))
    $plainBytes = [System.Security.Cryptography.ProtectedData]::Unprotect(
        $encrypted,
        $null,
        [System.Security.Cryptography.DataProtectionScope]::LocalMachine
    )
    [System.Text.Encoding]::UTF8.GetString($plainBytes)
}

$service = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if (-not $service) {
    throw "Packaged PostgreSQL service $ServiceName was not found. Install the fixed app first."
}
if ($service.Status -ne "Running") {
    Start-Service -Name $ServiceName
}

$bin = Find-PostgresBin -Requested $PostgresBin
$pgDump = Join-Path $bin "pg_dump.exe"
$pgRestore = Join-Path $bin "pg_restore.exe"
$psql = Join-Path $bin "psql.exe"
$password = Get-PackagedDatabasePassword

$env:PGPASSWORD = $password
try {
    $timestamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
    $preRestoreBackup = Join-Path $BackupDirectory "pre_restore_${DatabaseName}_${timestamp}.dump"

    Write-Host "Creating pre-restore backup of packaged database..."
    & $pgDump -h 127.0.0.1 -p $Port -U $DatabaseUser -d $DatabaseName -Fc -f $preRestoreBackup
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create pre-restore backup. The packaged database was not modified."
    }

    Write-Host "Clearing packaged database schema before restore..."
    & $psql -h 127.0.0.1 -p $Port -U $DatabaseUser -d $DatabaseName -v "ON_ERROR_STOP=1" -c "drop schema if exists public cascade; create schema public authorization $DatabaseUser;"
    if ($LASTEXITCODE -ne 0) {
        throw "Could not prepare packaged database schema. Pre-restore backup is at $preRestoreBackup"
    }

    Write-Host "Restoring dev database dump into packaged PostgreSQL..."
    & $pgRestore -h 127.0.0.1 -p $Port -U $DatabaseUser -d $DatabaseName --no-owner --role $DatabaseUser $DumpPath
    if ($LASTEXITCODE -ne 0) {
        throw "Restore failed. Pre-restore backup is at $preRestoreBackup"
    }

    $recordCount = & $psql -h 127.0.0.1 -p $Port -U $DatabaseUser -d $DatabaseName -tAc "select count(*) from records;"
    $fieldCount = & $psql -h 127.0.0.1 -p $Port -U $DatabaseUser -d $DatabaseName -tAc "select count(*) from field_definitions;"

    Write-Host "Restore completed."
    Write-Host "Pre-restore backup: $preRestoreBackup"
    Write-Host "Records: $($recordCount.Trim())"
    Write-Host "Fields: $($fieldCount.Trim())"
}
finally {
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
}
