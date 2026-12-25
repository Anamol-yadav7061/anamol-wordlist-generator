# ANAMOL WORDLIST GENERATOR — Windows PowerShell Installer
# Run: powershell -ExecutionPolicy Bypass -File install.ps1
$ErrorActionPreference = "Stop"

Write-Host "⚡ ANAMOL WORDLIST GENERATOR — Windows Installer" -ForegroundColor Cyan

$Python = $null
foreach ($cand in @("python", "python3", "py")) {
    if (Get-Command $cand -ErrorAction SilentlyContinue) {
        $Python = $cand
        break
    }
}

if (-not $Python) {
    Write-Host "[-] Python 3.9+ not found. Install from https://www.python.org/downloads/ and re-run." -ForegroundColor Red
    exit 1
}

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
& $Python (Join-Path $ScriptDir "bootstrap.py")

$BinDir = Join-Path $env:LOCALAPPDATA "anamol-wlgen\bin"
$UserPath = [Environment]::GetEnvironmentVariable("Path", "User")
if (-not $UserPath) { $UserPath = "" }
if ($UserPath.Split(";") -notcontains $BinDir) {
    $NewPath = if ($UserPath) { "$UserPath;$BinDir" } else { $BinDir }
    [Environment]::SetEnvironmentVariable("Path", $NewPath, "User")
    Write-Host "[+] Added $BinDir to your User PATH. Restart your terminal to use 'wlgen'." -ForegroundColor Green
}

if (-not (Get-Command "g++" -ErrorAction SilentlyContinue) -and -not (Get-Command "clang++" -ErrorAction SilentlyContinue) -and -not (Get-Command "cl" -ErrorAction SilentlyContinue)) {
    Write-Host ""
    Write-Host "Optional: Install MinGW-w64 (g++) or MSVC Build Tools for the C++17 native engine." -ForegroundColor Yellow
    Write-Host "Then run: wlgen doctor --compile" -ForegroundColor Yellow
}
