param(
    [string]$WikiUrl = "https://github.com/evg1394/auto-insurer-zcode.wiki.git"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Source = Join-Path $Root "docs\wiki"
$Work = Join-Path $env:TEMP "auto-insurer-wiki"

if (-not (Test-Path $Source)) { throw "Не найдена папка $Source" }
if (Test-Path $Work) { Remove-Item $Work -Recurse -Force }
git clone $WikiUrl $Work
if ($LASTEXITCODE -ne 0) {
    Write-Host "Wiki ещё не инициализирована. GitHub создаёт wiki-репозиторий только после первой страницы."
    Write-Host 'Откройте https://github.com/evg1394/auto-insurer-zcode/wiki , нажмите «Create the first page»,'
    Write-Host "сохраните любую страницу и запустите этот скрипт снова."
    exit 1
}
Copy-Item (Join-Path $Source "*.md") $Work -Force
Push-Location $Work
git add .
git -c user.name="AutoInsurer" -c user.email="auto-insurer@users.noreply.github.com" commit -m "Update help pages"
if ($LASTEXITCODE -ne 0) { Write-Host "Нечего публиковать."; Pop-Location; exit 0 }
git push
Pop-Location
Write-Host "Wiki обновлена: https://github.com/evg1394/auto-insurer-zcode/wiki"
