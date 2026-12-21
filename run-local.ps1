$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$serverScript = Join-Path $projectRoot 'app\src\server\server.py'

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    throw 'Python 3 is required to serve this local prototype.'
}

Write-Host 'Aile Bütcesi yerel uygulama: http://127.0.0.1:8765'
Write-Host 'Veriler local-data\aile-butcesi.sqlite3 dosyasinda tutulur.'
Write-Host 'Durdurmak icin Ctrl+C.'
python $serverScript
