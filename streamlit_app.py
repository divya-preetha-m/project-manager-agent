"""Streamlit front end for the AI Project Manager Agent.

Run locally:
    streamlit run streamlit_app.py

On Streamlit Community Cloud this file is the main file path. It imports the
backend package in-process, so the SQLAlchemy session, RBAC rules, private
meeting exclusion, evidence validation and the approval engine are exactly the
code the FastAPI service uses. No Jira write and no notification happens
without an approval click in this UI.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pandas as pd
import streamlit as st
from fastapi import HTTPException
from sqlalchemy import select

from app import permissions
from app.agents.context import line_dicts
from app.config import settings
from app.database import init_db, session_scope
from app.models import AIDraft, ChangeHistory, Integration, JiraIssue, Meeting, Project, User
from app.security import verify_password
from app.seed import seed_if_empty
from app.services import analysis as analysis_service
from app.services import approval as approval_service
from app.services import dashboard as dashboard_service

DEMO_PASSWORD = "demo1234"
REVIEW_STATUSES = ("pending", "edited")


@st.cache_resource(show_spinner="Preparing the database…")
def bootstrap() -> bool:
    """Create the schema and seed the demo organisation once per process."""
    init_db()
    if settings.seed_demo_data:
        with session_scope() as db:
            seed_if_empty(db)
    return True


def signed_in_user() -> dict | None:
    return st.session_state.get("user")


def _as_user(db):
    """Re-attach the signed-in user to the current session."""
    identity = signed_in_user()
    return db.get(User, identity["id"]) if identity else None


def _detail(exc: HTTPException) -> str:
    detail = exc.detail
    if isinstance(detail, dict):
        return str(detail.get("message") or detail)
    return str(detail)


# --- sign in ---------------------------------------------------------------
def sign_in() -> None:
    st.title("AI Project Manager Agent")
    st.caption(
        "Meeting transcripts become evidence-backed drafts. Nothing is written to Jira and no one "
        "is notified until a project manager approves the draft."
    )
    with session_scope() as db:
        accounts = {
            f"{user.full_name} — {user.role.replace('_', ' ')} ({user.email})": user.email
            for user in db.scalars(
                select(User).where(User.is_active.is_(True)).order_by(User.role, User.full_name)
            ).all()
        }

    with st.form("sign-in"):
        label = st.selectbox("Demo account", list(accounts) or ["no seeded users"])
        password = st.text_input("Password", type="password", help=f"Demo password: {DEMO_PASSWORD}")
        submitted = st.form_submit_button("Sign in", type="primary")

    if not submitted:
        return
    email = accounts.get(label)
    identity = None
    with session_scope() as db:
        user = db.scalar(select(User).where(User.email == email)) if email else None
        if user is not None and verify_password(password, user.hashed_password):
            identity = {
                "id": user.id,
                "full_name": user.full_name,
                "email": user.email,
                "role": user.role,
            }
    if identity is None:
        st.error("Incorrect password for that demo account.")
        return
    st.session_state.user = identity
    st.rerun()


# --- dashboard -------------------------------------------------------------
def view_dashboard() -> None:
    with session_scope() as db:
        user = _as_user(db)
        data = dashboard_service.build_dashboard(db, user)
        stats = data["stats"]
        project_rows = [
            {
                "Key": card["key"],
                "Project": card["name"],
                "Health": card["health"],
                "Progress %": card["progress_percent"],
                "Open items": card["open_action_items"],
                "Overdue": card["overdue_action_items"],
                "Pending drafts": card["pending_drafts"],
            }
            for card in data["projects"]
        ]
        alerts = [
            {"severity": alert.severity, "title": alert.title, "detail": alert.detail}
            for alert in data["alerts"]
        ]
        meeting_rows = [
            {
                "Meeting": meeting.title,
                "Date": meeting.meeting_date.strftime("%Y-%m-%d"),
                "Status": meeting.status,
                "Engine": meeting.analysis_engine or "—",
            }
            for meeting in data["recent_meetings"]
        ]

    columns = st.columns(4)
    columns[0].metric("Projects", stats["total_projects"])
    columns[1].metric("Active tasks", stats["active_tasks"])
    columns[2].metric("Awaiting approval", stats["pending_approvals"])
    columns[3].metric("Overdue", stats["overdue_tasks"])

    columns = st.columns(4)
    columns[0].metric("Completed", stats["completed_tasks"])
    columns[1].metric("Due this week", stats["tasks_due_this_week"])
    columns[2].metric("Open risks", stats["open_risks"])
    columns[3].metric("Scope changes", stats["scope_changes"])

    if alerts:
        st.subheader("Alerts")
        for alert in alerts[:6]:
            text = f"**{alert['title']}** — {alert['detail']}"
            if alert["severity"] == "critical":
                st.error(text)
            elif alert["severity"] == "high":
                st.warning(text)
            else:
                st.info(text)

    st.subheader("Projects")
    if project_rows:
        st.dataframe(pd.DataFrame(project_rows), hide_index=True, width="stretch")
    else:
        st.info("No project is visible to this account.")

    st.subheader("Recent meetings")
    if meeting_rows:
        st.dataframe(pd.DataFrame(meeting_rows), hide_index=True, width="stretch")
    else:
        st.caption("No meetings yet.")


# --- meetings and analysis -------------------------------------------------
def view_meetings() -> None:
    with session_scope() as db:
        user = _as_user(db)
        project_ids = dashboard_service.project_ids(db, user)
        if not project_ids:
            st.info("No project is visible to this account.")
            return
        query = select(Meeting).where(Meeting.project_id.in_(project_ids))
        if not permissions.is_manager(user):
            query = query.where(Meeting.is_private.is_(False))
        meetings = db.scalars(query.order_by(Meeting.meeting_date.desc())).all()
        project_keys = {
            project.id: f"{project.key} · {project.name}"
            for project in db.scalars(select(Project).where(Project.id.in_(project_ids))).all()
        }
        options = {
            (
                f"{meeting.title} · {meeting.meeting_date.strftime('%Y-%m-%d')} · "
                f"{project_keys.get(meeting.project_id, meeting.project_id)}"
                + (" · private" if meeting.is_private else "")
            ): meeting.id
            for meeting in meetings
        }
        private_note = (
            "Private meetings are excluded from AI processing."
            if permissions.is_manager(user)
            else "Private meetings are not listed for this role."
        )

    st.caption(private_note)
    if not options:
        st.info("No meetings available. Upload a transcript through the API (`POST /api/meetings`).")
        return

    label = st.selectbox("Meeting", list(options))
    meeting_id = options[label]

    with session_scope() as db:
        meeting = db.get(Meeting, meeting_id)
        line_count = len(line_dicts(db, meeting_id))
        summary = {
            "Status": meeting.status,
            "Engine": meeting.analysis_engine or "—",
            "Source": meeting.source,
            "Attendees": ", ".join(meeting.attendees or []) or "—",
            "Transcript lines": line_count,
        }
    st.table(pd.DataFrame([summary]))

    if st.button("Run the agent pipeline", type="primary"):
        try:
            with session_scope() as db:
                project = db.get(Project, db.get(Meeting, meeting_id).project_id)
                meeting = db.get(Meeting, meeting_id)
                result = analysis_service.analyze_meeting(db, project, meeting, _as_user(db))
                st.session_state["last_analysis"] = {
                    "meeting": meeting.title,
                    "drafts_created": result["drafts_created"],
                    "engine": result["engine"],
                    "orchestration": result["orchestration"],
                    "validation": result["validation"],
                    "warnings": result["warnings"],
                }
        except HTTPException as exc:
            st.error(_detail(exc))
            return
        st.rerun()

    result = st.session_state.get("last_analysis")
    if result and result.get("meeting") == label.split(" · ")[0]:
        st.success(
            f"{result['drafts_created']} draft(s) created with the {result['engine']} engine "
            f"({result['orchestration']} orchestration). Nothing is applied yet — review them in "
            "the Review queue."
        )
        validation = result.get("validation") or {}
        if validation:
            st.caption(
                f"Evidence validation: {validation.get('accepted', 0)} accepted, "
                f"{validation.get('rejected', 0)} rejected."
            )
        for warning in result.get("warnings") or []:
            st.warning(warning)


# --- review queue ----------------------------------------------------------
def _queue_rows(user_id: int) -> list[dict]:
    with session_scope() as db:
        user = db.get(User, user_id)
        if not permissions.can_approve(user):
            return []
        project_ids = dashboard_service.project_ids(db, user)
        if not project_ids:
            return []
        drafts = db.scalars(
            select(AIDraft)
            .where(AIDraft.project_id.in_(project_ids), AIDraft.status.in_(REVIEW_STATUSES))
            .order_by(AIDraft.created_at)
        ).all()
        project_keys = {
            project.id: project.key
            for project in db.scalars(select(Project).where(Project.id.in_(project_ids))).all()
        }
        return [
            {
                "id": draft.id,
                "project": project_keys.get(draft.project_id, "—"),
                "type": draft.draft_type,
                "title": draft.title,
                "confidence": round(draft.confidence, 2),
                "status": draft.status,
                "agent": draft.agent,
                "evidence": bool(draft.evidence_quote),
            }
            for draft in drafts
        ]


def _review(draft_id: int, *, approve: bool, note: str) -> None:
    label = "Approved" if approve else "Rejected"
    try:
        with session_scope() as db:
            draft = db.get(AIDraft, draft_id)
            if draft is None:
                st.error("That draft no longer exists.")
                return
            if approve:
                approval_service.apply_draft(db, draft, _as_user(db), note or None)
                outcome = f"{label} and applied as {draft.applied_entity_type} #{draft.applied_entity_id}."
            else:
                approval_service.reject_draft(db, draft, _as_user(db), note or None)
                outcome = f"{label}. Nothing was written to Jira or GitHub."
    except HTTPException as exc:
        st.error(_detail(exc))
        return
    st.session_state["review_flash"] = outcome
    st.rerun()


def view_review_queue() -> None:
    identity = signed_in_user()
    rows = _queue_rows(identity["id"])
    if not rows and identity["role"] not in ("project_manager", "admin"):
        st.info(
            "Only project managers and admins can review AI drafts. Sign in as the project manager "
            "to exercise the approval gate."
        )
        return

    flash = st.session_state.pop("review_flash", None)
    if flash:
        st.success(flash)

    if not rows:
        st.info("The review queue is empty. Run the agent pipeline on a meeting first.")
        return

    st.caption(
        f"{len(rows)} draft(s) awaiting review. Approving a draft is the only path to a Jira write."
    )
    st.dataframe(
        pd.DataFrame(rows)[["project", "type", "title", "confidence", "status", "evidence"]],
        hide_index=True,
        width="stretch",
    )

    labels = {f"#{row['id']} · {row['type']} · {row['title']}": row["id"] for row in rows}
    selected = st.selectbox("Draft", list(labels))
    draft_id = labels[selected]

    with session_scope() as db:
        draft = db.get(AIDraft, draft_id)
        project = db.get(Project, draft.project_id)
        payload = dict(draft.payload or {})
        evidence_ids = list(draft.evidence_line_ids or [])
        lines = line_dicts(db, draft.meeting_id) if draft.meeting_id else []
        detail = {
            "agent": draft.agent,
            "confidence": round(draft.confidence, 2),
            "status": draft.status,
            "project": f"{project.key} · {project.name}" if project else "—",
            "evidence_quote": draft.evidence_quote or "—",
            "validation_notes": draft.validation_notes or [],
        }
        evidence_text = draft.evidence_quote or ""

    st.table(pd.DataFrame([{k: v for k, v in detail.items() if k != "validation_notes"}]))

    st.subheader("Transcript evidence")
    if evidence_text:
        st.info(f"“{evidence_text}”")
    else:
        st.warning("This draft carries no transcript quote.")

    if lines:
        with st.expander(f"Transcript lines ({len(lines)})", expanded=bool(evidence_ids)):
            for line in lines:
                stamp = line["timestamp_label"] or f"{line['line_number']:02d}"
                marker = "**◀ evidence**" if line["id"] in evidence_ids else ""
                st.markdown(f"`{stamp}` **{line['speaker'] or 'Unknown'}** — {line['text']} {marker}")
    for note in detail["validation_notes"]:
        st.caption(f"Validation: {note}")

    st.subheader("Structured payload")
    st.json(payload)

    note = st.text_input("Review note (optional)", key=f"note-{draft_id}")
    left, right = st.columns(2)
    if left.button("Approve draft", type="primary", key=f"approve-{draft_id}"):
        _review(draft_id, approve=True, note=note)
    if right.button("Reject draft", key=f"reject-{draft_id}"):
        _review(draft_id, approve=False, note=note)


# --- Jira ------------------------------------------------------------------
def view_jira() -> None:
    with session_scope() as db:
        user = _as_user(db)
        project_ids = dashboard_service.project_ids(db, user)
        projects = db.scalars(
            select(Project).where(Project.id.in_(project_ids)).order_by(Project.key)
        ).all()
        modes = {
            integration.provider: integration.mode
            for integration in db.scalars(
                select(Integration).where(Integration.organisation_id == user.organisation_id)
            ).all()
        }
        options = {f"{project.key} · {project.name}": project.id for project in projects}
        mode = modes.get("jira", "mock")

    if mode != "live":
        st.info(
            "Jira runs in mock mode: approved issues are written to the local issue cache, not to a "
            "real tenant. Set JIRA_BASE_URL, JIRA_EMAIL and JIRA_API_TOKEN to go live."
        )

    if not options:
        st.info("No project is visible to this account.")
        return

    label = st.selectbox("Project", list(options), key="jira-project")
    with session_scope() as db:
        issues = db.scalars(
            select(JiraIssue)
            .where(JiraIssue.project_id == options[label])
            .order_by(JiraIssue.issue_key)
        ).all()
        rows = [
            {
                "Key": issue.issue_key,
                "Summary": issue.summary,
                "Status": issue.status,
                "Assignee": issue.assignee or "—",
                "Source": issue.source,
            }
            for issue in issues
        ]

    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.caption("No issues synced for this project yet. Run an analysis to sync Jira.")


# --- history ---------------------------------------------------------------
def view_history() -> None:
    with session_scope() as db:
        user = _as_user(db)
        project_ids = dashboard_service.project_ids(db, user)
        entries = db.scalars(
            select(ChangeHistory)
            .where(
                (ChangeHistory.project_id.in_(project_ids) if project_ids else False)
                | (ChangeHistory.organisation_id == user.organisation_id)
            )
            .order_by(ChangeHistory.created_at.desc())
            .limit(50)
        ).all()
        project_keys = {
            project.id: project.key
            for project in db.scalars(select(Project).where(Project.id.in_(project_ids))).all()
        }
        rows = [
            {
                "When": entry.created_at.strftime("%Y-%m-%d %H:%M"),
                "Actor": entry.actor_label or "system",
                "Source": entry.source,
                "Action": entry.action,
                "Summary": entry.summary,
                "Project": project_keys.get(entry.project_id, "—"),
            }
            for entry in entries
        ]

    st.caption("Append-only change history. Every approval, rejection and analysis is recorded here.")
    if rows:
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    else:
        st.info("No history yet.")


# --- shell -----------------------------------------------------------------
def main() -> None:
    st.set_page_config(page_title="AI Project Manager Agent", page_icon="🗂", layout="wide")
    bootstrap()

    if signed_in_user() is None:
        sign_in()
        return

    identity = signed_in_user()
    st.sidebar.title("AI Project Manager Agent")
    st.sidebar.write(f"**{identity['full_name']}**")
    st.sidebar.caption(f"{identity['role'].replace('_', ' ')} · {identity['email']}")
    if not settings.llm_configured:
        st.sidebar.caption(
            f"AI engine: {settings.ai_provider} (deterministic). No model key configured."
        )
    st.sidebar.divider()
    if st.sidebar.button("Sign out"):
        st.session_state.pop("user", None)
        st.session_state.pop("last_analysis", None)
        st.rerun()

    tabs = st.tabs(["Dashboard", "Meetings", "Review queue", "Jira", "Change history"])
    with tabs[0]:
        view_dashboard()
    with tabs[1]:
        view_meetings()
    with tabs[2]:
        view_review_queue()
    with tabs[3]:
        view_jira()
    with tabs[4]:
        view_history()


if __name__ == "__main__":
    main()
