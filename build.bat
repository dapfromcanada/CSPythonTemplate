@echo off
rem ============================================================
rem  Release build (programmer / release gate). Domain experts don't need this.
rem
rem  1. Makes sure the app's own tools are installed (run launch.bat once first)
rem  2. Runs ALL tests - never ships a build that fails its own tests
rem  3. Builds dist\<App>\<App>.exe with its private Python inside (PyInstaller)
rem  4. Runs the PACKAGED exe's selftest against samples\ (proves the build works)
rem  5. Zips it: dist\<App>_<version>.zip, ready to hand out
rem
rem  build.bat /skiptests   build without the test run (not for releases)
rem  set NOPAUSE=1          no "press a key" at the end (when Claude runs it)
rem ============================================================
setlocal
cd /d "%~dp0"

set "UV=%~dp0.uv\uv.exe"
set "PY=%~dp0.venv\Scripts\python.exe"
set "UV_PYTHON_INSTALL_DIR=%~dp0.python"
set "UV_PYTHON_PREFERENCE=only-managed"

if not exist "%UV%" (
    echo  ERROR: run launch.bat once first, so the app's own tools are installed.
    goto :fail
)

echo === Getting build tools ready ===
"%UV%" sync --quiet
if errorlevel 1 goto :fail

rem Read the app's name and version from app\app_info.py (the one place they live).
set "VARS=%TEMP%\app_build_vars.bat"
"%PY%" -c "from app import app_info as a; print(f'set NAME={a.NAME}'); print(f'set VERSION={a.VERSION}'); print(f'set PROTO={a.PROTOTYPE}')" > "%VARS%"
if errorlevel 1 goto :fail
call "%VARS%"
del "%VARS%"
if "%NAME%"=="" (
    echo  ERROR: could not read the app name from app\app_info.py
    goto :fail
)

if /i "%~1"=="/skiptests" goto :build
echo === Running tests ===
"%PY%" -m pytest -q
if errorlevel 1 (
    echo.
    echo  BUILD STOPPED: tests failed. Fix them first.
    goto :fail
)

:build
echo === Building dist\%NAME%\%NAME%.exe  (version %VERSION%) ===
set "ICON="
if exist "app\icon.ico" set "ICON=--icon %~dp0app\icon.ico"
"%PY%" -m PyInstaller --noconfirm --clean --windowed --log-level WARN ^
    --name "%NAME%" --paths "%~dp0." ^
    --collect-submodules base --collect-submodules app ^
    --add-data "%~dp0resources;resources" --add-data "%~dp0app\rules.yaml;app" ^
    --add-data "%~dp0app\icon.ico;app" ^
    --distpath "%~dp0dist" --workpath "%~dp0build" --specpath "%~dp0build" ^
    %ICON% run_app.py
if errorlevel 1 (
    echo  BUILD FAILED.
    goto :fail
)

echo === Checking the packaged app (selftest) ===
set "REPORT=%TEMP%\%NAME%_selftest.txt"
if exist "%REPORT%" del "%REPORT%"
start "" /wait "dist\%NAME%\%NAME%.exe" selftest --samples-folder "%~dp0samples" --output-file "%REPORT%"
set "RC=%errorlevel%"
if exist "%REPORT%" (type "%REPORT%") else (echo  The packaged app wrote no selftest report.)
if not "%RC%"=="0" (
    echo.
    echo  BUILD NOT OK: the packaged app failed its selftest, exit code %RC%.
    goto :fail
)

echo === Zipping ===
powershell -NoProfile -Command "Compress-Archive -Path 'dist\%NAME%\*' -DestinationPath 'dist\%NAME%_%VERSION%.zip' -Force"
if errorlevel 1 goto :fail

echo.
echo  Done:  dist\%NAME%_%VERSION%.zip
if /i "%PROTO%"=="True" echo  NOTE: this build is still marked PROTOTYPE (app\app_info.py). Not for release.
if not "%NOPAUSE%"=="1" pause
exit /b 0

:fail
if not "%NOPAUSE%"=="1" pause
exit /b 1
