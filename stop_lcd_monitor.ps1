$ErrorActionPreference = 'Stop'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcherName = 'denon_lcd_monitor.pyw'

$processes = Get-CimInstance Win32_Process |
    Where-Object {
        $_.Name -match '^python' -and $_.CommandLine -match [regex]::Escape($launcherName)
    }

if (-not $processes) {
    Write-Host 'No running LCD monitor process found.'
    exit 0
}

$processes | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force
    Write-Host "Stopped LCD monitor process $($_.ProcessId)."
}