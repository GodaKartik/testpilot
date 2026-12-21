import csv
from datetime import datetime
from io import StringIO

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_session
from app.automation_models import AutomationRun, AutomationSuite
from app.generation import get_design
from app.projects import find_project
from app.requirements_models import Requirement, SourceDocument

router = APIRouter(prefix="/projects/{project_id}/traceability", tags=["traceability"])


class TraceScenario(BaseModel):
    id: str
    code: str
    title: str


class TraceExecution(BaseModel):
    id: str
    suite_name: str
    status: str
    created_at: datetime


class TraceCase(TraceScenario):
    status: str
    priority: str
    scenario_id: str
    executions: list[TraceExecution]


class TraceCriterion(BaseModel):
    id: str
    code: str
    statement: str
    status: str
    scenarios: list[TraceScenario]
    cases: list[TraceCase]


class TraceRequirement(BaseModel):
    id: str
    code: str
    statement: str
    status: str
    source_text: str
    source_location: str
    document_id: str
    filename: str
    criteria: list[TraceCriterion]


class TraceSummary(BaseModel):
    approved_requirements: int
    covered_requirements: int
    active_criteria: int
    covered_criteria: int
    approved_cases: int
    draft_cases: int


class TraceMatrix(BaseModel):
    summary: TraceSummary
    requirements: list[TraceRequirement]


def build_matrix(project_id: str, session: Session) -> TraceMatrix:
    find_project(project_id, session)
    designs = {a.requirement_id: a for a in get_design(project_id, session) if a.current}
    executions: dict[str, list[TraceExecution]] = {}
    runs = session.execute(select(AutomationRun.id, AutomationRun.results, AutomationRun.created_at,
                                  AutomationSuite.name).join(AutomationSuite)
                           .where(AutomationSuite.project_id == project_id)
                           .order_by(AutomationRun.created_at.desc()))
    for run_id, results, created_at, suite_name in runs:
        for result in results:
            executions.setdefault(result["case_id"], []).append(TraceExecution(
                id=run_id, suite_name=suite_name, status=result["status"], created_at=created_at))
    records = session.execute(select(Requirement, SourceDocument.filename)
                              .join(SourceDocument, Requirement.document_id == SourceDocument.id)
                              .where(Requirement.project_id == project_id).order_by(Requirement.code))
    rows = []
    approved = covered_req = active = covered_ac = approved_cases = draft_cases = 0
    for req, filename in records:
        design = designs.get(req.id)
        criteria = []
        if design:
            approved_cases += sum(c.status == "approved" for c in design.cases)
            draft_cases += sum(c.status == "draft" for c in design.cases)
            for criterion in design.criteria:
                scenarios = [TraceScenario(id=s.id, code=s.code, title=s.title)
                             for s in design.scenarios if any(c.id == criterion.id for c in s.criteria)]
                cases = [TraceCase(id=c.id, code=c.code, title=c.title, status=c.status,
                                   priority=c.priority, scenario_id=c.scenario_id,
                                   executions=executions.get(c.id, []))
                         for c in design.cases if any(x.id == criterion.id for x in c.criteria)]
                criteria.append(TraceCriterion(**criterion.model_dump(), scenarios=scenarios, cases=cases))
        if req.status == "approved":
            approved += 1
            relevant = [c for c in criteria if c.status != "excluded"]
            active += len(relevant)
            covered = sum(any(case.status == "approved" for case in c.cases) for c in relevant)
            covered_ac += covered
            covered_req += int(covered > 0)
        rows.append(TraceRequirement(id=req.id, code=req.code, statement=req.statement, status=req.status,
                                     source_text=req.source_text, source_location=req.source_location,
                                     document_id=req.document_id, filename=filename, criteria=criteria))
    return TraceMatrix(summary=TraceSummary(approved_requirements=approved, covered_requirements=covered_req,
                                          active_criteria=active, covered_criteria=covered_ac,
                                          approved_cases=approved_cases, draft_cases=draft_cases), requirements=rows)


@router.get("", response_model=TraceMatrix)
def get_matrix(project_id: str, session: Session = Depends(get_session)):
    return build_matrix(project_id, session)


@router.get("/csv")
def export_matrix(project_id: str, session: Session = Depends(get_session)):
    matrix = build_matrix(project_id, session)
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["Requirement ID", "Requirement", "Requirement status", "Source document", "Source location",
                     "Acceptance criterion ID", "Acceptance criterion", "Criterion status", "Scenarios",
                     "Test case ID", "Test case", "Case status", "Priority", "Original source text",
                     "Execution IDs", "Execution results"])
    for req in matrix.requirements:
        for criterion in req.criteria or [None]:
            for case in (criterion.cases if criterion else []) or [None]:
                writer.writerow([req.code, req.statement, req.status, req.filename, req.source_location,
                                 criterion.code if criterion else "", criterion.statement if criterion else "",
                                 criterion.status if criterion else "",
                                 ", ".join(s.code for s in criterion.scenarios
                                           if not case or s.id == case.scenario_id) if criterion else "",
                                 case.code if case else "", case.title if case else "",
                                 case.status if case else "", case.priority if case else "", req.source_text,
                                 ", ".join(e.id for e in case.executions) if case else "",
                                 ", ".join(e.status for e in case.executions) if case else ""])
    return Response(content=stream.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="testpilot-rtm.csv"'})
