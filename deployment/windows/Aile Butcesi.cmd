@echo off
rem Aile Butcesi'ni bu bilgisayarda acar. Pencereyi kapatmak uygulamayi kapatir.
cd /d "%~dp0"
"python\python.exe" -I -B -X utf8 baslat.py %*
