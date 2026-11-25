@echo off
title Lyra setup check
cd /d "%~dp0.."
if exist ".venv\Scripts\python.exe" (".venv\Scripts\python.exe" scripts\check_setup.py) else (python scripts\check_setup.py)
echo.
pause
