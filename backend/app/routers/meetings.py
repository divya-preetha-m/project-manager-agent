"""Meeting ingestion, transcript access and AI analysis triggering."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import httpx
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.transcript import parse_attendees, parse_transcript
from ..config import settings
from ..database import get_db
from ..deps import get_current_user, require_manager
from ..models import (
    AIDraft,
    Meeting,
    Project,
    TranscriptLine,
    User,
)
from ..permissions import can_view_meeting, is_manager, project_membership
from ..schemas import (
    AnalysisRequest,
    AnalysisResultOut,
    DraftOut,
    MeetingCreate,
    MeetingDetail,
    MeetingOut,
    MeetingUpdate,
    TranscriptLineOut,
    TranscriptOut,
)
from ..services import analysis, history

logger = logging.getLogger("pm_agent.meetings")
router = APIRouter(prefix="/api/meetings", tags=["meetings"])

TEXT_EXTENSIONS = {".txt", ".vtt", ".srt", ".md", ".text"}
AUDIO_EXTENSIONS = {".mp3", ".wav", ".m4a", ".mp4", ".aac", ".ogg", ".webm"}
MAX_UPLOAD_BYTES = 2 * 1024 * 1024


def _serialize_meeting(db: Session, meeting: Meeting) -> dict:
    data = MeetingOut.model_validate(meeting).model_dump()
    data["line_count"] = len(
        db.scalars(select(TranscriptLine.id).where(TranscriptLine.meeting_id == meeting.id)).all()
    )
    data["pending_drafts"] = len(
        db.scalars(
            select(AIDraft.id).where(
                AIDraft.meeting_id == meeting.id, AIDraft.status.in_(("pending", "edited"))
            )
        ).all()
    )
    return data


def _authorize_meeting(db: Session, user: User, meeting_id: int) -> Meeting:
    meeting = db.get(Meeting, meeting_id)
    if meeting is None:
        raise HTTPException(status_code=404, detail="Meeting not found")
    project = db.get(Project, meeting.project_id)
    if project is None or project.organisation_id != user.organisation_id:
        raise HTTPException(status_code=404, detail="Meeting not found")
    if not is_manager(user) and not can_view_meeting(db, user, meeting):
        # Do not disclose private meetings to non-managers.
        raise HTTPException(status_code=404, detail="Meeting not found")
    if not is_manager(user) and project_membership(db, user, project.id) is None:
        raise HTTPException(status_code=403, detail="You are not a member of this project")
    return meeting


def _store_meeting(
    db: Session,
    *,
    project: Project,
    title: str,
    meeting_date: datetime,
    transcript_text: str,
    source: str,
    user: User,
    attendees: list[str] | None = None,
    original_filename: str | None = None,
    is_private: bool = False,
) -> Meeting:
    parsed = parse_transcript(transcript_text)
    if not parsed.lines:
        raise HTTPException(
            status_code=422,
            detail="No transcript lines could be parsed from the uploaded content.",
        )
    meeting = Meeting(
        project_id=project.id,
        title=title.strip()[:200],
        meeting_date=meeting_date,
        source=source,
        attendees=parse_attendees(parsed, attendees),
        transcript_text=transcript_text,
        original_filename=original_filename,
        is_private=is_private,
        status="uploaded",
        created_by=user.id,
    )
    db.add(meeting)
    db.flush()
    for line in parsed.lines:
        db.add(
            TranscriptLine(
                meeting_id=meeting.id,
                line_number=line.line_number,
                speaker=line.speaker,
                timestamp_seconds=line.timestamp_seconds,
                timestamp_label=line.timestamp_label,
                text=line.text,
            )
        )
    history.record(
        db,
        entity_type="meeting",
        entity_id=meeting.id,
        action="meeting.uploaded",
        summary=f"Uploaded transcript '{meeting.title}' ({len(parsed.lines)} lines, {parsed.format}).",
        project_id=project.id,
        organisation_id=project.organisation_id,
        actor=user,
        after={"source": source, "is_private": is_private, "lines": len(parsed.lines)},
    )
    db.flush()
    return meeting


@router.get("", response_model=list[MeetingOut])
def list_meetings(
    project_id: int | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> list[dict]:
    from ..services.dashboard import project_ids

    allowed = project_ids(db, user)
    stmt = select(Meeting).where(Meeting.project_id.in_(allowed)).order_by(Meeting.meeting_date.desc())
    if project_id:
        if project_id not in allowed:
            raise HTTPException(status_code=403, detail="You are not a member of this project")
        stmt = stmt.where(Meeting.project_id == project_id)
    if not is_manager(user):
        stmt = stmt.where(Meeting.is_private.is_(False))
    return [_serialize_meeting(db, meeting) for meeting in db.scalars(stmt).all()]


@router.post("", response_model=MeetingOut, status_code=201)
def create_meeting(
    payload: MeetingCreate,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    project = db.get(Project, payload.project_id)
    if project is None or project.organisation_id != user.organisation_id:
        raise HTTPException(status_code=404, detail="Project not found")
    from ..permissions import can_view_project

    if not can_view_project(db, user, project):
        raise HTTPException(status_code=403, detail="You are not a member of this project")
    if payload.is_private and not is_manager(user):
        raise HTTPException(status_code=403, detail="Only project managers can mark meetings private")
    if not payload.transcript_text:
        raise HTTPException(status_code=422, detail="transcript_text is required")
    meeting = _store_meeting(
        db,
        project=project,
        title=payload.title,
        meeting_date=_ensure_tz(payload.meeting_date),
        transcript_text=payload.transcript_text,
        source=payload.source,
        user=user,
        attendees=payload.attendees,
        is_private=payload.is_private,
    )
    db.commit()
    db.refresh(meeting)
    return _serialize_meeting(db, meeting)


@router.post("/upload", response_model=MeetingOut, status_code=201)
async def upload_meeting(
    project_id: int = Form(...),
    title: str = Form(...),
    meeting_date: str = Form(...),
    is_private: bool = Form(False),
    attendees: str = Form(""),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> dict:
    project = db.get(Project, project_id)
    if project is None or project.organisation_id != user.organisation_id:
        raise HTTPException(status_code=404, detail="Project not found")
    from ..permissions import can_view_project

    if not can_view_project(db, user, project):
        raise HTTPException(status_code=403, detail="You are not a member of this project")
    if is_private and not is_manager(user):
        raise HTTPException(status_code=403, detail="Only project managers can mark meetings private")

    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="Upload exceeds the 2 MB limit")
    filename = file.filename or "transcript.txt"
    suffix = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if suffix in AUDIO_EXTENSIONS:
        transcript_text = _transcribe_audio(content, filename)
    elif suffix in TEXT_EXTENSIONS or not suffix:
        try:
            transcript_text = content.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                transcript_text = content.decode("utf-16")
            except UnicodeDecodeError as exc:
                raise HTTPException(
                    status_code=415, detail="Transcript files must be UTF-8 or UTF-16 text."
                ) from exc
    else:
        raise HTTPException(
            status_code=415,
            detail=f"Unsupported file type '{suffix}'. Upload .txt, .vtt, .srt, .md or audio.",
        )

    meeting = _store_meeting(
        db,
        project=project,
        title=title,
        meeting_date=_parse_datetime(meeting_date),
        transcript_text=transcript_text,
        source="upload",
        user=user,
        attendees=[a.strip() for a in attendees.split(",") if a.strip()],
        original_filename=filename,
        is_private=is_private,
    )
    db.commit()
    db.refresh(meeting)
    return _serialize_meeting(db, meeting)


@router.get("/{meeting_id}", response_model=MeetingDetail)
def get_meeting(
    meeting_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    meeting = _authorize_meeting(db, user, meeting_id)
    data = _serialize_meeting(db, meeting)
    data["transcript_excerpt"] = (meeting.transcript_text or "")[:400]
    return data


@router.get("/{meeting_id}/transcript", response_model=TranscriptOut)
def get_transcript(
    meeting_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    meeting = _authorize_meeting(db, user, meeting_id)
    lines = db.scalars(
        select(TranscriptLine)
        .where(TranscriptLine.meeting_id == meeting.id)
        .order_by(TranscriptLine.line_number)
    ).all()
    return {
        "meeting_id": meeting.id,
        "is_private": meeting.is_private,
        "lines": [TranscriptLineOut.model_validate(line).model_dump() for line in lines],
    }


@router.patch("/{meeting_id}", response_model=MeetingOut)
def update_meeting(
    meeting_id: int,
    payload: MeetingUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> dict:
    meeting = _authorize_meeting(db, user, meeting_id)
    changes = payload.model_dump(exclude_unset=True)
    if "meeting_date" in changes and changes["meeting_date"]:
        changes["meeting_date"] = _ensure_tz(changes["meeting_date"])
    before = {"title": meeting.title, "is_private": meeting.is_private}
    for key, value in changes.items():
        setattr(meeting, key, value)
    if changes.get("is_private"):
        pending = db.scalars(
            select(AIDraft).where(
                AIDraft.meeting_id == meeting.id, AIDraft.status.in_(("pending", "edited"))
            )
        ).all()
        for draft in pending:
            draft.status = "superseded"
    history.record(
        db,
        entity_type="meeting",
        entity_id=meeting.id,
        action="meeting.updated",
        summary=f"Updated meeting '{meeting.title}'.",
        project_id=meeting.project_id,
        organisation_id=user.organisation_id,
        actor=user,
        before=before,
        after={k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in changes.items()},
    )
    db.commit()
    db.refresh(meeting)
    return _serialize_meeting(db, meeting)


@router.post("/{meeting_id}/analyze", response_model=AnalysisResultOut)
def analyze(
    meeting_id: int,
    payload: AnalysisRequest | None = None,
    db: Session = Depends(get_db),
    user: User = Depends(require_manager),
) -> dict:
    meeting = _authorize_meeting(db, user, meeting_id)
    project = db.get(Project, meeting.project_id)
    options = payload or AnalysisRequest()
    result = analysis.analyze_meeting(
        db,
        project,
        meeting,
        user,
        include_jira_github=options.include_jira_github,
        include_project_status=options.include_project_status,
    )
    db.commit()
    for draft in result["drafts"]:
        db.refresh(draft)
    return result


@router.get("/{meeting_id}/analysis", response_model=dict)
def meeting_analysis(
    meeting_id: int, db: Session = Depends(get_db), user: User = Depends(get_current_user)
) -> dict:
    meeting = _authorize_meeting(db, user, meeting_id)
    if not is_manager(user):
        raise HTTPException(status_code=403, detail="AI drafts are only visible to project managers")
    drafts = db.scalars(
        select(AIDraft)
        .where(AIDraft.meeting_id == meeting.id, AIDraft.status != "superseded")
        .order_by(AIDraft.created_at.desc())
    ).all()
    grouped: dict[str, list] = {}
    for draft in drafts:
        grouped.setdefault(draft.draft_type, []).append(DraftOut.model_validate(draft).model_dump())
    return {
        "meeting": _serialize_meeting(db, meeting),
        "engine": meeting.analysis_engine,
        "drafts": [DraftOut.model_validate(draft).model_dump() for draft in drafts],
        "grouped": grouped,
        "counts": {key: len(value) for key, value in grouped.items()},
    }


def _parse_datetime(value: str) -> datetime:
    cleaned = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(cleaned)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail="meeting_date must be an ISO-8601 date/time") from exc
    return _ensure_tz(parsed)


def _ensure_tz(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def _transcribe_audio(content: bytes, filename: str) -> str:
    if not settings.openai_api_key or settings.ai_provider != "openai":
        raise HTTPException(
            status_code=415,
            detail=(
                "Audio transcription is not configured. Set AI_PROVIDER=openai and OPENAI_API_KEY, "
                "or upload a .txt/.vtt/.srt transcript instead."
            ),
        )
    try:
        response = httpx.post(
            f"{settings.openai_base_url.rstrip('/')}/audio/transcriptions",
            headers={"Authorization": f"Bearer {settings.openai_api_key}"},
            files={"file": (filename, content)},
            data={"model": "whisper-1", "response_format": "vtt"},
            timeout=180,
        )
        response.raise_for_status()
    except httpx.HTTPError as exc:
        logger.warning("Audio transcription failed: %s", exc)
        raise HTTPException(status_code=502, detail="Audio transcription provider failed.") from exc
    return response.text
