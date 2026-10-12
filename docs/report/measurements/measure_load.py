"""Measure backend load while streaming seeded Patient E: peak memory
(Windows peak working set), start-route time, CPU time, frame rate."""
import ctypes
import ctypes.wintypes as wt
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path.cwd()))


class PMC(ctypes.Structure):
    _fields_ = [("cb", wt.DWORD), ("PageFaultCount", wt.DWORD), ("PeakWorkingSetSize", ctypes.c_size_t),
                ("WorkingSetSize", ctypes.c_size_t), ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
                ("QuotaPagedPoolUsage", ctypes.c_size_t), ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
                ("QuotaNonPagedPoolUsage", ctypes.c_size_t), ("PagefileUsage", ctypes.c_size_t),
                ("PeakPagefileUsage", ctypes.c_size_t)]


def mem():
    c = PMC(); c.cb = ctypes.sizeof(c)
    k = ctypes.windll.kernel32
    k.GetCurrentProcess.restype = wt.HANDLE
    k.K32GetProcessMemoryInfo.argtypes = [wt.HANDLE, ctypes.POINTER(PMC), wt.DWORD]
    k.K32GetProcessMemoryInfo.restype = wt.BOOL
    assert k.K32GetProcessMemoryInfo(k.GetCurrentProcess(), ctypes.byref(c), c.cb)
    return c.WorkingSetSize / 2**20, c.PeakWorkingSetSize / 2**20


import backend.app.core.db as db_module  # noqa: E402

db_module.DB_PATH = Path(tempfile.mkdtemp()) / "load.sqlite3"
db_module.reset_connection()
import scripts.seed_demo_patients as seed  # noqa: E402

seed.seed_demo_patients(db_module.get_connection())
from fastapi.testclient import TestClient  # noqa: E402

from backend.app.main import app  # noqa: E402

print("after import: working set %.0f MB" % mem()[0])
STREAM_S = float(sys.argv[1]) if len(sys.argv) > 1 else 20.0
with TestClient(app) as client:
    e = next(p for p in client.get("/monitoring/patient-overview").json()["patients"] if p["label"].startswith("Patient E"))
    created = client.post("/monitoring/sessions", json={
        "patient_id": e["patient_id"], "procedure_id": e["procedure_id"], "vessel_id": e["vessel_id"]}).json()
    t0 = time.perf_counter()
    started = client.post(f"/monitoring/sessions/{created['session_id']}/start").json()
    start_s = time.perf_counter() - t0
    cpu0, w0 = time.process_time(), time.perf_counter()
    n = 0
    with client.websocket_connect(f"/simulation/{started['simulation_session_id']}/stream") as ws:
        while True:
            f = ws.receive_json(); n += 1
            if f["t"] >= STREAM_S:
                break
        ws.send_json({"action": "stop"})
    wall = time.perf_counter() - w0
    cpu = time.process_time() - cpu0
ws_now, peak = mem()
print(f"start route (incl. 152-step plan + reference): {start_s:.3f} s")
print(f"streamed {n} frames over {wall:.1f} s wall -> {n / wall:.1f} frames/s")
print(f"CPU time while streaming: {cpu:.1f} s = {100 * cpu / wall:.0f}% of one core")
print(f"working set now {ws_now:.0f} MB, peak {peak:.0f} MB")
