"""Projects, members and project status."""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import ensure_project_access, get_current_user, get_project, require_manager
from ..models import (
    ActionItem,
    AIDraft,
    Meeting,
    Project,
    ProjectMember,
    Risk,
    ScopeChangeRequest,
    User,
)
from ..schemas import (
    MemberCreate,
    MemberOut,
    ProjectCreate,
    ProjectOut,
    ProjectSummary,
    ProjectUpdate,
)
from ..services import dashboard, history

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _summary(db: Session, project: Project, user: User) -> dict:
    progress, overdue, _ = dashboard.progress_for(db, project.id)
    open_items = len(
        db.scalars(
            select(ActionItem.id).where(
                ActionItem.project_id == project.id, ActionItem.status != "done"
            )
        ).all()
    )
    pending = 0
    if user.role in ("admin", "project_manager"):
        pending = len(
            db.scalars(
                select(AIDraft.id).where(
                    AIDraft.project_id == project.id, AIDraft.status.in_(("pending", "edited"))
                )
            ).all()
        )
    data = ProjectOut.model_validate(project).model_dump()
    data.update(
        {
            "open_action_items": open_items,
            "overdue_action_items": overdue,
            "pending_drafts": pending,
            "progress_percent": progress,
        }
    )
    return data


@router.get("", response_model=list[ProjectSummary])
def list_projects(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    return [_summary(db, project, user) for project in dashboard.accessible_projects(db, user)]


@router.post("", response_model=ProjectSummary, status_code=201)
def create_project(
    payload: ProjectCreate,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> dict:
    exists = db.scalar(
        select(Project).where(
            Project.organisation_id == user.organisation_id, Project.key == payload.key.upper()
        )
    )
    if exists:
        raise HTTPException(status_code=409, detail="A project with that key already exists")
    project = Project(
        organisation_id=user.organisation_id,
        owner_id=user.id,
        key=payload.key.upper(),
        name=payload.name,
        description=payload.description,
        scope_statement=payload.scope_statement,
        status=payload.status,
        start_date=payload.start_date,
        target_date=payload.target_date,
        jira_project_key=payload.jira_project_key,
        github_repo=payload.github_repo,
    )
    db.add(project)
    db.flush()
    db.add(ProjectMember(project_id=project.id, user_id=user.id, project_role="manager"))
    history.record(
        db,
        entity_type="project",
        entity_id=project.id,
        action="project.created",
        summary=f"Created project {project.name} ({project.key}).",
        project_id=project.id,
        organisation_id=user.organisation_id,
        actor=user,
        after=payload.model_dump(mode="json"),
    )
    db.commit()
    db.refresh(project)
    return _summary(db, project, user)


@router.get("/{project_id}", response_model=ProjectSummary)
def get_project_detail(
    project: Project = Depends(get_project), db: Session = Depends(get_db), user: User = Depends(get_current_user)
):
    return _summary(db, project, user)


@router.patch("/{project_id}", response_model=ProjectSummary)
def update_project(
    payload: ProjectUpdate,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> dict:
    before = {
        "name": project.name,
        "status": project.status,
        "health": project.health,
        "scope_statement": project.scope_statement,
        "target_date": project.target_date.isoformat() if project.target_date else None,
    }
    changes = payload.model_dump(exclude_unset=True)
    for key, value in changes.items():
        setattr(project, key, value)
    db.flush()
    history.record(
        db,
        entity_type="project",
        entity_id=project.id,
        action="project.updated",
        summary=f"Updated project {project.name}.",
        project_id=project.id,
        organisation_id=project.organisation_id,
        actor=user,
        before=before,
        after=changes,
    )
    db.commit()
    db.refresh(project)
    return _summary(db, project, user)


@router.get("/{project_id}/members", response_model=list[MemberOut])
def list_members(
    project: Project = Depends(get_project), db: Session = Depends(get_db)
) -> list[ProjectMember]:
    return list(
        db.scalars(
            select(ProjectMember)
            .where(ProjectMember.project_id == project.id)
            .order_by(ProjectMember.id)
        ).all()
    )


@router.post("/{project_id}/members", response_model=MemberOut, status_code=201)
def add_member(
    payload: MemberCreate,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> ProjectMember:
    target = db.get(User, payload.user_id)
    if target is None or target.organisation_id != project.organisation_id:
        raise HTTPException(status_code=404, detail="User not found in this organisation")
    existing = db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id, ProjectMember.user_id == target.id
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="User is already a project member")
    member = ProjectMember(
        project_id=project.id, user_id=target.id, project_role=payload.project_role
    )
    db.add(member)
    db.flush()
    history.record(
        db,
        entity_type="project_member",
        entity_id=member.id,
        action="project.member_added",
        summary=f"Added {target.full_name} to {project.name}.",
        project_id=project.id,
        organisation_id=project.organisation_id,
        actor=user,
        after={"user_id": target.id, "project_role": member.project_role},
    )
    db.commit()
    db.refresh(member)
    return member


@router.delete("/{project_id}/members/{user_id}", status_code=204)
def remove_member(
    user_id: int,
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> None:
    member = db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project.id, ProjectMember.user_id == user_id
        )
    )
    if member is None:
        raise HTTPException(status_code=404, detail="Membership not found")
    if project.owner_id == user_id:
        raise HTTPException(status_code=400, detail="The project owner cannot be removed")
    db.delete(member)
    history.record(
        db,
        entity_type="project_member",
        entity_id=member.id,
        action="project.member_removed",
        summary=f"Removed user #{user_id} from {project.name}.",
        project_id=project.id,
        organisation_id=project.organisation_id,
        actor=user,
    )
    db.commit()


@router.get("/{project_id}/status")
def project_status(
    project: Project = Depends(get_project),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    """Deterministic status snapshot used by the project detail page."""
    tasks = db.scalars(select(ActionItem).where(ActionItem.project_id == project.id)).all()
    risks = db.scalars(
        select(Risk).where(Risk.project_id == project.id, Risk.status == "open")
    ).all()
    scope_changes = db.scalars(
        select(ScopeChangeRequest).where(
            ScopeChangeRequest.project_id == project.id,
            ScopeChangeRequest.status == "proposed",
        )
    ).all()
    today = date.today()
    done = [task for task in tasks if task.status == "done"]
    overdue = [
        task
        for task in tasks
        if task.status != "done" and task.due_date and task.due_date < today
    ]
    upcoming = sorted(
        [task for task in tasks if task.status != "done" and task.due_date and task.due_date >= today],
        key=lambda task: task.due_date,
    )[:5]
    progress = round(len(done) / len(tasks) * 100) if tasks else 0
    days_remaining = (project.target_date - today).days if project.target_date else None
    health = project.health
    if overdue or (days_remaining is not None and days_remaining < 14 and progress < 80):
        health = "at_risk"
    return {
        "project_id": project.id,
        "name": project.name,
        "health": health,
        "progress_percent": progress,
        "total_tasks": len(tasks),
        "completed_tasks": len(done),
        "overdue_tasks": len(overdue),
        "open_risks": len(risks),
        "proposed_scope_changes": len(scope_changes),
        "days_remaining": days_remaining,
        "target_date": project.target_date,
        "upcoming_deadlines": [
            {
                "id": task.id,
                "title": task.title,
                "due_date": task.due_date,
                "status": task.status,
                "owner_name": (
                    db.get(User, task.owner_user_id).full_name if task.owner_user_id else None
                ),
            }
            for task in upcoming
        ],
        "meetings": len(db.scalars(select(Meeting.id).where(Meeting.project_id == project.id)).all()),
    }
