# TestPilot

TestPilot is a local quality engineering workspace for turning requirements into traceable tests and automation.

## What works locally

- Create, view, edit, archive and restore projects.
- Browse and search active and archived projects.
- View project counts and recent activity in the dashboard.
- Persist projects in SQLite locally.
- Run API tests and build the TypeScript frontend.
- Upload TXT, Markdown, text-based PDF and DOCX documents to a project.
- Review extracted requirement candidates, edit statements and approve or exclude them.
- View original source excerpts and locations, and download the original document.
- Generate acceptance criteria, scenarios and draft test cases using the free local mock provider.
- Edit, approve or exclude generated cases and inspect their requirement and criterion links.
- Preserve earlier design revisions when an approved requirement changes.
- Review acceptance criteria and link a case to multiple criteria in its requirement.
- View and export a requirement traceability matrix with coverage counts.
- Map approved cases to local demo behaviors and generate executable Robot Framework suites.
- Run suites in headless Chrome and inspect actual results, screenshots and Robot reports.
- Download suites with a traceability manifest and navigate between cases and executions.
- Review requirement, criterion and case execution coverage, with CSV export.
- Analyze failed runs using the free local mock provider and retain analysis history.
- Generate immutable test documentation snapshots and export PDF, Excel, CSV and Markdown.
- Configure an optional OpenAI provider for test design and failure analysis, with validated structured outputs and project usage history.

The local mock provider is the default. No OpenAI account or paid API calls are required.

## Local setup

Requirements are Python 3.11 or newer and Node.js 22 or newer with npm or pnpm.

From the repository root, in PowerShell

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e './backend[test]'
Set-Location backend
..\.venv\Scripts\alembic.exe upgrade head
..\.venv\Scripts\uvicorn.exe app.main:app --reload --port 8000
```

In another terminal, from the repository root

```powershell
Set-Location frontend
npm install
npm run dev
```

Use `pnpm install` and `pnpm dev` if you prefer pnpm. Open [the workspace](http://localhost:5173). The [API reference](http://localhost:8000/docs) is available while the backend is running.

## Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `TESTPILOT_DATABASE_URL` | `sqlite:///./testpilot.db` | SQLAlchemy connection URL |
| `TESTPILOT_FRONTEND_ORIGIN` | `http://localhost:5173` | Browser origin for the API |
| `TESTPILOT_PDF_FONT` | Bundled Vera | Optional path to a TrueType font for PDF text |
| `TESTPILOT_PDF_BOLD_FONT` | Regular PDF font | Optional path to a bold TrueType font |

Run Alembic from `backend` so the default SQLite path is consistent with the server. Chrome is required for browser execution. Selenium Manager can download a matching driver on first use. Set `TESTPILOT_CHROME_DRIVER` to the full path of an existing ChromeDriver executable to use it instead.

## Requirements workflow

If you already ran an earlier phase, update dependencies with `..\.venv\Scripts\python.exe -m pip install -e '../backend[test]'` from `backend`, then run `..\.venv\Scripts\alembic.exe upgrade head` before restarting the API.

Open a project, select **Upload document**, and choose a TXT, Markdown, PDF or DOCX file up to 10 MB. The sample `examples/login-requirements.md` can be used for a first run.

The importer creates draft candidates from text lines or sentences. Review each candidate, edit its statement and approve or exclude it. IDs remain stable within the project. The review dialog retains the original excerpt, source location and a link to the original file. Headings may also become candidates and can be excluded. Scanned PDFs need OCR before upload.

## Mock test design

After approving requirements, select **Generate with mock** in the project’s test design section. The local provider creates a criterion, scenario and draft case for each approved requirement. Review the case steps and expected behavior before approving it.

Generation is deterministic and uses no API key or paid service. The templates are intentionally basic. Changing an approved requirement allows generation of a new revision while retaining earlier cases. Use **Show previous revisions** to inspect history.

Use **Regenerate all** to create fresh revisions for approved requirements, including when changing providers. Previous revisions remain available, and new cases require review and approval.

## Optional OpenAI provider

Keep the default mock provider while developing the prototype. OpenAI is available only after explicitly enabling it in the backend environment. Requests may incur charges and send the selected requirement or failure details to OpenAI.

To enable it for a backend session, set these variables before starting the API. Supply the API key through your environment or secret manager and keep it out of source files.

~~~powershell
$env:TESTPILOT_LLM_PROVIDER = 'openai'
$env:TESTPILOT_ALLOW_PAID_LLM = 'true'
$env:TESTPILOT_OPENAI_MODEL = '<structured-output-compatible-model>'
# Set OPENAI_API_KEY securely in the backend environment.
~~~

