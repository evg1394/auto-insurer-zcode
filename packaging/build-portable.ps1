param(
    [string]$Version = "0.1.0",
    [string]$PythonHome = "$env:LOCALAPPDATA\Programs\Python\Python314",
    [string]$OutputDir = ""
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
if (-not $OutputDir) { $OutputDir = Join-Path $Root "build\portable\AutoInsurer" }
$VenvSite = Join-Path $Root ".venv\Lib\site-packages"

foreach ($path in @($PythonHome, $VenvSite)) {
    if (-not (Test-Path $path)) { throw "Не найдено: $path" }
}

Write-Host "Очищаю $OutputDir"
if (Test-Path $OutputDir) { Remove-Item $OutputDir -Recurse -Force }
New-Item -ItemType Directory -Path $OutputDir | Out-Null

Write-Host "Копирую Python..."
New-Item -ItemType Directory -Path (Join-Path $OutputDir "python") | Out-Null
Copy-Item (Join-Path $PythonHome "*") (Join-Path $OutputDir "python") -Recurse -Force

Write-Host "Копирую зависимости..."
Copy-Item $VenvSite (Join-Path $OutputDir "site-packages") -Recurse -Force
Get-ChildItem (Join-Path $OutputDir "site-packages") -Filter "_editable*.pth" -ErrorAction SilentlyContinue | Remove-Item -Force

Write-Host "Копирую приложение..."
$AppDir = Join-Path $OutputDir "app\auto_insurer"
New-Item -ItemType Directory -Path $AppDir | Out-Null
Copy-Item (Join-Path $Root "src\auto_insurer\*") $AppDir -Recurse -Force
Copy-Item (Join-Path $Root "alembic") (Join-Path $OutputDir "alembic") -Recurse -Force
Copy-Item (Join-Path $Root "alembic.ini") (Join-Path $OutputDir "alembic.ini") -Force
Copy-Item (Join-Path $Root "models") (Join-Path $OutputDir "models") -Recurse -Force
Copy-Item (Join-Path $Root "LICENSE") (Join-Path $OutputDir "LICENSE") -Force
Copy-Item (Join-Path $Root "THIRD-PARTY-LICENSES.txt") (Join-Path $OutputDir "THIRD-PARTY-LICENSES.txt") -Force
Get-ChildItem $AppDir -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force
Get-ChildItem (Join-Path $OutputDir "alembic") -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force

Write-Host "Собираю лаунчер..."
Copy-Item (Join-Path $Root "packaging\launcher.py") (Join-Path $OutputDir "launcher.py") -Force
Copy-Item (Join-Path $Root "packaging\app.ico") (Join-Path $OutputDir "app.ico") -Force

Set-Content -Path (Join-Path $OutputDir "VERSION") -Value $Version -Encoding ASCII
@"
AutoInsurer CRM $Version
Запуск: ярлык «AutoInsurer CRM» на рабочем столе.
Данные и резервные копии хранятся в папке, выбранной при установке.
"@ | Set-Content -Path (Join-Path $OutputDir "README.txt") -Encoding UTF8

$size = (Get-ChildItem $OutputDir -Recurse -File | Measure-Object Length -Sum).Sum
Write-Host ("Готово: {0} ({1:N0} МБ)" -f $OutputDir, ($size / 1MB))
