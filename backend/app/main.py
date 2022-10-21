import os
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Depends, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .auth import hash_password, verify_password, create_session, current_user
from .database import init_db, connect
from .detector import analyze_image


UPLOAD_ROOT = Path(os.getenv("VISIONAI_UPLOADS", "data/uploads"))
UPLOAD_ROOT.mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="VisionAI API",
    version="1.0.0",
    description="Privacy-conscious visual intelligence for authorized images, videos, and camera streams.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()


class RegisterRequest(BaseModel):
    email: str
    password: str
    display_name: str


class LoginRequest(BaseModel):
    email: str
    password: str


class CameraRequest(BaseModel):
    name: str
    location: str
    source_type: str
    source_url: Optional[str] = None


class AssistantRequest(BaseModel):
    message: str


@app.on_event("startup")
def startup():
    init_db()


@app.get("/api/health")
def health():
    return {"status": "ok", "service": "VisionAI", "time": datetime.utcnow().isoformat()}


@app.post("/api/auth/register")
def register(payload: RegisterRequest):
    with connect() as db:
        if db.execute("SELECT id FROM users WHERE email = ?", (payload.email.lower(),)).fetchone():
            raise HTTPException(status_code=409, detail="An account with this email already exists")
        cursor = db.execute(
            "INSERT INTO users (email,password_hash,display_name) VALUES (?,?,?)",
            (payload.email.lower(), hash_password(payload.password), payload.display_name),
        )
        user_id = cursor.lastrowid
    return {"token": create_session(user_id), "user": {"id": user_id, "email": payload.email.lower(), "display_name": payload.display_name}}


@app.post("/api/auth/login")
def login(payload: LoginRequest):
    with connect() as db:
        row = db.execute(
            "SELECT id,email,password_hash,display_name,role FROM users WHERE email = ?",
            (payload.email.lower(),),
        ).fetchone()
    if not row or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(status_code=401, detail="Invalid email or password")
    return {"token": create_session(row["id"]), "user": {k: row[k] for k in ("id", "email", "display_name", "role")}}


@app.get("/api/dashboard")
def dashboard(user=Depends(current_user)):
    user_id = user["id"]
    with connect() as db:
        cameras = db.execute("SELECT COUNT(*) AS n FROM cameras WHERE user_id=?", (user_id,)).fetchone()["n"]
        online = db.execute("SELECT COUNT(*) AS n FROM cameras WHERE user_id=? AND status='online'", (user_id,)).fetchone()["n"]
        images = db.execute("SELECT COUNT(*) AS n FROM media WHERE user_id=? AND kind='image'", (user_id,)).fetchone()["n"]
        videos = db.execute("SELECT COUNT(*) AS n FROM media WHERE user_id=? AND kind='video'", (user_id,)).fetchone()["n"]
        detections = db.execute(
            "SELECT COUNT(*) AS n FROM detections d JOIN media m ON m.id=d.media_id WHERE m.user_id=?",
            (user_id,),
        ).fetchone()["n"]
        events = db.execute(
            "SELECT id,event_type,description,severity,created_at,timestamp_seconds FROM events WHERE user_id=? ORDER BY created_at DESC LIMIT 8",
            (user_id,),
        ).fetchall()
        recent = db.execute(
            "SELECT id,kind,filename,caption,analysis_status,created_at FROM media WHERE user_id=? ORDER BY created_at DESC LIMIT 6",
            (user_id,),
        ).fetchall()
    return {
        "stats": {"cameras": cameras, "online": online, "images": images, "videos": videos, "detections": detections},
        "events": [dict(row) for row in events],
        "recent": [dict(row) for row in recent],
    }


@app.post("/api/media/upload")
async def upload_media(file: UploadFile = File(...), user=Depends(current_user)):
    mime = file.content_type or ""
    kind = "video" if mime.startswith("video/") else "image"
    suffix = Path(file.filename or "upload").suffix.lower()
    if not mime.startswith(("image/", "video/")):
        raise HTTPException(status_code=400, detail="Only image and video uploads are supported")
    filename = f"{uuid.uuid4().hex}{suffix}"
    destination = UPLOAD_ROOT / filename
    with destination.open("wb") as target:
        shutil.copyfileobj(file.file, target)
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO media (user_id,kind,filename,stored_path,mime_type,analysis_status) VALUES (?,?,?,?,?,?)",
            (user["id"], kind, file.filename or filename, str(destination), mime, "queued"),
        )
        media_id = cursor.lastrowid
    if kind == "image":
        result = analyze_image(str(destination))
        status = result["status"]
        with connect() as db:
            db.execute("UPDATE media SET caption=?,analysis_status=? WHERE id=?", (result["caption"], status, media_id))
            for item in result["detections"]:
                db.execute(
                    "INSERT INTO detections (media_id,label,category,confidence,x,y,width,height) VALUES (?,?,?,?,?,?,?,?)",
                    (media_id, item["label"], item["category"], item["confidence"], item["x"], item["y"], item["width"], item["height"]),
                )
    else:
        try:
            import cv2
            capture = cv2.VideoCapture(str(destination))
            success, frame = capture.read()
            if success:
                frame_path = destination.with_suffix(".sample.jpg")
                cv2.imwrite(str(frame_path), frame)
                result = analyze_image(str(frame_path))
                status = result["status"]
                caption = result["caption"] or "Video frame analysis was not available."
            else:
                status = "failed"
                caption = "Could not decode the uploaded video."
            capture.release()
        except Exception as exc:
            status = "failed"
            caption = f"Video analysis failed: {exc}"
        with connect() as db:
            db.execute("UPDATE media SET caption=?,analysis_status=? WHERE id=?", (caption, status, media_id))
    with connect() as db:
        row = db.execute("SELECT * FROM media WHERE id=?", (media_id,)).fetchone()
    return dict(row)


