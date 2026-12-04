"""Integration status, setup, connectivity tests and Jira/GitHub sync."""

from __future__ import annotations

import logging

import httpx
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import settings
from ..database import get_db
from ..deps import get_current_user, require_admin
from ..models import ActionItem, GitHubActivity, Integration, JiraIssue, Project, User
from ..permissions import can_view_project
from ..schemas import (
    GitHubActivityOut,
    IntegrationOut,
    IntegrationUpdate,
    JiraIssueOut,
    SyncResult,
)
from ..services.integrations import GitHubAdapter, IntegrationError, JiraAdapter, TeamsAdapter
from ..services.integrations.base import get_integration, mode_for, utcnow
from ..services.sync import sync_github, sync_jira

logger = logging.getLogger("pm_agent.integrations")
router = APIRouter(prefix="/api/integrations", tags=["integrations"])

PROVIDERS = ("jira", "github", "teams")
REQUIRED_ENV = {
    "jira": ["JIRA_BASE_URL", "JIRA_EMAIL", "JIRA_API_TOKEN"],
    "github": ["GITHUB_TOKEN", "GITHUB_OWNER", "GITHUB_REPO"],
    "teams": ["TEAMS_TENANT_ID", "TEAMS_CLIENT_ID", "TEAMS_CLIENT_SECRET"],
}


def _configured(provider: str) -> bool:
    if provider == "jira":
        return settings.jira_configured()
    if provider == "github":
        return settings.github_configured()
    if provider == "teams":
        return settings.teams_configured()
    return False


def _ensure_row(db: Session, organisation_id: int, provider: str) -> Integration:
    row = get_integration(db, organisation_id, provider)
    if row is None:
        row = Integration(
            organisation_id=organisation_id,
            provider=provider,
            mode="live" if _configured(provider) else "mock",
            status="connected" if _configured(provider) else "not_configured",
            config={},
        )
        db.add(row)
        db.flush()
    return row


def _serialize(provider: str, row: Integration) -> dict:
    configured = _configured(provider)
    mode = row.mode if configured else "mock"
    if provider == "teams" and not configured:
        mode = "disabled"
    status = row.status
    if configured and row.mode != "mock" and status == "not_configured":
        status = "connected"
    if not configured and status == "connected":
        status = "not_configured"
    return {
        "id": row.id,
        "provider": provider,
        "mode": mode,
        "status": status,
        "config": row.config or {},
        "last_error": row.last_error,
        "last_checked_at": row.last_checked_at,
        "updated_at": row.updated_at,
        "configured": configured,
        "required_env": REQUIRED_ENV[provider],
    }


