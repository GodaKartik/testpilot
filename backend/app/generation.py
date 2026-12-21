from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.database import get_session
from app.generation_models import AcceptanceCriterion, GenerationRun, RequirementAnalysis, TestCase, TestScenario, case_criteria
from app.generation_provider import GenerationProvider
from app.llm_client import LlmProviderError
from app.llm_providers import generation_provider, provider_client
from app.generation_schemas import AnalysisRead, CaseRead, CaseUpdate, CriterionRead, CriterionUpdate, GenerateResult
from app.projects import find_project
from app.requirements_models import Requirement

router = APIRouter(prefix="/projects/{project_id}/test-design", tags=["test design"])


def get_provider(project_id: str, session: Session = Depends(get_session)):
    with provider_client(project_id, session) as client:
        yield generation_provider(client)


def generated_code(prefix: str, requirement_code: str, revision: int, position: int) -> str:
    number = requirement_code.removeprefix("REQ-")
    revision_suffix = f"-R{revision}" if revision > 1 else ""
    return f"{prefix}-{number}{revision_suffix}-{position:02d}"


def latest_analyses(session: Session, project_id: str) -> dict[str, RequirementAnalysis]:
    rows = session.scalars(select(RequirementAnalysis).join(Requirement)
                           .where(Requirement.project_id == project_id)
                           .order_by(RequirementAnalysis.revision)).all()
    return {row.requirement_id: row for row in rows}


def is_current(analysis: RequirementAnalysis, latest: dict[str, RequirementAnalysis]) -> bool:
    requirement = analysis.requirement
    return (latest[analysis.requirement_id].id == analysis.id
            and requirement.status == "approved"
            and requirement.statement == analysis.statement_snapshot)


@router.get("", response_model=list[AnalysisRead])
def get_design(project_id: str, session: Session = Depends(get_session)):
    find_project(project_id, session)
    latest = latest_analyses(session, project_id)
    query = (select(RequirementAnalysis).join(Requirement)
             .where(Requirement.project_id == project_id)
             .options(selectinload(RequirementAnalysis.run), selectinload(RequirementAnalysis.requirement),
                      selectinload(RequirementAnalysis.criteria),
                      selectinload(RequirementAnalysis.scenarios).selectinload(TestScenario.criteria),
                      selectinload(RequirementAnalysis.cases).selectinload(TestCase.criteria))
             .order_by(RequirementAnalysis.requirement_code, RequirementAnalysis.revision))
    return [AnalysisRead.model_validate(row).model_copy(update={"current": is_current(row, latest)})
            for row in session.scalars(query).all()]


@router.post("/generate", response_model=GenerateResult)
def generate_design(project_id: str, regenerate: bool = False, session: Session = Depends(get_session),
                    provider: GenerationProvider = Depends(get_provider)):
    find_project(project_id, session)
    latest = latest_analyses(session, project_id)
    requirements = session.scalars(select(Requirement).where(
        Requirement.project_id == project_id, Requirement.status == "approved"
    ).order_by(Requirement.code)).all()
    pending = [req for req in requirements if regenerate or req.id not in latest
               or latest[req.id].statement_snapshot != req.statement]
    if not pending:
        return GenerateResult(generated=0, unchanged=len(requirements))

    # Validate every provider response before writing any generated records.
    try:
        outputs = [(req, provider.generate(req.code, req.statement)) for req in pending]
    except LlmProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="Generated design failed validation.") from exc

    try:
        run = GenerationRun(project_id=project_id, provider=provider.name, version=provider.version)
        session.add(run)
        session.flush()
        for req, output in outputs:
            revision = latest[req.id].revision + 1 if req.id in latest else 1
            analysis = RequirementAnalysis(run_id=run.id, requirement_id=req.id, revision=revision,
                                           requirement_code=req.code, statement_snapshot=req.statement,
                                           summary=output.summary, questions=output.questions)
            session.add(analysis)
            session.flush()
            criteria = {}
            for index, item in enumerate(output.criteria, 1):
                criterion = AcceptanceCriterion(analysis_id=analysis.id,
                    code=generated_code("AC", req.code, revision, index), statement=item.statement)
                session.add(criterion)
                criteria[item.key] = criterion
            session.flush()
            scenarios = {}
            for index, item in enumerate(output.scenarios, 1):
                scenario = TestScenario(analysis_id=analysis.id, code=generated_code("SC", req.code, revision, index),
                                        title=item.title, category=item.category,
                                        criteria=[criteria[key] for key in dict.fromkeys(item.criterion_keys)])
                session.add(scenario)
                scenarios[item.key] = scenario
            session.flush()
            for index, item in enumerate(output.cases, 1):
                session.add(TestCase(analysis_id=analysis.id, scenario_id=scenarios[item.scenario_key].id,
                    code=generated_code("TC", req.code, revision, index), title=item.title, reason=item.reason,
                    steps=item.steps, expected=item.expected, category=item.category, priority=item.priority,
                    status="draft", criteria=[criteria[key] for key in dict.fromkeys(item.criterion_keys)]))
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="Design changed during generation. Reload and try again.") from exc
    return GenerateResult(generated=len(pending), unchanged=len(requirements) - len(pending))


