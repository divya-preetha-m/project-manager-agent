"""Action items, risks and scope change requests."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_manager
from ..models import ActionItem, Meeting, Project, Risk, ScopeChangeRequest, User
from ..permissions import can_edit_action_item, can_view_project, is_manager, project_membership
from ..schemas import (
    ActionItemOut,
    ActionItemUpdate,
    RiskOut,
    RiskUpdate,
    ScopeChangeOut,
    ScopeDecision,
)
from ..services import dashboard, history

router = APIRouter(prefix="/api", tags=["work items"])


def _project(db: Session, user: User, project_id: int) -> Project:
    project = db.get(Project, project_id)
    if project is None or project.organisation_id != user.organisation_id:
        raise HTTPException(status_code=404, detail="Project not found")
    if not can_view_project(db, user, project):
        raise HTTPException(status_code=403, detail="You are not a member of this project")
    return project


@router.get("/action-items", response_model=list[ActionItemOut])
def list_action_items(
    project_id: int | None = None,
    status: str | None = None,
    owner: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict]:
    allowed = dashboard.project_ids(db, user)
    stmt = select(ActionItem).where(ActionItem.project_id.in_(allowed)).order_by(
        ActionItem.due_date.is_(None), ActionItem.due_date, ActionItem.id
    )
    if project_id:
        _project(db, user, project_id)
        stmt = stmt.where(ActionItem.project_id == project_id)
    if status:
        stmt = stmt.where(ActionItem.status.in_([part.strip() for part in status.split(",")]))
    if owner == "me" or user.role == "team_member":
        stmt = stmt.where(ActionItem.owner_user_id == user.id)
    items = db.scalars(stmt).all()
    projects = {p.id: p.name for p in dashboard.accessible_projects(db, user)}
    owners = {u.id: u.full_name for u in db.scalars(select(User)).all()}
    result = []
    for item in items:
        data = ActionItemOut.model_validate(item).model_dump()
        data["owner_name"] = owners.get(item.owner_user_id) if item.owner_user_id else item.owner_name_raw
        data["project_name"] = projects.get(item.project_id)
        result.append(data)
    return result


@router.patch("/action-items/{item_id}", response_model=ActionItemOut)
def update_action_item(
    item_id: int,
    payload: ActionItemUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> ActionItem:
    item = db.get(ActionItem, item_id)
    if item is None:
        raise HTTPException(status_code=404, detail="Action item not found")
    project = _project(db, user, item.project_id)
    if user.role == "sponsor":
        raise HTTPException(status_code=403, detail="Sponsors have read-only access")
    if not can_edit_action_item(db, user, item.project_id, item.owner_user_id):
        raise HTTPException(status_code=403, detail="You can only update action items assigned to you")

    changes = payload.model_dump(exclude_unset=True)
    if user.role == "team_member":
        forbidden = set(changes) - {"status"}
        if forbidden:
            raise HTTPException(
                status_code=403,
                detail="Team members may only change the status of their own action items",
            )
    before = {key: getattr(item, key) for key in changes}
    for key, value in changes.items():
        setattr(item, key, value)
    if "owner_user_id" in changes and changes["owner_user_id"]:
        if project_membership(db, user, project.id) is None and not is_manager(user):
            raise HTTPException(status_code=403, detail="You are not a member of this project")
    db.flush()
    history.record(
        db,
        entity_type="action_item",
        entity_id=item.id,
        action="action_item.updated",
        summary=f"Updated action item '{item.title}'.",
        project_id=project.id,
        organisation_id=project.organisation_id,
        actor=user,
        before={k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in before.items()},
        after={k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in changes.items()},
    )
    db.commit()
    db.refresh(item)
    return item


@router.get("/risks", response_model=list[RiskOut])
def list_risks(
    project_id: int | None = None,
    status: str | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[Risk]:
    allowed = dashboard.project_ids(db, user)
    stmt = select(Risk).where(Risk.project_id.in_(allowed)).order_by(Risk.created_at.desc())
    if project_id:
        _project(db, user, project_id)
        stmt = stmt.where(Risk.project_id == project_id)
    if status:
        stmt = stmt.where(Risk.status == status)
    return list(db.scalars(stmt).all())


@router.patch("/risks/{risk_id}", response_model=RiskOut)
def update_risk(
    risk_id: int,
    payload: RiskUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> Risk:
    risk = db.get(Risk, risk_id)
    if risk is None:
        raise HTTPException(status_code=404, detail="Risk not found")
    project = _project(db, user, risk.project_id)
    changes = payload.model_dump(exclude_unset=True)
    before = {key: getattr(risk, key) for key in changes}
    for key, value in changes.items():
        setattr(risk, key, value)
    db.flush()
    history.record(
        db,
        entity_type="risk",
        entity_id=risk.id,
        action="risk.updated",
        summary=f"Updated {risk.kind} '{risk.title}'.",
        project_id=project.id,
        organisation_id=project.organisation_id,
        actor=user,
        before={k: (v.isoformat() if hasattr(v, "isoformat") else v) for k, v in before.items()},
        after=changes,
    )
    db.commit()
    db.refresh(risk)
    return risk


@router.get("/scope-changes", response_model=list[ScopeChangeOut])
def list_scope_changes(
    project_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[ScopeChangeRequest]:
    allowed = dashboard.project_ids(db, user)
    stmt = (
        select(ScopeChangeRequest)
        .where(ScopeChangeRequest.project_id.in_(allowed))
        .order_by(ScopeChangeRequest.created_at.desc())
    )
    if project_id:
        _project(db, user, project_id)
        stmt = stmt.where(ScopeChangeRequest.project_id == project_id)
    return list(db.scalars(stmt).all())


@router.post("/scope-changes/{change_id}/decide", response_model=ScopeChangeOut)
def decide_scope_change(
    change_id: int,
    payload: ScopeDecision,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> ScopeChangeRequest:
    change = db.get(ScopeChangeRequest, change_id)
    if change is None:
        raise HTTPException(status_code=404, detail="Scope change request not found")
    project = _project(db, user, change.project_id)
    before = {"status": change.status}
    change.status = payload.decision
    change.decided_by = user.id
    from ..services.approval import _now

    change.decided_at = _now()
    db.flush()
    history.record(
        db,
        entity_type="scope_change",
        entity_id=change.id,
        action=f"scope_change.{payload.decision}",
        summary=f"Scope change '{change.title}' {payload.decision} by a project manager.",
        project_id=project.id,
        organisation_id=project.organisation_id,
        actor=user,
        before=before,
        after={"status": change.status, "note": payload.note},
    )
    db.commit()
    db.refresh(change)
    return change
