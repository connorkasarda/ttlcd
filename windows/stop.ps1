$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

$processes = Get-CimInstance Win32_Process -Filter "Name='python.exe'" | Where-Object {
    $_.CommandLine -match 'ttlcd\.py'
}
if (-not $processes) {
    Write-Host "ttlcd is not running."
    exit 0
}

foreach ($process in $processes) {
    Stop-Process -Id $process.ProcessId -Force
}
Write-Host "ttlcd stopped."
