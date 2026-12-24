@echo off
rem Unutulan yonetici sifresini kaldirir; kayitlara dokunmaz.
cd /d "%~dp0"
"python\python.exe" -I -B -X utf8 baslat.py --yonetici-sifirla %*
