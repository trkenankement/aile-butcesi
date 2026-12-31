# Windows paketini gerçek bir Windows makinesinde dener: kurulumsuz zip ve kurulum programı.
param([Parameter(Mandatory)][ValidateSet('zip', 'kurulum')][string]$Kip)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$adres = 'http://127.0.0.1:8765'
$veri = Join-Path $env:LOCALAPPDATA 'AileButcesi'
$kok = $null

trap {
    Write-Host "::error title=Windows denemesi ($Kip)::$($_.Exception.Message)"
    foreach ($dosya in @("$veri\gunluk.log", "$env:RUNNER_TEMP\kurulum.log")) {
        if (Test-Path $dosya) { Write-Host "--- $dosya"; Get-Content $dosya -Tail 30 }
    }
    exit 1
}

function Dene {
    python app/tests/smoke.py @args
    if ($LASTEXITCODE) { throw "deneme başarısız: $args" }
}

function Sart([bool]$kosul, [string]$ileti) {
    if (-not $kosul) { throw $ileti }
    Write-Host "tamam: $ileti"
}

function Durdur {
    Get-Process python -ErrorAction SilentlyContinue |
        Where-Object { $_.Path -and $_.Path.StartsWith($script:kok, [StringComparison]::OrdinalIgnoreCase) } |
        Stop-Process -Force -PassThru | Wait-Process -Timeout 20
}

Remove-Item $veri -Recurse -Force -ErrorAction SilentlyContinue

if ($Kip -eq 'zip') {
    # Boşluk ve Türkçe harf içeren bir klasörden de çalışmalı.
    $yer = Join-Path $env:RUNNER_TEMP 'deneme klasörü ğşı'
    Expand-Archive "dist\aile-butcesi-$env:SURUM-windows.zip" $yer -Force
    $kok = Join-Path $yer 'AileButcesi'
    $python = "$kok\python\python.exe"

    Start-Process "$kok\Aile Butcesi.cmd" -ArgumentList '--tarayicisiz' -WindowStyle Minimized
    Dene $adres
    $ikinci = & $python -I -B -X utf8 "$kok\baslat.py" --tarayicisiz | Out-String
    Sart ($LASTEXITCODE -eq 0 -and $ikinci -match 'zaten') 'ikinci kez açınca yeni kopya başlamıyor'
    Sart (Test-Path "$veri\aile-butcesi.sqlite3") 'kayıtlar program klasörünün dışında'
    Sart (-not (Get-ChildItem $kok -Recurse -Filter '*.sqlite3')) 'program klasörüne kayıt yazılmıyor'
    Durdur

    Start-Process "$kok\Aile Butcesi - telefondan da ac.cmd" -ArgumentList '--tarayicisiz' -WindowStyle Minimized
    # Birden fazla bağdaştırıcı bulunan çalıştırıcılarda da başlatıcının gösterdiği adresi dene.
    $ip = & $python -I -B -c "import sys; sys.path.insert(0, sys.argv[1]); import baslat; print(baslat.lan_address() or '')" $kok
    Sart ($LASTEXITCODE -eq 0 -and $ip) 'başlatıcı ev ağı adresini buldu'
    Dene "http://$($ip):8765" --oku
    Dene "http://$($env:COMPUTERNAME.ToLower()):8765" --oku --acik
    Durdur

    & $python -I -B -X utf8 "$kok\baslat.py" --yonetici-sifirla
    Sart ($LASTEXITCODE -eq 0) 'yönetici şifresi sıfırlanıyor'
    exit 0
}

$kurulum = (Resolve-Path "dist\aile-butcesi-$env:SURUM-windows-kurulum.exe").Path
$kok = Join-Path $env:LOCALAPPDATA 'Programs\AileButcesi'
$menu = Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs'
$acilis = Join-Path $menu 'Startup\Aile Bütçesi.lnk'
$masaustu = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Aile Bütçesi.lnk'

function Kur([string]$gorevler = 'masaustu,acilista', [int]$beklenenKod = 0) {
    $islem = Start-Process $kurulum -Wait -PassThru -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART',
        "/TASKS=`"$gorevler`"", "/LOG=`"$env:RUNNER_TEMP\kurulum.log`""
    Sart ($islem.ExitCode -eq $beklenenKod) "kurulum çıkış kodu $($islem.ExitCode), beklenen $beklenenKod"
}

Kur
foreach ($kisayol in @("$menu\Aile Bütçesi.lnk", $acilis, $masaustu)) { Sart (Test-Path $kisayol) "kısayol: $kisayol" }
# Açılıştaki kısayolla başlatılır: kısayolun yolu ve seçenekleri de denenmiş olur.
Start-Process $acilis
Dene $adres
Kur   # uygulama açıkken güncelleme
Start-Process $acilis
Dene $adres --oku
Durdur
# Kısayol başka bir süreçte açık kalırsa kuruluma başarılı denmemeli.
# FileShare.Read, Windows'ta başka bir işlemin dosyayı silmesine izin vermez.
$kilit = [System.IO.File]::Open($masaustu, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::Read)
try {
    Kur '' 7   # Inno Setup: PrepareToInstall aşamasında kuruluma devam edilemedi
    Sart (Select-String -LiteralPath "$env:RUNNER_TEMP\kurulum.log" -SimpleMatch 'Kısayol silinemedi, deneme 20:' -Quiet) 'kilitli kısayolun silinmesi sınırlı sayıda tekrar denendi'
    Sart (Test-Path $masaustu) 'kilitli kısayol korunuyor ve kurulum başarısız sayılıyor'
    Sart (Test-Path "$kok\python\python.exe") 'engellenen güncelleme programı kaldırmıyor'
    Sart (Test-Path "$veri\aile-butcesi.sqlite3") 'engellenen güncelleme kayıtları koruyor'
} finally {
    $kilit.Dispose()
}
Kur ''   # kilit bırakıldıktan sonra seçenekler kaldırılınca kısayolları da gider
foreach ($kisayol in @($acilis, $masaustu)) { Sart (-not (Test-Path $kisayol)) "kaldırılan seçenek: $kisayol" }
Sart (Test-Path "$menu\Aile Bütçesi.lnk") 'başlat menüsü kısayolu korunuyor'
Kur 'masaustu'
Sart (Test-Path $masaustu) 'yalnız masaüstü seçilince kısayol oluşturuluyor'
Sart (-not (Test-Path $acilis)) 'başlangıç seçilmediğinde kısayol yok'
Kur 'acilista'
Sart (Test-Path $acilis) 'yalnız başlangıç seçilince kısayol oluşturuluyor'
Sart (-not (Test-Path $masaustu)) 'masaüstü seçilmediğinde kısayol yok'

$islem = Start-Process "$kok\unins000.exe" -Wait -PassThru -ArgumentList '/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART'
Sart ($islem.ExitCode -eq 0) 'kaldırma programı çalıştı'
for ($i = 0; $i -lt 60 -and (Test-Path "$kok\python"); $i++) { Start-Sleep -Seconds 1 }
Sart (-not (Test-Path "$kok\python\python.exe")) 'program dosyaları kaldırıldı'
Sart (-not (Test-Path $acilis)) 'kısayollar kaldırıldı'
Sart (Test-Path "$veri\aile-butcesi.sqlite3") 'kaldırınca kayıtlar silinmedi'
