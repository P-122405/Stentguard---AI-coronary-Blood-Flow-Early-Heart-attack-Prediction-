# Appendix A — API reference

This appendix lists the routes that the backend serves and gives an example of the frame streamed over the WebSocket. The route list was generated from the application's own interface description, so it matches the code. The interactive version, with request bodies and responses, is served at http://127.0.0.1:8000/docs when the application is running.

## A.1 Routes

Table A.1 lists every route. Routes for the simulation and the monitoring session are grouped together, with the patient and clinical records after them.

*Table A.1 Routes served by the backend.*

| Verb | Path | Purpose |
|------|--------------------------------|-----------------------------|
| GET | /health | Liveness and readiness check |
| GET | /scenarios | List the available scenario configurations |
| GET | /scenarios/{scenario_id} | Fetch one scenario's full configuration |
| POST | /simulation/start | Begin a simulation session |
| POST | /simulation/{session_id}/stop | End a simulation session |
| WS | /simulation/{session_id}/stream | Stream the session at about 25 Hz, paced 1:1 with simulated time, until the client stops it |
| GET | /metrics/{session_id} | Derived metrics summary for a session |
| POST | /ml/predict | Run inference on one feature window |
| GET | /ml/models | List the available model versions |
| GET | /datasets | List the dataset metadata |
| GET | /monitoring/patient-overview | Patient list for the monitoring dashboard |
| POST | /patients | Create a research-record patient |
| GET | /patients | List all patients |
| GET | /patients/{patient_id} | Retrieve one patient |
| GET | /patients/{patient_id}/procedures | List the procedures for one patient |
| GET | /patients/{patient_id}/monitoring-sessions | List the monitoring sessions for one patient |
| POST | /procedures | Create a procedure for an existing patient |
| GET | /procedures/{procedure_id} | Retrieve one procedure |
| GET | /procedures/{procedure_id}/vessels | List the vessels recorded for one procedure |
| POST | /vessels | Create a vessel for an existing patient |
| GET | /vessels/{vessel_id} | Retrieve one vessel |
| GET | /vessels/{vessel_id}/state | Retrieve a vessel's geometry with its lesions and stents |
| POST | /vessels/{vessel_id}/lesions | Add a lesion to an existing vessel |
| POST | /vessels/{vessel_id}/stents | Add a stent to an existing vessel |
| POST | /monitoring/sessions | Create a monitoring session, with status created |
| GET | /monitoring/sessions/{session_id} | Retrieve one monitoring session |
| POST | /monitoring/sessions/{session_id}/start | Move a session from created to running |
| POST | /monitoring/sessions/{session_id}/stop | Move a session from running to stopped |
| GET | /monitoring/sessions/by-simulation/{simulation_session_id} | Resolve the patient and procedure for a live simulation session, if any |
| GET | /monitoring/sessions/{session_id}/measurements | Retrieve all measurements for one session |
| GET | /monitoring/sessions/{session_id}/measurements/recent | Retrieve the most recent N measurements, in chronological order |
| GET | /monitoring/sessions/{session_id}/predictions | Retrieve the classifier prediction history for one session |
| GET | /monitoring/sessions/{session_id}/events | Retrieve the event history for one session |
| POST | /ward/start | Start monitoring every patient with a deployed stent (seven patients in the demonstration) |
| POST | /ward/stop | Stop every ward patient and clear the active alarms |
| GET | /ward/status | Whether the ward is running, when it started, how many patients it monitors and how many viewers are connected |
| GET | /ward/snapshot | The current ward summary, in the same shape as the ward stream |
| POST | /ward/alarms/{alarm_id}/acknowledge | Acknowledge one active alarm; an unknown identifier returns 404 |
| WS | /ward/stream | Send the ward summary when it changes, about 4 Hz while the ward runs; the ward runs while a viewer is connected and stops after 60 s without one |

The WebSocket route streams the session continuously until the client sends a stop message, the session is stopped through the REST route, or the client disconnects. Closing the page therefore ends the stream. The ward stream has no control messages: the ward is started and stopped through the REST routes above. The ward summary holds one entry for each patient, with the status, the narrowing, the pressure-drop ratio, the classifier output, the trend, the patient's active alarm and a sparkline, together with the list of active alarms, most severe first.

## A.2 Stream frame

Each frame on the WebSocket is a JSON object. Two blocks inside the comparison section carry the progression and the trend. They are nested there, so the top-level keys of the frame do not change. A stent without a progression sends `null` for the progression block.

*Listing A.1 Progression and trend blocks in one streamed frame.*

```json
"progression": {
  "label": "Simulated progression (time-compressed, synthetic)",
  "effectiveness": 0.374, "residual_stenosis_pct": 50.1,
  "fraction_complete": 0.809, "active": true,
  "start_effectiveness": 0.9, "final_effectiveness": 0.25,
  "duration_s": 120.0, "shape": "sigmoid"
},
"trend": {
  "direction": "rising", "rate_per_s": 0.0829, "window_s": 10.0,
  "next_threshold": null, "seconds_to_next_threshold": null
}
```

The `active` field becomes `false` once the final effectiveness is reached. The trend is included in every frame, for every session. It is the slope of the pressure-drop ratio over the last 10 simulated seconds. Its direction changes from stable to rising or falling only when the rate passes ±0.001 per second, and it returns to stable only when the rate falls back within ±0.0005 per second, so a rate that hovers near the boundary does not flicker.
