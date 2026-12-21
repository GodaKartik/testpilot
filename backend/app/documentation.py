from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_session
from app.documentation_models import TestDocument
from app.documentation_pdf import PdfFontError, render_pdf
from app.documentation_schemas import DocumentCreate, DocumentRead, DocumentSummary, ExportFormat
from app.documentation_service import build_snapshot
from app.documentation_tables import render_csv, render_xlsx
from app.documentation_text import render_markdown
from app.projects import find_project

router = APIRouter(prefix="/projects/{project_id}/test-documents", tags=["test documentation"])


def find_document(project_id: str, document_id: str, session: Session) -> TestDocument:
    record = session.scalar(select(TestDocument).where(
        TestDocument.id == document_id, TestDocument.project_id == project_id))
    if record is None:
        raise HTTPException(status_code=404, detail="Test document not found.")
    return record


def document_read(record: TestDocument) -> DocumentRead:
    snapshot = record.snapshot
    return DocumentRead(id=record.id, title=record.title, created_at=record.created_at,
                        requirement_count=len(snapshot["requirements"]),
                        case_count=sum(len(r["cases"]) for r in snapshot["requirements"]), snapshot=snapshot)


@router.get("", response_model=list[DocumentSummary])
def list_documents(project_id: str, session: Session = Depends(get_session)):
    find_project(project_id, session)
    records = session.scalars(select(TestDocument).where(TestDocument.project_id == project_id)
                              .order_by(TestDocument.created_at.desc(), TestDocument.id.desc()))
    return [document_read(record).model_dump(exclude={"snapshot"}) for record in records]


@router.post("", response_model=DocumentRead, status_code=201)
def generate_document(project_id: str, data: DocumentCreate, session: Session = Depends(get_session)):
    snapshot = build_snapshot(project_id, session)
    if not snapshot.requirements:
        raise HTTPException(status_code=422, detail="Approve at least one requirement before generating documentation.")
    record = TestDocument(project_id=project_id, title=data.title, snapshot=snapshot.model_dump(mode="json"))
    session.add(record)
    session.commit()
    session.refresh(record)
    return document_read(record)


@router.get("/{document_id}", response_model=DocumentRead)
def get_document(project_id: str, document_id: str, session: Session = Depends(get_session)):
    return document_read(find_document(project_id, document_id, session))


@router.get("/{document_id}/export/{format}")
def export_document(project_id: str, document_id: str, format: ExportFormat,
                    session: Session = Depends(get_session)):
    document = document_read(find_document(project_id, document_id, session))
    renderers = {"pdf": (render_pdf, "application/pdf"),
                 "xlsx": (render_xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
                 "csv": (render_csv, "text/csv"), "md": (render_markdown, "text/markdown")}
    render, media_type = renderers[format]
    try:
        content = render(document)
    except PdfFontError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return Response(content, media_type=media_type,
                    headers={"Content-Disposition": f'attachment; filename="testpilot-{document.id}.{format}"'})
