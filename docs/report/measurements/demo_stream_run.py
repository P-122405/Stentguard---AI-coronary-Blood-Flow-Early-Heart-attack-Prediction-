"""Stream one seeded demonstration patient through the real app and record a
summary: frames at chosen times, the stored monitoring events and the
predictions. Used for the Chapter 8 results.

Run from the repository root with the project environment:
    python docs/report/measurements/demo_stream_run.py "Patient E" 150 out.json

argv: label prefix, duration in simulated seconds, output JSON path.
"""
import json
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

import backend.app.core.db as db_module  # noqa: E402

db_module.DB_PATH = Path(tempfile.mkdtemp()) / "demo_run.sqlite3"
db_module.reset_connection()
import scripts.seed_demo_patients as seed  # noqa: E402

seed.seed_demo_patients(db_module.get_connection())
from fastapi.testclient import TestClient  # noqa: E402

from backend.app.main import app  # noqa: E402

prefix, duration, out_path = sys.argv[1], float(sys.argv[2]), Path(sys.argv[3])
SAMPLE_TIMES = [1.0, 5.0, 10.0, 20.0, 30.0, 45.0, 60.0, 63.8, 75.0, 90.0, 100.0, 110.0, 120.0, 130.0, 150.0]


def summarise(frame):
    c = frame.get("comparison") or {}
    prog = c.get("progression") or {}
    trend = c.get("trend") or {}
    ml = frame.get("ml_prediction") or {}
    return {
        "t": round(frame["t"], 2),
        "status": c.get("status"),
        "pressure_drop_ratio": round(c["pressure_drop_ratio"], 4) if c else None,
        "residual_stenosis_pct": round(prog["residual_stenosis_pct"], 2) if prog else None,
        "effectiveness": round(prog["effectiveness"], 4) if prog else None,
        "trend_direction": trend.get("direction"),
        "trend_rate_per_s": round(trend["rate_per_s"], 5) if trend else None,
        "seconds_to_next_threshold": round(trend["seconds_to_next_threshold"], 1)
        if trend and trend.get("seconds_to_next_threshold") is not None else None,
        "ml_flow_state": ml.get("flow_state"),
        "ml_confidence": round(ml["confidence"], 3) if ml else None,
        "ml_agrees_with_status": c.get("ml_agrees_with_status"),
    }


with TestClient(app) as client:
    entry = next(p for p in client.get("/monitoring/patient-overview").json()["patients"]
                 if p["label"].startswith(prefix))
    created = client.post("/monitoring/sessions", json={
        "patient_id": entry["patient_id"], "procedure_id": entry["procedure_id"],
        "vessel_id": entry["vessel_id"]}).json()
    started = client.post(f"/monitoring/sessions/{created['session_id']}/start").json()
    frames = 0
    samples = {}
    dense = []
    next_dense = 0.0
    first_ml_t = None
    pending = list(SAMPLE_TIMES)
    with client.websocket_connect(f"/simulation/{started['simulation_session_id']}/stream") as ws:
        while True:
            frame = ws.receive_json()
            frames += 1
            if frame.get("ml_prediction") and first_ml_t is None:
                first_ml_t = frame["t"]
            if frame["t"] >= next_dense:
                dense.append(summarise(frame))
                next_dense += 0.5
            while pending and frame["t"] >= pending[0]:
                samples[str(pending[0])] = summarise(frame)
                pending.pop(0)
            if frame["t"] >= duration:
                break
        ws.send_json({"action": "stop"})
    events = client.get(f"/monitoring/sessions/{created['session_id']}/events").json()
    predictions = client.get(f"/monitoring/sessions/{created['session_id']}/predictions").json()

result = {
    "patient": entry["label"],
    "frames": frames,
    "first_ml_prediction_t": round(first_ml_t, 2) if first_ml_t is not None else None,
    "samples": samples,
    "every_half_second": dense,
    "events": events,
    "predictions_count": len(predictions) if isinstance(predictions, list) else predictions,
}
out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
print(entry["label"], "frames", frames, "first ML t", result["first_ml_prediction_t"],
      "events", len(events) if isinstance(events, list) else events)
