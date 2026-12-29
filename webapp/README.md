# Web App — Scale Monitor

```
[ESP32 / simulator.py] --MQTT--> [broker] --MQTT--> [FastAPI: run.py] --WebSocket--> [Browser]
                                                          |
                                                    SQLite (app.db): admin, scales, results
```

- **Admin:** login, see every scale live (Input / Value / Raw / Output), the results history, CSV export, register scales and print QR codes
- **Monitor (QR):** one scale, no login, read-only: live Value, progress, result banner, 5-minute chart, last 10 results

The scale runs the session itself (Input, Start, Stop, Output). The web only watches.

- How to start it: [คู่มือการเปิดเว็บ.md](คู่มือการเปิดเว็บ.md)
- How it works, file by file: [เว็บทำงานยังไง.md](เว็บทำงานยังไง.md)

## Quick start

```bash
pip install -r requirements.txt
python run.py            # http://localhost:8000
python simulator.py      # optional: fake scale "sim-01"
```

Settings live in `.env` (copy from `.env.example`).

## Frontend (React + TypeScript)

The pages are a React + TypeScript app in [`frontend/`](frontend/README.md). Build it once:

```bash
cd frontend
npm install
npm run build            # -> frontend/dist, served by run.py
```

Until `frontend/dist` exists, `run.py` serves the old HTML pages in `static/`.
For live editing run `npm run dev` (http://localhost:5173) next to `python run.py`.

## MQTT format

Each scale publishes to its own topic `elex/<Tag_ID>` (the web subscribes to `MQTT_TOPIC`, default `elex/+`).
Tag_ID is a random 8-digit number created once on the scale and shown at the top right of its screen.

```json
{"Tag_ID":48213907,"status":"progress","start_weight":1050.0,"current_weight":876.6}
{"Tag_ID":48213907,"status":"success","start_weight":1050.0,"current_weight":550.2}
```

| Field | Meaning |
|---|---|
| `Tag_ID` | 8-digit number, must match the topic |
| `status` | `progress` every second while dispensing, `success` once at the end (then the scale sleeps) |
| `start_weight` | Bag weight read from the load cell when START was pressed, g |
| `current_weight` | Live load-cell reading, g |

The web shows **Dispensed = start_weight − current_weight**.
The first `success` of each session is saved to the `sessions` table in `app.db` (Finished sessions + CSV).
Every message is also stored in PostgreSQL by Node-RED (see `../node-red/README.md`).
A scale that sent `success` and then stops sending is shown as **Asleep**, not Offline.
