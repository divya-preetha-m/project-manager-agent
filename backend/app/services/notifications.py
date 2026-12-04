"""Notifications. Created only after a change has been approved and applied."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import Notification, User


def notify(
    db: Session,
    user_id: int | None,
    *,
    title: str,
    body: str | None = None,
    kind: str = "info",
    project_id: int | None = None,
    draft_id: int | None = None,
    dedupe_key: str | None = None,
) -> Notification | None:
    if user_id is None:
        return None
    if dedupe_key:
        existing = db.scalar(select(Notification).where(Notification.dedupe_key == dedupe_key))
        if existing:
            return existing
    notification = Notification(
        user_id=user_id,
        project_id=project_id,
        draft_id=draft_id,
        kind=kind,
        title=title,
        body=body,
        dedupe_key=dedupe_key,
    )
    db.add(notification)
    return notification


def managers_for_project(db: Session, project_id: int, organisation_id: int) -> list[User]:
    return list(
        db.scalars(
            select(User).where(
                User.organisation_id == organisation_id,
                User.role.in_(("admin", "project_manager")),
                User.is_active.is_(True),
            )
        ).all()
    )
