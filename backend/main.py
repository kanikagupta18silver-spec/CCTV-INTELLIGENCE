from __future__ import annotations
import asyncio, json, os, random, sqlite3, uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Any
from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect, Query
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(os.getenv("CCTV_INTELLIGENCE_DB", str(ROOT / "cctv_intelligence.db")))
app = FastAPI(title="CCTV Intelligence Prototype", version="1.0.0",
              description="Synthetic CCTV monitoring, event ingestion, watchlist correlation and alert demo.")
app.mount("/static", StaticFiles(directory=str(ROOT / "frontend")), name="static")

def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

@contextmanager
def connect():
    c = sqlite3.connect(DB_PATH, check_same_thread=False)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    try:
        yield c
    finally:
        c.close()

def rowdict(row):
    return dict(row) if row else None

def init_db():
    with connect() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS cameras (
          camera_id TEXT PRIMARY KEY, name TEXT NOT NULL, department TEXT NOT NULL,
          latitude REAL NOT NULL, longitude REAL NOT NULL, camera_type TEXT NOT NULL,
          source_protocol TEXT NOT NULL, stream_endpoint_ref TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'Online', last_heartbeat TEXT NOT NULL,
          zone TEXT NOT NULL, storage_metadata TEXT NOT NULL DEFAULT '{}',
          enabled INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL, updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS watchlist (
          id TEXT PRIMARY KEY, entity_type TEXT NOT NULL, identifier TEXT NOT NULL UNIQUE,
          label TEXT NOT NULL, reason TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
          created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS events (
          event_id TEXT PRIMARY KEY, camera_id TEXT NOT NULL, timestamp TEXT NOT NULL,
          vehicle_number TEXT NOT NULL, confidence REAL NOT NULL, vehicle_type TEXT NOT NULL,
          event_type TEXT NOT NULL, bounding_box TEXT NOT NULL, watchlist_match INTEGER NOT NULL DEFAULT 0,
          FOREIGN KEY(camera_id) REFERENCES cameras(camera_id)
        );
        CREATE TABLE IF NOT EXISTS alerts (
          alert_id TEXT PRIMARY KEY, event_id TEXT NOT NULL, camera_id TEXT NOT NULL,
          timestamp TEXT NOT NULL, identifier TEXT NOT NULL, matched_entity TEXT NOT NULL,
          confidence REAL NOT NULL, status TEXT NOT NULL DEFAULT 'Active',
          severity TEXT NOT NULL DEFAULT 'High', location TEXT NOT NULL, created_at TEXT NOT NULL,
          FOREIGN KEY(event_id) REFERENCES events(event_id)
        );
        CREATE TABLE IF NOT EXISTS audit_logs (
          id INTEGER PRIMARY KEY AUTOINCREMENT, timestamp TEXT NOT NULL,
          action TEXT NOT NULL, target_type TEXT NOT NULL, target_id TEXT NOT NULL, details TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_events_vehicle_time ON events(vehicle_number, timestamp);
        CREATE INDEX IF NOT EXISTS idx_events_camera_time ON events(camera_id, timestamp);
        CREATE INDEX IF NOT EXISTS idx_alerts_status_time ON alerts(status, timestamp);
        """)
        if c.execute("SELECT COUNT(*) FROM cameras").fetchone()[0] == 0:
            seeds = [
             ("CAM-AH-001","SG Highway Junction","Traffic Police",23.0395,72.5060,"Traffic CCTV","SIMULATED","demo://feed/traffic-01","Online","West Zone"),
             ("CAM-AH-002","RTO Checkpoint","RTO",23.0225,72.5714,"Checkpoint CCTV","SIMULATED","demo://feed/rto-02","Online","Central Zone"),
             ("CAM-AH-003","Riverfront Road","City Surveillance",23.0270,72.5800,"Road CCTV","SIMULATED","demo://feed/road-03","Degraded","East Zone"),
             ("CAM-AH-004","Industrial Gate","Industrial Security",22.9990,72.6500,"Gate CCTV","SIMULATED","demo://feed/gate-04","Offline","East Zone")]
            for cid,name,dept,lat,lon,typ,proto,endpoint,status,zone in seeds:
                c.execute("""INSERT INTO cameras VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                 (cid,name,dept,lat,lon,typ,proto,endpoint,status,now(),zone,json.dumps({"retention_days":7,"kind":"synthetic"}),1,now(),now()))
        if c.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0] == 0:
            for ident,label,reason in [("DL8CAF1234","Demo vehicle A","Synthetic stolen-vehicle training record"),
                                       ("GJ01XX0001","Demo vehicle B","Synthetic watchlist training record")]:
                c.execute("INSERT INTO watchlist VALUES(?,?,?,?,?,?,?)",
                          (str(uuid.uuid4()),"vehicle",ident,label,reason,1,now()))
        if c.execute("SELECT COUNT(*) FROM events").fetchone()[0] == 0:
            cam_ids=["CAM-AH-001","CAM-AH-002","CAM-AH-003"]
            sample=[("DL8CAF1234",0.97,"Car","ANPR"),("GJ01XX0001",0.91,"Motorcycle","Vehicle Detection"),
                    ("DL3CBA4567",0.89,"Car","ANPR"),("UP16BT8901",0.93,"Truck","ANPR")]
            for i,(plate,conf,vtype,etype) in enumerate(sample):
                cid=cam_ids[i%len(cam_ids)]
                cam=c.execute("SELECT latitude,longitude,name FROM cameras WHERE camera_id=?",(cid,)).fetchone()
                ts=datetime.now(timezone.utc).replace(microsecond=0).isoformat()
                eid=str(uuid.uuid4())
                match=c.execute("SELECT * FROM watchlist WHERE identifier=? AND active=1",(plate,)).fetchone()
                c.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)",
                    (eid,cid,ts,plate,conf,vtype,etype,json.dumps({"x":0.2,"y":0.2,"w":0.3,"h":0.2}),int(bool(match))))
                if match:
                    aid=str(uuid.uuid4())
                    c.execute("INSERT INTO alerts VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                        (aid,eid,cid,ts,plate,match["label"],conf,"Active","High",
                         f'{cam["name"]} ({cam["latitude"]:.4f}, {cam["longitude"]:.4f})',now()))
        c.commit()

