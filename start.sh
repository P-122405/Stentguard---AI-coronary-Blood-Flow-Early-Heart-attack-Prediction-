#!/usr/bin/env bash
# ============================================================================
#  StentGuard - one-command start (Linux and macOS).
#
#  Run from anywhere: ./start.sh  (or: bash start.sh). It:
#    1. creates the Python virtual environment (.venv) and installs the
#       pinned packages from requirements-lock.txt, if not already done
#    2. builds the frontend (npm install, npm run build) if the build is
#       missing or older than the frontend source
#    3. regenerates the dataset and trains the model, if the trained model
#       is missing (never retrains an existing model)
#    4. seeds the five demonstration patients (safe to run every time)
#    5. starts the backend on http://127.0.0.1:8000 in the background and
#       opens the dashboard in the browser
# ============================================================================
set -u

# Step 6: work from the repository root, whatever the current directory is.
cd "$(dirname "$0")" || { echo "[FAILED] Could not change to the repository folder."; exit 1; }

APP_URL="http://127.0.0.1:8000"
VENV_PY=".venv/bin/python"
BACKEND_LOG="stentguard-backend.log"
BACKEND_PID_FILE=".stentguard-backend.pid"

fail() {
    echo ""
    echo "============================================================"
    echo " StentGuard did not start. Fix the problem above and run start.sh again."
    echo "============================================================"
    exit 1
}

echo ""
echo "============================================================"
echo " StentGuard - starting"
echo "============================================================"

# ------------------------------------------------------------- 1. Python
echo ""
echo "[1/5] Python environment"
# The marker holds the SHA-256 of the requirements-lock.txt that was installed. A missing marker,
# or one written for an older lock file, means the packages are not confirmed for this lock file.
if command -v sha256sum >/dev/null 2>&1; then
    LOCK_HASH=$(sha256sum requirements-lock.txt | awk '{print $1}')
else
    LOCK_HASH=$(shasum -a 256 requirements-lock.txt | awk '{print $1}')
fi
if [ -z "$LOCK_HASH" ]; then
    echo "      [FAILED] Could not read the hash of requirements-lock.txt."
    fail
fi
if [ -x "$VENV_PY" ] && [ "$(cat .venv/.stentguard-installed 2>/dev/null)" = "$LOCK_HASH" ]; then
    echo "      Found .venv with the packages from requirements-lock.txt - skipping installation."
else
    if [ -x "$VENV_PY" ]; then
        echo "      Found .venv, but its packages are not confirmed for this requirements-lock.txt - installing..."
    fi
    if [ ! -x "$VENV_PY" ]; then
        PY_CMD=""
        for candidate in python3.11 python3 python; do
            if command -v "$candidate" >/dev/null 2>&1 && \
               "$candidate" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >/dev/null 2>&1; then
                PY_CMD="$candidate"
                break
            fi
        done
        if [ -z "$PY_CMD" ]; then
            echo "      [FAILED] Python 3.11 or newer was not found."
            echo "      Install it (for example: sudo apt install python3.11 python3.11-venv, or brew install python@3.11),"
            echo "      then run start.sh again."
            fail
        fi
        echo "      Creating .venv with $PY_CMD ..."
        "$PY_CMD" -m venv .venv || { echo "      [FAILED] Could not create the virtual environment in .venv."; fail; }
    fi
    echo "      Installing pinned packages from requirements-lock.txt (this can take a few minutes)..."
    "$VENV_PY" -m pip install --upgrade pip --quiet || { echo "      [FAILED] Could not upgrade pip inside .venv."; fail; }
    "$VENV_PY" -m pip install -r requirements-lock.txt || {
        echo "      [FAILED] pip could not install requirements-lock.txt. The message above says which package.";
        fail; }
    echo "$LOCK_HASH" > ".venv/.stentguard-installed"
    echo "      Python packages installed."
fi

# ------------------------------------------------------------ 2. Frontend
echo ""
echo "[2/5] Frontend build"
if [ -f "frontend/dist/index.html" ] && \
   [ -z "$(find frontend/src -type f -newer frontend/dist/index.html -print -quit)" ]; then
    echo "      Build is present and up to date - skipping."
else
    if [ -f "frontend/dist/index.html" ]; then
        echo "      Build is older than the frontend source. Rebuilding..."
    else
        echo "      No frontend build found. Building the frontend..."
    fi
    if ! command -v npm >/dev/null 2>&1; then
        echo "      [FAILED] npm was not found. Install Node.js 24 LTS from https://nodejs.org and run start.sh again."
        fail
    fi
    (
        cd frontend || exit 1
        if [ ! -d node_modules ]; then
            if [ -f package-lock.json ]; then
                echo "      Installing frontend packages with npm ci from package-lock.json (first run only)..."
                npm ci || exit 1
            else
                echo "      No package-lock.json found - installing frontend packages with npm install (first run only)..."
                npm install || exit 1
            fi
        fi
        npm run build || exit 1
    ) || { echo "      [FAILED] The frontend build failed. The message above says why."; fail; }
    echo "      Frontend built into frontend/dist."
fi

# ------------------------------------------------------- 3. Trained model
echo ""
echo "[3/5] Trained model"
if [ -f "models/random_forest_v1/model.joblib" ]; then
    echo "      Trained model found - skipping training."
else
    echo "      No trained model found. Generating the dataset (medium, seed 20260823)..."
    "$VENV_PY" -m scripts.generate_dataset --size medium --seed 20260823 --write --no-experiment-record || {
        echo "      [FAILED] Dataset generation failed. The message above says why."; fail; }
    echo "      Training the model..."
    "$VENV_PY" -m scripts.train_baseline --no-experiment-record || { echo "      [FAILED] Training failed. The message above says why."; fail; }
    echo "      Model trained and saved to models/random_forest_v1."
fi

# ------------------------------------------------------ 4. Demo patients
echo ""
echo "[4/5] Demonstration patients"
"$VENV_PY" scripts/seed_demo_patients.py || {
    echo "      [FAILED] Seeding the demonstration patients failed. The message above says why."; fail; }

# ------------------------------------------------------ 5. Backend, browser
echo ""
echo "[5/5] Backend"
if [ -f "$BACKEND_PID_FILE" ] && kill -0 "$(cat "$BACKEND_PID_FILE")" 2>/dev/null; then
    echo "      A StentGuard backend is already running (pid $(cat "$BACKEND_PID_FILE"))."
else
    echo "      Starting the backend in the background (log: $BACKEND_LOG)..."
    nohup "$VENV_PY" -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000 >"$BACKEND_LOG" 2>&1 &
    echo $! > "$BACKEND_PID_FILE"
fi

ready=""
for _ in $(seq 1 60); do
    if curl -fsS "$APP_URL/health" >/dev/null 2>&1; then
        ready="yes"
        break
    fi
    sleep 1
done
if [ -z "$ready" ]; then
    echo "      [FAILED] The backend did not answer on $APP_URL within 60 seconds."
    echo "      Look at $BACKEND_LOG for the error."
    fail
fi
echo "      Backend is running. Opening the dashboard..."
if command -v xdg-open >/dev/null 2>&1; then
    xdg-open "$APP_URL" >/dev/null 2>&1 || true
elif command -v open >/dev/null 2>&1; then
    open "$APP_URL" || true
else
    echo "      Open $APP_URL in your browser."
fi

echo ""
echo "============================================================"
echo " StentGuard is running at $APP_URL"
echo " To stop it: kill \$(cat $BACKEND_PID_FILE)"
echo "============================================================"
echo ""
exit 0
