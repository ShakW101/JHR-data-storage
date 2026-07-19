param(
    [string]$ArtifactDirectory = "src-tauri\target\release\bundle"
)

$ErrorActionPreference = "Stop"
Set-StrictMode -Version Latest

$repoRoot = Split-Path -Parent $PSScriptRoot
$root = Join-Path $repoRoot $ArtifactDirectory
if (-not (Test-Path -LiteralPath $root)) {
    throw "Release artifact directory not found: $root"
}

$setup = Get-ChildItem -LiteralPath $root -Recurse -Filter "*.exe" | Where-Object { $_.Name -match "setup|installer|Lepto|JHR" }
if (-not $setup) {
    throw "No Windows installer executable was found under $root."
}

$checksums = Join-Path $root "SHA256SUMS.txt"
Get-ChildItem -LiteralPath $root -Recurse -File | ForEach-Object {
    $hash = (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash
    "$hash  $($_.FullName.Substring($root.Length + 1))"
} | Set-Content -LiteralPath $checksums -Encoding UTF8

Write-Host "Release artifacts found. Checksums written to $checksums"
