"""Dashboard, alerts, history, notifications and settings."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user, require_admin
from ..models import ChangeHistory, Notification, Project, User
from ..permissions import is_manager
from ..schemas import (
    AlertOut,
    DashboardOut,
    HistoryOut,
    NotificationOut,
)
from ..services import dashboard, history

router = APIRouter(prefix="/api", tags=["dashboard"])


@router.get("/dashboard", response_model=DashboardOut, response_model_exclude_none=True)
def get_dashboard(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> dict:
    return dashboard.build_dashboard(db, user)


@router.get("/alerts", response_model=list[AlertOut])
def get_alerts(db: Session = Depends(get_db), user: User = Depends(get_current_user)) -> list[AlertOut]:
    return dashboard.compute_alerts(db, user)


@router.get("/history", response_model=list[HistoryOut])
def get_history(
    project_id: int | None = None,
    entity_type: str | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ChangeHistory]:
    allowed = dashboard.project_ids(db, user)
    stmt = (
        select(ChangeHistory)
        .where(ChangeHistory.organisation_id == user.organisation_id)
        .order_by(ChangeHistory.created_at.desc())
        .limit(min(limit, 300))
    )
    if project_id:
        if project_id not in allowed:
            raise HTTPException(status_code=403, detail="You are not a member of this project")
        stmt = stmt.where(ChangeHistory.project_id == project_id)
    elif not is_manager(user):
        stmt = stmt.where(
            (ChangeHistory.project_id.in_(allowed)) | (ChangeHistory.project_id.is_(None))
        )
    if entity_type:
        stmt = stmt.where(ChangeHistory.entity_type == entity_type)
    return list(db.scalars(stmt).all())


@router.get("/notifications", response_model=list[NotificationOut])
def list_notifications(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[Notification]:
    return list(
        db.scalars(
            select(Notification)
            .where(Notification.user_id == user.id)
            .order_by(Notification.created_at.desc())
            .limit(100)
        ).all()
    )


@router.post("/notifications/{notification_id}/read", response_model=NotificationOut)
def mark_read(
    notification_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> Notification:
    notification = db.get(Notification, notification_id)
    if notification is None or notification.user_id != user.id:
        raise HTTPException(status_code=404, detail="Notification not found")
    notification.read_at = datetime.utcnow()
    db.commit()
    db.refresh(notification)
    return notification


@router.post("/notifications/read-all", response_model=dict)
def mark_all_read(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    rows = db.scalars(
        select(Notification).where(Notification.user_id == user.id, Notification.read_at.is_(None))
    ).all()
    for row in rows:
        row.read_at = datetime.utcnow()
    db.commit()
    return {"marked": len(rows)}


@router.get("/settings")
def get_settings(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    from ..services.integrations import MCPRegistry
    from ..services.integrations.base import get_integration

    integrations = []
    for provider in ("jira", "github", "teams"):
        row = get_integration(db, user.organisation_id, provider)
        integrations.append(
            {
                "provider": provider,
                "mode": row.mode if row else "mock",
                "status": row.status if row else "not_configured",
            }
        )
    mcp = []
    if user.role == "admin":
        registry = MCPRegistry()
        if registry.configured:
            mcp = registry.health()
    return {
        "organisation": {"id": user.organisation_id},
        "ai": {
            "provider": settings.ai_provider,
            "model": settings.openai_model if settings.ai_provider == "openai" else settings.bedrock_model_id,
            "configured": settings.llm_configured,
            "mode": (
                "generative + deterministic validation"
                if settings.llm_configured
                else "deterministic extraction engine (no external LLM calls)"
            ),
        },
        "environment": settings.environment,
        "integrations": integrations,
        "mcp_servers": mcp,
        "privacy": {
            "private_meetings_processed": False,
            "training_on_customer_data": False,
            "transcripts_sent_to_llm": "only when AI_PROVIDER is openai/bedrock and the meeting is not private",
            "evidence_required": True,
        },
        "roles": {
            "project_manager": "review/approve AI drafts, manage risks and scope, mark meetings private",
            "team_member": "view assigned action items and update their status",
            "sponsor": "read-only project progress and forecasts",
            "admin": "manage integrations, users, projects and private meeting settings",
        },
    }