@router.put("/cases/{case_id}", response_model=CaseRead)
def update_case(project_id: str, case_id: str, data: CaseUpdate, session: Session = Depends(get_session)):
    case = session.scalar(select(TestCase).join(RequirementAnalysis).join(Requirement)
                          .where(TestCase.id == case_id, Requirement.project_id == project_id))
    if case is None:
        raise HTTPException(status_code=404, detail="Test case not found")
    latest = latest_analyses(session, project_id)
    if not is_current(case.analysis, latest):
        raise HTTPException(status_code=409, detail="This design is outdated. Generate a new revision first.")
    if data.criterion_ids is not None:
        selected = set(data.criterion_ids)
        criteria = session.scalars(select(AcceptanceCriterion).where(
            AcceptanceCriterion.analysis_id == case.analysis_id, AcceptanceCriterion.id.in_(selected),
            AcceptanceCriterion.status != "excluded"
        )).all()
        if len(criteria) != len(selected):
            raise HTTPException(status_code=422, detail="Choose active criteria from this requirement revision.")
        case.criteria = criteria
        scenario = session.get(TestScenario, case.scenario_id)
        existing = {item.id for item in scenario.criteria}
        scenario.criteria.extend(item for item in criteria if item.id not in existing)
    if data.status == "approved" and (not case.criteria or any(c.status == "excluded" for c in case.criteria)):
        raise HTTPException(status_code=422, detail="Approved cases must link to active criteria.")
    for key, value in data.model_dump(exclude={"criterion_ids"}).items():
        setattr(case, key, value)
    session.commit()
    session.refresh(case)
    return CaseRead.model_validate(case)


def current_analysis(session: Session, project_id: str, analysis_id: str) -> RequirementAnalysis:
    analysis = session.scalar(select(RequirementAnalysis).join(Requirement).where(
        RequirementAnalysis.id == analysis_id, Requirement.project_id == project_id
    ))
    if analysis is None:
        raise HTTPException(status_code=404, detail="Design revision not found")
    if not is_current(analysis, latest_analyses(session, project_id)):
        raise HTTPException(status_code=409, detail="This design revision is outdated.")
    return analysis


@router.post("/analyses/{analysis_id}/criteria", response_model=CriterionRead, status_code=201)
def create_criterion(project_id: str, analysis_id: str, data: CriterionUpdate, session: Session = Depends(get_session)):
    analysis = current_analysis(session, project_id, analysis_id)
    position = max((int(item.code.rsplit("-", 1)[-1]) for item in analysis.criteria), default=0) + 1
    item = AcceptanceCriterion(analysis_id=analysis.id,
        code=generated_code("AC", analysis.requirement_code, analysis.revision, position),
        statement=data.statement, status=data.status)
    session.add(item)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(status_code=409, detail="Criteria changed. Reload and try again.") from exc
    session.refresh(item)
    return item


@router.put("/criteria/{criterion_id}", response_model=CriterionRead)
def update_criterion(project_id: str, criterion_id: str, data: CriterionUpdate, session: Session = Depends(get_session)):
    item = session.scalar(select(AcceptanceCriterion).join(RequirementAnalysis).join(Requirement).where(
        AcceptanceCriterion.id == criterion_id, Requirement.project_id == project_id
    ))
    if item is None:
        raise HTTPException(status_code=404, detail="Acceptance criterion not found")
    current_analysis(session, project_id, item.analysis_id)
    if item.statement != data.statement or data.status == "excluded":
        linked = session.scalars(select(TestCase).join(case_criteria, TestCase.id == case_criteria.c.case_id)
                                 .where(case_criteria.c.criterion_id == item.id, TestCase.status == "approved"))
        for case in linked:
            case.status = "draft"
    item.statement, item.status = data.statement, data.status
    session.commit()
    session.refresh(item)
    return item
