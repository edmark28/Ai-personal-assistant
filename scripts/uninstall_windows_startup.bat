@echo off
title Lyra - remove startup shortcut
echo.
echo   Removing Lyra's Startup and Desktop shortcuts...
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0lyra_windows.ps1" -Action remove
echo   Lyra will no longer start when you log in. (Your data and settings are untouched.)
echo.
pause
