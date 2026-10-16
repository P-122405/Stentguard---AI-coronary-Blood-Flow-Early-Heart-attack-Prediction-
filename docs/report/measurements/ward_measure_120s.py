"""Measure the ward under load: CPU (% of one core), ML windows per patient, prediction gaps.

Runs the real app in this process (uvicorn on a thread), starts the ward through HTTP,
holds one real /ward/stream websocket viewer open, and samples each ward runner's latest
frame for the measurement window. Run with the repo's venv:
    python -I measure_ward.py <repo_root> <label> <seconds> <port>
"""
import json
import statistics
import sys
import threading
import time

repo, label, seconds, port = sys.argv[1], sys.argv[2], float(sys.argv[3]), int(sys.argv[4])
sys.path.insert(0, repo)

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from websockets.sync.client import connect  # noqa: E402

from backend.app.main import app  # noqa: E402
from backend.app.services import simulation_stream  # noqa: E402
from backend.app.services.ward import get_ward_monitor  # noqa: E402

base = f"http://127.0.0.1:{port}"
server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
threading.Thread(target=server.run, daemon=True).start()
for _ in range(200):
    try:
        if httpx.get(f"{base}/health", timeout=1).status_code == 200:
            break
    except httpx.HTTPError:
        time.sleep(0.1)

ward = get_ward_monitor()
r = httpx.post(f"{base}/ward/start", timeout=120)
r.raise_for_status()
status = r.json()
print("ward status:", status, flush=True)

viewer = connect(f"ws://127.0.0.1:{port}/ward/stream", open_timeout=10)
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
changes: dict[str, list[tuple[float, int]]] = {m.simulation_session_id: [] for m in members}
last_idx: dict[str, object] = {m.simulation_session_id: object() for m in members}

cpu0 = time.process_time()
wall0 = time.perf_counter()
while True:
    now = time.perf_counter()
    if now - wall0 >= seconds:
        break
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

result = {
    "label": label,
    "seconds": round(wall, 1),
    "cpu_percent_of_one_core": round(100 * cpu / wall, 1),
    "frames_seen_by_viewer": drained["n"],
    "patients": per_patient,
}
out = json.dumps(result, indent=2)
print(out, flush=True)
with open(f"{sys.argv[0]}.{label}.json", "w", encoding="utf-8") as fh:
    fh.write(out)
