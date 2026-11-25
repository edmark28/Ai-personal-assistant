@echo off
title Stop Lyra
echo.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0lyra_windows.ps1" -Action stop
echo.
timeout /t 3 >nul
