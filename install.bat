@echo off
setlocal
echo ANAMOL WORDLIST GENERATOR - Windows Installer
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1"
if errorlevel 1 (
    echo.
    echo Falling back to direct bootstrap.py...
    where python >nul 2>nul && (python "%~dp0bootstrap.py") || (
        where py >nul 2>nul && (py -3 "%~dp0bootstrap.py") || (
            echo [-] Python 3.9+ not found. Please install Python first.
            exit /b 1
        )
    )
)
endlocal
