# Prints "stale" when the frontend build is missing or older than the frontend
# source, and "fresh" otherwise. Used by start.bat and start.sh decisions.
$root = Split-Path -Parent $PSScriptRoot
$index = Join-Path $root "frontend\dist\index.html"
$source = Join-Path $root "frontend\src"
if (-not (Test-Path $index)) { "stale"; exit 0 }
$built = (Get-Item $index).LastWriteTime
$newest = (Get-ChildItem -Path $source -Recurse -File | Sort-Object LastWriteTime -Descending | Select-Object -First 1).LastWriteTime
if ($newest -gt $built) { "stale" } else { "fresh" }
