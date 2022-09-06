# VisionAI

VisionAI is a full-stack AI-powered visual intelligence platform for authorized image, video, and browser camera sources.

## Features

- User registration and session authentication
- Real image and video uploads
- Optional YOLO object detection with Ultralytics
- Metadata-backed media search and visual assistant
- Browser mobile-camera capture with explicit consent
- Camera device registration
- Responsive React dashboard
- SQLite local database; PostgreSQL-ready architecture
- Docker deployment

## Run locally

### Backend

```powershell
cd backend
py -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

The API is available at `http://localhost:8000`, with interactive docs at `http://localhost:8000/docs`.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173`.

## Docker

```powershell
docker compose up --build
```

Frontend: `http://localhost:5173`  
API: `http://localhost:8000`

## YOLO setup

YOLO is enabled only when `ultralytics`, `opencv-python-headless`, and a compatible model are available. Set:

```text
VISIONAI_YOLO_MODEL=yolo11n.pt
```

The application does not substitute synthetic detections. If dependencies or model loading are unavailable, uploads remain transparently marked `unavailable` or `failed`.

## Privacy

The system does not perform face identification or infer personal identity. Browser camera access requires explicit user action, and configured media should be treated as authorized, private data.
