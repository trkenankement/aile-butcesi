$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$serverScript = Join-Path $projectRoot 'app\src\server\server.py'

# Windows'ta Python bazen yalnız "py" başlatıcısıyla kurulu gelir.
$usePy = $false
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    if (Get-Command py -ErrorAction SilentlyContinue) {
        $usePy = $true
    } else {
        throw 'Python 3.11 ya da üstü gerekli. https://www.python.org/downloads/ adresinden kurabilirsiniz.'
    }
}

# Uygulama Python 3.11 ve üstüyle test edildi.
$versionCheck = 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'
if ($usePy) { py -3 -c $versionCheck } else { python -c $versionCheck }
if ($LASTEXITCODE -ne 0) {
    throw 'Python 3.11 ya da üstü gerekli. https://www.python.org/downloads/ adresinden güncelleyebilirsiniz.'
}

$port = if ($env:AILE_BUTCESI_PORT) { $env:AILE_BUTCESI_PORT } else { '8765' }
Write-Host "Aile Bütçesi yerel uygulama: http://127.0.0.1:$port"
Write-Host 'Veriler local-data\aile-butcesi.sqlite3 dosyasinda tutulur.'
Write-Host 'Durdurmak icin Ctrl+C.'
if ($usePy) { py -3 $serverScript } else { python $serverScript }
