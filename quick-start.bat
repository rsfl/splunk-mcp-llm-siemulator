@echo off
setlocal
cd /d "%~dp0"
where pwsh.exe >nul 2>&1
if %errorlevel%==0 (
    pwsh.exe -NoProfile -File "%~dp0start-raw-hec-lab.ps1"
) else (
    powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-raw-hec-lab.ps1"
)
if errorlevel 1 (
    echo SIEMulator setup failed. Review the error above.
    pause
    exit /b 1
)
pause
