@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

rem --- Auto Insurer CRM: start the database if needed, then the app (port 8898) ---
powershell -NoProfile -ExecutionPolicy Bypass -Command "Get-Service -Name 'postgresql*' -ErrorAction SilentlyContinue | Where-Object Status -ne 'Running' | ForEach-Object { Start-Service $_.Name }"

if not exist ".venv\Scripts\python.exe" (
  echo The virtual environment is missing.
  echo Create it once:  py -3.14 -m venv .venv
  echo Then:            .venv\Scripts\pip install -e ".[dev]"
  pause
  exit /b 1
)

set AUTO_INSURER_API_PORT=8898
".venv\Scripts\python.exe" -m auto_insurer.main
