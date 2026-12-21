from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis_models import FailureAnalysis
from app.automation_models import AutomationRun, AutomationSuite
from app.database import get_session
from app.failure_provider import FailureAdvice, FailureProvider
from app.llm_client import LlmProviderError
from app.llm_providers import failure_provider, provider_client
from app.projects import find_project

router = APIRouter(prefix="/projects/{project_id}", tags=["failure analysis"])


class AnalyzedCase(FailureAdvice):
    case_id: str
    code: str
    requirement_code: str
    criterion_codes: list[str]


class AnalysisRead(BaseModel):
    id: str
    run_id: str
    suite_name: str
    provider: str
    version: str
    items: list[AnalyzedCase]
    created_at: datetime


class FailedRun(BaseModel):
    id: str
    suite_name: str
    failed_count: int
    created_at: datetime


class AnalysisWorkspace(BaseModel):
    analyses: list[AnalysisRead]
    failed_runs: list[FailedRun]


def get_failure_provider(project_id: str, session: Session = Depends(get_session)):
    with provider_client(project_id, session) as client:
        yield failure_provider(client)


def analysis_read(record: FailureAnalysis, suite_name: str) -> AnalysisRead:
    return AnalysisRead(id=record.id, run_id=record.run_id, suite_name=suite_name,
                        provider=record.provider, version=record.version, items=record.items,
                        created_at=record.created_at)


@router.get("/failure-analysis", response_model=AnalysisWorkspace)
def list_analyses(project_id: str, session: Session = Depends(get_session)):
    find_project(project_id, session)
    rows = session.execute(select(FailureAnalysis, AutomationSuite.name)
                           .join(AutomationRun, FailureAnalysis.run_id == AutomationRun.id)
                           .join(AutomationSuite, AutomationRun.suite_id == AutomationSuite.id)
                           .where(AutomationSuite.project_id == project_id)
                           .order_by(FailureAnalysis.created_at.desc(), FailureAnalysis.id.desc()))
    analyses = [analysis_read(record, suite_name) for record, suite_name in rows]
    runs = session.execute(select(AutomationRun.id, AutomationRun.results, AutomationRun.created_at,
                                  AutomationSuite.name).join(AutomationSuite)
                           .where(AutomationSuite.project_id == project_id, AutomationRun.status == "completed")
                           .order_by(AutomationRun.created_at.desc(), AutomationRun.id.desc()))
    failed_runs = [FailedRun(id=run_id, suite_name=name, created_at=created_at,
                             failed_count=sum(result["status"] == "FAIL" for result in results))
                   for run_id, results, created_at, name in runs
                   if any(result["status"] == "FAIL" for result in results)]
    return AnalysisWorkspace(analyses=analyses, failed_runs=failed_runs)


@router.post("/runs/{run_id}/failure-analysis", response_model=AnalysisRead, status_code=201)
def analyze_run(project_id: str, run_id: str, session: Session = Depends(get_session),
                provider: FailureProvider = Depends(get_failure_provider)):
    row = session.execute(select(AutomationRun.results, AutomationRun.status, AutomationSuite.name,
                                 AutomationSuite.cases).join(AutomationSuite)
                          .where(AutomationRun.id == run_id, AutomationSuite.project_id == project_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Execution not found.")
    results, status, suite_name, cases = row
    if status != "completed":
        raise HTTPException(status_code=409, detail="Only completed executions can be analyzed.")
    failed = [result for result in results if result["status"] == "FAIL"]
    if not failed:
        raise HTTPException(status_code=422, detail="This execution has no failed cases.")
    snapshots = {case["case_id"]: case for case in cases}
    items = []
    try:
        for result in failed:
            case = snapshots[result["case_id"]]
            advice = FailureAdvice.model_validate(provider.analyze(result.get("message", ""), case))
            items.append(AnalyzedCase(**advice.model_dump(), case_id=case["case_id"], code=case["code"],
                                      requirement_code=case["requirement_code"],
                                      criterion_codes=case["criterion_codes"]).model_dump())
    except LlmProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except (ValueError, KeyError) as exc:
        raise HTTPException(status_code=502, detail="Failure analysis could not be validated.") from exc
    record = FailureAnalysis(run_id=run_id, provider=provider.name, version=provider.version, items=items)
    session.add(record)
    session.commit()
    session.refresh(record)
    return analysis_read(record, suite_name)
