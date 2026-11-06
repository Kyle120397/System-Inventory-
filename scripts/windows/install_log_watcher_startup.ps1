# Makes the live access-log window open automatically whenever this Windows user logs in,
# and puts a "ActivationRecords Live Log" shortcut on the desktop. No admin needed.
# Remove with:  .\scripts\windows\install_log_watcher_startup.ps1 -Remove
[CmdletBinding()]
param([switch]$Remove)
. (Join-Path $PSScriptRoot '_common.ps1')

$name = 'ActivationRecords Live Log.lnk'
$startupLink = Join-Path ([Environment]::GetFolderPath('Startup')) $name
$desktopLink = Join-Path ([Environment]::GetFolderPath('Desktop')) $name

if ($Remove) {
    foreach ($link in @($startupLink, $desktopLink)) {
        if (Test-Path $link) { Remove-Item -LiteralPath $link; Write-Host "Removed $link" }
    }
    return
}

$watcher = Join-Path $PSScriptRoot 'watch_access_log.ps1'
$projectRoot = Get-ProjectRoot
$powershell = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe'
$shell = New-Object -ComObject WScript.Shell

foreach ($link in @($startupLink, $desktopLink)) {
    $shortcut = $shell.CreateShortcut($link)
    $shortcut.TargetPath = $powershell
    $shortcut.Arguments = "-NoExit -ExecutionPolicy Bypass -File `"$watcher`""
    $shortcut.WorkingDirectory = $projectRoot
    $shortcut.Description = 'Live ActivationRecords access log (read-only)'
    $shortcut.Save()
    Write-Host "Created $link"
}
Write-Host 'The live log window will now open at every logon. Double-click the desktop shortcut to open it now.' -ForegroundColor Cyan
