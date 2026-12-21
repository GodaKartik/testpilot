import csv
from io import StringIO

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

    def override():
        with sessions() as session:
            yield session

    app.dependency_overrides[get_session] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    engine.dispose()


def setup_design(client):
    project = client.post("/api/projects", json={"name": "Portal"}).json()["id"]
    base = f"/api/projects/{project}"
    client.post(f"{base}/documents", params={"filename": "spec.txt"}, content=b"The portal shall show a profile.")
    req = client.get(f"{base}/requirements").json()[0]
    client.put(f"{base}/requirements/{req['id']}", json={"statement": req["statement"], "status": "approved"})
    client.post(f"{base}/test-design/generate")
    design = client.get(f"{base}/test-design").json()[0]
    return base, req, design


def test_matrix_multiple_criteria_and_review(client):
    base, req, design = setup_design(client)
    first = design["criteria"][0]
    case = design["cases"][0]
    result = client.post(f"{base}/test-design/analyses/{design['id']}/criteria",
                         json={"statement": "The profile displays the user's name.", "status": "approved"})
    assert result.status_code == 201
    second = result.json()
    assert second["code"] != first["code"]
    client.put(f"{base}/test-design/criteria/{first['id']}",
               json={"statement": first["statement"], "status": "approved"})
    payload = {key: case[key] for key in ("title", "reason", "steps", "expected", "category", "priority")}
    payload.update(status="approved", criterion_ids=[first["id"], second["id"]])
    assert client.put(f"{base}/test-design/cases/{case['id']}", json=payload).status_code == 200
    matrix = client.get(f"{base}/traceability").json()
    assert matrix["summary"]["covered_requirements"] == 1
    assert matrix["summary"]["covered_criteria"] == 2
    assert matrix["summary"]["active_criteria"] == 2
    assert matrix["requirements"][0]["code"] == req["code"]
    assert all(row["cases"][0]["id"] == case["id"] for row in matrix["requirements"][0]["criteria"])
    assert matrix["requirements"][0]["criteria"][1]["scenarios"]
    exported = list(csv.reader(StringIO(client.get(f"{base}/traceability/csv").text)))
    assert len(exported) == 3
    assert exported[1][0] == req["code"]

    changed = client.put(f"{base}/test-design/criteria/{second['id']}",
                         json={"statement": "The profile displays the full name.", "status": "approved"})
    assert changed.status_code == 200
    matrix = client.get(f"{base}/traceability").json()
    assert matrix["summary"]["covered_criteria"] == 0
    assert matrix["summary"]["draft_cases"] == 1


def test_scope_exclusion_and_outdated_design(client):
    base, req, design = setup_design(client)
    criterion = design["criteria"][0]
    other = client.post("/api/projects", json={"name": "Other"}).json()["id"]
    assert client.put(f"/api/projects/{other}/test-design/criteria/{criterion['id']}",
                      json={"statement": "Changed", "status": "approved"}).status_code == 404
    client.put(f"{base}/test-design/criteria/{criterion['id']}",
               json={"statement": criterion["statement"], "status": "excluded"})
    matrix = client.get(f"{base}/traceability").json()
    assert matrix["summary"]["active_criteria"] == 0
    case = design["cases"][0]
    payload = {key: case[key] for key in ("title", "reason", "steps", "expected", "category", "priority")}
    payload.update(status="approved", criterion_ids=[criterion["id"]])
    assert client.put(f"{base}/test-design/cases/{case['id']}", json=payload).status_code == 422
    client.put(f"{base}/requirements/{req['id']}", json={"statement": "Updated requirement.", "status": "approved"})
    assert client.put(f"{base}/test-design/criteria/{criterion['id']}",
                      json={"statement": "Changed", "status": "approved"}).status_code == 409
    assert client.get(f"{base}/traceability").json()["requirements"][0]["criteria"] == []
