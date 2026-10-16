@echo off
rem ============================================================================
rem  StentGuard - one-command start (Windows).
rem
rem  Run from anywhere (double-click it, or type start.bat). It:
rem    1. creates the Python virtual environment (.venv) and installs the
rem       pinned packages from requirements-lock.txt, if not already done
rem    2. builds the frontend (npm install, npm run build) if the build is
rem       missing or older than the frontend source
rem    3. regenerates the dataset and trains the model, if the trained model
rem       is missing (never retrains an existing model)
rem    4. seeds the five demonstration patients (safe to run every time)
rem    5. starts the backend on http://127.0.0.1:8000 in its own window and
rem       opens the dashboard in the browser
rem ============================================================================
setlocal EnableExtensions EnableDelayedExpansion

rem Step 6: work from the repository root, whatever the current directory is.
cd /d "%~dp0"
set "APP_URL=http://127.0.0.1:8000"
set "VENV_PY=.venv\Scripts\python.exe"

echo.
echo ============================================================
echo  StentGuard - starting
echo ============================================================

rem ---------------------------------------------------------------- 1. Python
echo.
echo [1/5] Python environment
rem The marker holds the SHA-256 of the requirements-lock.txt that was installed. A missing marker,
rem or one written for an older lock file, means the packages are not confirmed for this lock file.
set "LOCK_HASH="
for /f "delims=" %%H in ('powershell -NoProfile -Command "(Get-FileHash -Algorithm SHA256 requirements-lock.txt).Hash"') do set "LOCK_HASH=%%H"
if not defined LOCK_HASH (
    echo       [FAILED] Could not read the hash of requirements-lock.txt.
    goto :fail
)
if exist "%VENV_PY%" (
    set "INSTALLED_HASH="
    if exist ".venv\.stentguard-installed" set /p INSTALLED_HASH=<".venv\.stentguard-installed"
    if "!INSTALLED_HASH!"=="!LOCK_HASH!" (
        echo       Found .venv with the packages from requirements-lock.txt - skipping installation.
        goto :after_python
    )
    echo       Found .venv, but its packages are not confirmed for this requirements-lock.txt - installing...
    goto :install_packages
)

call :find_python
if errorlevel 1 goto :fail_python
echo       Creating .venv with %PY_DESC% ...
%PY_CMD% -m venv .venv
if errorlevel 1 (
    echo       [FAILED] Could not create the virtual environment in .venv.
    goto :fail
)

:install_packages
echo       Installing pinned packages from requirements-lock.txt - this can take a few minutes...
"%VENV_PY%" -m pip install --upgrade pip --quiet
if errorlevel 1 (
    echo       [FAILED] Could not upgrade pip inside .venv.
    goto :fail
)
"%VENV_PY%" -m pip install -r requirements-lock.txt
if errorlevel 1 (
    echo       [FAILED] pip could not install requirements-lock.txt. The message above says which package.
    goto :fail
)
> ".venv\.stentguard-installed" echo %LOCK_HASH%
echo       Python packages installed.

:after_python

rem --------------------------------------------------------------- 2. Frontend
echo.
echo [2/5] Frontend build
set "FRONTEND_STATE=missing"
for /f "delims=" %%S in ('powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\frontend_is_stale.ps1"') do set "FRONTEND_STATE=%%S"
if "!FRONTEND_STATE!"=="fresh" goto :frontend_ok
if "!FRONTEND_STATE!"=="missing" echo       No frontend build found. Building the frontend...
if "!FRONTEND_STATE!"=="stale" echo       The frontend build is older than the source. Rebuilding...
where npm >nul 2>nul
if errorlevel 1 goto :fail_npm
pushd frontend
if not exist "node_modules\" goto :npm_install
goto :npm_build
:npm_install
if exist package-lock.json (
  echo       Installing frontend packages with npm ci from package-lock.json - first run only...
  call npm ci
) else (
  echo       No package-lock.json found - installing frontend packages with npm install - first run only...
  call npm install
)
if errorlevel 1 goto :fail_npm_install
:npm_build
call npm run build
if errorlevel 1 goto :fail_npm_build
popd
echo       Frontend built into frontend\dist.
goto :frontend_ok
:fail_npm
echo       [FAILED] npm was not found. Install Node.js 24 LTS from https://nodejs.org and run start.bat again.
goto :fail
:fail_npm_install
popd
echo       [FAILED] npm install failed. The message above says why.
goto :fail
:fail_npm_build
popd
echo       [FAILED] npm run build failed. The message above says why.
goto :fail
:frontend_ok
echo       Frontend build is ready.

rem ---------------------------------------------------------- 3. Trained model
echo.
echo [3/5] Trained model
if exist "models\random_forest_v1\model.joblib" (
    echo       Trained model found - skipping training.
    goto :after_model
)
echo       No trained model found. Generating the dataset - medium size, seed 20260823...
"%VENV_PY%" -m scripts.generate_dataset --size medium --seed 20260823 --write --no-experiment-record
if errorlevel 1 (
    echo       [FAILED] Dataset generation failed. The message above says why.
    goto :fail
)
echo       Training the model...
"%VENV_PY%" -m scripts.train_baseline --no-experiment-record
if errorlevel 1 (
    echo       [FAILED] Training failed. The message above says why.
    goto :fail
)
echo       Model trained and saved to models\random_forest_v1.

:after_model

rem ------------------------------------------------------- 4. Demo patients
echo.
echo [4/5] Demonstration patients
"%VENV_PY%" scripts\seed_demo_patients.py
if errorlevel 1 (
    echo       [FAILED] Seeding the demonstration patients failed. The message above says why.
    goto :fail
)

rem ------------------------------------------------- 5. Backend and browser
echo.
echo [5/5] Backend
echo       Starting the backend in its own window - close that window to stop StentGuard...
start "StentGuard backend" /min cmd /k ""%VENV_PY%" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000"
set "WAIT_OK="
for /l %%I in (1,1,60) do (
    if not defined WAIT_OK (
        powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri '%APP_URL%/health' -TimeoutSec 2; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>nul
        if not errorlevel 1 set "WAIT_OK=yes"
        if not defined WAIT_OK ping -n 2 127.0.0.1 >nul
    )
)
if not defined WAIT_OK (
    echo       [FAILED] The backend did not answer on %APP_URL% within 60 seconds.
    echo       Look in the "StentGuard backend" window for the error.
    goto :fail
)
echo       Backend is running. Opening the dashboard...
start "" "%APP_URL%"

echo.
echo ============================================================
echo  StentGuard is running at %APP_URL%
echo  To stop it, close the "StentGuard backend" window.
echo ============================================================
echo.
pause
exit /b 0

rem ============================================================ helpers
:find_python
set "PY_CMD="
set "PY_DESC="
py -3.11 -c "import sys" >nul 2>nul
if not errorlevel 1 (
    set "PY_CMD=py -3.11"
    set "PY_DESC=Python 3.11 (py launcher)"
    exit /b 0
)
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if not errorlevel 1 (
    set "PY_CMD=python"
    set "PY_DESC=the python on PATH"
    exit /b 0
)
exit /b 1

:fail_python
echo       [FAILED] Python 3.11 or newer was not found.
echo       Install Python 3.11 from https://www.python.org/downloads/ - tick Add python.exe to PATH -
echo       then run start.bat again.
goto :fail

:fail
echo.
echo ============================================================
echo  StentGuard did not start. Fix the problem above and run start.bat again.
echo ============================================================
echo.
pause
exit /b 1
