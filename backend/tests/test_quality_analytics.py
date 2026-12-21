import csv
from io import StringIO

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.coverage import CaseCoverage, outcome_for
from app.database import Base, get_session
from app.failure_analysis import get_failure_provider
from app.failure_provider import MockFailureProvider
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


def setup_cases(client):
    project = client.post("/api/projects", json={"name": "Analytics"}).json()["id"]
    base = f"/api/projects/{project}"
    client.post(f"{base}/documents", params={"filename": "tasks.txt"},
                content=b"Add a task.\nComplete a task.\nFilter tasks.")
    for req in client.get(f"{base}/requirements").json():
        client.put(f"{base}/requirements/{req['id']}", json={"statement": req["statement"], "status": "approved"})
    client.post(f"{base}/test-design/generate")
    designs = client.get(f"{base}/test-design").json()
    cases = [design["cases"][0] for design in designs]
    for case in cases:
        update = {key: case[key] for key in ("title", "reason", "steps", "expected", "category", "priority")}
        client.put(f"{base}/test-design/cases/{case['id']}", json={**update, "status": "approved"})
    return base, cases


def test_group_outcomes():
    def cases(*statuses):
        return [CaseCoverage(id=str(i), code=str(i), title="Case", status=status, run_id=None)
                for i, status in enumerate(statuses)]
    assert outcome_for(cases()) == "uncovered"
    assert outcome_for(cases(None)) == "not_run"
    assert outcome_for(cases("PASS", None)) == "partial"
    assert outcome_for(cases("PASS", "FAIL")) == "fail"
    assert outcome_for(cases("SKIP", "SKIP")) == "skip"
    assert outcome_for(cases("PASS", "PASS")) == "pass"


def test_mock_classifies_actual_driver_startup_message():
    message = "Setup failed: NoSuchDriverException: Message: Unable to obtain driver for chrome"
    assert MockFailureProvider().analyze(message, {}).cause == "environment"


def test_coverage_and_failure_analysis_use_current_real_results(client, monkeypatch):
    base, cases = setup_cases(client)
    before = client.get(f"{base}/coverage").json()
    assert before["requirement_counts"]["total"] == 3
    assert before["criterion_counts"]["designed"] == 3
    assert before["case_counts"]["executed"] == 0
    for case, flow in zip(cases[:2], ("add_task", "complete_task")):
        client.put(f"{base}/automation/cases/{case['id']}", json={"flow": flow})
    suite = client.post(f"{base}/automation/suites", json={"name": "Suite",
                        "case_ids": [case["id"] for case in cases[:2]]}).json()

    def execute(_suite):
        return "completed", [
            {"case_id": cases[0]["id"], "code": cases[0]["code"], "status": "PASS", "message": "", "elapsed_ms": 10},
            {"case_id": cases[1]["id"], "code": cases[1]["code"], "status": "FAIL",
             "message": "No such element: task button", "elapsed_ms": 20},
        ], "", {}

    monkeypatch.setattr("app.automation.execute_suite", execute)
    run = client.post(f"{base}/automation/suites/{suite['id']}/run").json()
    report = client.get(f"{base}/coverage").json()
    assert report["requirement_counts"]["executed"] == 2
    assert report["criterion_counts"]["passed"] == 1
    assert report["case_counts"]["failed"] == 1
    rows = list(csv.reader(StringIO(client.get(f"{base}/coverage/csv").text)))
    assert len(rows) == 4 and run["id"] in rows[1]
    workspace = client.get(f"{base}/failure-analysis").json()
    assert workspace["failed_runs"][0]["failed_count"] == 1
    analyzed = client.post(f"{base}/runs/{run['id']}/failure-analysis")
    assert analyzed.status_code == 201
    item = analyzed.json()["items"][0]
    assert item["cause"] == "locator" and item["case_id"] == cases[1]["id"]
    assert client.get(f"{base}/failure-analysis").json()["analyses"][0]["id"] == analyzed.json()["id"]
    assert client.get(f"{base}/automation").json()["runs"][0]["results"][1]["status"] == "FAIL"

    other = client.post("/api/projects", json={"name": "Other"}).json()["id"]
    assert client.post(f"/api/projects/{other}/runs/{run['id']}/failure-analysis").status_code == 404
    assert client.get(f"/api/projects/{other}/coverage").json()["case_counts"]["total"] == 0
    case = cases[0]
    update = {key: case[key] for key in ("title", "reason", "steps", "expected", "category", "priority")}
    update.update(status="approved", expected="Updated expected behavior")
    client.put(f"{base}/test-design/cases/{case['id']}", json=update)
    assert client.get(f"{base}/coverage").json()["case_counts"]["executed"] == 1
    assert client.post(f"{base}/automation/suites/{suite['id']}/run").status_code == 409


def test_analysis_rejects_invalid_provider_output(client, monkeypatch):
    base, cases = setup_cases(client)
    client.put(f"{base}/automation/cases/{cases[0]['id']}", json={"flow": "add_task"})
    suite = client.post(f"{base}/automation/suites", json={"name": "Suite", "case_ids": [cases[0]["id"]]}).json()
    monkeypatch.setattr("app.automation.execute_suite", lambda _suite: (
        "completed", [{"case_id": cases[0]["id"], "code": cases[0]["code"], "status": "FAIL",
                       "message": "Expected value", "elapsed_ms": 1}], "", {}))
    run = client.post(f"{base}/automation/suites/{suite['id']}/run").json()

    class InvalidProvider:
        name = "invalid"
        version = "1"

        def analyze(self, message, case):
            return {"cause": "invented"}

    app.dependency_overrides[get_failure_provider] = InvalidProvider
    assert client.post(f"{base}/runs/{run['id']}/failure-analysis").status_code == 502
    assert client.get(f"{base}/failure-analysis").json()["analyses"] == []
