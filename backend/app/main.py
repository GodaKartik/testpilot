from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import Settings
from app.projects import router
from app.requirements import router as requirements_router
from app.generation import router as generation_router
from app.traceability import router as traceability_router
from app.automation import router as automation_router
from app.failure_analysis import router as failure_analysis_router
from app.coverage import router as coverage_router
from app.documentation import router as documentation_router
from app.llm_routes import router as llm_router

app = FastAPI(title="TestPilot API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[Settings().frontend_origin],
    allow_methods=["GET", "POST", "PUT"],
    allow_headers=["Content-Type"],
)
app.include_router(router, prefix="/api")
app.include_router(requirements_router, prefix="/api")
app.include_router(generation_router, prefix="/api")
app.include_router(traceability_router, prefix="/api")
app.include_router(automation_router, prefix="/api")
app.include_router(failure_analysis_router, prefix="/api")
app.include_router(coverage_router, prefix="/api")
app.include_router(documentation_router, prefix="/api")
app.include_router(llm_router, prefix="/api")


@app.get("/api/health", tags=["health"])
def health():
    return {"status": "ok"}
