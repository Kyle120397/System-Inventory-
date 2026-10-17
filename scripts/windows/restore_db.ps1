[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string]$BackupFile,
    [Parameter(Mandatory = $true)][string]$DatabaseName,
    [string]$Python,
    [string]$PgBin
)
. (Join-Path $PSScriptRoot '_common.ps1')
$projectRoot = Get-ProjectRoot
$appPython = Get-AppPython -Python $Python -ProjectRoot $projectRoot
$restoreTool = Get-PgTool -PgBin $PgBin -Name 'pg_restore'
$createTool = Get-PgTool -PgBin $PgBin -Name 'createdb'
$BackupFile = (Resolve-Path -LiteralPath $BackupFile).Path
if ($DatabaseName -notmatch '^[A-Za-z_][A-Za-z0-9_]*$') { throw 'Use a simple database name containing letters, numbers, and underscores.' }
$previousPassword = $env:PGPASSWORD
Push-Location $projectRoot
try {
    $db = Get-AppDatabase -Python $appPython
    if ($DatabaseName -ieq $db.NAME) { throw 'Choose a new database name, different from the configured live database.' }
    $env:PGPASSWORD = [string]$db.PASSWORD
    # createdb fails if the target exists. Never drop or clean an existing DB.
    & $createTool --no-password --host=$($db.HOST) --port=$($db.PORT) --username=$($db.USER) --template=template0 $DatabaseName
    if ($LASTEXITCODE -ne 0) { throw 'Could not create a new database. The target must not already exist, and the role needs CREATEDB permission.' }
    & $restoreTool --no-password --host=$($db.HOST) --port=$($db.PORT) --username=$($db.USER) --dbname=$DatabaseName --single-transaction --exit-on-error --no-owner --no-privileges $BackupFile
    if ($LASTEXITCODE -ne 0) { throw 'Restore failed. The newly created target database remains for inspection.' }
    Write-Output "Restored into new database: $DatabaseName"
    Write-Output 'Point only a staging copy of .env to this database before testing migrations.'
} finally {
    $env:PGPASSWORD = $previousPassword
    Pop-Location
}
