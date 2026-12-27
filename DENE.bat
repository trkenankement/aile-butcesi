@echo off
rem Cift tiklayinca uydurma bir aileyle deneme surumunu acar. Gercek kayitlara dokunmaz.
cd /d "%~dp0"
set "PY="
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if not errorlevel 1 (set "PY=py -3" & goto calistir)
python -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if not errorlevel 1 (set "PY=python" & goto calistir)
echo.
echo Python 3.11 ya da ustu bulunamadi.
echo 1. https://www.python.org/downloads/ adresinden indirip kurun.
echo 2. Kurulumda "Add python.exe to PATH" kutusunu isaretleyin.
echo 3. Bu dosyaya yeniden cift tiklayin.
echo.
pause
exit /b 1

:calistir
echo Deneme aciliyor. Bu pencere acik kaldigi surece uygulama calisir.
echo Kapatmak icin bu pencereyi kapatin.
echo.
%PY% app\src\server\demo.py --ac
pause
