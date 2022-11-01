import os
from fastapi.testclient import TestClient

os.environ["VISIONAI_DATABASE"] = "test-visionai.db"
os.environ["VISIONAI_UPLOADS"] = "test-uploads"

from app.main import app

client = TestClient(app)


def test_register_login_and_dashboard():
    register = client.post("/api/auth/register", json={"email":"test@example.com","password":"secret123","display_name":"Test User"})
    assert register.status_code == 200
    token = register.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    dashboard = client.get("/api/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["stats"]["images"] == 0


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