@app.get("/api/media")
def list_media(kind: Optional[str] = None, user=Depends(current_user)):
    query = "SELECT * FROM media WHERE user_id=?"
    params = [user["id"]]
    if kind:
        query += " AND kind=?"
        params.append(kind)
    query += " ORDER BY created_at DESC"
    with connect() as db:
        rows = db.execute(query, params).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/media/{media_id}")
def get_media(media_id: int, user=Depends(current_user)):
    with connect() as db:
        media = db.execute("SELECT * FROM media WHERE id=? AND user_id=?", (media_id, user["id"])).fetchone()
        if not media:
            raise HTTPException(status_code=404, detail="Media not found")
        detections = db.execute("SELECT * FROM detections WHERE media_id=? ORDER BY confidence DESC", (media_id,)).fetchall()
    return {"media": dict(media), "detections": [dict(row) for row in detections]}


@app.get("/api/search")
def search_media(q: str = "", kind: Optional[str] = None, user=Depends(current_user)):
    query = """
        SELECT DISTINCT m.* FROM media m
        LEFT JOIN detections d ON d.media_id=m.id
        WHERE m.user_id=? 
    """
    params = [user["id"]]
    if kind:
        query += " AND m.kind=?"
        params.append(kind)
    if q:
        query += " AND (LOWER(m.filename) LIKE ? OR LOWER(COALESCE(m.caption,'')) LIKE ? OR LOWER(d.label) LIKE ?)"
        pattern = f"%{q.lower()}%"
        params.extend([pattern, pattern, pattern])
    query += " ORDER BY m.created_at DESC"
    with connect() as db:
        rows = db.execute(query, params).fetchall()
    return [dict(row) for row in rows]


@app.get("/api/cameras")
def list_cameras(user=Depends(current_user)):
    with connect() as db:
        rows = db.execute("SELECT * FROM cameras WHERE user_id=? ORDER BY created_at DESC", (user["id"],)).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/cameras")
def create_camera(payload: CameraRequest, user=Depends(current_user)):
    if payload.source_type not in {"mobile", "ip", "rtsp", "onvif", "web"}:
        raise HTTPException(status_code=400, detail="Unsupported camera source type")
    with connect() as db:
        cursor = db.execute(
            "INSERT INTO cameras (user_id,name,location,source_type,source_url,status) VALUES (?,?,?,?,?,?)",
            (user["id"], payload.name, payload.location, payload.source_type, payload.source_url, "configured"),
        )
        row = db.execute("SELECT * FROM cameras WHERE id=?", (cursor.lastrowid,)).fetchone()
    return dict(row)


@app.get("/api/events")
def list_events(user=Depends(current_user)):
    with connect() as db:
        rows = db.execute("SELECT * FROM events WHERE user_id=? ORDER BY created_at DESC LIMIT 100", (user["id"],)).fetchall()
    return [dict(row) for row in rows]


@app.post("/api/assistant")
def assistant(payload: AssistantRequest, user=Depends(current_user)):
    question = payload.message.lower()
    with connect() as db:
        media = db.execute(
            "SELECT m.id,m.kind,m.filename,m.caption,m.created_at,d.label,d.confidence FROM media m LEFT JOIN detections d ON d.media_id=m.id WHERE m.user_id=? ORDER BY m.created_at DESC LIMIT 100",
            (user["id"],),
        ).fetchall()
    labels = sorted({row["label"] for row in media if row["label"]})
    image_count = sum(row["kind"] == "image" for row in media)
    video_count = sum(row["kind"] == "video" for row in media)
    if "how many people" in question:
        answer = "No people were detected in indexed results." if "person" not in labels else "One or more person detections are present in indexed media."
    elif "summarize" in question or "today" in question:
        answer = f"You have {image_count} analyzed image entries and {video_count} video entries. " + (
            f"Detected labels include {', '.join(labels[:8])}." if labels else "No object detections are currently indexed."
        )
    elif "what" in question or "describe" in question:
        answer = "Confirmed indexed observations: " + (", ".join(labels[:12]) if labels else "No confirmed detections are available yet.")
    else:
        answer = "I found indexed results for your library" + (
            f"; confirmed labels include {', '.join(labels[:8])}." if labels else ", but no detections are indexed."
        )
    return {"answer": answer, "observations": [{"label": label} for label in labels], "sources": [{"id": row["id"], "filename": row["filename"]} for row in media[:5]]}


@app.websocket("/ws/events")
async def event_socket(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        return
