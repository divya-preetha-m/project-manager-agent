"""Append-only change history (audit trail)."""

from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from ..models import ChangeHistory, User


def record(
    db: Session,
    *,
    entity_type: str,
    action: str,
    summary: str,
    project_id: int | None = None,
    organisation_id: int | None = None,
    entity_id: int | None = None,
    actor: User | None = None,
    actor_label: str | None = None,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    source: str = "human",
) -> ChangeHistory:
    entry = ChangeHistory(
        organisation_id=organisation_id,
        project_id=project_id,
        entity_type=entity_type,
        entity_id=entity_id,
        action=action,
        actor_id=actor.id if actor else None,
        actor_label=actor_label or (actor.full_name if actor else "system"),
        summary=summary,
        before=before,
        after=after,
        source=source,
    )
    db.add(entry)
    return entry
