from sqlalchemy import select
from sqlalchemy.orm import Session

from app.analysis_models import FailureAnalysis
from app.automation import available_cases
from app.automation_models import AutomationRun, AutomationSuite
from app.coverage import build_coverage
from app.documentation_schemas import (
    DocumentSnapshot, SnapshotAdvice, SnapshotCase, SnapshotCriterion,
    SnapshotExecution, SnapshotRequirement, SnapshotScenario,
)
from app.generation import get_design
from app.projects import find_project
from app.requirements_models import Requirement, SourceDocument


def execution_history(project_id: str, session: Session) -> dict[str, list[SnapshotExecution]]:
    available = available_cases(project_id, session)
    analyses = session.scalars(select(FailureAnalysis).join(AutomationRun)
                               .join(AutomationSuite, AutomationRun.suite_id == AutomationSuite.id)
                               .where(AutomationSuite.project_id == project_id)
                               .order_by(FailureAnalysis.created_at.desc(), FailureAnalysis.id.desc()))
    advice = {}
    for analysis in analyses:
        for item in analysis.items:
            advice.setdefault((analysis.run_id, item["case_id"]), SnapshotAdvice(
                provider=analysis.provider, version=analysis.version, cause=item["cause"],
                summary=item["summary"], suggested_checks=item["suggested_checks"]))
    runs = session.execute(select(AutomationRun.id, AutomationRun.results, AutomationRun.created_at,
                                  AutomationSuite.name, AutomationSuite.cases)
                           .join(AutomationSuite)
                           .where(AutomationSuite.project_id == project_id)
                           .order_by(AutomationRun.created_at.desc(), AutomationRun.id.desc()))
    history: dict[str, list[SnapshotExecution]] = {}
    for run_id, results, created_at, suite_name, cases in runs:
        fingerprints = {case["case_id"]: case["fingerprint"] for case in cases}
        for result in results:
            case_id = result["case_id"]
            if case_id not in available:
                continue
            history.setdefault(case_id, []).append(SnapshotExecution(
                run_id=run_id, suite_name=suite_name, status=result["status"], created_at=created_at,
                matches_current=available[case_id]["fingerprint"] == fingerprints.get(case_id),
                elapsed_ms=result.get("elapsed_ms", 0), analysis=advice.get((run_id, case_id))))
    return history


def build_snapshot(project_id: str, session: Session) -> DocumentSnapshot:
    project = find_project(project_id, session)
    designs = {item.requirement_id: item for item in get_design(project_id, session) if item.current}
    history = execution_history(project_id, session)
    records = session.execute(select(Requirement, SourceDocument.filename)
                              .join(SourceDocument, Requirement.document_id == SourceDocument.id)
                              .where(Requirement.project_id == project_id, Requirement.status == "approved")
                              .order_by(Requirement.code))
    requirements = []
    for req, filename in records:
        design = designs.get(req.id)
        criteria, scenarios, cases = [], [], []
        if design:
            active = {c.id for c in design.criteria if c.status != "excluded"}
            criteria = [SnapshotCriterion(code=c.code, statement=c.statement, status=c.status)
                        for c in design.criteria if c.id in active]
            scenarios = [SnapshotScenario(code=s.code, title=s.title, category=s.category,
                         criterion_codes=[c.code for c in s.criteria if c.id in active])
                         for s in design.scenarios if any(c.id in active for c in s.criteria)]
            scenario_codes = {s.id: s.code for s in design.scenarios}
            for case in design.cases:
                if case.status != "approved":
                    continue
                cases.append(SnapshotCase(code=case.code, title=case.title, reason=case.reason,
                    steps=case.steps, expected=case.expected, category=case.category, priority=case.priority,
                    scenario_code=scenario_codes[case.scenario_id],
                    criterion_codes=[c.code for c in case.criteria if c.id in active],
                    executions=history.get(case.id, [])))
        requirements.append(SnapshotRequirement(code=req.code, statement=req.statement,
            source_text=req.source_text, source_location=req.source_location, document_id=req.document_id,
            filename=filename, criteria=criteria, scenarios=scenarios, cases=cases))
    coverage = build_coverage(project_id, session)
    return DocumentSnapshot(project_name=project.name, project_description=project.description,
        requirement_counts=coverage.requirement_counts, criterion_counts=coverage.criterion_counts,
        case_counts=coverage.case_counts, requirements=requirements)
