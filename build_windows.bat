@echo off
REM Gera dist\Transcritor\Transcritor.exe (rode no Windows, com Python 3.10-3.12)
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv-build\Scripts\python.exe" (
    py -3 -m venv .venv-build 2>nul || python -m venv .venv-build
)
".venv-build\Scripts\python.exe" -m pip install --upgrade pip
".venv-build\Scripts\python.exe" -m pip install -r requirements-build.txt || goto erro
".venv-build\Scripts\python.exe" -m PyInstaller transcritor.spec --noconfirm --clean || goto erro
copy /Y config.json dist\Transcritor\config.json >nul
echo.
echo Pronto: dist\Transcritor\Transcritor.exe
pause
goto :eof
:erro
echo Falha ao gerar o executavel.
pause
