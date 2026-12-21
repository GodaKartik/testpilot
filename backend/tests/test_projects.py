import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.database import Base, get_session
from app.main import app


@pytest.fixture
def client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)

    def override_session():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def test_project_lifecycle(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/api/projects").json() == []
    response = client.post("/api/projects", json={"name": "  Portal  ", "description": "Customer portal"})
    assert response.status_code == 201
    project = response.json()
    assert project["name"] == "Portal"
    assert project["status"] == "active"
    path = f"/api/projects/{project['id']}"
    assert client.get(path).json()["id"] == project["id"]
    updated = client.put(path, json={"name": "Portal v2", "description": "", "status": "archived"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "archived"
    assert client.get("/api/projects").json()[0]["name"] == "Portal v2"
    restored = client.put(path, json={"name": "Portal v2", "description": "", "status": "active"})
    assert restored.status_code == 200
    assert restored.json()["id"] == project["id"]
    assert restored.json()["status"] == "active"


def test_invalid_and_missing_projects(client):
    assert client.post("/api/projects", json={"name": "   "}).status_code == 422
    assert client.post("/api/projects", json={"name": "x" * 121}).status_code == 422
    assert client.post("/api/projects", json={"name": "A", "description": "x" * 4001}).status_code == 422
    assert client.get("/api/projects/missing").status_code == 404
    assert client.put("/api/projects/missing", json={"name": "A", "status": "active"}).status_code == 404


def test_invalid_status_does_not_change_project(client):
    project = client.post("/api/projects", json={"name": "Portal"}).json()
    path = f"/api/projects/{project['id']}"
    response = client.put(path, json={"name": "Changed", "status": "unknown"})
    assert response.status_code == 422
    assert client.get(path).json()["name"] == "Portal"
