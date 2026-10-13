"""Capture one real StreamFrame from a monitored session (Patient D), for the
API reference example. Writes the frame as JSON to the path given as argv[1].

Run from the repository root with the project environment:
    python docs/report/measurements/capture_frame.py out.json
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import backend.app.core.db as db_module  # noqa: E402

db_module.DB_PATH = Path(tempfile.mkdtemp()) / "capture.sqlite3"
db_module.reset_connection()
import scripts.seed_demo_patients as seed  # noqa: E402

seed.seed_demo_patients(db_module.get_connection())
from fastapi.testclient import TestClient  # noqa: E402

from backend.app.main import app  # noqa: E402

with TestClient(app) as client:
    d = next(p for p in client.get("/monitoring/patient-overview").json()["patients"]
             if p["label"].startswith("Patient D"))
    created = client.post("/monitoring/sessions", json={
        "patient_id": d["patient_id"], "procedure_id": d["procedure_id"], "vessel_id": d["vessel_id"]}).json()
    started = client.post(f"/monitoring/sessions/{created['session_id']}/start").json()
    with client.websocket_connect(f"/simulation/{started['simulation_session_id']}/stream") as ws:
        while True:
            frame = ws.receive_json()
            if frame["t"] >= 3.0 and frame.get("ml_prediction") is not None:
                break
        ws.send_json({"action": "stop"})
Path(sys.argv[1]).write_text(json.dumps(frame, indent=2, ensure_ascii=False), encoding="utf-8")
print("t =", frame["t"], "status =", frame["comparison"]["status"], "ratio =", frame["comparison"]["pressure_drop_ratio"])
