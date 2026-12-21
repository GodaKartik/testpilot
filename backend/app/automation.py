import base64
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, ConfigDict, Field
from robot.api import ExecutionResult
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.automation_models import AutomationBinding, AutomationRun, AutomationSuite
from app.database import get_session
from app.generation import get_design
from app.projects import find_project
from app.requirements_models import Requirement
from app.robot_adapter import FLOWS, RobotFrameworkAdapter

router = APIRouter(tags=["automation"])
Flow = Literal["add_task", "complete_task", "filter_completed"]
DEMO_URL = "http://127.0.0.1:8000/api/demo"
RUN_TIMEOUT = 180


class BindingUpdate(BaseModel):
    flow: Flow | None


class SuiteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    case_ids: list[str] = Field(min_length=1, max_length=100)


class SuiteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    cases: list[dict]
    created_at: datetime
    stale: bool = False


class RunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    suite_id: str
    status: str
    results: list[dict]
    message: str
    created_at: datetime
    artifacts: list[str]


def run_read(run: AutomationRun) -> RunRead:
    return RunRead(id=run.id, suite_id=run.suite_id, status=run.status,
                   results=run.results, message=run.message, created_at=run.created_at,
                   artifacts=sorted(run.artifacts))


@router.get("/demo", response_class=HTMLResponse)
def demo():
    return Path(__file__).with_name("demo.html").read_text(encoding="utf-8")


def available_cases(project_id: str, session: Session) -> dict[str, dict]:
    bindings = {b.case_id: b.flow for b in session.scalars(select(AutomationBinding)).all()}
    cases = {}
    for analysis in get_design(project_id, session):
        if not analysis.current:
            continue
        requirement = session.get(Requirement, analysis.requirement_id)
        for case in analysis.cases:
            if case.status != "approved":
                continue
            data = {"case_id": case.id, "code": case.code, "title": case.title,
                    "requirement_code": analysis.requirement_code,
                    "criterion_codes": sorted(c.code for c in case.criteria),
                    "category": case.category, "priority": case.priority, "flow": bindings.get(case.id)}
            snapshot = {**data, "reason": case.reason, "steps": case.steps, "expected": case.expected,
                        "requirement_statement": analysis.statement_snapshot,
                        "source_text": requirement.source_text, "source_location": requirement.source_location,
                        "document_id": requirement.document_id,
                        "criteria": [{"code": c.code, "statement": c.statement, "status": c.status}
                                     for c in sorted(case.criteria, key=lambda c: c.code)]}
            data = snapshot
            data["fingerprint"] = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
            cases[case.id] = data
    return cases


def find_suite(project_id: str, suite_id: str, session: Session) -> AutomationSuite:
    suite = session.scalar(select(AutomationSuite).where(
        AutomationSuite.id == suite_id, AutomationSuite.project_id == project_id))
    if suite is None:
        raise HTTPException(status_code=404, detail="Suite not found")
    return suite


def suite_stale(suite: AutomationSuite, available: dict[str, dict]) -> bool:
    return any(item["case_id"] not in available or
               available[item["case_id"]]["fingerprint"] != item["fingerprint"] for item in suite.cases)


def suite_read(suite: AutomationSuite, available: dict[str, dict]) -> SuiteRead:
    return SuiteRead.model_validate(suite).model_copy(update={"stale": suite_stale(suite, available)})


@router.get("/projects/{project_id}/automation")
def automation_workspace(project_id: str, session: Session = Depends(get_session)):
    find_project(project_id, session)
    available = available_cases(project_id, session)
    suites = session.scalars(select(AutomationSuite).where(AutomationSuite.project_id == project_id)
                             .order_by(AutomationSuite.created_at.desc())).all()
    runs = session.scalars(select(AutomationRun).join(AutomationSuite)
                           .where(AutomationSuite.project_id == project_id)
                           .order_by(AutomationRun.created_at.desc())).all()
    return {"flows": FLOWS, "cases": list(available.values()),
            "suites": [suite_read(s, available) for s in suites],
            "runs": [run_read(r) for r in runs]}


@router.put("/projects/{project_id}/automation/cases/{case_id}")
def bind_case(project_id: str, case_id: str, data: BindingUpdate, session: Session = Depends(get_session)):
    if case_id not in available_cases(project_id, session):
        raise HTTPException(status_code=404, detail="Current approved case not found")
    binding = session.get(AutomationBinding, case_id)
    if data.flow is None:
        if binding:
            session.delete(binding)
    elif binding:
        binding.flow = data.flow
    else:
        session.add(AutomationBinding(case_id=case_id, flow=data.flow))
    session.commit()
    return {"flow": data.flow}


