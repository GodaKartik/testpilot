import csv
from io import StringIO
from typing import Literal

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.automation import available_cases
from app.automation_models import AutomationRun, AutomationSuite
from app.database import get_session
from app.traceability import build_matrix

router = APIRouter(prefix="/projects/{project_id}/coverage", tags=["coverage"])
Outcome = Literal["pass", "fail", "skip", "partial", "not_run", "uncovered"]


class CaseCoverage(BaseModel):
    id: str
    code: str
    title: str
    status: str | None
    run_id: str | None


class CoverageGroup(BaseModel):
    id: str
    code: str
    statement: str
    designed: bool
    executed: bool
    outcome: Outcome
    cases: list[CaseCoverage]


class RequirementCoverage(CoverageGroup):
    criteria: list[CoverageGroup]


class CoverageCounts(BaseModel):
    total: int
    designed: int
    executed: int
    passed: int
    failed: int
    skipped: int
    partial: int
    not_run: int
    uncovered: int


class CoverageReport(BaseModel):
    requirements: list[RequirementCoverage]
    requirement_counts: CoverageCounts
    criterion_counts: CoverageCounts
    case_counts: CoverageCounts


def current_results(project_id: str, session: Session) -> dict[str, tuple[str, str]]:
    available = available_cases(project_id, session)
    rows = session.execute(select(AutomationRun.id, AutomationRun.results, AutomationSuite.cases)
                           .join(AutomationSuite)
                           .where(AutomationSuite.project_id == project_id, AutomationRun.status == "completed")
                           .order_by(AutomationRun.created_at.desc(), AutomationRun.id.desc()))
    latest = {}
    for run_id, results, snapshots in rows:
        fingerprints = {case["case_id"]: case["fingerprint"] for case in snapshots}
        for result in results:
            case_id = result["case_id"]
            if (case_id not in latest and case_id in available
                    and available[case_id]["fingerprint"] == fingerprints.get(case_id)):
                latest[case_id] = (result["status"], run_id)
    return latest


def outcome_for(cases: list[CaseCoverage]) -> Outcome:
    if not cases:
        return "uncovered"
    statuses = [case.status for case in cases]
    if "FAIL" in statuses:
        return "fail"
    if all(status == "PASS" for status in statuses):
        return "pass"
    if all(status == "SKIP" for status in statuses):
        return "skip"
    if any(status in {"PASS", "SKIP"} for status in statuses):
        return "partial"
    return "not_run"


def group_coverage(id: str, code: str, statement: str, cases: list[CaseCoverage]) -> CoverageGroup:
    return CoverageGroup(id=id, code=code, statement=statement, designed=bool(cases),
                         executed=any(case.status in {"PASS", "FAIL"} for case in cases),
                         outcome=outcome_for(cases), cases=cases)


def count_groups(groups: list[CoverageGroup]) -> CoverageCounts:
    outcomes = [group.outcome for group in groups]
    return CoverageCounts(total=len(groups), designed=sum(group.designed for group in groups),
                          executed=sum(group.executed for group in groups), passed=outcomes.count("pass"),
                          failed=outcomes.count("fail"), skipped=outcomes.count("skip"),
                          partial=outcomes.count("partial"), not_run=outcomes.count("not_run"),
                          uncovered=outcomes.count("uncovered"))


def build_coverage(project_id: str, session: Session) -> CoverageReport:
    matrix = build_matrix(project_id, session)
    latest = current_results(project_id, session)
    requirements = []
    criteria = []
    all_cases: dict[str, CaseCoverage] = {}
    for requirement in matrix.requirements:
        if requirement.status != "approved":
            continue
        groups = []
        requirement_cases = {}
        for criterion in requirement.criteria:
            if criterion.status == "excluded":
                continue
            cases = []
            for case in criterion.cases:
                if case.status != "approved":
                    continue
                status, run_id = latest.get(case.id, (None, None))
                item = CaseCoverage(id=case.id, code=case.code, title=case.title, status=status, run_id=run_id)
                cases.append(item)
                requirement_cases[case.id] = all_cases[case.id] = item
            groups.append(group_coverage(criterion.id, criterion.code, criterion.statement, cases))
        criteria.extend(groups)
        group = group_coverage(requirement.id, requirement.code, requirement.statement, list(requirement_cases.values()))
        requirements.append(RequirementCoverage(**group.model_dump(), criteria=groups))
    case_groups = [group_coverage(c.id, c.code, c.title, [c]) for c in all_cases.values()]
    return CoverageReport(requirements=requirements, requirement_counts=count_groups(requirements),
                          criterion_counts=count_groups(criteria), case_counts=count_groups(case_groups))


@router.get("", response_model=CoverageReport)
def coverage(project_id: str, session: Session = Depends(get_session)):
    return build_coverage(project_id, session)


@router.get("/csv")
def coverage_csv(project_id: str, session: Session = Depends(get_session)):
    report = build_coverage(project_id, session)
    stream = StringIO(newline="")
    writer = csv.writer(stream)
    writer.writerow(["Requirement ID", "Criterion ID", "Case ID", "Latest current result", "Execution ID"])
    for requirement in report.requirements:
        for criterion in requirement.criteria or [None]:
            for case in (criterion.cases if criterion else []) or [None]:
                writer.writerow([requirement.code, criterion.code if criterion else "", case.code if case else "",
                                 case.status if case else "", case.run_id if case else ""])
    return Response(stream.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="testpilot-coverage.csv"'})
