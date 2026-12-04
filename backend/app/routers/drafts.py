"""Human review queue: list, edit, approve, reject and retry AI drafts."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_db
from ..deps import require_manager
from ..models import AIDraft, ApprovalRecord, ChangeHistory, Project, User
from ..schemas import (
    ApprovalRecordOut,
    BulkReviewRequest,
    DraftDetail,
    DraftEdit,
    DraftOut,
    HistoryOut,
    ReviewRequest,
)
from ..services import approval

router = APIRouter(prefix="/api/drafts", tags=["approvals"])


def _authorize(db: Session, user: User, draft_id: int) -> AIDraft:
    draft = db.get(AIDraft, draft_id)
    if draft is None:
        raise HTTPException(status_code=404, detail="Draft not found")
    project = db.get(Project, draft.project_id)
    if project is None or project.organisation_id != user.organisation_id:
        raise HTTPException(status_code=404, detail="Draft not found")
    return draft


@router.get("", response_model=list[DraftOut])
def list_drafts(
    status: str | None = None,
    project_id: int | None = None,
    meeting_id: int | None = None,
    limit: int = 100,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> list[AIDraft]:
    stmt = (
        select(AIDraft)
        .join(Project, Project.id == AIDraft.project_id)
        .where(Project.organisation_id == user.organisation_id)
        .order_by(AIDraft.created_at.desc())
        .limit(min(limit, 300))
    )
    if status:
        statuses = [part.strip() for part in status.split(",") if part.strip()]
        stmt = stmt.where(AIDraft.status.in_(statuses))
    if project_id:
        stmt = stmt.where(AIDraft.project_id == project_id)
    if meeting_id:
        stmt = stmt.where(AIDraft.meeting_id == meeting_id)
    return list(db.scalars(stmt).all())


@router.get("/{draft_id}", response_model=DraftDetail)
def get_draft(
    draft_id: int, db: Session = Depends(get_db), user: User = Depends(require_manager)
) -> dict:
    draft = _authorize(db, user, draft_id)
    approvals = db.scalars(
        select(ApprovalRecord)
        .where(ApprovalRecord.draft_id == draft.id)
        .order_by(ApprovalRecord.created_at)
    ).all()
    history_rows = db.scalars(
        select(ChangeHistory)
        .where(ChangeHistory.entity_type.in_(("ai_draft", draft.applied_entity_type or "ai_draft")))
        .where(
            (ChangeHistory.entity_id == draft.id)
            | (ChangeHistory.entity_id == (draft.applied_entity_id or -1))
        )
        .order_by(ChangeHistory.created_at)
    ).all()
    data = DraftOut.model_validate(draft).model_dump()
    data["approvals"] = [ApprovalRecordOut.model_validate(row).model_dump() for row in approvals]
    data["history"] = [HistoryOut.model_validate(row).model_dump() for row in history_rows]
    return data


@router.patch("/{draft_id}", response_model=DraftOut)
def edit(
    draft_id: int,
    payload: DraftEdit,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> AIDraft:
    draft = _authorize(db, user, draft_id)
    approval.edit_draft(
        db,
        draft,
        user,
        payload=payload.payload,
        title=payload.title,
        note=payload.review_note,
    )
    db.commit()
    db.refresh(draft)
    return draft


@router.post("/{draft_id}/approve", response_model=DraftOut)
def approve(
    draft_id: int,
    payload: ReviewRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> AIDraft:
    draft = _authorize(db, user, draft_id)
    approval.apply_draft(db, draft, user, payload.note if payload else None)
    db.commit()
    db.refresh(draft)
    return draft


@router.post("/{draft_id}/reject", response_model=DraftOut)
def reject(
    draft_id: int,
    payload: ReviewRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> AIDraft:
    draft = _authorize(db, user, draft_id)
    approval.reject_draft(db, draft, user, payload.note if payload else None)
    db.commit()
    db.refresh(draft)
    return draft


@router.post("/{draft_id}/retry", response_model=DraftOut)
def retry(
    draft_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> AIDraft:
    draft = _authorize(db, user, draft_id)
    if draft.status != "failed":
        raise HTTPException(status_code=409, detail="Only failed drafts can be retried.")
    draft.status = "pending"
    draft.error = None
    db.flush()
    approval.apply_draft(db, draft, user, "Retry after integration failure")
    db.commit()
    db.refresh(draft)
    return draft


@router.post("/bulk", response_model=dict)
def bulk_review(
    payload: BulkReviewRequest,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> dict:
    results = []
    for draft_id in payload.draft_ids:
        try:
            draft = _authorize(db, user, draft_id)
            if payload.action == "approve":
                approval.apply_draft(db, draft, user, payload.note)
            else:
                approval.reject_draft(db, draft, user, payload.note)
            results.append({"draft_id": draft_id, "status": draft.status})
        except HTTPException as exc:
            results.append({"draft_id": draft_id, "status": "error", "detail": exc.detail})
    db.commit()
    approved = sum(1 for item in results if item["status"] == "approved")
    rejected = sum(1 for item in results if item["status"] == "rejected")
    return {
        "processed": len(results),
        "approved": approved,
        "rejected": rejected,
        "results": results,
    }
