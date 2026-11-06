# Shows the ActivationRecords access log live (who opened what), following the daily
# file written by config/access_log.py. Read-only: it never touches Waitress, so it does
# not need admin and closing this window does not stop the site.
[CmdletBinding()]
param(
    [string]$LogDir,
    [ValidateRange(0, 10000)][int]$Tail = 50
)
. (Join-Path $PSScriptRoot '_common.ps1')

$projectRoot = Get-ProjectRoot
if (-not $LogDir) { $LogDir = Join-Path $projectRoot 'logs' }
$Host.UI.RawUI.WindowTitle = 'ActivationRecords - live access log'
Write-Host "Watching $LogDir (Ctrl+C or close this window to stop watching; the site keeps running)" -ForegroundColor Cyan

function Write-LogLine([string]$line) {
    if (-not $line) { return }
    # Line format: date time ip user method path status duration (path may contain spaces)
    $parts = $line -split ' '
    $status = if ($parts.Count -ge 8) { $parts[$parts.Count - 2] } else { '' }
    if ($status -like '5*') { Write-Host $line -ForegroundColor Red }
    elseif ($status -like '4*') { Write-Host $line -ForegroundColor Yellow }
    elseif ($parts.Count -ge 5 -and $parts[4] -ne 'GET') { Write-Host $line -ForegroundColor Green }
    else { Write-Host $line }
}

$currentFile = $null
$position = 0
$pending = ''
$waitingShown = $false

while ($true) {
    $todayFile = Join-Path $LogDir ('access-{0:yyyy-MM-dd}.log' -f (Get-Date))
    if ($todayFile -ne $currentFile) {
        $isFirstFile = ($null -eq $currentFile)
        $currentFile = $todayFile
        $position = 0
        $pending = ''
        if ($isFirstFile -and $Tail -gt 0 -and (Test-Path $currentFile)) {
            Get-Content -LiteralPath $currentFile -Tail $Tail -Encoding UTF8 | ForEach-Object { Write-LogLine $_ }
            $position = (Get-Item -LiteralPath $currentFile).Length
        }
    }

    if (Test-Path $currentFile) {
        $waitingShown = $false
        try {
            $stream = [System.IO.File]::Open($currentFile, 'Open', 'Read', 'ReadWrite')
            try {
                if ($stream.Length -lt $position) { $position = 0 }
                if ($stream.Length -gt $position) {
                    [void]$stream.Seek($position, 'Begin')
                    $reader = New-Object System.IO.StreamReader($stream, [System.Text.Encoding]::UTF8)
                    $text = $pending + $reader.ReadToEnd()
                    $position = $stream.Position
                    $lines = $text -split "`r?`n"
                    $pending = $lines[-1]
                    if ($lines.Count -gt 1) {
                        $lines[0..($lines.Count - 2)] | ForEach-Object { Write-LogLine $_ }
                    }
                }
            } finally {
                $stream.Dispose()
            }
        } catch {
            # The server may be mid-write; try again on the next pass instead of closing.
        }
    } elseif (-not $waitingShown) {
        Write-Host "No requests logged yet today. Waiting for $currentFile ..." -ForegroundColor DarkGray
        $waitingShown = $true
    }
    Start-Sleep -Milliseconds 500
}
