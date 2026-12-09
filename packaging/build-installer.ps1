param(
    [string]$Version = "",
    [string]$OutputDir = "",
    [switch]$SkipPortable
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
if (-not $OutputDir) { $OutputDir = Join-Path $Root "dist" }
$Iscc = Join-Path $env:LOCALAPPDATA "Programs\Inno Setup 6\ISCC.exe"
if (-not $Version) {
    $IssText = Get-Content (Join-Path $PSScriptRoot "installer.iss") -Raw
    $Version = [regex]::Match($IssText, '#define MyAppVersion "([^"]+)"').Groups[1].Value
}
if (-not $Version) { throw "Не удалось определить версию из installer.iss" }

if (-not $SkipPortable) {
    powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot "build-portable.ps1") -Version $Version
}
if (-not (Test-Path $Iscc)) { throw "Inno Setup не найден: $Iscc" }
New-Item -ItemType Directory -Path $OutputDir -Force | Out-Null

& $Iscc "/O$OutputDir" (Join-Path $PSScriptRoot "installer.iss")
if ($LASTEXITCODE -ne 0) { throw "ISCC завершился с кодом $LASTEXITCODE" }

$setup = Join-Path $OutputDir "AutoInsurer-$Version-Setup.exe"
if (-not (Test-Path $setup)) { throw "Установщик не найден: $setup" }
$hash = Get-FileHash $setup -Algorithm SHA256
Set-Content -Path (Join-Path $OutputDir "SHA256SUMS.txt") -Value ($hash.Hash + "  " + (Split-Path -Leaf $setup)) -Encoding ASCII
Write-Host ("Готово: {0} ({1:N0} МБ)" -f $setup, ((Get-Item $setup).Length / 1MB))
