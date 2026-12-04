"""Shared FastAPI dependencies: authentication, roles, project scoping."""

from __future__ import annotations

from typing import Callable

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from . import permissions
from .database import get_db
from .models import Project, User
from .security import decode_access_token

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload.get("sub", 0))
    except (ValueError, TypeError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token")
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User is not active")
    return user


def require_roles(*roles: str) -> Callable:
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, "You do not have permission to perform this action"
            )
        return user

    return dependency


require_manager = require_roles(permissions.ADMIN, permissions.PROJECT_MANAGER)
require_admin = require_roles(permissions.ADMIN)


def get_project(
    project_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Project:
    project = db.get(Project, project_id)
    if project is None or project.organisation_id != user.organisation_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Project not found")
    if not permissions.can_view_project(db, user, project):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not a member of this project")
    return project


def ensure_project_access(db: Session, user: User, project: Project) -> None:
    if project.organisation_id != user.organisation_id or not permissions.can_view_project(
        db, user, project
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "You are not a member of this project")
