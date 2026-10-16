# Appendix B — Setup guide

This appendix explains how to run StentGuard. Section B.1 gives the one-command start, which is the way to run the application. Section B.2 lists the steps that the start script performs, so that each one can be run by hand. Section B.3 covers the separate development setup, and Section B.4 the tests and the environment variables.

## B.1 One-command start

On Windows, run the start script in the repository folder by double-clicking it or by typing `start.bat`. On Linux or macOS, run `./start.sh`. Either script can be started from any folder.

The script prints a line for each step, and it opens the dashboard at http://127.0.0.1:8000 when the backend is ready. The dashboard and the API are served from that one port. The interactive API reference is at http://127.0.0.1:8000/docs.

On the first run the script installs everything the application needs. It takes several minutes, mostly for the downloads. Later runs skip every step that is already done, and they are quick.

To stop StentGuard, close the "StentGuard backend" window on Windows. On Linux and macOS, stop the process named in the final message of the script.

If a step fails, the script prints the reason and stops with a message. Fix the problem named in the message and run the script again. The steps are safe to repeat.

## B.2 What the start script does

The script runs five steps in order.

1. **Python environment.** It creates the virtual environment `.venv` with Python 3.11 or newer, if the folder does not exist, and installs the pinned packages from the lock file `requirements-lock.txt`. The lock file pins every package to the version used in development.
2. **Frontend build.** It runs `npm install` and `npm run build` in the frontend folder, if the build is missing or older than the frontend source. The built files go to the `frontend/dist` folder, which the backend serves.
3. **Trained model.** If the trained model is missing, it generates the medium dataset with seed 20260823, and then trains the model. An existing model is never retrained. The generated dataset and the model are regenerable and are not committed to the repository.
4. **Demonstration patients.** It runs the seed script, which creates the seven demonstration patients, Patients A to G. The seed script is idempotent, so running it again creates no duplicates.
5. **Backend and browser.** It starts the backend on http://127.0.0.1:8000, waits until the health route answers, and opens the browser.

Requirements: Python 3.11 or newer, and Node.js 24 with npm. On Windows the script finds Python through the `py` launcher or through `python` on the PATH. On Linux and macOS it looks for `python3.11`, `python3` or `python`.

## B.3 Manual steps and development setup

The steps below are the same as the script's, for a reader who wants to run them one at a time. Run every command from the repository root.

Create the environment and install the pinned packages:

```bash
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-lock.txt    # Windows
.venv/bin/python -m pip install -r requirements-lock.txt        # Linux and macOS
```

Build the frontend:

```bash
cd frontend
npm install
npm run build
cd ..
```

Generate the dataset and train the model:

```bash
python -m scripts.generate_dataset --size medium --seed 20260823 --write
python -m scripts.train_baseline
```

Seed the demonstration patients and start the backend:

```bash
python scripts/seed_demo_patients.py
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

For development, the backend and the frontend run separately, with hot reload. Start the backend with `uvicorn backend.app.main:app --reload`, then in the frontend folder run `npm run dev`. The dashboard is then at http://localhost:5173. In this mode the frontend calls the API at the address given by `VITE_API_BASE_URL`, which defaults to http://localhost:8000. The backend's CORS allow-list permits the development origin by default. A production build (`npm run build`) always calls the API on the page's own origin, so it does not use this setting.

## B.4 Tests and environment variables

Run the backend tests from the repository root with `pytest`. Run the frontend checks from the frontend folder with `npm test`, `npm run typecheck` and `npm run build`.

Two environment variables are read by the backend. Both are optional.

- `STENTGUARD_CORS_ORIGINS` sets the origins allowed for cross-origin requests. Its default is the development origin, http://localhost:5173. The integrated app on port 8000 is same-origin, so it needs no CORS setting.
- `STENTGUARD_LOG_LEVEL` sets the logging level, with the default INFO.

The frontend reads one variable at build or development time.

- `VITE_API_BASE_URL` sets the API address in development. It is ignored by a production build, which uses the page's own origin.
