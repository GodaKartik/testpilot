import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str = os.getenv("TESTPILOT_DATABASE_URL", "sqlite:///./testpilot.db")
    frontend_origin: str = os.getenv("TESTPILOT_FRONTEND_ORIGIN", "http://localhost:5173")
