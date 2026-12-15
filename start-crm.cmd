@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

rem --- Auto Insurer CRM ---
rem By default the CRM uses a local SQLite database (data/auto_insurer.db);
rem set AUTO_INSURER_DATABASE_URL in .env to keep using PostgreSQL.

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

rem --- apply database migrations (SQLite: create schema; PostgreSQL: upgrade) ---
".venv\Scripts\python.exe" -m alembic upgrade head
if errorlevel 1 (
  echo.
  echo   Не удалось обновить схему базы данных.
  echo   Проверьте настройки базы данных и попробуйте снова.
  echo.
  pause
  exit /b 1
)

set AUTO_INSURER_API_PORT=8898
".venv\Scripts\python.exe" -m auto_insurer.main