def _project_for(db: Session, user: User, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None or project.organisation_id != user.organisation_id:
        raise HTTPException(status_code=404, detail="Project not found")
    if not can_view_project(db, user, project):
        raise HTTPException(status_code=403, detail="You are not a member of this project")
    return project


@router.get("", response_model=list[IntegrationOut])
def list_integrations(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[dict]:
    rows = [_ensure_row(db, user.organisation_id, provider) for provider in PROVIDERS]
    db.commit()
    return [_serialize(provider, row) for provider, row in zip(PROVIDERS, rows)]


@router.patch("/{provider}", response_model=IntegrationOut)
def update_integration(
    provider: str,
    payload: IntegrationUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> dict:
    if provider not in PROVIDERS:
        raise HTTPException(status_code=404, detail="Unknown integration")
    row = _ensure_row(db, admin.organisation_id, provider)
    if payload.mode == "live":
        if not _configured(provider):
            missing = "\n".join(f"- {name}" for name in REQUIRED_ENV[provider])
            raise HTTPException(
                status_code=400,
                detail=(
                    f"Cannot switch {provider} to live mode: credentials are missing.\n{missing}\n"
                    "Add them to backend/.env and restart the API."
                ),
            )
        row.mode = "live"
        row.status = "connected"
    elif payload.mode == "mock":
        row.mode = "mock"
        row.status = "mock"
    db.commit()
    db.refresh(row)
    return _serialize(provider, row)


@router.post("/{provider}/test", response_model=dict)
def test_integration(
    provider: str, db: Session = Depends(get_db), admin: User = Depends(require_admin)
) -> dict:
    if provider not in PROVIDERS:
        raise HTTPException(status_code=404, detail="Unknown integration")
    row = _ensure_row(db, admin.organisation_id, provider)
    row.last_checked_at = utcnow()
    try:
        if provider == "jira":
            if settings.jira_configured():
                response = httpx.get(
                    f"{settings.jira_base_url.rstrip('/')}/rest/api/3/myself",
                    auth=(settings.jira_email, settings.jira_api_token),
                    headers={"Accept": "application/json"},
                    timeout=20,
                )
                if response.status_code >= 400:
                    raise IntegrationError(f"Jira returned {response.status_code}")
                message = f"Connected as {response.json().get('displayName', 'unknown user')}."
                row.status = "connected"
            else:
                count = len(
                    db.scalars(
                        select(JiraIssue.id).where(JiraIssue.project_id.in_(
                            select(Project.id).where(Project.organisation_id == admin.organisation_id)
                        ))
                    ).all()
                )
                message = f"Mock mode. {count} issue(s) in the local dataset; no Jira call was made."
                row.status = "mock"
        elif provider == "github":
            if settings.github_configured():
                response = httpx.get(
                    f"https://api.github.com/repos/{settings.github_owner}/{settings.github_repo}",
                    headers={
                        "Authorization": f"Bearer {settings.github_token}",
                        "Accept": "application/vnd.github+json",
                    },
                    timeout=20,
                )
                if response.status_code >= 400:
                    raise IntegrationError(f"GitHub returned {response.status_code}")
                message = f"Connected to {response.json().get('full_name')}."
                row.status = "connected"
            else:
                message = "Mock mode. No GitHub API call was made; activity is local development data."
                row.status = "mock"
        else:
            result = TeamsAdapter().check()
            message = result["message"]
            row.status = "connected" if result["status"] == "connected" else result["status"]
        row.last_error = None
        db.commit()
        return {
            "provider": provider,
            "status": row.status,
            "mode": row.mode,
            "message": message,
            "checked_at": row.last_checked_at.isoformat() if row.last_checked_at else None,
        }
    except (IntegrationError, httpx.HTTPError) as exc:
        row.status = "error"
        row.last_error = str(exc)
        db.commit()
        return {
            "provider": provider,
            "status": "error",
            "mode": row.mode,
            "message": str(exc),
            "checked_at": row.last_checked_at.isoformat() if row.last_checked_at else None,
        }


@router.post("/jira/sync", response_model=SyncResult)
def jira_sync(
    project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    project = _project_for(db, user, project_id)
    if user.role == "sponsor":
        raise HTTPException(status_code=403, detail="Sponsors have read-only access")
    try:
        result = sync_jira(db, project, user)
    except IntegrationError as exc:
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc))
    db.commit()
    return result


@router.get("/jira/issues", response_model=list[JiraIssueOut])
def jira_issues(
    project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[dict]:
    _project_for(db, user, project_id)
    issues = db.scalars(
        select(JiraIssue).where(JiraIssue.project_id == project_id).order_by(JiraIssue.issue_key)
    ).all()
    activity = db.scalars(
        select(GitHubActivity).where(GitHubActivity.project_id == project_id)
    ).all()
    counts: dict[str, int] = {}
    for item in activity:
        if item.matched_jira_key:
            counts[item.matched_jira_key] = counts.get(item.matched_jira_key, 0) + 1
    linked = {
        item.jira_issue_key
        for item in db.scalars(
            select(ActionItem).where(ActionItem.project_id == project_id)
        ).all()
        if item.jira_issue_key
    }
    result = []
    for issue in issues:
        data = JiraIssueOut.model_validate(issue).model_dump()
        data["activity_count"] = counts.get(issue.issue_key, 0)
        data["linked_action_items"] = 1 if issue.issue_key in linked else 0
        result.append(data)
    return result


@router.post("/github/sync", response_model=SyncResult)
def github_sync(
    project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    project = _project_for(db, user, project_id)
    if user.role == "sponsor":
        raise HTTPException(status_code=403, detail="Sponsors have read-only access")
    try:
        result = sync_github(db, project, user)
    except IntegrationError as exc:
        db.commit()
        raise HTTPException(status_code=502, detail=str(exc))
    db.commit()
    return result


@router.get("/github/activity", response_model=list[GitHubActivityOut])
def github_activity(
    project_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[GitHubActivity]:
    _project_for(db, user, project_id)
    return list(
        db.scalars(
            select(GitHubActivity)
            .where(GitHubActivity.project_id == project_id)
            .order_by(GitHubActivity.occurred_at.desc())
            .limit(100)
        ).all()
    )


@router.get("/mcp/servers", response_model=list[dict])
def mcp_servers(admin: User = Depends(require_admin)) -> list[dict]:
    from ..services.integrations import MCPRegistry

    registry = MCPRegistry()
    if not registry.configured:
        return []
    return registry.health()
