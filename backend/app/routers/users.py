"""Team management."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import get_current_user, require_admin
from ..models import User
from ..schemas import UserCreate, UserOut, UserUpdate
from ..security import hash_password
from ..services import history

router = APIRouter(prefix="/api/users", tags=["users"])


@router.get("", response_model=list[UserOut])
def list_users(
    db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> list[User]:
    return list(
        db.scalars(
            select(User)
            .where(User.organisation_id == user.organisation_id)
            .order_by(User.full_name)
        ).all()
    )


@router.post("", response_model=UserOut, status_code=201)
def create_user(
    payload: UserCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> User:
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing:
        raise HTTPException(status_code=409, detail="A user with that email already exists")
    created = User(
        organisation_id=admin.organisation_id,
        email=payload.email,
        full_name=payload.full_name.strip(),
        hashed_password=hash_password(payload.password),
        role=payload.role,
        title=payload.title,
    )
    db.add(created)
    db.flush()
    history.record(
        db,
        entity_type="user",
        entity_id=created.id,
        action="user.created",
        summary=f"Created {created.role.replace('_', ' ')} {created.full_name}.",
        organisation_id=admin.organisation_id,
        actor=admin,
        after={"email": created.email, "role": created.role},
    )
    db.commit()
    db.refresh(created)
    return created


@router.patch("/{user_id}", response_model=UserOut)
def update_user(
    user_id: int,
    payload: UserUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
) -> User:
    target = db.get(User, user_id)
    if target is None or target.organisation_id != admin.organisation_id:
        raise HTTPException(status_code=404, detail="User not found")
    before = {"role": target.role, "is_active": target.is_active, "title": target.title}
    changes = payload.model_dump(exclude_unset=True)
    if "role" in changes and changes["role"] and target.id == admin.id:
        raise HTTPException(status_code=400, detail="You cannot change your own role")
    for key, value in changes.items():
        setattr(target, key, value)
    db.flush()
    history.record(
        db,
        entity_type="user",
        entity_id=target.id,
        action="user.updated",
        summary=f"Updated team member {target.full_name}.",
        organisation_id=admin.organisation_id,
        actor=admin,
        before=before,
        after=changes,
    )
    db.commit()
    db.refresh(target)
    return target
