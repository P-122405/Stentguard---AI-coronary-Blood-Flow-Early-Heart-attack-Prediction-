"""Reference ward run: seven patients for 300 s, one ward viewer, and an acknowledgement of
Patient D's critical alarm at about 60 s. Writes docs/report/measurements/ward_reference_300s.json.

Run from the repository root, with the repo's venv and no other backend or browser running:

    .venv\\Scripts\\python.exe -I docs\\report\\measurements\\ward_reference_run.py

The script starts the real application in this process (uvicorn on a thread), starts the ward
through HTTP, holds one real /ward/stream websocket viewer, and samples each ward runner's latest
frame. It reads the ward's alarm events back from the events table, so the timeline is the one
the application recorded, not one the script inferred. It stops the ward at the end. Clear the
history afterwards with `scripts/seed_demo_patients.py --clean-history`.
"""
import json
import pathlib
import statistics
import sys
import threading
import time
from datetime import datetime

REPO = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO))
RUN_S = 300.0
ACK_AT_S = 60.0
PORT = 8790
OUT = REPO / "docs" / "report" / "measurements" / "ward_reference_300s.json"

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from websockets.sync.client import connect  # noqa: E402

from backend.app.core.db import get_connection  # noqa: E402
from backend.app.main import app  # noqa: E402
from backend.app.services import simulation_stream  # noqa: E402
from backend.app.services.ward import get_ward_monitor  # noqa: E402

base = f"http://127.0.0.1:{PORT}"
server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning"))
threading.Thread(target=server.run, daemon=True).start()
for _ in range(300):
    try:
        if httpx.get(f"{base}/health", timeout=1).status_code == 200:
            break
    except httpx.HTTPError:
        time.sleep(0.1)

ward = get_ward_monitor()
started = httpx.post(f"{base}/ward/start", timeout=120)
started.raise_for_status()
ward_started_at = ward.started_at
print("ward started", ward_started_at, flush=True)

viewer = connect(f"ws://127.0.0.1:{PORT}/ward/stream", open_timeout=10)
drained = {"n": 0, "stop": False}


def _drain():
    while not drained["stop"]:
        try:
            viewer.recv(timeout=1)
            drained["n"] += 1
        except TimeoutError:
            pass
        except Exception:
            return


threading.Thread(target=_drain, daemon=True).start()

members = list(ward._members)
names = {m.simulation_session_id: m.name for m in members}
changes = {m.simulation_session_id: [] for m in members}
last_idx = {m.simulation_session_id: object() for m in members}
acknowledged = None

cpu0 = time.process_time()
wall0 = time.perf_counter()
while True:
    now = time.perf_counter()
    elapsed = now - wall0
    if elapsed >= RUN_S:
        break
    if acknowledged is None and elapsed >= ACK_AT_S:
        snapshot = httpx.get(f"{base}/ward/snapshot", timeout=10).json()
        critical = [a for a in snapshot["alarms"] if a["patient_name"].startswith("Patient D") and a["level"] == "critical" and not a["acknowledged"]]
        if critical:
            httpx.post(f"{base}/ward/alarms/{critical[0]['id']}/acknowledge", timeout=10).raise_for_status()
            acknowledged = round(elapsed, 2)
            print("acknowledged Patient D critical at", acknowledged, "s", flush=True)
    for m in ward._members:
        sid = m.simulation_session_id
        frame = simulation_stream.runner_for(sid, ward._store).latest
        idx = frame.get("ml_window_index") if frame else None
        if idx is not None and idx != last_idx[sid]:
            last_idx[sid] = idx
            changes[sid].append((now, idx))
    time.sleep(0.01)
wall = time.perf_counter() - wall0
cpu = time.process_time() - cpu0

httpx.post(f"{base}/ward/stop", timeout=60)
drained["stop"] = True
viewer.close()
server.should_exit = True

per_patient = {}
for sid, pts in changes.items():
    times = [t for t, _ in pts]
    gaps = [b - a for a, b in zip(times, times[1:])]
    per_patient[names[sid]] = {
        "ml_windows": len(pts),
        "mean_gap_s": round(statistics.mean(gaps), 3) if gaps else None,
        "max_gap_s": round(max(gaps), 3) if gaps else None,
    }

start_dt = datetime.fromisoformat(ward_started_at)
timeline = []
conn = get_connection()
rows = conn.execute(
    "SELECT e.recorded_at, e.event_type, e.severity, e.message, p.label "
    "FROM events e JOIN monitoring_sessions m ON e.session_id = m.session_id "
    "JOIN patients p ON p.patient_id = m.patient_id "
    "WHERE e.event_type LIKE 'ward_alarm%' ORDER BY e.recorded_at"
).fetchall()
for recorded_at, event_type, severity, message, label in rows:
    at = datetime.fromisoformat(recorded_at)
    if at < start_dt:
        continue
    timeline.append({
        "t_s": round((at - start_dt).total_seconds(), 2),
        "event": event_type,
        "patient": label,
        "level": severity,
        "message": message,
    })

result = {
    "label": "reference ward run, 300 s, seven patients, one viewer",
    "ward_started_at": ward_started_at,
    "run_seconds": round(wall, 1),
    "acknowledged_patient_d_critical_at_s": acknowledged,
    "cpu_percent_of_one_core": round(100 * cpu / wall, 1),
    "frames_seen_by_viewer": drained["n"],
    "patients": per_patient,
    "alarm_timeline": timeline,
}
OUT.write_text(json.dumps(result, indent=2), encoding="utf-8")
print(json.dumps({k: result[k] for k in ("run_seconds", "cpu_percent_of_one_core", "acknowledged_patient_d_critical_at_s")}, indent=2))
print("timeline rows:", len(timeline), "->", OUT)
