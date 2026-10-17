[CmdletBinding()]
param(
    [string]$Python,
    [string]$PgBin,
    [string]$OutputDirectory
)
. (Join-Path $PSScriptRoot '_common.ps1')
$projectRoot = Get-ProjectRoot
$appPython = Get-AppPython -Python $Python -ProjectRoot $projectRoot
$dumpTool = Get-PgTool -PgBin $PgBin -Name 'pg_dump'
if (-not $OutputDirectory) { $OutputDirectory = Join-Path $projectRoot 'backups' }
$OutputDirectory = [IO.Path]::GetFullPath($OutputDirectory)
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss_fff'
$backupFile = Join-Path $OutputDirectory ("database_$stamp.dump")
$partialFile = $backupFile + '.partial'
$previousPassword = $env:PGPASSWORD
Push-Location $projectRoot
try {
    $db = Get-AppDatabase -Python $appPython
    $env:PGPASSWORD = [string]$db.PASSWORD
    & $dumpTool --no-password --format=custom --host=$($db.HOST) --port=$($db.PORT) --username=$($db.USER) --dbname=$($db.NAME) --file=$partialFile
    if ($LASTEXITCODE -ne 0) { throw 'Database backup failed.' }
    Move-Item -LiteralPath $partialFile -Destination $backupFile
    Write-Output "Database backup saved: $backupFile"
    Write-Output 'Back up MEDIA_ROOT separately; uploads are not stored inside PostgreSQL.'
} finally {
    $env:PGPASSWORD = $previousPassword
    if (Test-Path -LiteralPath $partialFile) { Remove-Item -LiteralPath $partialFile }
    Pop-Location
}