init_db()

class CameraIn(BaseModel):
    camera_id: str = Field(min_length=3, max_length=40)
    name: str = Field(min_length=2, max_length=100)
    department: str = Field(min_length=2, max_length=100)
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    camera_type: str = "Traffic CCTV"
    source_protocol: str = "SIMULATED"
    stream_endpoint_ref: str = "demo://feed/new"
    status: str = "Online"
    zone: str = "Unassigned"
    storage_metadata: dict[str, Any] = Field(default_factory=dict)
    @field_validator("status")
    @classmethod
    def valid_status(cls,v):
        if v not in {"Online","Offline","Degraded"}: raise ValueError("status must be Online, Offline, or Degraded")
        return v

class CameraPatch(BaseModel):
    name: Optional[str] = None
    department: Optional[str] = None
    latitude: Optional[float] = Field(default=None, ge=-90, le=90)
    longitude: Optional[float] = Field(default=None, ge=-180, le=180)
    camera_type: Optional[str] = None
    source_protocol: Optional[str] = None
    stream_endpoint_ref: Optional[str] = None
    status: Optional[str] = None
    zone: Optional[str] = None
    enabled: Optional[bool] = None

class EventIn(BaseModel):
    camera_id: str
    timestamp: Optional[str] = None
    vehicle_number: str = Field(min_length=3, max_length=24)
    confidence: float = Field(ge=0, le=1)
    vehicle_type: str = "Unknown"
    event_type: str = "ANPR"
    bounding_box: dict[str, float] = Field(default_factory=dict)
    @field_validator("vehicle_number")
    @classmethod
    def normalize_plate(cls,v):
        cleaned = "".join(v.upper().split())
        if len(cleaned) < 3:
            raise ValueError("vehicle_number must have at least 3 non-whitespace characters")
        return cleaned

