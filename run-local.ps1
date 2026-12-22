$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$serverScript = Join-Path $projectRoot 'app\src\server\server.py'

# Windows'ta Python bazen yalnız "py" başlatıcısıyla kurulu gelir.
$usePy = $false
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $usePy = $true
    } else {
        throw 'Python 3 gerekli. https://www.python.org/downloads/ adresinden kurabilirsiniz.'
    }
}

Write-Host 'Aile Bütçesi yerel uygulama: http://127.0.0.1:8765'
Write-Host 'Veriler local-data\aile-butcesi.sqlite3 dosyasinda tutulur.'
Write-Host 'Durdurmak icin Ctrl+C.'
if ($usePy) { py -3 $serverScript } else { python $serverScript }
