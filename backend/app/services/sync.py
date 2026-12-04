"""Jira / GitHub synchronisation into the local cache."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import GitHubActivity, Integration, JiraIssue, Project
from . import history
from .integrations import GitHubAdapter, IntegrationError, JiraAdapter
from .integrations.base import utcnow


def _integration_row(db: Session, project: Project, provider: str) -> Integration:
    row = db.scalar(
        select(Integration).where(
            Integration.organisation_id == project.organisation_id, Integration.provider == provider
        )
    )
    if row is None:
        row = Integration(organisation_id=project.organisation_id, provider=provider)
        db.add(row)
        db.flush()
    return row


def _mark(
    db: Session,
    project: Project,
    provider: str,
    mode: str,
    status: str,
    *,
    error: str | None = None,
    config: dict | None = None,
) -> None:
    row = _integration_row(db, project, provider)
    row.mode = mode
    row.status = status
    row.last_error = error
    row.last_checked_at = utcnow()
    if config is not None:
        row.config = config
    db.flush()


def sync_jira(db: Session, project: Project, actor=None) -> dict:
    adapter = JiraAdapter(db, project)
    try:
        issues = adapter.fetch_issues()
    except IntegrationError as exc:
        _mark(db, project, "jira", adapter.mode, "error", error=str(exc))
        raise
    created = updated = 0
    for payload in issues:
        existing = db.scalar(
            select(JiraIssue).where(
                JiraIssue.project_id == project.id, JiraIssue.issue_key == payload["issue_key"]
            )
        )
        if existing:
            existing.summary = payload["summary"]
            existing.description = payload.get("description")
            existing.status = payload["status"]
            existing.assignee = payload.get("assignee")
            existing.issue_type = payload.get("issue_type") or existing.issue_type
            existing.priority = payload.get("priority")
            existing.url = payload.get("url")
            existing.source = adapter.mode
            existing.synced_at = utcnow()
            updated += 1
        else:
            db.add(
                JiraIssue(
                    project_id=project.id,
                    issue_key=payload["issue_key"],
                    summary=payload["summary"],
                    description=payload.get("description"),
                    status=payload["status"],
                    assignee=payload.get("assignee"),
                    issue_type=payload.get("issue_type") or "Task",
                    priority=payload.get("priority"),
                    url=payload.get("url"),
                    source=adapter.mode,
                    synced_at=utcnow(),
                )
            )
            created += 1
    _mark(
        db,
        project,
        "jira",
        adapter.mode,
        "connected" if adapter.mode == "live" else "mock",
        config={"project_key": project.jira_project_key, "base_url": "configured" if adapter.mode == "live" else None},
    )
    db.flush()
    history.record(
        db,
        entity_type="integration",
        entity_id=project.id,
        action="jira.sync",
        summary=f"Jira sync ({adapter.mode}): {len(issues)} issue(s), {created} new, {updated} updated.",
        project_id=project.id,
        organisation_id=project.organisation_id,
        actor=actor,
        source="system",
    )
    return {
        "provider": "jira",
        "mode": adapter.mode,
        "fetched": len(issues),
        "created": created,
        "updated": updated,
        "message": (
            "Synced from Jira Cloud."
            if adapter.mode == "live"
            else "Mock adapter: issues are read from the local development dataset, not Jira."
        ),
    }


def sync_github(db: Session, project: Project, actor=None) -> dict:
    adapter = GitHubAdapter(db, project)
    try:
        counts = adapter.sync()
    except IntegrationError as exc:
        _mark(db, project, "github", adapter.mode, "error", error=str(exc))
        raise
    _mark(
        db,
        project,
        "github",
        adapter.mode,
        "connected" if adapter.mode == "live" else "mock",
        config={"repo": project.github_repo or None},
    )
    history.record(
        db,
        entity_type="integration",
        entity_id=project.id,
        action="github.sync",
        summary=(
            f"GitHub sync ({adapter.mode}): {counts['fetched']} item(s), "
            f"{counts['created']} new, {counts['updated']} updated."
        ),
        project_id=project.id,
        organisation_id=project.organisation_id,
        actor=actor,
        source="system",
    )
    return {
        "provider": "github",
        "mode": adapter.mode,
        "fetched": counts["fetched"],
        "created": counts["created"],
        "updated": counts["updated"],
        "message": (
            "Synced from the GitHub REST API."
            if adapter.mode == "live"
            else "Mock adapter: activity comes from the local development dataset, not GitHub."
        ),
    }


def jira_issue_count(db: Session, project_id: int) -> int:
    return len(db.scalars(select(JiraIssue.id).where(JiraIssue.project_id == project_id)).all())


def github_activity_count(db: Session, project_id: int) -> int:
    return len(db.scalars(select(GitHubActivity.id).where(GitHubActivity.project_id == project_id)).all())
