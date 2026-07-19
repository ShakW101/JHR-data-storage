param(
    [string]$ContainerName = "jhr-records-postgres",
    [string]$DatabaseName = "jhr_records",
    [string]$DatabaseUser = "postgres",
    [string]$OutputDirectory = "database-dumps"
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$repoRoot = Split-Path -Parent $PSScriptRoot
$outputRoot = Join-Path $repoRoot $OutputDirectory
New-Item -ItemType Directory -Force -Path $outputRoot | Out-Null

$timestamp = Get-Date -Format "yyyy-MM-dd_HH-mm-ss"
$fileName = "dev_${DatabaseName}_${timestamp}.dump"
$containerPath = "/tmp/$fileName"
$localPath = Join-Path $outputRoot $fileName

$container = docker ps --filter "name=^/$ContainerName$" --format "{{.Names}}"
if ($container -ne $ContainerName) {
    throw "Docker container $ContainerName is not running. Start it with docker compose up -d."
}

Write-Host "Creating PostgreSQL custom-format dump inside $ContainerName..."
docker exec $ContainerName pg_dump -U $DatabaseUser -d $DatabaseName -Fc -f $containerPath
if ($LASTEXITCODE -ne 0) {
    throw "pg_dump failed inside $ContainerName."
}

docker cp "${ContainerName}:$containerPath" $localPath
if ($LASTEXITCODE -ne 0) {
    throw "docker cp failed while copying $containerPath to $localPath."
}

docker exec $ContainerName rm -f $containerPath | Out-Null

$recordCount = docker exec $ContainerName psql -U $DatabaseUser -d $DatabaseName -tAc "select count(*) from records;" 2>$null
$fieldCount = docker exec $ContainerName psql -U $DatabaseUser -d $DatabaseName -tAc "select count(*) from field_definitions;" 2>$null

Write-Host "Dev database dump created:"
Write-Host $localPath
Write-Host "Records: $($recordCount.Trim())"
Write-Host "Fields: $($fieldCount.Trim())"
