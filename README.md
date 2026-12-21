# TestPilot

TestPilot is a quality engineering workspace for turning requirements into traceable tests and automation. Phase 1 provides the project workspace and application foundation.

## What works in Phase 1

- Create, view, edit, archive and restore projects.
- Browse and search active and archived projects.
- View project counts and recent activity in the dashboard.
- Persist projects in SQLite locally.
- Run API tests and build the TypeScript frontend.

Requirements ingestion, AI generation, traceability, automation and reporting are planned for later phases. No sample execution results are displayed.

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

## Verification

From `backend`, run `pytest` with the virtual environment activated, or use `..\.venv\Scripts\python.exe -m pytest`. Run `npm run build` from `frontend` for the frontend type check and production build. GitHub Actions runs both checks and applies the initial migration.

## Architecture

The FastAPI application exposes project routes under `/api/projects`. Pydantic validates request and response data. SQLAlchemy models persist projects and Alembic manages schema changes. The React application calls the API through the Vite development proxy. Project IDs are UUIDs and remain stable through edits and archival.

The next phase adds requirements document ingestion, parsing and review.
