import csv
from io import BytesIO, StringIO

import pytest
from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pypdf import PdfReader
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


def setup_document_case(client):
    project = client.post("/api/projects", json={"name": "Task board"}).json()["id"]
    base = f"/api/projects/{project}"
    client.post(f"{base}/documents", params={"filename": "tasks.txt"}, content=b"Tasks & labels shall be visible.")
    req = client.get(f"{base}/requirements").json()[0]
    client.put(f"{base}/requirements/{req['id']}", json={"statement": req["statement"], "status": "approved"})
    client.post(f"{base}/test-design/generate")
    case = client.get(f"{base}/test-design").json()[0]["cases"][0]
    update = {key: case[key] for key in ("title", "reason", "steps", "expected", "category", "priority")}
    update.update(status="approved", title="=Literal case title")
    assert client.put(f"{base}/test-design/cases/{case['id']}", json=update).status_code == 200
    return base, case, update


def test_document_exports_and_snapshot_history(client, monkeypatch):
    base, case, update = setup_document_case(client)
    client.put(f"{base}/automation/cases/{case['id']}", json={"flow": "add_task"})
    suite = client.post(f"{base}/automation/suites", json={"name": "Task suite", "case_ids": [case["id"]]}).json()
    monkeypatch.setattr("app.automation.execute_suite", lambda _suite: (
        "completed", [{"case_id": case["id"], "code": case["code"], "status": "FAIL",
                       "message": "Expected value was different", "elapsed_ms": 42}], "", {}))
    run = client.post(f"{base}/automation/suites/{suite['id']}/run").json()
    client.post(f"{base}/runs/{run['id']}/failure-analysis")
    response = client.post(f"{base}/test-documents", json={"title": " Quality report "})
    assert response.status_code == 201
    document = response.json()
    assert document["title"] == "Quality report"
    snapshot = document["snapshot"]
    req = snapshot["requirements"][0]
    assert req["source_text"] == "Tasks & labels shall be visible."
    assert req["cases"][0]["executions"][0]["analysis"]["cause"] == "assertion"
    assert snapshot["case_counts"]["failed"] == 1
    doc_url = f"{base}/test-documents/{document['id']}"

    pdf = client.get(f"{doc_url}/export/pdf")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF")
    text = "\n".join(page.extract_text() for page in PdfReader(BytesIO(pdf.content)).pages)
    assert "Quality report" in text and case["code"] in text and "Tasks & labels" in text
    xlsx = client.get(f"{doc_url}/export/xlsx")
    book = load_workbook(BytesIO(xlsx.content))
    assert {"Requirements", "Criteria", "Test cases", "Test steps", "Executions", "Traceability"} <= set(book.sheetnames)
    title_cell = book["Test cases"]["C2"]
    assert title_cell.value == "=Literal case title" and title_cell.data_type == "s"
    rows = list(csv.DictReader(StringIO(client.get(f"{doc_url}/export/csv").content.decode("utf-8-sig"))))
    assert rows[0]["Execution ID"] == run["id"] and rows[0]["Result"] == "FAIL"
    markdown = client.get(f"{doc_url}/export/md").text
    assert "# Quality report" in markdown and case["code"] in markdown and run["id"] in markdown

    update["expected"] = "A revised expected result"
    client.put(f"{base}/test-design/cases/{case['id']}", json=update)
    assert client.get(doc_url).json()["snapshot"] == snapshot
    second = client.post(f"{base}/test-documents", json={"title": "Updated report"}).json()
    assert second["snapshot"]["requirements"][0]["cases"][0]["expected"] == update["expected"]
    assert second["snapshot"]["requirements"][0]["cases"][0]["executions"][0]["matches_current"] is False
    assert len(client.get(f"{base}/test-documents").json()) == 2

    other = client.post("/api/projects", json={"name": "Other"}).json()["id"]
    assert client.get(f"/api/projects/{other}/test-documents/{document['id']}/export/pdf").status_code == 404
    assert client.post(f"/api/projects/{other}/test-documents", json={"title": "Empty"}).status_code == 422
    assert client.get(f"{doc_url}/export/unknown").status_code == 422


def test_pdf_reports_missing_glyphs_without_changing_other_exports(client):
    base, _case, _update = setup_document_case(client)
    doc = client.post(f"{base}/test-documents", json={"title": "Report 🦄"}).json()
    url = f"{base}/test-documents/{doc['id']}/export"
    response = client.get(f"{url}/pdf")
    assert response.status_code == 422
    assert "TESTPILOT_PDF_FONT" in response.json()["detail"]
    assert client.get(f"{url}/md").status_code == 200
