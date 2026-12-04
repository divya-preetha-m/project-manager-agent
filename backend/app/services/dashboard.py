"""Dashboard aggregation and alert calculation, scoped to the caller's access."""

from __future__ import annotations

from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from .. import permissions
from ..models import (
    ActionItem,
    AIDraft,
    GitHubActivity,
    Integration,
    Meeting,
    Project,
    ProjectMember,
    Risk,
    ScopeChangeRequest,
    User,
)
from ..schemas import AlertOut


def accessible_projects(db: Session, user: User) -> list[Project]:
    query = select(Project).where(Project.organisation_id == user.organisation_id)
    if permissions.is_manager(user):
        return list(db.scalars(query.order_by(Project.name)).all())
    return list(
        db.scalars(
            query.join(ProjectMember, ProjectMember.project_id == Project.id)
            .where(ProjectMember.user_id == user.id)
            .order_by(Project.name)
        ).all()
    )


def project_ids(db: Session, user: User) -> list[int]:
    return [project.id for project in accessible_projects(db, user)]


def progress_for(db: Session, project_id: int) -> tuple[int, int, int]:
    tasks = db.scalars(select(ActionItem).where(ActionItem.project_id == project_id)).all()
    today = date.today()
    done = sum(1 for task in tasks if task.status == "done")
    overdue = sum(
        1
        for task in tasks
        if task.status != "done" and task.due_date is not None and task.due_date < today
    )
    progress = round(done / len(tasks) * 100) if tasks else 0
    return progress, overdue, len(tasks)


def compute_alerts(db: Session, user: User) -> list[AlertOut]:
    projects = accessible_projects(db, user)
    today = date.today()
    alerts: list[AlertOut] = []
    for project in projects:
        tasks = db.scalars(
            select(ActionItem).where(
                ActionItem.project_id == project.id, ActionItem.status != "done"
            )
        ).all()
        for task in tasks:
            if task.due_date is None:
                continue
            days = (task.due_date - today).days
            if days < 0:
                alerts.append(
                    AlertOut(
                        id=f"overdue-{task.id}",
                        kind="overdue",
                        severity="critical" if days <= -5 else "high",
                        title=f"Overdue: {task.title}",
                        detail=f"{abs(days)} day(s) overdue",
                        project_id=project.id,
                        project_name=project.name,
                        entity_type="action_item",
                        entity_id=task.id,
                        due_date=task.due_date,
                        days=days,
                    )
                )
            elif days <= 3:
                alerts.append(
                    AlertOut(
                        id=f"due-soon-{task.id}",
                        kind="due_soon",
                        severity="medium",
                        title=f"Due soon: {task.title}",
                        detail=f"Due in {days} day(s)",
                        project_id=project.id,
                        project_name=project.name,
                        entity_type="action_item",
                        entity_id=task.id,
                        due_date=task.due_date,
                        days=days,
                    )
                )
        if project.target_date:
            remaining = (project.target_date - today).days
            if remaining < 14:
                progress, overdue, _ = progress_for(db, project.id)
                alerts.append(
                    AlertOut(
                        id=f"deadline-{project.id}",
                        kind="deadline",
                        severity="critical" if remaining < 0 else "high",
                        title=f"Deadline risk: {project.name}",
                        detail=(
                            f"{remaining} day(s) to target date, {progress}% complete"
                            + (f", {overdue} overdue item(s)" if overdue else "")
                        ),
                        project_id=project.id,
                        project_name=project.name,
                        entity_type="project",
                        entity_id=project.id,
                        due_date=project.target_date,
                        days=remaining,
                    )
                )
    if permissions.can_approve(user) and projects:
        ids = [project.id for project in projects]
        pending = db.scalars(
            select(AIDraft).where(AIDraft.project_id.in_(ids), AIDraft.status.in_(("pending", "edited")))
        ).all()
        if pending:
            alerts.append(
                AlertOut(
                    id="pending-approvals",
                    kind="approval",
                    severity="high" if len(pending) > 5 else "medium",
                    title=f"{len(pending)} AI draft(s) awaiting review",
                    detail="No Jira or GitHub change is made until a project manager approves.",
                    entity_type="ai_draft",
                )
            )
        failed = db.scalars(
            select(AIDraft).where(AIDraft.project_id.in_(ids), AIDraft.status == "failed")
        ).all()
        if failed:
            alerts.append(
                AlertOut(
                    id="failed-applications",
                    kind="integration",
                    severity="high",
                    title=f"{len(failed)} approved change(s) failed to apply",
                    detail="Open the review queue to retry the integration step.",
                    entity_type="ai_draft",
                )
            )
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3}
    alerts.sort(key=lambda alert: (order.get(alert.severity, 4), alert.due_date or date.max))
    return alerts


