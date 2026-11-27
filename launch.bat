@echo off
rem Double-click to set up (first time) and start the app.
rem Everything the app needs lives inside this folder:
rem   .uv\       the setup tool (uv)
rem   .python\   the app's own private Python
rem   .venv\     the app's packages (PySide6 ...)
rem Delete the folder and it is all gone. The user never types commands.
setlocal
cd /d "%~dp0"

set "UV=%~dp0.uv\uv.exe"
set "UV_PYTHON_INSTALL_DIR=%~dp0.python"
set "UV_PYTHON_PREFERENCE=only-managed"
set "UV_NO_MODIFY_PATH=1"

if not exist "%UV%" (
    echo First-time setup: getting uv, the tool that manages Python for this app...
    powershell -NoProfile -ExecutionPolicy Bypass -Command "$env:UV_INSTALL_DIR='%~dp0.uv'; irm https://astral.sh/uv/install.ps1 | iex"
)
if not exist "%UV%" (
    echo.
    echo Could not get uv. Open Claude in this folder and say: "launch.bat failed".
    pause
    exit /b 1
)

echo Getting the app ready...
"%UV%" sync --quiet
if errorlevel 1 (
    echo.
    echo Setup did not finish. Open Claude in this folder and say: "launch.bat failed".
    pause
    exit /b 1
)

start "" ".venv\Scripts\pythonw.exe" -m base
endlocal
