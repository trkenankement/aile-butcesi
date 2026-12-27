@echo off
rem Unutulan yonetici sifresini kaldirir; kayitlara dokunmaz.
cd /d "%~dp0"
if not exist "python\python.exe" (
  echo Program dosyalari bulunamadi. Once zip dosyasinin tamamini bir klasore cikarin,
  echo sonra o klasordeki dosyaya cift tiklayin.
  pause
  exit /b 1
)
"python\python.exe" -I -B -X utf8 baslat.py --yonetici-sifirla %*
