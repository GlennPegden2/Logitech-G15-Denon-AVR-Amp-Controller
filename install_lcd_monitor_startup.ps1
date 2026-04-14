$ErrorActionPreference = 'Stop'

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$launcherPath = Join-Path $scriptDir 'denon_lcd_monitor.pyw'

if (-not (Test-Path $launcherPath)) {
    throw "Launcher not found: $launcherPath"
}

$startupFolder = [Environment]::GetFolderPath('Startup')
$shortcutPath = Join-Path $startupFolder 'Denon AVR LCD Monitor.lnk'

$shell = New-Object -ComObject WScript.Shell
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $launcherPath
$shortcut.Arguments = ''
$shortcut.WorkingDirectory = $scriptDir
$shortcut.IconLocation = "$env:SystemRoot\System32\shell32.dll,220"
$shortcut.Description = 'Starts the Denon AVR Logitech G15 LCD monitor in the background.'
$shortcut.Save()

Write-Host "Startup shortcut created: $shortcutPath"
Write-Host "Target: $launcherPath"