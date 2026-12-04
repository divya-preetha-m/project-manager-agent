"""Test fixtures. Uses a dedicated SQLite file and the deterministic AI engine."""

from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DB_FILE = ROOT / "test_pm_agent.db"
os.environ["DATABASE_URL"] = f"sqlite:///{DB_FILE.as_posix()}"
os.environ["AI_PROVIDER"] = "heuristic"
os.environ["SEED_DEMO_DATA"] = "true"
os.environ["SECRET_KEY"] = "test-secret-key-not-for-production"
os.environ["ENVIRONMENT"] = "test"
os.environ["MCP_SERVERS"] = "[]"
os.environ["JIRA_BASE_URL"] = ""
os.environ["JIRA_EMAIL"] = ""
os.environ["JIRA_API_TOKEN"] = ""
os.environ["GITHUB_TOKEN"] = ""
os.environ["GITHUB_OWNER"] = ""
os.environ["GITHUB_REPO"] = ""
os.environ["TEAMS_TENANT_ID"] = ""
os.environ["TEAMS_CLIENT_ID"] = ""
os.environ["TEAMS_CLIENT_SECRET"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import DEMO_PASSWORD, seed_demo  # noqa: E402


def login(client: TestClient, email: str, password: str = DEMO_PASSWORD) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_demo(db)
        db.commit()
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def pm_headers(client):
    return login(client, "pm@demo.io")


@pytest.fixture()
def dev_headers(client):
    return login(client, "dev@demo.io")


@pytest.fixture()
def sponsor_headers(client):
    return login(client, "sponsor@demo.io")


@pytest.fixture()
def admin_headers(client):
    return login(client, "admin@demo.io")


@pytest.fixture()
def atlas_id(client, pm_headers) -> int:
    response = client.get("/api/projects", headers=pm_headers)
    assert response.status_code == 200
    return next(project["id"] for project in response.json() if project["key"] == "ATLAS")


def pytest_sessionfinish(session, exitstatus):  # noqa: ANN001
    try:
        if DB_FILE.exists():
            DB_FILE.unlink()
    except OSError:  # pragma: no cover
        pass
