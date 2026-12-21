from io import BytesIO

import pytest
from docx import Document
from fastapi.testclient import TestClient
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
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


def project(client, name="Portal"):
    return client.post("/api/projects", json={"name": name}).json()["id"]


def upload(client, project_id, filename, content):
    return client.post(f"/api/projects/{project_id}/documents", params={"filename": filename},
                       content=content, headers={"Content-Type": "application/octet-stream"})


def test_upload_review_and_traceability(client):
    project_id = project(client)
    base = f"/api/projects/{project_id}"
    original = b"# Login\n- Users shall sign in.\n- Users shall sign out.\n"
    response = upload(client, project_id, "login.md", original)
    assert response.status_code == 201
    document = response.json()
    assert document["filename"] == "login.md"
    document_id = document["id"]
    detail = client.get(f"{base}/documents/{document_id}").json()
    assert detail["blocks"][1] == {"location": "Line 2", "text": "- Users shall sign in."}
    assert client.get(f"{base}/documents/{document_id}/file").content == original
    requirements = client.get(f"{base}/requirements", params={"document_id": document_id}).json()
    assert [item["code"] for item in requirements] == ["REQ-0001", "REQ-0002", "REQ-0003"]
    item = requirements[1]
    assert item["statement"] == "Users shall sign in."
    assert item["source_text"] == "- Users shall sign in."
    path = f"{base}/requirements/{item['id']}"
    reviewed = client.put(path, json={"statement": "Users must sign in.", "status": "approved"}).json()
    assert reviewed["status"] == "approved"
    assert reviewed["source_text"] == item["source_text"]
    assert reviewed["code"] == item["code"]
    assert client.put(path, json={"statement": " ", "status": "approved"}).status_code == 422
    assert upload(client, project_id, "more.txt", b"Users shall reset passwords.").status_code == 201
    assert client.get(f"{base}/requirements").json()[-1]["code"] == "REQ-0004"


def test_project_scoping_and_invalid_documents(client):
    first, second = project(client), project(client, "Other")
    assert upload(client, first, "notes.txt", b"Example requirement").status_code == 201
    item = client.get(f"/api/projects/{first}/requirements").json()[0]
    assert client.put(f"/api/projects/{second}/requirements/{item['id']}",
                      json={"statement": "Changed", "status": "approved"}).status_code == 404
    assert upload(client, second, "bad.exe", b"data").status_code == 422
    assert upload(client, second, "bad.pdf", b"not a PDF").status_code == 422
    assert upload(client, second, "empty.txt", b"").status_code == 422
    assert client.get(f"/api/projects/{second}/documents").json() == []


def test_docx_and_pdf_parsing(client):
    project_id = project(client)
    doc = Document()
    doc.add_paragraph("The portal shall show a profile.")
    doc.add_table(rows=1, cols=2).rows[0].cells[0].text = "Account"
    stream = BytesIO()
    doc.save(stream)
    response = upload(client, project_id, "spec.docx", stream.getvalue())
    assert response.status_code == 201
    blocks = client.get(f"/api/projects/{project_id}/documents/{response.json()['id']}").json()["blocks"]
    assert blocks[0]["text"] == "The portal shall show a profile."
    assert blocks[1]["location"].startswith("Table")

    writer = PdfWriter()
    page = writer.add_blank_page(width=300, height=300)
    font = DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                             NameObject("/Subtype"): NameObject("/Type1"),
                             NameObject("/BaseFont"): NameObject("/Helvetica")})
    page[NameObject("/Resources")] = DictionaryObject({
        NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})
    })
    content = DecodedStreamObject()
    content.set_data(b"BT /F1 12 Tf 20 200 Td (The portal shall display a dashboard.) Tj ET")
    page[NameObject("/Contents")] = writer._add_object(content)
    stream = BytesIO()
    writer.write(stream)
    response = upload(client, project_id, "spec.pdf", stream.getvalue())
    assert response.status_code == 201
    blocks = client.get(f"/api/projects/{project_id}/documents/{response.json()['id']}").json()["blocks"]
    assert blocks[0]["location"] == "Page 1"
    assert "dashboard" in blocks[0]["text"]
