# TestPilot

TestPilot is a quality engineering workspace for turning requirements into traceable tests and automation. Phase 1 provides the project workspace and application foundation.

## What works locally

- Create, view, edit, archive and restore projects.
- Browse and search active and archived projects.
- View project counts and recent activity in the dashboard.
- Persist projects in SQLite locally.
- Run API tests and build the TypeScript frontend.
- Upload TXT, Markdown, text-based PDF and DOCX documents to a project.
- Review extracted requirement candidates, edit statements and approve or exclude them.
- View original source excerpts and locations, and download the original document.

AI generation, acceptance criteria, test cases, automation and reporting are planned for later phases. No sample execution results are displayed.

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

Run Alembic from `backend` so the default SQLite path is consistent with the server.

## Requirements workflow

If you already ran Phase 1, update dependencies with `..\.venv\Scripts\python.exe -m pip install -e '../backend[test]'` from `backend`, then run `..\.venv\Scripts\alembic.exe upgrade head` before restarting the API.

Open a project, select **Upload document**, and choose a TXT, Markdown, PDF or DOCX file up to 10 MB. The sample `examples/login-requirements.md` can be used for a first run.

The importer creates draft candidates from text lines or sentences. Review each candidate, edit its statement and approve or exclude it. IDs remain stable within the project. The review dialog retains the original excerpt, source location and a link to the original file. Headings may also become candidates and can be excluded. Scanned PDFs need OCR before upload.

## Verification

From `backend`, run `pytest` with the virtual environment activated, or use `..\.venv\Scripts\python.exe -m pytest`. Run `npm run build` from `frontend` for the frontend type check and production build. GitHub Actions runs both checks and applies the initial migration.

## Architecture

The FastAPI application exposes project routes under `/api/projects`. Pydantic validates request and response data. SQLAlchemy models persist projects and Alembic manages schema changes. The React application calls the API through the Vite development proxy. Project IDs are UUIDs and remain stable through edits and archival.

The next phase adds AI-assisted requirements analysis, acceptance criteria, scenarios and test cases.
