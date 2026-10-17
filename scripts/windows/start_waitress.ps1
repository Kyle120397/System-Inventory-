[CmdletBinding()]
param(
    [string]$Python,
    [string]$Bind = '0.0.0.0',
    [ValidateRange(1, 65535)][int]$Port = 8000,
    [ValidateRange(1, 128)][int]$Threads = 8
)
. (Join-Path $PSScriptRoot '_common.ps1')
$projectRoot = Get-ProjectRoot
$appPython = Get-AppPython -Python $Python -ProjectRoot $projectRoot
Push-Location $projectRoot
try {
    & $appPython -m waitress "--listen=${Bind}:${Port}" "--threads=$Threads" config.wsgi:application
    $serviceExitCode = $LASTEXITCODE
} finally {
    Pop-Location
}
exit $serviceExitCode
