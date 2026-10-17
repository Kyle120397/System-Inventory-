Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-ProjectRoot {
    return (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
}

function Get-AppPython {
    param([string]$Python, [string]$ProjectRoot)
    if ($Python) { return $Python }
    $venvPython = Join-Path $ProjectRoot 'venv\Scripts\python.exe'
    if (Test-Path $venvPython) { return $venvPython }
    $dotVenvPython = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
    if (Test-Path $dotVenvPython) { return $dotVenvPython }
    throw 'Pass -Python with the Python executable used by the Windows service.'
}

function Get-AppDatabase {
    param([string]$Python)
    $code = @'
import json, os
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
from django.conf import settings
print(json.dumps(settings.DATABASES["default"]))
'@
    $output = & $Python -c $code
    if ($LASTEXITCODE -ne 0) { throw 'Could not load the application database configuration.' }
    $db = ($output -join "`n") | ConvertFrom-Json
    if ($db.ENGINE -ne 'django.db.backends.postgresql') { throw 'These scripts require PostgreSQL.' }
    foreach ($key in @('NAME', 'USER', 'HOST', 'PORT')) {
        if (-not $db.$key) { throw "Missing database setting: $key" }
    }
    return $db
}

function Get-PgTool {
    param([string]$PgBin, [string]$Name)
    if ($PgBin) {
        $path = Join-Path $PgBin ($Name + '.exe')
        if (-not (Test-Path $path)) { throw "PostgreSQL tool not found: $path" }
        return $path
    }
    $command = Get-Command $Name -ErrorAction Stop
    return $command.Source
}
