from collections.abc import Iterator

from app.documentation_schemas import DocumentRead


def document_blocks(document: DocumentRead) -> Iterator[tuple[str, str]]:
    snapshot = document.snapshot
    yield "title", document.title
    yield "meta", f"TestPilot | {snapshot.project_name} | {document.created_at.isoformat()}"
    yield "meta", f"Document ID: {document.id}"
    if snapshot.project_description:
        yield "body", snapshot.project_description
    yield "h1", "Coverage summary"
    for label, counts in (("Requirements", snapshot.requirement_counts), ("Criteria", snapshot.criterion_counts),
                          ("Cases", snapshot.case_counts)):
        yield "body", (f"{label}: {counts.total} total, {counts.designed} designed, {counts.executed} exercised, "
                       f"{counts.passed} pass, {counts.failed} fail, {counts.skipped} skipped, "
                       f"{counts.partial} partial, {counts.not_run} not run, {counts.uncovered} uncovered.")
    yield "meta", "Includes approved requirements and cases, and non-excluded criteria. Coverage uses current matching results."
    yield "h1", "Requirements and test design"
    for req in snapshot.requirements:
        yield "h2", req.code
        yield "body", req.statement
        yield "meta", f"Source: {req.filename} | {req.source_location} | Document {req.document_id}"
        yield "body", f"Original source: {req.source_text}"
        if not req.criteria:
            yield "meta", "No active acceptance criteria."
        for criterion in req.criteria:
            yield "body", f"{criterion.code} ({criterion.status}) - {criterion.statement}"
        for scenario in req.scenarios:
            yield "body", f"{scenario.code} ({scenario.category}) - {scenario.title}"
            yield "meta", f"Criteria: {', '.join(scenario.criterion_codes)}"
        if not req.cases:
            yield "meta", "No approved test cases."
        for case in req.cases:
            yield "h3", f"{case.code} - {case.title}"
            yield "meta", (f"Scenario: {case.scenario_code} | Criteria: {', '.join(case.criterion_codes)} | "
                           f"Category: {case.category} | Priority: {case.priority}")
            yield "body", f"Reason: {case.reason}"
            for index, step in enumerate(case.steps, 1):
                yield "step", f"{index}. {step}"
            yield "body", f"Expected behavior: {case.expected}"
            if not case.executions:
                yield "meta", "No recorded executions."
            for run in case.executions:
                match = "matches current case" if run.matches_current else "historical case version"
                yield "body", (f"Execution {run.run_id} | {run.suite_name} | {run.status} | "
                               f"{run.created_at.isoformat()} | {run.elapsed_ms} ms | {match}")
                if run.analysis:
                    advice = run.analysis
                    yield "meta", f"Failure suggestion ({advice.provider} v{advice.version}, {advice.cause}): {advice.summary}"
                    for check in advice.suggested_checks:
                        yield "bullet", check


def markdown_text(value: str) -> str:
    for char in ("\\", "`", "*", "_", "[", "]", "<", ">", "#", "|"):
        value = value.replace(char, "\\" + char)
    return value


def render_markdown(document: DocumentRead) -> bytes:
    lines = []
    prefixes = {"title": "# ", "h1": "## ", "h2": "### ", "h3": "#### ", "bullet": "- "}
    for kind, value in document_blocks(document):
        text = markdown_text(value)
        if kind in {"title", "h1", "h2", "h3"}:
            text = " ".join(text.splitlines())
        lines.append(prefixes.get(kind, "") + text)
    return ("\n\n".join(lines) + "\n").encode("utf-8")
