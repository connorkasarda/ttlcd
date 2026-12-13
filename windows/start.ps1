param([string]$Config = "config.yaml")

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$service = Get-Service -Name "ttlcd" -ErrorAction SilentlyContinue
if ($service -and $service.Status -ne [System.ServiceProcess.ServiceControllerStatus]::Stopped) {
    throw "The ttlcd Windows service is active. Stop it with .\windows\service-stop.ps1 first."
}

if (-not (Test-Path $Config)) { $Config = Join-Path $Root $Config }
$Config = (Resolve-Path $Config).Path
$Python = Join-Path $Root ".venv\Scripts\python.exe"
& $Python (Join-Path $Root "ttlcd.py") --config $Config
