param(
    [string]$DestinationDirectory = "release-assets\postgresql"
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$PostgreSqlVersion = "16.14-2"
$InstallerName = "postgresql-$PostgreSqlVersion-windows-x64.exe"
$InstallerUrl = "https://get.enterprisedb.com/postgresql/$InstallerName"
$ExpectedSha256 = "6D3919BC23CFB45E79C6E391DE8B689C32101F2C1B73377AA26E4CE593C0EF28"

$repoRoot = Split-Path -Parent $PSScriptRoot
$destinationRoot = Join-Path $repoRoot $DestinationDirectory
New-Item -ItemType Directory -Force -Path $destinationRoot | Out-Null
$installerPath = Join-Path $destinationRoot $InstallerName

if (-not (Test-Path -LiteralPath $installerPath)) {
    Invoke-WebRequest -Uri $InstallerUrl -OutFile $installerPath
}

$actualSha256 = (Get-FileHash -LiteralPath $installerPath -Algorithm SHA256).Hash.ToUpperInvariant()
if ($actualSha256 -ne $ExpectedSha256) {
    throw "PostgreSQL installer checksum mismatch. Expected $ExpectedSha256 but got $actualSha256."
}

Write-Host "Verified PostgreSQL $PostgreSqlVersion installer at $installerPath"
return $installerPath
