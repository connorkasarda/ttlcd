param([string]$Config = "config.yaml")

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$id = [Security.Principal.WindowsIdentity]::GetCurrent()
$principal = New-Object Security.Principal.WindowsPrincipal($id)
if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    $arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$($MyInvocation.MyCommand.Path)`" -Config `"$Config`""
    Start-Process -FilePath "powershell.exe" -ArgumentList $arguments -Verb RunAs
    exit
}

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) { throw "Virtual environment not found. Run: py -m venv .venv" }

if (-not (Test-Path $Config)) { $Config = Join-Path $Root $Config }
$Config = (Resolve-Path $Config).Path

& $Python -m pip install -r (Join-Path $Root "requirements.txt")

$Nssm = Get-ChildItem (Join-Path $env:LOCALAPPDATA "Microsoft\WinGet\Packages") -Filter nssm.exe -Recurse -ErrorAction SilentlyContinue | Where-Object { $_.FullName -match 'win64' } | Select-Object -First 1 -ExpandProperty FullName
if (-not $Nssm) { throw "NSSM was not found. Install it with: winget install NSSM.NSSM" }

sc.exe stop ttlcd *> $null
sc.exe delete ttlcd *> $null

& $Nssm install ttlcd $Python
if ($LASTEXITCODE -ne 0) { throw "NSSM could not install ttlcd" }
& $Nssm set ttlcd AppDirectory $Root
& $Nssm set ttlcd AppParameters "`"$Root\ttlcd.py`" --config `"$Config`""
& $Nssm set ttlcd AppStopMethodConsole 30000
& $Nssm set ttlcd AppStopMethodWindow 0
& $Nssm set ttlcd AppStopMethodThreads 0
& $Nssm set ttlcd AppExit Default Restart
& $Nssm set ttlcd AppRotateFiles 1
& $Nssm set ttlcd AppRotateBytes 1048576
& $Nssm set ttlcd Start SERVICE_AUTO_START
& $Nssm set ttlcd Description "Thermaltake LCD Panel Controller"

Write-Host "Installed and enabled ttlcd for Windows startup."
Write-Host "Start it with: .\windows\service-start.ps1"
