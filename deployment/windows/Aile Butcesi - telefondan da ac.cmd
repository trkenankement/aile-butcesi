@echo off
rem Aile Butcesi'ni ev agindaki telefon ve bilgisayarlara da acar.
cd /d "%~dp0"
"python\python.exe" -I -B -X utf8 baslat.py --ag %*
