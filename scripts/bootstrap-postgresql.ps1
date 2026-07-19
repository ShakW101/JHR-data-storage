param(
    [string]$PostgresBin = "C:\Program Files\PostgreSQL\16\bin",
    [string]$ServiceName = "LeptoResearchPostgreSQL",
    [string]$DatabaseName = "lepto_research",
    [string]$AppRole = "lepto_app",
    [int]$Port = 55432
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$credentialTarget = "LeptoResearchManager.PostgreSQL"
$credentialAccount = "lepto_app_password"
$programDataRoot = Join-Path $env:ProgramData "Lepto Research Manager"
$logRoot = Join-Path $env:LOCALAPPDATA "Lepto Research Manager\logs"
New-Item -ItemType Directory -Force -Path $programDataRoot, $logRoot | Out-Null

$psql = Join-Path $PostgresBin "psql.exe"
$pgIsReady = Join-Path $PostgresBin "pg_isready.exe"
if (-not (Test-Path -LiteralPath $psql)) {
    throw "PostgreSQL command-line tools were not found at $PostgresBin."
}

$service = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($service -and $service.Status -ne "Running") {
    Start-Service -Name $ServiceName
}

$deadline = (Get-Date).AddSeconds(60)
do {
    & $pgIsReady -h 127.0.0.1 -p $Port | Out-Null
    if ($LASTEXITCODE -eq 0) { break }
    Start-Sleep -Seconds 1
} while ((Get-Date) -lt $deadline)
if ($LASTEXITCODE -ne 0) {
    throw "PostgreSQL did not become ready on localhost port $Port."
}

$passwordBytes = New-Object byte[] 36
$rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    $rng.GetBytes($passwordBytes)
    $password = [Convert]::ToBase64String($passwordBytes)
}
finally {
    $rng.Dispose()
}
& cmdkey.exe "/generic:$credentialTarget" "/user:$credentialAccount" "/pass:$password" | Out-Null

$env:PGHOST = "127.0.0.1"
$env:PGPORT = [string]$Port
$env:PGDATABASE = "postgres"

$roleExists = & $psql -U postgres -tAc "select 1 from pg_roles where rolname = '$AppRole'"
if (($roleExists -join "").Trim() -ne "1") {
    & $psql -U postgres -v "ON_ERROR_STOP=1" -c "create role $AppRole login password '$password'"
}

$databaseExists = & $psql -U postgres -tAc "select 1 from pg_database where datname = '$DatabaseName'"
if (($databaseExists -join "").Trim() -ne "1") {
    & $psql -U postgres -v "ON_ERROR_STOP=1" -c "create database $DatabaseName owner $AppRole"
}

& $psql -U postgres -v "ON_ERROR_STOP=1" -d $DatabaseName -c "grant all privileges on database $DatabaseName to $AppRole"

Write-Host "PostgreSQL bootstrap completed for service $ServiceName and database $DatabaseName."
