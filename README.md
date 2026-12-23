# CCTV Intelligence

A runnable demonstration prototype for CCTV Intelligence.

## Live Demo
🔗 **[Open Live Dashboard](https://cctv-intelligence-tj90.onrender.com)** | **[API Docs (`/docs`)](https://cctv-intelligence-tj90.onrender.com/docs)**

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/kanikagupta18silver-spec/CCTV-INTELLIGENCE)

> Note: Render free tier sleeps when idle and uses ephemeral SQLite storage (demo data re-seeds automatically on restart).

## Included 
- FastAPI backend with SQLite persistence
- Camera registry (create/list/update/disable)
- Synthetic camera feeds and heartbeat status
- Detection event ingestion with validation
- Synthetic watchlist matching and alert generation
- WebSocket broadcast for new events/alerts
- Vehicle/entity search and movement history
- Leaflet map dashboard and camera/event tables
- Basic demo login token endpoint (prototype only)
- OpenAPI docs at `/docs`

## Important limitations
This is a **prototype**, not a production surveillance system. It uses simulated camera feeds and synthetic detection events; it does not perform real ANPR, facial recognition, or AI inference. It does not connect to real RTSP/ONVIF devices. Authentication is intentionally minimal for local demonstration. Use only synthetic/demo data and legally authorized footage.

## Requirements
- Python 3.10+
- Internet connection for Leaflet CDN tiles and fonts (map tiles may be unavailable offline)

## Run on Windows
1. Extract the ZIP.
2. Open the extracted `CCTV Intelligence` folder in VS Code.
3. Open Terminal in that folder.
4. Create environment:
   ```powershell
   py -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   uvicorn backend.main:app --reload
   ```
5. Open `http://127.0.0.1:8000` in your browser.
6. API docs: `http://127.0.0.1:8000/docs`

If PowerShell blocks activation, use `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` and `.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload`.

## Demo flow
1. Dashboard loads with seeded synthetic cameras, watchlist and recent events.
2. Click **Simulate detection** to create a new vehicle event.
3. A watchlist match produces a real-time alert; the dashboard updates over WebSocket.
4. Search a vehicle number such as `DL8CAF1234` and review its movement history.
5. Add a camera through the form; camera markers appear on the map.
6. Acknowledge/resolve alerts in the alerts table.

## Main API endpoints
- `GET /api/health`
- `GET /api/cameras`
- `POST /api/cameras`
- `PATCH /api/cameras/{camera_id}`
- `GET /api/events`
- `POST /api/events`
- `POST /api/demo/simulate`
- `GET /api/watchlist`
- `POST /api/watchlist`
- `GET /api/alerts`
- `PATCH /api/alerts/{alert_id}`
- `GET /api/entities/{vehicle_number}/history`
- `POST /api/auth/login`
- `WS /ws/events`

## Architecture
Browser dashboard → FastAPI REST/WebSocket → SQLite persistence → event validation → watchlist correlation → alert persistence → WebSocket update. Camera sources and AI detections are simulated through an adapter/demo endpoint.