Restart the backend after changing environment variables. Set `TESTPILOT_LLM_PROVIDER` to `mock` to return to free local generation. The optional limits `TESTPILOT_OPENAI_TIMEOUT_SECONDS`, `TESTPILOT_OPENAI_MAX_RETRIES` and `TESTPILOT_OPENAI_MAX_OUTPUT_TOKENS` default to 60, 2 and 4000 respectively.

The project’s **LLM provider and usage** panel shows the active provider, prompt versions and recorded requests. Token counts appear when returned by the provider. Requests without reported usage remain marked as unknown. The panel does not estimate charges. The backend validates generated outputs and retains execution results independently of AI suggestions.

## Traceability and review

The project’s **Requirement traceability matrix** links requirements, source documents, criteria, scenarios and cases. Select an ID to open its review dialog. Use **Export CSV** to download the matrix.

Coverage counts approved requirements and non-excluded criteria linked to approved cases. Editing or excluding a criterion returns its linked approved cases to draft. Previous requirement revisions remain available in the test design history.

## Robot Framework automation

Start the API on port 8000 and open a project. In **Robot Framework execution**, map each approved case to the matching demo behavior, select mapped cases and generate a suite. The demo task board supports adding tasks, completing tasks and filtering completed tasks. The mapping is a manual review step and only these three behaviors are available.

Use **Preview** to inspect generated files or **ZIP** to download the suite, shared keywords and `manifest.json`. The manifest records the reviewed requirement, source excerpt, criteria, case reason, steps and expected behavior. A suite becomes outdated when a mapped case or its traceability changes. Generate a new suite before running it again.

Select **Run** to execute the suite against the local demo at `http://127.0.0.1:8000/api/demo`. Execution uses Robot Framework and SeleniumLibrary with headless Chrome. A run can take up to three minutes. Execution history links to the real Robot log, report, output XML and captured screenshots when available. Select a result in the traceability matrix to jump to its execution.

The downloaded suite requires this repository's Python environment and the running demo API. From `backend`, extract the ZIP and run `..\.venv\Scripts\python.exe -m robot --variable BASE_URL:http://127.0.0.1:8000/api/demo PATH_TO_SUITE\suite.robot`.

## Quality coverage and failure investigation

**Quality coverage** counts approved requirements, non-excluded criteria and approved linked cases. A group is exercised when at least one linked case has a PASS or FAIL result. A group passes only when all its linked cases pass. SKIP results remain visible and do not count as exercised. The latest result is used only when the case and its mapping still match the suite snapshot. Editing a case or mapping requires a new run for current coverage.

**Failure investigation** accepts completed runs containing failed cases. The local mock provider classifies Robot messages and suggests checks. These suggestions are hypotheses for review. Analyses are saved with their provider version and link back to the execution. Robot results remain authoritative.

## Test documentation

In **Test documentation**, enter a title and select **Generate document**. At least one approved requirement is needed. The saved snapshot includes approved requirements and cases, non-excluded criteria, scenarios, source excerpts, coverage, recorded executions and any saved failure suggestions. Historical executions are marked when they no longer match the current case.

Select a saved document to preview it or download PDF, Excel, CSV or Markdown. PDF and Markdown provide a readable report. Excel contains separate worksheets for requirements, criteria, scenarios, cases, steps, executions and traceability. CSV contains traceability rows. Exports use the saved snapshot, so later edits appear only in a newly generated document.

PDF export checks font coverage. If a character is unavailable, configure a TrueType font that includes it and restart the API. The other export formats remain available.

## Verification

From `backend`, run `pytest` with the virtual environment activated, or use `..\.venv\Scripts\python.exe -m pytest`. Run `npm run build` from `frontend` for the frontend type check and production build. Browser execution additionally requires Chrome and a matching driver.

With the API running on port 8000 and the mock provider enabled, run `..\.venv\Scripts\python.exe ..\scripts\local_smoke.py` from `backend` to verify generation, real browser execution, coverage and exports. The script archives its verification project afterward.

## Architecture

The FastAPI application exposes project routes under `/api/projects`. Pydantic validates request and response data. SQLAlchemy models persist projects and Alembic manages schema changes. The React application calls the API through the Vite development proxy. Project IDs are UUIDs and remain stable through edits and archival.

The local mock remains the default. The optional OpenAI integration is covered by offline SDK and API tests. A live OpenAI request requires an explicitly configured account and is not part of local verification.
