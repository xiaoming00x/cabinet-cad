@echo off
setlocal
chcp 65001 >nul
set "ROOT=%~dp0.."
cd /d "%ROOT%"

echo Building standalone CabinetGen.exe (PyInstaller onedir)...
python -m PyInstaller --noconfirm --clean ^
  --name CabinetGen ^
  --onedir ^
  --console ^
  --add-data "params.json;." ^
  --hidden-import cadquery ^
  --hidden-import ezdxf ^
  --hidden-import matplotlib ^
  --hidden-import matplotlib.backends.backend_pdf ^
  --hidden-import matplotlib.backends.backend_agg ^
  --collect-data ezdxf ^
  --collect-data matplotlib ^
  --exclude-module scipy ^
  --exclude-module numba ^
  --exclude-module llvmlite ^
  --exclude-module IPython ^
  --exclude-module PyQt5 ^
  --exclude-module PySide6 ^
  generator.py
if errorlevel 1 (
    echo [ERROR] Build failed. Fall back to install.bat + run.bat.
    pause
    exit /b 1
)
echo [DONE] exe at: %ROOT%\dist\CabinetGen\CabinetGen.exe
pause