def build_dashboard(db: Session, user: User) -> dict:
    projects = accessible_projects(db, user)
    ids = [project.id for project in projects]
    today = date.today()
    week_end = today + timedelta(days=7)

    tasks = (
        db.scalars(select(ActionItem).where(ActionItem.project_id.in_(ids))).all() if ids else []
    )
    active = [task for task in tasks if task.status in ("todo", "in_progress")]
    completed = [task for task in tasks if task.status == "done"]
    overdue = [
        task
        for task in tasks
        if task.status != "done" and task.due_date is not None and task.due_date < today
    ]
    due_week = [
        task
        for task in tasks
        if task.status != "done" and task.due_date is not None and today <= task.due_date <= week_end
    ]
    pending = (
        db.scalars(
            select(AIDraft).where(AIDraft.project_id.in_(ids), AIDraft.status.in_(("pending", "edited")))
        ).all()
        if ids and permissions.can_approve(user)
        else []
    )
    risks = db.scalars(select(Risk).where(Risk.project_id.in_(ids), Risk.status == "open")).all() if ids else []
    scopes = (
        db.scalars(
            select(ScopeChangeRequest).where(
                ScopeChangeRequest.project_id.in_(ids), ScopeChangeRequest.status == "proposed"
            )
        ).all()
        if ids
        else []
    )

    project_cards = []
    for project in projects:
        progress, overdue_count, total = progress_for(db, project.id)
        drafts = (
            db.scalars(
                select(AIDraft).where(
                    AIDraft.project_id == project.id, AIDraft.status.in_(("pending", "edited"))
                )
            ).all()
            if permissions.can_approve(user)
            else []
        )
        project_cards.append(
            {
                "id": project.id,
                "key": project.key,
                "name": project.name,
                "description": project.description,
                "scope_statement": project.scope_statement,
                "status": project.status,
                "health": project.health,
                "start_date": project.start_date,
                "target_date": project.target_date,
                "jira_project_key": project.jira_project_key,
                "github_repo": project.github_repo,
                "owner_id": project.owner_id,
                "created_at": project.created_at,
                "open_action_items": sum(
                    1 for task in tasks if task.project_id == project.id and task.status != "done"
                ),
                "overdue_action_items": overdue_count,
                "pending_drafts": len(drafts),
                "progress_percent": progress,
            }
        )

    meetings = (
        db.scalars(
            select(Meeting)
            .where(Meeting.project_id.in_(ids), Meeting.is_private.is_(False))
            .order_by(Meeting.meeting_date.desc())
            .limit(6)
        ).all()
        if ids
        else []
    )
    upcoming = sorted(
        [task for task in tasks if task.status != "done" and task.due_date is not None and task.due_date >= today],
        key=lambda task: task.due_date,
    )[:6]
    activity = (
        db.scalars(
            select(GitHubActivity)
            .where(GitHubActivity.project_id.in_(ids))
            .order_by(GitHubActivity.occurred_at.desc())
            .limit(8)
        ).all()
        if ids
        else []
    )
    recent_drafts = (
        db.scalars(
            select(AIDraft)
            .where(AIDraft.project_id.in_(ids), AIDraft.status.in_(("pending", "edited")))
            .order_by(AIDraft.created_at.desc())
            .limit(6)
        ).all()
        if ids and permissions.can_approve(user)
        else []
    )

    avg_progress = round(sum(card["progress_percent"] for card in project_cards) / len(project_cards)) if project_cards else 0
    health_counts: dict[str, int] = {}
    for card in project_cards:
        health_counts[card["health"]] = health_counts.get(card["health"], 0) + 1
    status_counts: dict[str, int] = {}
    for task in tasks:
        status_counts[task.status] = status_counts.get(task.status, 0) + 1

    return {
        "stats": {
            "total_projects": len(projects),
            "active_tasks": len(active),
            "completed_tasks": len(completed),
            "overdue_tasks": len(overdue),
            "pending_approvals": len(pending),
            "open_risks": len(risks),
            "scope_changes": len(scopes),
            "tasks_due_this_week": len(due_week),
            "avg_progress": avg_progress,
        },
        "projects": project_cards,
        "recent_meetings": meetings,
        "upcoming_deadlines": upcoming,
        "recent_activity": activity,
        "pending_drafts": recent_drafts,
        "health_breakdown": [{"name": key, "value": value} for key, value in health_counts.items()],
        "task_breakdown": [{"name": key, "value": value} for key, value in status_counts.items()],
        "alerts": compute_alerts(db, user),
        "integrations": db.scalars(
            select(Integration).where(Integration.organisation_id == user.organisation_id)
        ).all(),
    }
