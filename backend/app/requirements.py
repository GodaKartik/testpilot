from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session, defer
from starlette.concurrency import run_in_threadpool

from app.database import get_session
from app.document_parser import MAX_FILE_BYTES, DocumentError, document_name, parse_document, requirement_candidates
from app.models import Project
from app.projects import find_project
from app.requirements_models import Requirement, SourceDocument
from app.requirements_schemas import DocumentDetail, DocumentRead, RequirementRead, RequirementUpdate

router = APIRouter(prefix="/projects/{project_id}", tags=["requirements"])


def find_document(project_id: str, document_id: str, session: Session) -> SourceDocument:
    document = session.scalar(select(SourceDocument).where(
        SourceDocument.id == document_id, SourceDocument.project_id == project_id
    ))
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found")
    return document


@router.get("/documents", response_model=list[DocumentRead])
def list_documents(project_id: str, session: Session = Depends(get_session)):
    find_project(project_id, session)
    return session.scalars(select(SourceDocument).options(defer(SourceDocument.content), defer(SourceDocument.blocks))
                           .where(SourceDocument.project_id == project_id)
                           .order_by(SourceDocument.created_at.desc())).all()


def save_document(project_id: str, filename: str, content: bytes, session: Session) -> SourceDocument:
    find_project(project_id, session)
    try:
        media_type, blocks = parse_document(filename, content)
        candidates = requirement_candidates(blocks)
        if any(len(item["statement"]) > 10000 for item in candidates):
            raise DocumentError("A text section exceeds 10,000 characters. Split it into shorter paragraphs.")
    except DocumentError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    document = SourceDocument(project_id=project_id, filename=filename, media_type=media_type,
                              size=len(content), content=content, blocks=blocks)
    session.add(document)
    session.flush()
    end = session.scalar(update(Project).where(Project.id == project_id).values(
        next_requirement_number=Project.next_requirement_number + len(candidates)
    ).returning(Project.next_requirement_number).execution_options(synchronize_session=False))
    if end is None:
        raise HTTPException(status_code=404, detail="Project not found")
    for index, candidate in enumerate(candidates):
        number = end - len(candidates) + index
        session.add(Requirement(project_id=project_id, document_id=document.id, code=f"REQ-{number:04d}",
                                position=index + 1, **candidate))
    session.commit()
    session.refresh(document)
    return document


@router.post("/documents", response_model=DocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(project_id: str, filename: str, request: Request, session: Session = Depends(get_session)):
    filename = document_name(filename)
    if not filename:
        raise HTTPException(status_code=422, detail="A document filename is required.")
    content = bytearray()
    async for chunk in request.stream():
        content.extend(chunk)
        if len(content) > MAX_FILE_BYTES:
            raise HTTPException(status_code=413, detail="The document exceeds the 10 MB limit.")
    return await run_in_threadpool(save_document, project_id, filename, bytes(content), session)


@router.get("/documents/{document_id}", response_model=DocumentDetail)
def get_document(project_id: str, document_id: str, session: Session = Depends(get_session)):
    return find_document(project_id, document_id, session)


@router.get("/documents/{document_id}/file")
def download_document(project_id: str, document_id: str, session: Session = Depends(get_session)):
    document = find_document(project_id, document_id, session)
    return Response(content=document.content, media_type=document.media_type,
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(document.filename, safe='')}"})


@router.get("/requirements", response_model=list[RequirementRead])
def list_requirements(project_id: str, document_id: str | None = None, session: Session = Depends(get_session)):
    find_project(project_id, session)
    query = select(Requirement).where(Requirement.project_id == project_id)
    if document_id:
        find_document(project_id, document_id, session)
        query = query.where(Requirement.document_id == document_id)
    return session.scalars(query.order_by(Requirement.code)).all()


@router.put("/requirements/{requirement_id}", response_model=RequirementRead)
def update_requirement(project_id: str, requirement_id: str, data: RequirementUpdate,
                       session: Session = Depends(get_session)):
    requirement = session.scalar(select(Requirement).where(
        Requirement.id == requirement_id, Requirement.project_id == project_id
    ))
    if requirement is None:
        raise HTTPException(status_code=404, detail="Requirement not found")
    requirement.statement = data.statement
    requirement.status = data.status
    session.commit()
    session.refresh(requirement)
    return requirement
