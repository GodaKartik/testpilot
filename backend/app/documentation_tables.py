import csv
from io import BytesIO, StringIO

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from app.documentation_schemas import DocumentRead

TRACE_HEADERS = [
    "Requirement ID", "Requirement", "Source document", "Source location", "Source text",
    "Criterion ID", "Criterion", "Criterion status", "Scenario ID", "Case ID", "Case title",
    "Reason", "Steps", "Expected behavior", "Category", "Priority", "Execution ID", "Suite",
    "Result", "Execution date", "Matches current case", "Failure suggestion",
]


def trace_rows(document: DocumentRead):
    for req in document.snapshot.requirements:
        for criterion in req.criteria or [None]:
            cases = [c for c in req.cases if criterion and criterion.code in c.criterion_codes]
            for case in cases or [None]:
                for run in (case.executions if case else []) or [None]:
                    yield [
                        req.code, req.statement, req.filename, req.source_location, req.source_text,
                        criterion.code if criterion else "", criterion.statement if criterion else "",
                        criterion.status if criterion else "", case.scenario_code if case else "",
                        case.code if case else "", case.title if case else "", case.reason if case else "",
                        "\n".join(case.steps) if case else "", case.expected if case else "",
                        case.category if case else "", case.priority if case else "",
                        run.run_id if run else "", run.suite_name if run else "", run.status if run else "",
                        run.created_at.isoformat() if run else "", run.matches_current if run else "",
                        run.analysis.summary if run and run.analysis else "",
                    ]


def render_csv(document: DocumentRead) -> bytes:
    output = StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(TRACE_HEADERS)
    writer.writerows(trace_rows(document))
    return output.getvalue().encode("utf-8-sig")


def workbook_tables(document: DocumentRead):
    snap = document.snapshot
    yield "Overview", ["Field", "Value"], [
        ["Document", document.title], ["Document ID", document.id], ["Created", document.created_at.isoformat()],
        ["Project", snap.project_name], ["Description", snap.project_description],
        *[[f"{name} coverage", f"{count.executed} exercised / {count.total} total; "
           f"{count.designed} designed; {count.passed} pass; {count.failed} fail"]
          for name, count in (("Requirements", snap.requirement_counts), ("Criteria", snap.criterion_counts),
                              ("Cases", snap.case_counts))],
    ]
    yield "Requirements", ["ID", "Statement", "Source document", "Document ID", "Location", "Original source"], (
        [r.code, r.statement, r.filename, r.document_id, r.source_location, r.source_text] for r in snap.requirements)
    yield "Criteria", ["Requirement ID", "Criterion ID", "Statement", "Status"], (
        [r.code, c.code, c.statement, c.status] for r in snap.requirements for c in r.criteria)
    yield "Scenarios", ["Requirement ID", "Scenario ID", "Title", "Category", "Criterion IDs"], (
        [r.code, s.code, s.title, s.category, ", ".join(s.criterion_codes)]
        for r in snap.requirements for s in r.scenarios)
    yield "Test cases", ["Requirement ID", "Case ID", "Title", "Scenario ID", "Criterion IDs", "Reason",
                         "Expected behavior", "Category", "Priority"], (
        [r.code, c.code, c.title, c.scenario_code, ", ".join(c.criterion_codes), c.reason, c.expected, c.category, c.priority]
        for r in snap.requirements for c in r.cases)
    yield "Test steps", ["Case ID", "Step", "Instruction"], (
        [c.code, index, step] for r in snap.requirements for c in r.cases for index, step in enumerate(c.steps, 1))
    yield "Executions", ["Case ID", "Execution ID", "Suite", "Result", "Date", "Elapsed ms", "Matches current",
                         "Analysis provider", "Cause", "Suggestion", "Suggested checks"], (
        [c.code, e.run_id, e.suite_name, e.status, e.created_at.isoformat(), e.elapsed_ms, e.matches_current,
         f"{e.analysis.provider} v{e.analysis.version}" if e.analysis else "",
         e.analysis.cause if e.analysis else "", e.analysis.summary if e.analysis else "",
         "\n".join(e.analysis.suggested_checks) if e.analysis else ""]
        for r in snap.requirements for c in r.cases for e in c.executions)
    yield "Traceability", TRACE_HEADERS, trace_rows(document)


def render_xlsx(document: DocumentRead) -> bytes:
    book = Workbook()
    book.remove(book.active)
    book.properties.title = document.title
    book.properties.creator = "TestPilot"
    for name, headers, rows in workbook_tables(document):
        sheet = book.create_sheet(name)
        sheet.freeze_panes = "A2"
        sheet.append(headers)
        for cell in sheet[1]:
            cell.font = Font(name="Calibri", bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="5847BD")
            cell.alignment = Alignment(vertical="center", wrap_text=True)
        sheet.row_dimensions[1].height = 28
        widths = [len(header) for header in headers]
        for row_index, values in enumerate(rows, 2):
            line_count = 1
            for column, value in enumerate(values, 1):
                if isinstance(value, str):
                    value = ILLEGAL_CHARACTERS_RE.sub(" ", value)
                cell = sheet.cell(row_index, column, value)
                if isinstance(value, str):
                    cell.data_type = "s"
                    line_count = max(line_count, sum(max(1, (len(line) + 49) // 50) for line in value.splitlines()))
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                if row_index % 2 == 0:
                    cell.fill = PatternFill("solid", fgColor="F4F3FA")
                widths[column - 1] = max(widths[column - 1], max((len(s) for s in str(value).splitlines()), default=0))
            sheet.row_dimensions[row_index].height = min(110, max(26, line_count * 15))
        for column, width in enumerate(widths, 1):
            sheet.column_dimensions[get_column_letter(column)].width = min(55, max(14, width + 2))
        sheet.auto_filter.ref = sheet.dimensions
    output = BytesIO()
    book.save(output)
    return output.getvalue()
