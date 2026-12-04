"""Shared integration errors and helpers."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...config import settings
from ...models import Integration, Project


class IntegrationNotConfigured(RuntimeError):
    """Raised when live credentials are missing and mock mode is not allowed."""


class IntegrationError(RuntimeError):
    """Raised when the remote provider returns an error."""


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def get_integration(db: Session, organisation_id: int, provider: str) -> Integration | None:
    return db.scalar(
        select(Integration).where(
            Integration.organisation_id == organisation_id, Integration.provider == provider
        )
    )


def mode_for(db: Session, organisation_id: int, provider: str, configured: bool) -> str:
    """Live when credentials exist and the admin has not forced mock mode."""
    record = get_integration(db, organisation_id, provider)
    if record is not None and record.mode == "mock":
        return "mock"
    return "live" if configured else "mock"


def project_jira_key(project: Project) -> str | None:
    return project.jira_project_key or settings.jira_default_project_key or None
