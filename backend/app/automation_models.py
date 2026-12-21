from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.generation_models import new_id
from app.models import utc_now


class AutomationBinding(Base):
    __tablename__ = "automation_bindings"
    case_id: Mapped[str] = mapped_column(ForeignKey("test_cases.id"), primary_key=True)
    flow: Mapped[str] = mapped_column(String(40))


class AutomationSuite(Base):
    __tablename__ = "automation_suites"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(ForeignKey("projects.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    cases: Mapped[list[dict]] = mapped_column(JSON)
    files: Mapped[dict[str, str]] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)


class AutomationRun(Base):
    __tablename__ = "automation_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    suite_id: Mapped[str] = mapped_column(ForeignKey("automation_suites.id"), index=True)
    status: Mapped[str] = mapped_column(String(20))
    results: Mapped[list[dict]] = mapped_column(JSON, default=list)
    message: Mapped[str] = mapped_column(Text, default="")
    artifacts: Mapped[dict[str, str]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now)
