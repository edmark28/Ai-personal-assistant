@echo off
setlocal
title Lyra - Windows setup
cd /d "%~dp0.."

echo.
echo   LYRA  -  Windows startup setup
echo   ==============================
echo.

if exist ".venv\Scripts\pythonw.exe" goto have_venv
echo   Creating Python environment (first time only)...
python -m venv .venv
if errorlevel 1 goto no_python
".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto pip_failed
:have_venv

if exist ".env" goto have_env
copy ".env.example" ".env" >nul
echo   Created .env  -  open it and add your ANTHROPIC_API_KEY before starting Lyra.
:have_env

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0lyra_windows.ps1" -Action install
if errorlevel 1 goto ps_failed

echo.
echo   Done! Lyra will now start automatically every time you log in.
echo   - Open her any time with the "Lyra" icon on your desktop.
echo   - Stop her with scripts\stop_lyra.bat
echo   - Undo this with scripts\uninstall_windows_startup.bat
echo   - Logs are in data\lyra.log
echo.
choice /c YN /m "  Start Lyra now"
if errorlevel 2 goto end
start "" ".venv\Scripts\pythonw.exe" run.py
goto end

:no_python
echo.
echo   Python was not found. Install Python 3.10+ from python.org
echo   and tick "Add Python to PATH" during setup, then run this again.
goto end

:pip_failed
echo.
echo   Installing the requirements failed. Check your internet connection and try again.
goto end

:ps_failed
echo.
echo   Creating the shortcuts failed (see the message above).

:end
echo.
pause
