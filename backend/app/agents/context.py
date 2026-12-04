"""Plain-dict analysis context shared by all agents (no ORM objects leak in)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import ActionItem, GitHubActivity, JiraIssue, Meeting, Project, ProjectMember, Risk, TranscriptLine, User


def member_dicts(db: Session, project_id: int) -> list[dict]:
    rows = db.execute(
        select(ProjectMember, User)
        .join(User, ProjectMember.user_id == User.id)
        .where(ProjectMember.project_id == project_id)
    ).all()
    members = []
    for membership, user in rows:
        members.append(
            {
                "id": user.id,
                "name": user.full_name,
                "email": user.email,
                "project_role": membership.project_role,
            }
        )
    return members


def line_dicts(db: Session, meeting_id: int) -> list[dict]:
    rows = db.scalars(
        select(TranscriptLine)
        .where(TranscriptLine.meeting_id == meeting_id)
        .order_by(TranscriptLine.line_number)
    ).all()
    return [
        {
            "id": line.id,
            "line_number": line.line_number,
            "speaker": line.speaker,
            "timestamp_label": line.timestamp_label,
            "timestamp_seconds": line.timestamp_seconds,
            "text": line.text,
        }
        for line in rows
    ]


def build_context(db: Session, project: Project, meeting: Meeting, lines: list[dict]) -> dict:
    jira_issues = db.scalars(
        select(JiraIssue).where(JiraIssue.project_id == project.id).order_by(JiraIssue.issue_key)
    ).all()
    activity = db.scalars(
        select(GitHubActivity)
        .where(GitHubActivity.project_id == project.id)
        .order_by(GitHubActivity.occurred_at.desc())
        .limit(60)
    ).all()
    risks = db.scalars(select(Risk).where(Risk.project_id == project.id)).all()
    tasks = db.scalars(select(ActionItem).where(ActionItem.project_id == project.id)).all()

    return {
        "project": {
            "id": project.id,
            "name": project.name,
            "key": project.key,
            "scope_statement": project.scope_statement,
            "target_date": project.target_date.isoformat() if project.target_date else None,
            "jira_project_key": project.jira_project_key,
        },
        "meeting": {
            "id": meeting.id,
            "title": meeting.title,
            "meeting_date": meeting.meeting_date.date().isoformat(),
            "attendees": meeting.attendees or [],
        },
        "lines": lines,
        "members": member_dicts(db, project.id),
        "jira_issues": [
            {
                "id": issue.id,
                "issue_key": issue.issue_key,
                "summary": issue.summary,
                "description": issue.description or "",
                "status": issue.status,
                "assignee": issue.assignee,
            }
            for issue in jira_issues
        ],
        "github_activity": [
            {
                "id": item.id,
                "kind": item.kind,
                "external_id": item.external_id,
                "title": item.title,
                "author": item.author,
                "branch": item.branch,
                "url": item.url,
                "state": item.state,
                "matched_jira_key": item.matched_jira_key,
                "match_confidence": item.match_confidence,
                "match_status": item.match_status,
                "occurred_at": item.occurred_at.isoformat(),
            }
            for item in activity
        ],
        "existing_risks": [
            {
                "id": risk.id,
                "kind": risk.kind,
                "title": risk.title,
                "fingerprint": risk.fingerprint,
                "status": risk.status,
            }
            for risk in risks
        ],
        "tasks": [
            {
                "id": task.id,
                "title": task.title,
                "status": task.status,
                "due_date": task.due_date.isoformat() if task.due_date else None,
                "owner_user_id": task.owner_user_id,
                "jira_issue_key": task.jira_issue_key,
            }
            for task in tasks
        ],
    }
