param(
    [Parameter(Mandatory = $true)]
    [string]$AppInstallDirectory,
    [Parameter(Mandatory = $true)]
    [string]$PostgreSqlInstaller
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$PostgreSqlVersion = "16.14-2"
$ExpectedSha256 = "6D3919BC23CFB45E79C6E391DE8B689C32101F2C1B73377AA26E4CE593C0EF28"
$ServiceName = "LeptoResearchPostgreSQL"
$DatabaseName = "lepto_research"
$AppRole = "lepto_app"
$Port = 55432
$CredentialTarget = "LeptoResearchManager.PostgreSQL"
$CredentialAccount = "lepto_app_password"

$ProgramDataRoot = Join-Path $env:ProgramData "Lepto Research Manager"
$LogRoot = Join-Path $env:LOCALAPPDATA "Lepto Research Manager\logs"
$PostgreSqlRoot = Join-Path $AppInstallDirectory "PostgreSQL"
$DataDirectory = Join-Path $ProgramDataRoot "PostgreSQL\data"
$CredentialFile = Join-Path $ProgramDataRoot "secure\postgres_password.dpapi"
$InstallLog = Join-Path $LogRoot "installer-runtime.log"

New-Item -ItemType Directory -Force -Path $ProgramDataRoot, $LogRoot, (Split-Path -Parent $DataDirectory) | Out-Null

function Write-ReleaseLog {
    param([string]$Message)
    $timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
    Add-Content -LiteralPath $InstallLog -Value "$timestamp $Message"
}

function New-SafePassword {
    $bytes = New-Object byte[] 36
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try {
        $rng.GetBytes($bytes)
        [Convert]::ToBase64String($bytes)
    }
    finally {
        $rng.Dispose()
    }
}

function Test-PortFree {
    param([int]$PortToCheck)
    $listener = Get-NetTCPConnection -LocalAddress 127.0.0.1 -LocalPort $PortToCheck -ErrorAction SilentlyContinue
    if ($listener) {
        $ownService = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
        if (-not $ownService) {
            throw "Port $PortToCheck is already in use by another process. Installation stopped without modifying that process."
        }
    }
}

function Invoke-PostgreSql {
    param(
        [string]$Sql,
        [string]$Database = "postgres",
        [string]$User = "postgres"
    )
    $psql = Join-Path $PostgreSqlRoot "bin\psql.exe"
    & $psql -h 127.0.0.1 -p $Port -U $User -d $Database -v "ON_ERROR_STOP=1" -c $Sql
    if ($LASTEXITCODE -ne 0) {
        throw "PostgreSQL command failed."
    }
}

function Find-LeptoApi {
    $matches = Get-ChildItem -LiteralPath $AppInstallDirectory -Recurse -Filter "lepto-api*.exe" -ErrorAction SilentlyContinue
    $api = $matches | Select-Object -First 1
    if (-not $api) {
        throw "Packaged FastAPI sidecar was not found under $AppInstallDirectory."
    }
    return $api.FullName
}

function Store-AppCredential {
    param([string]$Password)
    $api = Find-LeptoApi
    $env:LEPTO_BOOTSTRAP_POSTGRES_PASSWORD = $Password
    try {
        & $api --store-db-password-from-env | Out-Null
        if ($LASTEXITCODE -ne 0) {
            throw "Packaged credential helper failed."
        }
    }
    finally {
        Remove-Item Env:\LEPTO_BOOTSTRAP_POSTGRES_PASSWORD -ErrorAction SilentlyContinue
    }
}

try {
    Write-ReleaseLog "Starting runtime installation."
    Test-PortFree -PortToCheck $Port

    if (-not (Test-Path -LiteralPath $PostgreSqlInstaller)) {
        throw "Bundled PostgreSQL installer was not found."
    }
    $actualSha256 = (Get-FileHash -LiteralPath $PostgreSqlInstaller -Algorithm SHA256).Hash.ToUpperInvariant()
    if ($actualSha256 -ne $ExpectedSha256) {
        throw "Bundled PostgreSQL installer checksum did not match the pinned $PostgreSqlVersion checksum."
    }

    $service = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
    $freshPostgreSqlInstall = $false
    if (-not $service) {
        if ((Test-Path -LiteralPath $DataDirectory) -and (Get-ChildItem -LiteralPath $DataDirectory -Force -ErrorAction SilentlyContinue)) {
            throw "A preserved PostgreSQL data directory exists, but service $ServiceName is missing. Re-registration must be reviewed before continuing."
        }

        $freshPostgreSqlInstall = $true
        $superPassword = New-SafePassword
        $installerArgs = @(
            "--mode", "unattended",
            "--unattendedmodeui", "none",
            "--prefix", $PostgreSqlRoot,
            "--datadir", $DataDirectory,
            "--serverport", [string]$Port,
            "--servicename", $ServiceName,
            "--superaccount", "postgres",
            "--superpassword", $superPassword,
            "--enable-components", "server,commandlinetools",
            "--disable-components", "pgAdmin,stackbuilder"
        )
        Write-ReleaseLog "Installing application-owned PostgreSQL service $ServiceName."
        $process = Start-Process -FilePath $PostgreSqlInstaller -ArgumentList $installerArgs -Wait -PassThru -WindowStyle Hidden
        if ($process.ExitCode -ne 0) {
            throw "PostgreSQL installer failed with exit code $($process.ExitCode)."
        }
        $env:PGPASSWORD = $superPassword
    }

    $service = Get-Service -Name $ServiceName -ErrorAction Stop
    if ($service.Status -ne "Running") {
        Start-Service -Name $ServiceName
    }

    $pgIsReady = Join-Path $PostgreSqlRoot "bin\pg_isready.exe"
    $deadline = (Get-Date).AddSeconds(90)
    do {
        & $pgIsReady -h 127.0.0.1 -p $Port | Out-Null
        if ($LASTEXITCODE -eq 0) { break }
        Start-Sleep -Seconds 1
    } while ((Get-Date) -lt $deadline)
    if ($LASTEXITCODE -ne 0) {
        throw "PostgreSQL did not become ready on localhost port $Port."
    }

    $env:PGHOST = "127.0.0.1"
    $env:PGPORT = [string]$Port

    if ($freshPostgreSqlInstall) {
        $appPassword = New-SafePassword
        Store-AppCredential -Password $appPassword
        & cmdkey.exe "/generic:$CredentialTarget" "/user:$CredentialAccount" "/pass:$appPassword" | Out-Null

        $roleExists = (& (Join-Path $PostgreSqlRoot "bin\psql.exe") -U postgres -d postgres -tAc "select 1 from pg_roles where rolname = '$AppRole'") -join ""
        if ($roleExists.Trim() -ne "1") {
            Invoke-PostgreSql -Sql "create role $AppRole login password '$appPassword'"
        }
        else {
            Invoke-PostgreSql -Sql "alter role $AppRole with password '$appPassword'"
        }

        $databaseExists = (& (Join-Path $PostgreSqlRoot "bin\psql.exe") -U postgres -d postgres -tAc "select 1 from pg_database where datname = '$DatabaseName'") -join ""
        if ($databaseExists.Trim() -ne "1") {
            Invoke-PostgreSql -Sql "create database $DatabaseName owner $AppRole"
        }
        Invoke-PostgreSql -Database $DatabaseName -Sql "grant all privileges on database $DatabaseName to $AppRole"
    }
    elseif (-not (Test-Path -LiteralPath $CredentialFile)) {
        throw "An existing PostgreSQL service was found, but the packaged app database credential is missing. Restore the credential file or perform a reviewed repair installation."
    }
    else {
        Write-ReleaseLog "Existing PostgreSQL service and packaged credential detected; preserving database role and data."
    }

    Write-ReleaseLog "Runtime installation completed."
}
catch {
    Write-ReleaseLog "Runtime installation failed: $($_.Exception.Message)"
    throw
}
finally {
    Remove-Item Env:\PGPASSWORD -ErrorAction SilentlyContinue
}
