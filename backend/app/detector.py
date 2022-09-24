import os
from pathlib import Path
from typing import List, Dict, Any


def analyze_image(path: str) -> Dict[str, Any]:
    model_name = os.getenv("VISIONAI_YOLO_MODEL", "yolo11n.pt")
    try:
        from ultralytics import YOLO
        import cv2
    except ImportError:
        return {
            "detections": [],
            "caption": None,
            "status": "unavailable",
            "detail": "YOLO/OpenCV dependencies are not installed.",
        }

    if not Path(path).exists():
        return {"detections": [], "caption": None, "status": "failed", "detail": "Media file not found."}

    try:
        model = YOLO(model_name)
        image = cv2.imread(path)
        if image is None:
            return {"detections": [], "caption": None, "status": "failed", "detail": "Could not decode image."}
        result = model.predict(source=image, verbose=False)[0]
        detections: List[Dict[str, Any]] = []
        labels = []
        height, width = image.shape[:2]
        for box in result.boxes:
            cls = int(box.cls[0])
            label = result.names[cls]
            x1, y1, x2, y2 = map(float, box.xyxy[0])
            confidence = float(box.conf[0])
            detections.append(
                {
                    "label": label,
                    "category": "object",
                    "confidence": confidence,
                    "x": x1 / width,
                    "y": y1 / height,
                    "width": (x2 - x1) / width,
                    "height": (y2 - y1) / height,
                }
            )
            if label not in labels:
                labels.append(label)
        caption = f"Detected {', '.join(labels)}." if labels else "No objects reached the configured confidence threshold."
        return {"detections": detections, "caption": caption, "status": "complete", "detail": None}
    except Exception as exc:
        return {"detections": [], "caption": None, "status": "failed", "detail": str(exc)}
