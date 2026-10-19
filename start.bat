@echo off
rem ============================================================================
rem  StentGuard - one-command start (Windows).
rem
rem  Run from anywhere (double-click it, or type start.bat). On a fresh clone it:
rem    1. creates the Python virtual environment (.venv) and installs the
rem       pinned packages from requirements-lock.txt, if not already done
rem    2. installs the frontend packages (npm install) if frontend\node_modules is missing
rem    3. trains the model if models\random_forest_v1\model.joblib is missing (about 30 s, first run only)
rem    4. seeds the demonstration patients only if the database has no patients
rem    5. starts the backend (http://localhost:8000) and the frontend dev server
rem       (http://localhost:5173), waits until both respond, then opens the dashboard
rem ============================================================================
setlocal EnableExtensions EnableDelayedExpansion

rem Work from the repository root, whatever the current directory is.
cd /d "%~dp0"
set "APP_URL=http://localhost:5173"
set "API_URL=http://localhost:8000"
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
if not defined LOCK_HASH goto :fail_lockhash
if exist "%VENV_PY%" goto :check_venv
goto :create_venv

:check_venv
set "INSTALLED_HASH="
if exist ".venv\.stentguard-installed" set /p INSTALLED_HASH=<".venv\.stentguard-installed"
if "!INSTALLED_HASH!"=="!LOCK_HASH!" goto :python_ready
echo       Found .venv, but its packages are not confirmed for this requirements-lock.txt. Installing...
goto :install_packages

:create_venv
call :find_python
if errorlevel 1 goto :fail_python
echo       Creating .venv with %PY_DESC% ...
%PY_CMD% -m venv .venv
if errorlevel 1 goto :fail_venv

:install_packages
echo       Installing pinned packages from requirements-lock.txt. This can take a few minutes on the first run...
"%VENV_PY%" -m pip install --upgrade pip --quiet
if errorlevel 1 goto :fail_pip_upgrade
"%VENV_PY%" -m pip install -r requirements-lock.txt
if errorlevel 1 goto :fail_pip_install
> ".venv\.stentguard-installed" echo %LOCK_HASH%
echo       Python packages installed.
goto :python_ready

:python_ready
echo       Python environment is ready.

rem ------------------------------------------------------- 2. Frontend packages
echo.
echo [2/5] Frontend packages
if exist "frontend\node_modules\" goto :frontend_ready
where npm >nul 2>nul
if errorlevel 1 goto :fail_npm
echo       Installing frontend packages with npm. This can take a minute on the first run...
pushd frontend
if exist package-lock.json (call npm ci) else (call npm install)
set "NPM_RESULT=!errorlevel!"
popd
if not "!NPM_RESULT!"=="0" goto :fail_npm_install
:frontend_ready
echo       Frontend packages are ready.

rem ---------------------------------------------------------- 3. Trained model
echo.
echo [3/5] Trained model
if exist "models\random_forest_v1\model.joblib" goto :model_ready
echo       Training model (about 30 s, first run only)...
"%VENV_PY%" -m scripts.generate_dataset --size medium --seed 20260823 --write --no-experiment-record
if errorlevel 1 goto :fail_dataset
"%VENV_PY%" -m scripts.train_baseline --no-experiment-record
if errorlevel 1 goto :fail_training
echo       Model trained and saved to models\random_forest_v1.
goto :after_model
:model_ready
echo       Trained model found. Skipping training.
:after_model

rem ------------------------------------------------------- 4. Demo patients
echo.
echo [4/5] Demonstration patients
set "PATIENT_COUNT=0"
for /f "delims=" %%N in ('"%VENV_PY%" scripts\count_patients.py') do set "PATIENT_COUNT=%%N"
if not "!PATIENT_COUNT!"=="0" goto :seed_skip
"%VENV_PY%" scripts\seed_demo_patients.py
if errorlevel 1 goto :fail_seed
echo       Demonstration patients added.
goto :after_seed
:seed_skip
echo       The database already has !PATIENT_COUNT! patients. Skipping the demonstration seed.
:after_seed

rem ------------------------------------------------- 5. Backend, frontend, browser
echo.
echo [5/5] Starting StentGuard
echo       Starting the backend in its own window...
start "StentGuard backend" /min cmd /k ""%VENV_PY%" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000"
echo       Starting the frontend dev server in its own window...
start "StentGuard frontend" /min cmd /k "cd /d "%~dp0frontend" && npm run dev -- --port 5173 --strictPort"
echo       Waiting for both to respond. This can take up to a minute...
set "BACKEND_OK="
set "FRONTEND_OK="
for /l %%I in (1,1,90) do call :probe_both
if not defined BACKEND_OK goto :fail_backend_wait
if not defined FRONTEND_OK goto :fail_frontend_wait
echo       Backend is up at %API_URL%.
echo       Frontend is up at %APP_URL%. Opening the dashboard...
start "" "%APP_URL%"

echo.
echo ============================================================
echo  StentGuard is running at %APP_URL%
echo  To stop it, close the "StentGuard backend" and
echo  "StentGuard frontend" windows.
echo ============================================================
echo.
pause
exit /b 0

rem ============================================================ helpers
:probe_both
if not defined BACKEND_OK (
    powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri '%API_URL%/health' -TimeoutSec 10; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>nul
    if not errorlevel 1 set "BACKEND_OK=yes"
)
if not defined FRONTEND_OK (
    powershell -NoProfile -Command "try { $r = Invoke-WebRequest -UseBasicParsing -Uri '%APP_URL%/' -TimeoutSec 10; if ($r.StatusCode -eq 200) { exit 0 } else { exit 1 } } catch { exit 1 }" >nul 2>nul
    if not errorlevel 1 set "FRONTEND_OK=yes"
)
if defined BACKEND_OK if defined FRONTEND_OK exit /b 0
ping -n 2 127.0.0.1 >nul
exit /b 0

:find_python
set "PY_CMD="
set "PY_DESC="
py -3.11 -c "import sys" >nul 2>nul
if not errorlevel 1 (
    set "PY_CMD=py -3.11"
    set "PY_DESC=Python 3.11 ^(py launcher^)"
    exit /b 0
)
python -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>nul
if not errorlevel 1 (
    set "PY_CMD=python"
    set "PY_DESC=the python on PATH"
    exit /b 0
)
exit /b 1

:fail_lockhash
echo       [FAILED] Could not read the hash of requirements-lock.txt.
goto :fail

:fail_python
echo       [FAILED] Python 3.11 or newer was not found.
echo       Install Python 3.11 from https://www.python.org/downloads/ - tick Add python.exe to PATH -
echo       then run start.bat again.
goto :fail

:fail_venv
echo       [FAILED] Could not create the virtual environment in .venv.
goto :fail

:fail_pip_upgrade
echo       [FAILED] Could not upgrade pip inside .venv.
goto :fail

:fail_pip_install
echo       [FAILED] pip could not install requirements-lock.txt. The message above says which package.
goto :fail

:fail_npm
echo       [FAILED] npm was not found. Install Node.js 24 LTS from https://nodejs.org and run start.bat again.
goto :fail

:fail_npm_install
echo       [FAILED] npm could not install the frontend packages. The message above says why.
goto :fail

:fail_dataset
echo       [FAILED] Dataset generation failed. The message above says why.
goto :fail

:fail_training
echo       [FAILED] Training failed. The message above says why.
goto :fail

:fail_seed
echo       [FAILED] Seeding the demonstration patients failed. The message above says why.
goto :fail

:fail_backend_wait
echo       [FAILED] The backend did not answer on %API_URL% within 90 seconds.
echo       Look in the "StentGuard backend" window for the error.
goto :fail

:fail_frontend_wait
echo       [FAILED] The frontend did not answer on %APP_URL% within 90 seconds.
echo       Look in the "StentGuard frontend" window for the error.
goto :fail

:fail
echo.
echo ============================================================
echo  StentGuard did not start. Fix the problem above and run start.bat again.
echo ============================================================
echo.
pause
exit /b 1