@router.post("/projects/{project_id}/automation/suites", response_model=SuiteRead, status_code=201)
def create_suite(project_id: str, data: SuiteCreate, session: Session = Depends(get_session)):
    name = data.name.strip()
    if not name:
        raise HTTPException(status_code=422, detail="Enter a suite name.")
    available = available_cases(project_id, session)
    if len(set(data.case_ids)) != len(data.case_ids):
        raise HTTPException(status_code=422, detail="Select each case only once.")
    if any(case_id not in available or not available[case_id]["flow"] for case_id in data.case_ids):
        raise HTTPException(status_code=422, detail="Select current approved cases with demo mappings.")
    cases = [available[case_id] for case_id in data.case_ids]
    suite = AutomationSuite(project_id=project_id, name=name, cases=cases, files=RobotFrameworkAdapter().render(cases))
    session.add(suite)
    session.commit()
    session.refresh(suite)
    return suite_read(suite, available)


@router.get("/projects/{project_id}/automation/suites/{suite_id}")
def get_suite(project_id: str, suite_id: str, session: Session = Depends(get_session)):
    suite = find_suite(project_id, suite_id, session)
    return {"suite": suite_read(suite, available_cases(project_id, session)), "files": suite.files}


@router.get("/projects/{project_id}/automation/suites/{suite_id}/download")
def download_suite(project_id: str, suite_id: str, session: Session = Depends(get_session)):
    suite = find_suite(project_id, suite_id, session)
    stream = BytesIO()
    with ZipFile(stream, "w", ZIP_DEFLATED) as archive:
        for filename, content in suite.files.items():
            archive.writestr(filename, content)
    return Response(stream.getvalue(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="testpilot-suite.zip"'})


def execute_suite(suite: AutomationSuite) -> tuple[str, list[dict], str, dict[str, str]]:
    with TemporaryDirectory(prefix="testpilot-robot-") as directory:
        root = Path(directory)
        for filename, content in suite.files.items():
            (root / filename).write_text(content, encoding="utf-8")
        command = [sys.executable, "-m", "robot", "--outputdir", str(root),
                   "--variable", f"BASE_URL:{DEMO_URL}", str(root / "suite.robot")]
        try:
            process = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=RUN_TIMEOUT)
        except subprocess.TimeoutExpired:
            return "error", [], f"Execution exceeded {RUN_TIMEOUT} seconds.", {}
        output = root / "output.xml"
        if not output.exists():
            return "error", [], "Robot did not produce results. Check the local browser and driver.", {}
        try:
            result = ExecutionResult(str(output))
            results = [{"case_id": case["case_id"], "code": test.name, "status": test.status,
                        "message": test.message, "elapsed_ms": round(test.elapsed_time.total_seconds() * 1000)}
                       for test in result.suite.tests
                       for case in suite.cases if case["code"] == test.name]
            artifacts = {}
            for path in root.iterdir():
                if path.name in {"output.xml", "log.html", "report.html"}:
                    artifacts[path.name] = path.read_text(encoding="utf-8")
                elif path.suffix.lower() == ".png":
                    artifacts[path.name] = base64.b64encode(path.read_bytes()).decode("ascii")
            if len(results) != len(suite.cases) or process.returncode >= 250:
                return "error", results, "Robot execution did not complete as expected.", artifacts
            return "completed", results, "", artifacts
        except (ValueError, OSError) as exc:
            return "error", [], f"Could not read Robot results: {type(exc).__name__}.", {}


@router.post("/projects/{project_id}/automation/suites/{suite_id}/run", response_model=RunRead)
def run_suite(project_id: str, suite_id: str, session: Session = Depends(get_session)):
    suite = find_suite(project_id, suite_id, session)
    if suite_stale(suite, available_cases(project_id, session)):
        raise HTTPException(status_code=409, detail="Suite is outdated. Generate a new suite from current approved cases.")
    run = AutomationRun(suite_id=suite.id, status="running")
    session.add(run)
    session.commit()
    status, results, message, artifacts = execute_suite(suite)
    run.status, run.results, run.message, run.artifacts = status, results, message, artifacts
    session.commit()
    session.refresh(run)
    return run_read(run)


@router.get("/projects/{project_id}/automation/runs/{run_id}/artifacts/{filename}")
def artifact(project_id: str, run_id: str, filename: str, session: Session = Depends(get_session)):
    run = session.scalar(select(AutomationRun).join(AutomationSuite).where(
        AutomationRun.id == run_id, AutomationSuite.project_id == project_id))
    if run is None or filename not in run.artifacts:
        raise HTTPException(status_code=404, detail="Artifact not found")
    content = run.artifacts[filename]
    if filename.endswith(".png"):
        return Response(base64.b64decode(content), media_type="image/png")
    media = "text/html" if filename.endswith(".html") else "application/xml"
    return Response(content, media_type=media)
