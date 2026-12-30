@echo off
setlocal
chcp 65001 >nul
set "ROOT=%~dp0.."
cd /d "%ROOT%"

set "PY=%ROOT%\.venv\Scripts\python.exe"
if not exist "%PY%" (
    if exist "%ROOT%\dist\CabinetGen\CabinetGen.exe" (
        "%ROOT%\dist\CabinetGen\CabinetGen.exe" --params "%ROOT%\params.json" --out "%ROOT%\out"
        goto :end
    )
    echo [INFO] First run detected, running installer...
    call "%~dp0install.bat"
    if errorlevel 1 exit /b 1
)

echo ============================================================
echo  CabinetGen - Generating manufacturing files from params.json
echo ============================================================
"%PY%" generator.py --params params.json --out out
if errorlevel 1 (
    echo [ERROR] Generation failed. Check params.json / validation.json
    pause
    exit /b 1
)
echo.
echo [DONE] Files written to: %ROOT%\out
:end
pause
exit /b 0
