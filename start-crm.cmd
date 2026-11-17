@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

rem --- Auto Insurer CRM ---
rem 1. If the database is not answering on 127.0.0.1:5432, try to start a PostgreSQL service.
rem    Foreign services (for example "PostgreSQL_For_Odoo") are skipped silently: no admin rights, no errors.
powershell -NoProfile -ExecutionPolicy Bypass -Command "$ErrorActionPreference='SilentlyContinue'; $db = Get-NetTCPConnection -LocalPort 5432 -State Listen -ErrorAction SilentlyContinue; if (-not $db) { Get-Service -Name 'postgresql*' -ErrorAction SilentlyContinue | Where-Object { $_.Status -ne 'Running' -and $_.Name -match '^postgresql-x64' } | ForEach-Object { try { Start-Service -Name $_.Name -ErrorAction Stop } catch { } }; Start-Sleep -Seconds 2; $db = Get-NetTCPConnection -LocalPort 5432 -State Listen -ErrorAction SilentlyContinue; if (-not $db) { exit 1 } }" 2>nul
if errorlevel 1 (
  echo.
  echo   PostgreSQL не отвечает на порту 5432.
  echo   Запустите службу PostgreSQL и попробуйте снова.
  echo.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo.
  echo   Не найдено виртуальное окружение .venv.
  echo   Создайте его один раз:
  echo       py -3.14 -m venv .venv
  echo       .venv\Scripts\pip install -e ".[dev]"
  echo.
  pause
  exit /b 1
)

rem --- apply database migrations (safe: only adds what is missing) ---
".venv\Scripts\python.exe" -m alembic upgrade head
if errorlevel 1 (
  echo.
  echo   Не удалось обновить схему базы данных.
  echo   Проверьте, что PostgreSQL запущен, и попробуйте снова.
  echo.
  pause
  exit /b 1
)

set AUTO_INSURER_API_PORT=8898
".venv\Scripts\python.exe" -m auto_insurer.main
