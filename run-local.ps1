$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$serverScript = Join-Path $projectRoot 'app\src\server\server.py'

# "python" bazen yalnız Microsoft Store kısayoludur; önce "py" başlatıcısı denenir. Uygulama Python 3.11 ve üstüyle test edildi.
$versionCheck = 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'
$python = $null
foreach ($candidate in @(@('py', '-3'), @('python'))) {
    if (-not (Get-Command $candidate[0] -ErrorAction SilentlyContinue)) { continue }
    $first = @($candidate | Select-Object -Skip 1)
    try { & $candidate[0] @first -c $versionCheck 2>$null } catch { continue }
    if ($LASTEXITCODE -eq 0) { $python = $candidate[0]; $arguments = $first; break }
}
if (-not $python) {
    throw 'Python 3.11 ya da üstü gerekli. https://www.python.org/downloads/ adresinden kurabilirsiniz.'
}

$port = if ($env:AILE_BUTCESI_PORT) { $env:AILE_BUTCESI_PORT } else { '8765' }
Write-Host "Aile Bütçesi yerel uygulama: http://127.0.0.1:$port"
Write-Host 'Veriler local-data\aile-butcesi.sqlite3 dosyasında tutulur.'
Write-Host 'Durdurmak için Ctrl+C.'
& $python @arguments $serverScript