class WatchlistIn(BaseModel):
    entity_type: str = "vehicle"
    identifier: str = Field(min_length=3, max_length=100)
    label: str = Field(min_length=2, max_length=100)
    reason: str = "Synthetic demo record"
    @field_validator("identifier")
    @classmethod
    def normalize_identifier(cls,v):
        cleaned = "".join(v.upper().split())
        if len(cleaned) < 3:
            raise ValueError("identifier must have at least 3 non-whitespace characters")
        return cleaned

class AlertPatch(BaseModel):
    status: str
    @field_validator("status")
    @classmethod
    def valid_alert_status(cls,v):
        if v not in {"Active","Acknowledged","Resolved"}: raise ValueError("Invalid alert status")
        return v

class Hub:
    def __init__(self): self.connections: list[WebSocket] = []
    async def connect(self, ws):
        await ws.accept(); self.connections.append(ws)
    def disconnect(self, ws):
        if ws in self.connections: self.connections.remove(ws)
    async def broadcast(self, payload):
        dead=[]
        for ws in self.connections:
            try: await ws.send_json(payload)
            except Exception: dead.append(ws)
        for ws in dead: self.disconnect(ws)
hub=Hub()

def audit(action, target_type, target_id, details=""):
    with connect() as c:
        c.execute("INSERT INTO audit_logs(timestamp,action,target_type,target_id,details) VALUES(?,?,?,?,?)",
                  (now(),action,target_type,target_id,details)); c.commit()

@app.get("/", response_class=HTMLResponse)
def index():
    return (ROOT/"frontend"/"index.html").read_text(encoding="utf-8")

@app.get("/api/health")
def health():
    with connect() as c:
        return {"status":"ok","service":"CCTV Intelligence prototype","time":now(),
                "cameras":c.execute("SELECT COUNT(*) FROM cameras WHERE enabled=1").fetchone()[0]}

@app.get("/api/cameras")
def list_cameras(search: str="", status: str="", department: str=""):
    sql="SELECT * FROM cameras WHERE enabled=1"; args=[]
    if search:
        sql += " AND (camera_id LIKE ? OR name LIKE ? OR zone LIKE ?)"; args += [f"%{search}%"]*3
    if status:
        sql += " AND status=?"; args.append(status)
    if department:
        sql += " AND department LIKE ?"; args.append(f"%{department}%")
    sql += " ORDER BY camera_id"
    with connect() as c: rows=[dict(r) for r in c.execute(sql,args).fetchall()]
    for r in rows: r["storage_metadata"]=json.loads(r["storage_metadata"])
    return rows

