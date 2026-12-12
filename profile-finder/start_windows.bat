@echo off
rem Double-click to start Profile Finder. First run sets up Python packages.
cd /d "%~dp0"
if not exist .venv (
  python -m venv .venv || (echo Install Python 3.10+ from python.org first. & pause & exit /b 1)
  .venv\Scripts\python -m pip install -r requirements.txt
)
echo Allow Python through the Windows firewall if asked, so your phone can connect.
.venv\Scripts\python app.py
pause
