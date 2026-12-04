"""Human approval workflow.

No entity is written and no notification is sent until a project manager
approves a draft. Applying a draft is idempotent: retries reuse the recorded
integration operation and the source draft id prevents duplicate records.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..agents.evidence import find_evidence
from ..models import (
    ActionItem,
    AIDraft,
    ApprovalRecord,
    Decision,
    IntegrationOperation,
    JiraIssue,
    Meeting,
    Project,
    ProjectMember,
    Risk,
    ScopeChangeRequest,
    User,
)
from ..schemas_ai import validate_payload
from ..services import notifications
from . import history
from .integrations import IntegrationError, JiraAdapter
from .integrations.base import project_jira_key, utcnow

logger = logging.getLogger("pm_agent.approval")

EVIDENCE_REQUIRED = {"meeting_summary", "decision", "action_item", "risk", "scope_change"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _validated_payload(db: Session, draft: AIDraft) -> dict:
    try:
        payload = validate_payload(draft.draft_type, draft.payload).model_dump(mode="json")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=422, detail=f"Draft payload failed validation: {exc}")

    if draft.draft_type in EVIDENCE_REQUIRED:
        meeting = db.get(Meeting, draft.meeting_id) if draft.meeting_id else None
        if meeting is None:
            raise HTTPException(status_code=422, detail="Draft is not linked to a meeting transcript.")
        from ..agents.context import line_dicts

        lines = line_dicts(db, meeting.id)
        quote = payload.get("evidence_quote") or draft.evidence_quote or ""
        found, ids = find_evidence(lines, quote)
        if not found:
            raise HTTPException(
                status_code=422,
                detail=(
                    "The evidence quote for this draft could not be found in the transcript. "
                    "Re-run the analysis or correct the evidence before approving."
                ),
            )
        payload["evidence_quote"] = quote
        payload["evidence_line_ids"] = ids
        draft.evidence_line_ids = ids
    return payload


def _idempotent(db: Session, key: str, provider: str, operation: str, call, *args, **kwargs) -> dict:
    existing = db.scalar(select(IntegrationOperation).where(IntegrationOperation.idempotency_key == key))
    if existing is not None:
        return existing.result or {}
    result = call(*args, **kwargs)
    db.add(
        IntegrationOperation(
            idempotency_key=key,
            provider=provider,
            operation=operation,
            result=result,
        )
    )
    db.flush()
    return result


def apply_draft(db: Session, draft: AIDraft, reviewer: User, note: str | None = None) -> AIDraft:
    if draft.status == "approved":
        return draft  # idempotent: never apply twice
    if draft.status not in ("pending", "edited", "failed"):
        raise HTTPException(status_code=409, detail=f"Draft is '{draft.status}' and cannot be approved.")

    project = db.get(Project, draft.project_id)
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found")

    payload = _validated_payload(db, draft)
    previous_status = draft.status

    try:
        entity_type, entity_id = _apply_by_type(db, draft, project, payload, reviewer)
    except IntegrationError as exc:
        _fail(db, draft, reviewer, note, str(exc))
        raise HTTPException(
            status_code=502,
            detail={
                "message": f"Integration failure: {exc}",
                "draft_id": draft.id,
                "retry_available": True,
            },
        )
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        logger.exception("Draft application failed")
        _fail(db, draft, reviewer, note, str(exc))
        raise HTTPException(
            status_code=500,
            detail={"message": f"Could not apply draft: {exc}", "draft_id": draft.id, "retry_available": True},
        )

    draft.status = "approved"
    draft.payload = payload
    draft.reviewed_by = reviewer.id
    draft.reviewed_at = _now()
    draft.review_note = note
    draft.applied_entity_type = entity_type
    draft.applied_entity_id = entity_id
    draft.applied_at = _now()
    draft.error = None

    db.add(
        ApprovalRecord(
            draft_id=draft.id,
            approver_id=reviewer.id,
            action="approve_edited" if previous_status == "edited" else "approve",
            before={"payload": payload} if previous_status == "edited" else None,
            after={"entity_type": entity_type, "entity_id": entity_id},
            note=note,
        )
    )
    history.record(
        db,
        entity_type=entity_type,
        entity_id=entity_id,
        action=f"draft.approved.{draft.draft_type}",
        summary=f"Approved '{draft.title}' and applied it as {entity_type} #{entity_id}.",
        project_id=project.id,
        organisation_id=project.organisation_id,
        actor=reviewer,
        before={"draft_status": previous_status},
        after={"draft_id": draft.id, "draft_type": draft.draft_type},
        source="human",
    )
    _notify_affected(db, draft, project, payload)
    db.flush()
    return draft


def reject_draft(db: Session, draft: AIDraft, reviewer: User, note: str | None = None) -> AIDraft:
    if draft.status == "rejected":
        return draft
    if draft.status == "approved":
        raise HTTPException(status_code=409, detail="An approved draft cannot be rejected.")
    draft.status = "rejected"
    draft.reviewed_by = reviewer.id
    draft.reviewed_at = _now()
    draft.review_note = note
    db.add(
        ApprovalRecord(
            draft_id=draft.id,
            approver_id=reviewer.id,
            action="reject",
            note=note,
        )
    )
    project = db.get(Project, draft.project_id)
    history.record(
        db,
        entity_type="ai_draft",
        entity_id=draft.id,
        action="draft.rejected",
        summary=f"Rejected AI draft '{draft.title}'. Nothing was written to Jira or GitHub.",
        project_id=draft.project_id,
        organisation_id=project.organisation_id if project else None,
        actor=reviewer,
        after={"draft_type": draft.draft_type},
        source="human",
    )
    db.flush()
    return draft


def edit_draft(
    db: Session,
    draft: AIDraft,
    editor: User,
    *,
    payload: dict | None,
    title: str | None,
    note: str | None,
) -> AIDraft:
    if draft.status not in ("pending", "edited"):
        raise HTTPException(status_code=409, detail="Only pending drafts can be edited.")
    merged = {**draft.payload, **(payload or {})}
    try:
        validated = validate_payload(draft.draft_type, merged).model_dump(mode="json")
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=422, detail=f"Edited payload is invalid: {exc}")
    before = {"title": draft.title, "payload": draft.payload}
    draft.payload = validated
    if title:
        draft.title = title[:240]
    draft.status = "edited"
    draft.review_note = note
    db.add(
        ApprovalRecord(
            draft_id=draft.id,
            approver_id=editor.id,
            action="edit",
            before=before,
            after={"title": draft.title, "payload": validated},
            note=note,
        )
    )
    project = db.get(Project, draft.project_id)
    history.record(
        db,
        entity_type="ai_draft",
        entity_id=draft.id,
        action="draft.edited",
        summary=f"Edited AI draft '{draft.title}' before approval.",
        project_id=draft.project_id,
        organisation_id=project.organisation_id if project else None,
        actor=editor,
        before=before,
        after={"title": draft.title, "payload": validated},
        source="human",
    )
    db.flush()
    return draft


# --- apply handlers --------------------------------------------------------
def _apply_by_type(
    db: Session, draft: AIDraft, project: Project, payload: dict, reviewer: User
) -> tuple[str, int]:
    if draft.draft_type == "meeting_summary":
        return "meeting_summary", _apply_summary(db, draft, payload)
    if draft.draft_type == "decision":
        decision = _create_decision(db, draft, payload)
        return "decision", decision.id
    if draft.draft_type == "action_item":
        item = _apply_action_item(db, draft, project, payload)
        return "action_item", item.id
    if draft.draft_type == "risk":
        risk = _apply_risk(db, draft, project, payload)
        return "risk", risk.id
    if draft.draft_type == "scope_change":
        request = _apply_scope(db, draft, project, payload)
        return "scope_change", request.id
    if draft.draft_type == "jira_status":
        return "jira_issue", _apply_jira_status(db, draft, project, payload)
    if draft.draft_type == "project_status":
        project.health = payload.get("health", project.health)
        return "project_status", project.id
    raise HTTPException(status_code=422, detail=f"Unsupported draft type: {draft.draft_type}")


def _apply_summary(db: Session, draft: AIDraft, payload: dict) -> int:
    meeting_id = draft.meeting_id
    created = 0
    for decision in payload.get("decisions", []):
        existing = db.scalar(
            select(Decision).where(
                Decision.meeting_id == meeting_id, Decision.text == decision.get("text")
            )
        )
        if existing:
            continue
        evidence_ids = decision.get("evidence_line_ids") or draft.evidence_line_ids or []
        db.add(
            Decision(
                project_id=draft.project_id,
                meeting_id=meeting_id,
                text=decision.get("text", ""),
                rationale=decision.get("rationale"),
                evidence_quote=decision.get("evidence_quote"),
                evidence_line_ids=evidence_ids,
                source_draft_id=draft.id,
            )
        )
        created += 1
    meeting = db.get(Meeting, meeting_id) if meeting_id else None
    if meeting:
        meeting.status = "approved"
    return meeting_id or draft.project_id


def _create_decision(db: Session, draft: AIDraft, payload: dict) -> Decision:
    decision = Decision(
        project_id=draft.project_id,
        meeting_id=draft.meeting_id,
        text=payload.get("text", draft.title),
        rationale=payload.get("rationale"),
        evidence_quote=payload.get("evidence_quote") or draft.evidence_quote,
        evidence_line_ids=payload.get("evidence_line_ids") or draft.evidence_line_ids or [],
        source_draft_id=draft.id,
    )
    db.add(decision)
    db.flush()
    return decision


def _apply_action_item(db: Session, draft: AIDraft, project: Project, payload: dict) -> ActionItem:
    existing = db.scalar(select(ActionItem).where(ActionItem.source_draft_id == draft.id))
    if existing:
        return existing

    owner_id = payload.get("owner_user_id")
    if owner_id is not None:
        membership = db.scalar(
            select(ProjectMember).where(
                ProjectMember.project_id == project.id, ProjectMember.user_id == owner_id
            )
        )
        if membership is None:
            raise HTTPException(
                status_code=422,
                detail="The selected owner is not a member of this project. Add them to the project first.",
            )

    jira_key = payload.get("jira_issue_key")
    jira_url = None
    if jira_key:
        issue = db.scalar(
            select(JiraIssue).where(
                JiraIssue.project_id == project.id, JiraIssue.issue_key == jira_key
            )
        )
        if issue is not None:
            jira_url = issue.url
    elif project_jira_key(project):
        adapter = JiraAdapter(db, project)
        result = _idempotent(
            db,
            f"jira_create_draft_{draft.id}",
            "jira",
            "create_issue",
            adapter.create_issue,
            summary=payload["title"],
            description=(
                f"{payload.get('description') or payload['title']}\n\n"
                f"Approved from meeting draft #{draft.id} by {payload.get('_approver', 'project manager')}."
            ),
        )
        jira_key = result.get("issue_key")
        jira_url = result.get("url")

    item = ActionItem(
        project_id=project.id,
        meeting_id=draft.meeting_id,
        title=payload["title"][:240],
        description=payload.get("description"),
        owner_user_id=owner_id,
        owner_name_raw=payload.get("owner_name"),
        owner_confirmed=bool(payload.get("owner_confirmed")),
        due_date=_parse_date(payload.get("due_date")),
        due_date_source=payload.get("due_date_source", "missing"),
        priority=payload.get("priority", "medium"),
        jira_issue_key=jira_key,
        evidence_quote=payload.get("evidence_quote") or draft.evidence_quote,
        evidence_line_ids=payload.get("evidence_line_ids") or draft.evidence_line_ids or [],
        source_draft_id=draft.id,
    )
    db.add(item)
    db.flush()
    if jira_url and jira_key:
        issue = db.scalar(
            select(JiraIssue).where(
                JiraIssue.project_id == project.id, JiraIssue.issue_key == jira_key
            )
        )
        if issue:
            issue.url = jira_url
    return item


def _apply_risk(db: Session, draft: AIDraft, project: Project, payload: dict) -> Risk:
    from ..agents.heuristics import fingerprint_for

    fingerprint = fingerprint_for(payload.get("kind", "risk"), payload.get("title", ""))
    target = None
    if payload.get("update_of"):
        target = db.get(Risk, int(payload["update_of"]))
    if target is None:
        target = db.scalar(
            select(Risk).where(Risk.project_id == project.id, Risk.fingerprint == fingerprint)
        )
    if target is not None:
        target.kind = payload.get("kind", target.kind)
        target.title = payload.get("title", target.title)
        target.description = payload.get("description", target.description)
        target.severity = payload.get("severity", target.severity)
        target.likelihood = payload.get("likelihood", target.likelihood)
        target.evidence_quote = payload.get("evidence_quote") or draft.evidence_quote
        target.evidence_line_ids = payload.get("evidence_line_ids") or draft.evidence_line_ids or []
        target.source_draft_id = draft.id
        target.status = "open"
        db.flush()
        return target

    risk = Risk(
        project_id=project.id,
        meeting_id=draft.meeting_id,
        kind=payload.get("kind", "risk"),
        title=payload["title"][:240],
        description=payload.get("description"),
        severity=payload.get("severity", "medium"),
        likelihood=payload.get("likelihood", "medium"),
        owner_name_raw=payload.get("owner_name"),
        evidence_quote=payload.get("evidence_quote") or draft.evidence_quote,
        evidence_line_ids=payload.get("evidence_line_ids") or draft.evidence_line_ids or [],
        fingerprint=fingerprint,
        source_draft_id=draft.id,
    )
    db.add(risk)
    db.flush()
    return risk


def _apply_scope(db: Session, draft: AIDraft, project: Project, payload: dict) -> ScopeChangeRequest:
    existing = db.scalar(
        select(ScopeChangeRequest).where(ScopeChangeRequest.source_draft_id == draft.id)
    )
    if existing:
        return existing
    request = ScopeChangeRequest(
        project_id=project.id,
        meeting_id=draft.meeting_id,
        title=payload["title"][:240],
        description=payload.get("description"),
        transcript_quote=payload.get("transcript_quote"),
        impact_assessment=payload.get("impact_assessment"),
        impact_supported=bool(payload.get("impact_supported")),
        status="proposed",
        evidence_line_ids=payload.get("evidence_line_ids") or draft.evidence_line_ids or [],
        source_draft_id=draft.id,
    )
    db.add(request)
    db.flush()
    return request


def _apply_jira_status(db: Session, draft: AIDraft, project: Project, payload: dict) -> int:
    issue_key = payload.get("issue_key")
    proposed = payload.get("proposed_status") or ""
    issue = db.scalar(
        select(JiraIssue).where(JiraIssue.project_id == project.id, JiraIssue.issue_key == issue_key)
    )
    if issue is None:
        raise IntegrationError(
            f"{issue_key} is not in the synced issue cache. Sync Jira before approving this draft."
        )
    if proposed and proposed.lower() not in ("no change", "needs verification"):
        adapter = JiraAdapter(db, project)
        _idempotent(
            db,
            f"jira_status_draft_{draft.id}",
            "jira",
            "update_status",
            adapter.update_status,
            issue_key,
            proposed,
        )
        issue.status = proposed
    elif proposed.lower() == "needs verification":
        issue.description = (issue.description or "") + "\n\n[Needs human verification: reported progress does not match code activity.]"
    return issue.id


def _fail(db: Session, draft: AIDraft, reviewer: User, note: str | None, error: str) -> None:
    draft.status = "failed"
    draft.error = error[:2000]
    draft.reviewed_by = reviewer.id
    draft.reviewed_at = _now()
    draft.review_note = note
    project = db.get(Project, draft.project_id)
    history.record(
        db,
        entity_type="ai_draft",
        entity_id=draft.id,
        action="draft.apply_failed",
        summary=f"Applying '{draft.title}' failed: {error[:300]}",
        project_id=draft.project_id,
        organisation_id=project.organisation_id if project else None,
        actor=reviewer,
        source="system",
    )
    db.commit()


def _notify_affected(db: Session, draft: AIDraft, project: Project, payload: dict) -> None:
    if draft.draft_type == "action_item":
        owner_id = payload.get("owner_user_id")
        if owner_id:
            item = db.scalar(select(ActionItem).where(ActionItem.source_draft_id == draft.id))
            due = item.due_date.isoformat() if item and item.due_date else "no due date"
            notifications.notify(
                db,
                owner_id,
                title=f"New approved action item: {payload.get('title')}",
                body=(
                    f"Approved by a project manager for {project.name}. Due: {due}. "
                    f"Jira: {item.jira_issue_key if item and item.jira_issue_key else 'not linked'}."
                ),
                kind="action_item",
                project_id=project.id,
                draft_id=draft.id,
                dedupe_key=f"action_item_owner_{draft.id}",
            )
    elif draft.draft_type == "scope_change":
        for manager in notifications.managers_for_project(db, project.id, project.organisation_id):
            notifications.notify(
                db,
                manager.id,
                title=f"Scope change request logged: {payload.get('title')}",
                body=f"Review the impact assessment for {project.name}.",
                kind="scope_change",
                project_id=project.id,
                draft_id=draft.id,
                dedupe_key=f"scope_manager_{draft.id}_{manager.id}",
            )
    elif draft.draft_type == "project_status":
        sponsors = db.scalars(
            select(User)
            .join(ProjectMember, ProjectMember.user_id == User.id)
            .where(ProjectMember.project_id == project.id, User.role == "sponsor")
        ).all()
        for sponsor in sponsors:
            notifications.notify(
                db,
                sponsor.id,
                title=f"Project status update: {project.name}",
                body=payload.get("summary"),
                kind="status_report",
                project_id=project.id,
                draft_id=draft.id,
                dedupe_key=f"status_sponsor_{draft.id}_{sponsor.id}",
            )


def _parse_date(value):
    from datetime import date

    if not value:
        return None
    if isinstance(value, date):
        return value
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None
