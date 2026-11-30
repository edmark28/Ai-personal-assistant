@echo off
title Allow Lyra on your phone
rem Lets devices on your home (Private) network reach Lyra. Run as administrator.
rem Only "Private" networks are allowed, so Lyra stays closed on public Wi-Fi.
set PORT=8765
for /f "tokens=2 delims==" %%p in ('findstr /b /c:"PORT=" "%~dp0..\.env" 2^>nul') do set PORT=%%p
net session >nul 2>&1
if errorlevel 1 (
  echo.
  echo   Please right-click this file and choose "Run as administrator".
  echo.
  pause
  exit /b 1
)
netsh advfirewall firewall delete rule name="Lyra (phone access)" >nul 2>&1
netsh advfirewall firewall add rule name="Lyra (phone access)" dir=in action=allow protocol=TCP localport=%PORT% profile=private
echo.
echo   Done. Phones on your home Wi-Fi can now reach Lyra on port %PORT%.
echo   Make sure Windows treats your Wi-Fi as a Private network:
echo   Settings - Network ^& internet - Wi-Fi - your network - Private network.
echo.
pause
