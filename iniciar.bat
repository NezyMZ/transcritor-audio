@echo off
chcp 65001 >nul
cd /d "%~dp0"

if not exist ".venv\Scripts\python.exe" (
    echo Criando ambiente Python...
    py -3 -m venv .venv 2>nul || python -m venv .venv
)

if not exist ".venv\instalado.ok" (
    echo Instalando dependencias, somente na primeira vez...
    ".venv\Scripts\python.exe" -m pip install --upgrade pip
    ".venv\Scripts\python.exe" -m pip install -r requirements.txt || goto erro
    echo ok> ".venv\instalado.ok"
)

".venv\Scripts\python.exe" transcritor.py
goto fim

:erro
echo.
echo Falha ao instalar as dependencias. Verifique se o Python 3.10-3.12 esta instalado
echo (marque "Add Python to PATH" no instalador).
pause

:fim