@app.post("/api/cameras", status_code=201)
async def create_camera(data: CameraIn):
    with connect() as c:
        try:
            c.execute("""INSERT INTO cameras VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
              (data.camera_id,data.name,data.department,data.latitude,data.longitude,data.camera_type,
               data.source_protocol,data.stream_endpoint_ref,data.status,now(),data.zone,
               json.dumps(data.storage_metadata),1,now(),now())); c.commit()
        except sqlite3.IntegrityError: raise HTTPException(409,"Camera ID already exists")
    audit("camera.created","camera",data.camera_id,data.name)
    result={"type":"camera.created","camera":data.model_dump(),"timestamp":now()}
    await hub.broadcast(result)
    return {"ok":True,"camera_id":data.camera_id}

@app.patch("/api/cameras/{camera_id}")
async def patch_camera(camera_id: str, patch: CameraPatch):
    changes=patch.model_dump(exclude_unset=True)
    if not changes: return {"ok":True,"message":"No changes"}
    if "status" in changes and changes["status"] not in {"Online","Offline","Degraded"}:
        raise HTTPException(422,"Invalid status")
    if "enabled" in changes: changes["enabled"]=int(changes["enabled"])
    changes["updated_at"]=now()
    sql=", ".join(f"{k}=?" for k in changes)
    with connect() as c:
        cur=c.execute(f"UPDATE cameras SET {sql} WHERE camera_id=?",[*changes.values(),camera_id]); c.commit()
        if not cur.rowcount: raise HTTPException(404,"Camera not found")
    audit("camera.updated","camera",camera_id,json.dumps(changes))
    await hub.broadcast({"type":"camera.updated","camera_id":camera_id,"changes":changes,"timestamp":now()})
    return {"ok":True,"camera_id":camera_id}

@app.get("/api/watchlist")
def list_watchlist():
    with connect() as c: return [dict(r) for r in c.execute("SELECT * FROM watchlist ORDER BY created_at DESC")]

@app.post("/api/watchlist", status_code=201)
async def create_watchlist(data: WatchlistIn):
    ident="".join(data.identifier.upper().split())
    with connect() as c:
        try:
            c.execute("INSERT INTO watchlist VALUES(?,?,?,?,?,?,?)",
                      (str(uuid.uuid4()),data.entity_type,ident,data.label,data.reason,1,now())); c.commit()
        except sqlite3.IntegrityError: raise HTTPException(409,"Identifier already exists")
    audit("watchlist.created","watchlist",ident,data.label)
    await hub.broadcast({"type":"watchlist.updated","identifier":ident,"timestamp":now()})
    return {"ok":True,"identifier":ident}

@app.get("/api/events")
def list_events(search: str="", limit: int=Query(default=100, ge=1, le=500)):
    sql="""SELECT e.*,c.name AS camera_name,c.latitude,c.longitude,c.zone
           FROM events e JOIN cameras c ON e.camera_id=c.camera_id WHERE 1=1"""
    args=[]
    if search:
        sql += " AND (e.vehicle_number LIKE ? OR c.name LIKE ? OR e.event_type LIKE ?)"
        args += [f"%{search}%"]*3
    sql += " ORDER BY e.timestamp DESC LIMIT ?"; args.append(limit)
    with connect() as c: rows=[dict(r) for r in c.execute(sql,args).fetchall()]
    for r in rows: r["bounding_box"]=json.loads(r["bounding_box"]); r["watchlist_match"]=bool(r["watchlist_match"])
    return rows

@app.post("/api/events", status_code=201)
async def ingest_event(data: EventIn):
    with connect() as c:
        camera=c.execute("SELECT * FROM cameras WHERE camera_id=? AND enabled=1",(data.camera_id,)).fetchone()
        if not camera: raise HTTPException(404,"Enabled camera not found")
        ts=data.timestamp or now()
        match=c.execute("SELECT * FROM watchlist WHERE identifier=? AND active=1",(data.vehicle_number,)).fetchone()
        eid=str(uuid.uuid4())
        c.execute("INSERT INTO events VALUES(?,?,?,?,?,?,?,?,?)",
          (eid,data.camera_id,ts,data.vehicle_number,data.confidence,data.vehicle_type,data.event_type,
           json.dumps(data.bounding_box),int(bool(match))))
        alert=None
        if match:
            aid=str(uuid.uuid4())
            c.execute("INSERT INTO alerts VALUES(?,?,?,?,?,?,?,?,?,?,?)",
              (aid,eid,data.camera_id,ts,data.vehicle_number,match["label"],data.confidence,"Active","High",
               f'{camera["name"]} ({camera["latitude"]:.4f}, {camera["longitude"]:.4f})',now()))
            alert={"alert_id":aid,"event_id":eid,"identifier":data.vehicle_number,"matched_entity":match["label"],
                   "camera_id":data.camera_id,"timestamp":ts,"confidence":data.confidence,"status":"Active"}
        c.commit()
    audit("event.ingested","event",eid,data.vehicle_number)
    event={"event_id":eid,"camera_id":data.camera_id,"camera_name":camera["name"],"timestamp":ts,
           "vehicle_number":data.vehicle_number,"confidence":data.confidence,"vehicle_type":data.vehicle_type,
           "event_type":data.event_type,"watchlist_match":bool(match)}
    await hub.broadcast({"type":"event.created","event":event,"alert":alert,"timestamp":now()})
    return {"ok":True,"event":event,"alert":alert}

@app.post("/api/demo/simulate")
async def simulate_detection():
    with connect() as c:
        cameras=c.execute("SELECT * FROM cameras WHERE enabled=1 AND status!='Offline' ORDER BY camera_id").fetchall()
        if not cameras: raise HTTPException(400,"No active camera available")
        camera=random.choice(cameras)
        plates=["DL8CAF1234","GJ01XX0001","DL3CBA4567","UP16BT8901","HR26DK7712"]
        plate=random.choice(plates)
    payload=EventIn(camera_id=camera["camera_id"],vehicle_number=plate,
                    confidence=round(random.uniform(.82,.99),2),
                    vehicle_type=random.choice(["Car","Truck","Motorcycle","Bus"]),
                    event_type="ANPR")
    return await ingest_event(payload)

@app.get("/api/alerts")
def list_alerts(status: str=""):
    sql="""SELECT a.*,c.name AS camera_name,c.latitude,c.longitude FROM alerts a
           JOIN cameras c ON a.camera_id=c.camera_id"""
    args=[]
    if status: sql+=" WHERE a.status=?"; args.append(status)
    sql+=" ORDER BY a.timestamp DESC LIMIT 200"
    with connect() as c: return [dict(r) for r in c.execute(sql,args).fetchall()]

@app.patch("/api/alerts/{alert_id}")
async def update_alert(alert_id: str, patch: AlertPatch):
    with connect() as c:
        cur=c.execute("UPDATE alerts SET status=? WHERE alert_id=?",(patch.status,alert_id)); c.commit()
        if not cur.rowcount: raise HTTPException(404,"Alert not found")
    audit("alert.status_changed","alert",alert_id,patch.status)
    await hub.broadcast({"type":"alert.updated","alert_id":alert_id,"status":patch.status,"timestamp":now()})
    return {"ok":True,"alert_id":alert_id,"status":patch.status}

@app.get("/api/entities/{vehicle_number}/history")
def entity_history(vehicle_number: str):
    ident="".join(vehicle_number.upper().split())
    with connect() as c:
        rows=c.execute("""SELECT e.event_id,e.timestamp,e.vehicle_number,e.confidence,e.vehicle_type,e.event_type,
          e.camera_id,c.name AS camera_name,c.latitude,c.longitude,c.zone
          FROM events e JOIN cameras c ON e.camera_id=c.camera_id
          WHERE e.vehicle_number=? ORDER BY e.timestamp ASC""",(ident,)).fetchall()
    return {"vehicle_number":ident,"count":len(rows),"history":[dict(r) for r in rows]}

@app.get("/api/audit")
def get_audit(limit: int=Query(default=50, ge=1, le=200)):
    with connect() as c: return [dict(r) for r in c.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT ?",(limit,))]

@app.post("/api/auth/login")
def demo_login(payload: dict):
    # Demonstration-only authentication. Replace with a proper identity provider for production.
    if payload.get("username")=="operator" and payload.get("password")=="demo123":
        return {"access_token":"demo-local-token","token_type":"bearer","role":"operator",
                "warning":"Prototype token only; do not deploy as production authentication."}
    raise HTTPException(401,"Invalid demo credentials")

@app.websocket("/ws/events")
async def websocket_events(ws: WebSocket):
    await hub.connect(ws)
    try:
        await ws.send_json({"type":"connected","timestamp":now()})
        while True:
            # Keep the socket alive; clients may send ping messages.
            await ws.receive_text()
    except WebSocketDisconnect:
        hub.disconnect(ws)
