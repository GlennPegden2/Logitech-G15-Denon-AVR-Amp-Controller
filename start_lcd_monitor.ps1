$ErrorActionPreference = 'Stop'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcherPath = Join-Path $scriptDir 'denon_lcd_monitor.pyw'

if (-not (Test-Path $launcherPath)) {
    throw "Launcher not found: $launcherPath"
}

Start-Process -FilePath $launcherPath -WorkingDirectory $scriptDir
Write-Host "Started LCD monitor in background."