"""Role based access control. Enforced in the backend, never only in the UI."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Meeting, Project, ProjectMember, User

ADMIN = "admin"
PROJECT_MANAGER = "project_manager"
TEAM_MEMBER = "team_member"
SPONSOR = "sponsor"

ALL_ROLES = (ADMIN, PROJECT_MANAGER, TEAM_MEMBER, SPONSOR)
MANAGER_ROLES = (ADMIN, PROJECT_MANAGER)


def is_admin(user: User) -> bool:
    return user.role == ADMIN


def is_manager(user: User) -> bool:
    return user.role in MANAGER_ROLES


def can_approve(user: User) -> bool:
    """Only project managers and admins may review AI drafts."""
    return user.role in MANAGER_ROLES


def can_manage_project(user: User) -> bool:
    return user.role in MANAGER_ROLES


def can_manage_integrations(user: User) -> bool:
    return user.role == ADMIN


def can_manage_users(user: User) -> bool:
    return user.role == ADMIN


def can_mark_private(user: User) -> bool:
    return user.role in MANAGER_ROLES


def project_membership(db: Session, user: User, project_id: int) -> ProjectMember | None:
    return db.scalar(
        select(ProjectMember).where(
            ProjectMember.project_id == project_id, ProjectMember.user_id == user.id
        )
    )


def can_view_project(db: Session, user: User, project: Project) -> bool:
    if is_manager(user):
        return True
    return project_membership(db, user, project.id) is not None


def can_view_meeting(db: Session, user: User, meeting: Meeting) -> bool:
    """Private meetings are visible to managers only.

    Team members and sponsors receive 404 (not 403) so the existence of a
    private meeting is not disclosed.
    """
    if meeting.is_private and not is_manager(user):
        return False
    return True


def project_role_for(db: Session, user: User, project_id: int) -> str:
    if is_admin(user):
        return "admin"
    if user.role == PROJECT_MANAGER:
        return "project_manager"
    membership = project_membership(db, user, project_id)
    if membership is None:
        return "none"
    if user.role == SPONSOR:
        return "sponsor"
    return membership.project_role


def can_edit_action_item(db: Session, user: User, project_id: int, owner_user_id: int | None) -> bool:
    if is_manager(user):
        return True
    if user.role != TEAM_MEMBER:
        return False
    if project_membership(db, user, project_id) is None:
        return False
    return owner_user_id == user.id
