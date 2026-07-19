param(
    [Parameter(Mandatory = $true)]
    [string]$DumpPath,
    [string]$DatabaseName = "jhr_records",
    [string]$DatabaseUser = "postgres",
    [string]$HostName = "127.0.0.1",
    [int]$Port = 5432,
    [string]$PostgresBin = "",
    [string]$BackupDirectory = "",
    [string]$Password = ""
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

if (-not (Test-Path -LiteralPath $DumpPath)) {
    throw "Dump file not found: $DumpPath"
}
$DumpPath = (Resolve-Path -LiteralPath $DumpPath).Path

if (-not $BackupDirectory) {
    $BackupDirectory = Join-Path (Split-Path -Parent $PSScriptRoot) "database-dumps\manual-restore-backups"
}
New-Item -ItemType Directory -Force -Path $BackupDirectory | Out-Null

function Find-PostgresBin {
    param([string]$Requested)
    $candidates = @()
    if ($Requested) { $candidates += $Requested }
    $candidates += Join-Path $env:ProgramFiles "PostgreSQL\16\bin"
    $candidates += Join-Path $env:ProgramFiles "PostgreSQL\17\bin"
    $candidates += Join-Path $env:ProgramFiles "PostgreSQL\15\bin"
    foreach ($candidate in $candidates) {
        if ((Test-Path -LiteralPath (Join-Path $candidate "pg_restore.exe")) -and
            (Test-Path -LiteralPath (Join-Path $candidate "pg_dump.exe")) -and
            (Test-Path -LiteralPath (Join-Path $candidate "psql.exe"))) {
            return $candidate
        }
    }
    throw "PostgreSQL tools were not found. Pass -PostgresBin with the folder containing pg_restore.exe."
}

$bin = Find-PostgresBin -Requested $PostgresBin
$pgDump = Join-Path $bin "pg_dump.exe"
$pgRestore = Join-Path $bin "pg_restore.exe"
$psql = Join-Path $bin "psql.exe"

$previousPassword = $env:PGPASSWORD
if ($Password) {
    $env:PGPASSWORD = $Password
}

try {
    $timestamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
    $preRestoreBackup = Join-Path $BackupDirectory "pre_restore_${DatabaseName}_${timestamp}.dump"

    Write-Host "Checking target database connection..."
    & $psql -h $HostName -p $Port -U $DatabaseUser -d $DatabaseName -v "ON_ERROR_STOP=1" -c "select 1;" | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw "Could not connect to $DatabaseName as $DatabaseUser on ${HostName}:$Port."
    }

    Write-Host "Creating pre-restore backup of target database..."
    & $pgDump -h $HostName -p $Port -U $DatabaseUser -d $DatabaseName -Fc -f $preRestoreBackup
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create pre-restore backup. The target database was not modified."
    }

    Write-Host "Clearing target database schema before restore..."
    & $psql -h $HostName -p $Port -U $DatabaseUser -d $DatabaseName -v "ON_ERROR_STOP=1" -c "drop schema if exists public cascade; create schema public authorization $DatabaseUser;"
    if ($LASTEXITCODE -ne 0) {
        throw "Could not prepare target database schema. Pre-restore backup is at $preRestoreBackup"
    }

    Write-Host "Restoring dev database dump..."
    & $pgRestore -h $HostName -p $Port -U $DatabaseUser -d $DatabaseName --no-owner $DumpPath
    if ($LASTEXITCODE -ne 0) {
        throw "Restore failed. Pre-restore backup is at $preRestoreBackup"
    }

    $recordCount = & $psql -h $HostName -p $Port -U $DatabaseUser -d $DatabaseName -tAc "select count(*) from records;"
    $fieldCount = & $psql -h $HostName -p $Port -U $DatabaseUser -d $DatabaseName -tAc "select count(*) from field_definitions;"

    Write-Host "Restore completed."
    Write-Host "Pre-restore backup: $preRestoreBackup"
    Write-Host "Records: $($recordCount.Trim())"
    Write-Host "Fields: $($fieldCount.Trim())"
}
finally {
    if ($null -ne $previousPassword) {
        $env:PGPASSWORD = $previousPassword
    }
    else {
        Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
    }
}
