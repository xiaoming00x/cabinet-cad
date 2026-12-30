@echo off
setlocal
chcp 65001 >nul
set "ROOT=%~dp0.."
set "VENV=%ROOT%\.venv"
cd /d "%ROOT%"

echo ============================================================
echo  CabinetGen 19-inch Subrack - One-Click Installer (Windows)
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [ERROR] Python not found in PATH.
    echo         Install Python 3.10-3.13 x64 from https://www.python.org/downloads/
    echo         and check "Add python.exe to PATH" during install.
    pause
    exit /b 1
)

echo [1/4] Creating isolated environment: %VENV%
if not exist "%VENV%\Scripts\python.exe" (
    python -m venv "%VENV%"
    if errorlevel 1 goto :fail
)

echo [2/4] Installing locked dependencies...
"%VENV%\Scripts\python.exe" -m pip install --upgrade pip --quiet
if errorlevel 1 goto :fail
"%VENV%\Scripts\python.exe" -m pip install -r requirements.txt --quiet
if errorlevel 1 goto :fail

echo [3/4] Verifying imports...
"%VENV%\Scripts\python.exe" -c "import cadquery, ezdxf, matplotlib; print('  imports OK')"
if errorlevel 1 goto :fail

echo [4/4] Generating sample batch...
"%VENV%\Scripts\python.exe" generator.py --params params.json --out out
if errorlevel 1 goto :fail

echo.
echo [DONE] Installed. Next time just double-click run.bat
echo        Output folder: %ROOT%\out
pause
exit /b 0

:fail
echo.
echo [FAILED] Installation failed. Check network access and Python version.
pause
exit /b 1
