"""Meeting analysis pipeline: sync -> LangGraph agents -> validated drafts."""

from __future__ import annotations

import hashlib
import logging
import uuid

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents import orchestrator
from ..agents.context import build_context, line_dicts
from ..models import AIDraft, Meeting, Project, User
from ..security import new_idempotency_key
from . import history
from .integrations import GitHubAdapter, IntegrationError, JiraAdapter
from .sync import sync_github, sync_jira

logger = logging.getLogger("pm_agent.analysis")


def analyze_meeting(
    db: Session,
    project: Project,
    meeting: Meeting,
    actor: User,
    *,
    include_jira_github: bool = True,
    include_project_status: bool = True,
) -> dict:
    if meeting.is_private:
        # Private meetings are never processed by any agent or LLM provider.
        raise HTTPException(
            status_code=409,
            detail=(
                "This meeting is private. Private meetings are excluded from AI processing "
                "and no transcript content is sent to any model provider."
            ),
        )

    warnings: list[str] = []
    if include_jira_github:
        for provider, adapter_cls, sync_fn in (
            ("Jira", JiraAdapter, sync_jira),
            ("GitHub", GitHubAdapter, sync_github),
        ):
            try:
                sync_fn(db, project, actor)
            except IntegrationError as exc:
                warnings.append(f"{provider} sync skipped: {exc}")
            except Exception as exc:  # noqa: BLE001 - never block analysis on a connector
                logger.warning("%s sync failed: %s", provider, exc)
                warnings.append(f"{provider} sync failed: {exc}")

    lines = line_dicts(db, meeting.id)
    if not lines:
        raise HTTPException(status_code=422, detail="This meeting has no parsed transcript lines.")

    context = build_context(db, project, meeting, lines)
    result = orchestrator.run_analysis(
        context,
        include_jira_github=include_jira_github,
        include_project_status=include_project_status,
    )

    superseded = db.scalars(
        select(AIDraft).where(AIDraft.meeting_id == meeting.id, AIDraft.status.in_(("pending", "edited")))
    ).all()
    for old in superseded:
        old.status = "superseded"

    created: list[AIDraft] = []
    for item in result["drafts"]:
        digest = hashlib.sha1(
            f"{item['draft_type']}|{item['title']}|{item.get('evidence_quote', '')}".encode()
        ).hexdigest()[:10]
        draft = AIDraft(
            project_id=project.id,
            meeting_id=meeting.id,
            agent=item["agent"],
            draft_type=item["draft_type"],
            title=item["title"][:240],
            payload=item["payload"],
            status="pending",
            confidence=float(item.get("confidence", 0.5)),
            evidence_line_ids=item.get("evidence_line_ids") or [],
            evidence_quote=item.get("evidence_quote") or None,
            validation_notes=item.get("validation_notes") or [],
            analysis_engine=item.get("analysis_engine") or result["engine"],
            idempotency_key=f"draft_{meeting.id}_{digest}_{uuid.uuid4().hex[:8]}",
        )
        db.add(draft)
        created.append(draft)

    meeting.status = "analyzed"
    meeting.analyzed_at = meeting.analyzed_at or _now()
    meeting.analysis_engine = result["engine"]
    meeting.duration_minutes = meeting.duration_minutes or _duration(lines)

    history.record(
        db,
        entity_type="meeting",
        entity_id=meeting.id,
        action="meeting.analyzed",
        summary=(
            f"AI analysis produced {len(created)} draft(s) using {result['engine']} "
            f"({result['orchestration']} orchestration)."
        ),
        project_id=project.id,
        organisation_id=project.organisation_id,
        actor=actor,
        source="ai",
        after={
            "drafts": len(created),
            "validation": result["validation"],
            "warnings": warnings,
        },
    )
    db.flush()

    return {
        "meeting_id": meeting.id,
        "engine": result["engine"],
        "orchestration": result["orchestration"],
        "drafts_created": len(created),
        "validation": result["validation"],
        "warnings": warnings,
        "drafts": created,
    }


def _now():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc)


def _duration(lines: list[dict]) -> int | None:
    stamps = [line.get("timestamp_seconds") for line in lines if line.get("timestamp_seconds")]
    if not stamps:
        return None
    return max(1, round(max(stamps) / 60))
