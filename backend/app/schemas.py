"""Pydantic request/response contracts for the REST API."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

Role = Literal["admin", "project_manager", "team_member", "sponsor"]
DraftStatus = Literal["pending", "edited", "approved", "rejected", "failed", "superseded"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Auth ------------------------------------------------------------------
class LoginRequest(BaseModel):
    email: str
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: "UserOut"


class UserOut(ORMModel):
    id: int
    email: str
    full_name: str
    role: Role
    title: str | None = None
    is_active: bool = True
    organisation_id: int


class UserCreate(BaseModel):
    email: str
    full_name: str
    password: str = Field(min_length=8)
    role: Role = "team_member"
    title: str | None = None

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        v = v.strip().lower()
        if "@" not in v or "." not in v.split("@")[-1]:
            raise ValueError("A valid email is required")
        return v


class UserUpdate(BaseModel):
    full_name: str | None = None
    role: Role | None = None
    title: str | None = None
    is_active: bool | None = None


# --- Projects --------------------------------------------------------------
class ProjectCreate(BaseModel):
    key: str = Field(min_length=2, max_length=20)
    name: str = Field(min_length=2, max_length=160)
    description: str | None = None
    scope_statement: str | None = None
    status: str = "active"
    start_date: date | None = None
    target_date: date | None = None
    jira_project_key: str | None = None
    github_repo: str | None = None


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    scope_statement: str | None = None
    status: str | None = None
    health: str | None = None
    start_date: date | None = None
    target_date: date | None = None
    jira_project_key: str | None = None
    github_repo: str | None = None


class ProjectOut(ORMModel):
    id: int
    key: str
    name: str
    description: str | None
    scope_statement: str | None
    status: str
    health: str
    start_date: date | None
    target_date: date | None
    jira_project_key: str | None
    github_repo: str | None
    owner_id: int | None
    created_at: datetime


class MemberOut(ORMModel):
    id: int
    project_id: int
    user_id: int
    project_role: str
    user: UserOut


class MemberCreate(BaseModel):
    user_id: int
    project_role: str = "contributor"


# --- People ----------------------------------------------------------------
class ProjectSummary(ProjectOut):
    open_action_items: int = 0
    overdue_action_items: int = 0
    pending_drafts: int = 0
    progress_percent: int = 0


# --- Meetings & transcripts ------------------------------------------------
class TranscriptLineOut(ORMModel):
    id: int
    line_number: int
    speaker: str | None
    timestamp_seconds: int | None
    timestamp_label: str | None
    text: str


class MeetingCreate(BaseModel):
    project_id: int
    title: str = Field(min_length=2, max_length=200)
    meeting_date: datetime
    transcript_text: str | None = None
    attendees: list[str] = Field(default_factory=list)
    is_private: bool = False
    source: Literal["upload", "manual", "teams"] = "manual"


class MeetingUpdate(BaseModel):
    title: str | None = None
    meeting_date: datetime | None = None
    is_private: bool | None = None


class MeetingOut(ORMModel):
    id: int
    project_id: int
    title: str
    meeting_date: datetime
    source: str
    attendees: list | None
    duration_minutes: int | None
    original_filename: str | None
    is_private: bool
    status: str
    analysis_engine: str | None
    created_by: int | None
    created_at: datetime
    analyzed_at: datetime | None
    line_count: int = 0
    pending_drafts: int = 0


class MeetingDetail(MeetingOut):
    transcript_excerpt: str | None = None


class TranscriptOut(BaseModel):
    meeting_id: int
    is_private: bool
    lines: list[TranscriptLineOut]


class AnalysisRequest(BaseModel):
    include_jira_github: bool = True
    include_project_status: bool = True


class AnalysisResultOut(BaseModel):
    meeting_id: int
    engine: str
    orchestration: str = "langgraph"
    drafts_created: int
    validation: dict[str, Any]
    warnings: list[str] = Field(default_factory=list)
    drafts: list["DraftOut"]


# --- Drafts ----------------------------------------------------------------
class DraftOut(ORMModel):
    id: int
    project_id: int
    meeting_id: int | None
    agent: str
    draft_type: str
    title: str
    payload: dict
    status: str
    confidence: float
    evidence_line_ids: list | None
    evidence_quote: str | None
    validation_notes: list | None
    analysis_engine: str | None
    reviewed_by: int | None
    reviewed_at: datetime | None
    review_note: str | None
    applied_entity_type: str | None
    applied_entity_id: int | None
    applied_at: datetime | None
    error: str | None
    created_at: datetime
    updated_at: datetime


class DraftEdit(BaseModel):
    payload: dict | None = None
    title: str | None = None
    review_note: str | None = None


class ReviewRequest(BaseModel):
    note: str | None = None


class BulkReviewRequest(BaseModel):
    draft_ids: list[int] = Field(min_length=1, max_length=100)
    action: Literal["approve", "reject"] = "approve"
    note: str | None = None


class ApprovalRecordOut(ORMModel):
    id: int
    draft_id: int
    approver_id: int
    action: str
    before: dict | None
    after: dict | None
    note: str | None
    created_at: datetime


class DraftDetail(DraftOut):
    approvals: list[ApprovalRecordOut] = Field(default_factory=list)
    history: list["HistoryOut"] = Field(default_factory=list)


# --- Work items ------------------------------------------------------------
class ActionItemOut(ORMModel):
    id: int
    project_id: int
    meeting_id: int | None
    title: str
    description: str | None
    owner_user_id: int | None
    owner_name_raw: str | None
    owner_confirmed: bool
    due_date: date | None
    due_date_source: str | None
    priority: str
    status: str
    jira_issue_key: str | None
    evidence_quote: str | None
    evidence_line_ids: list | None
    source_draft_id: int | None
    created_at: datetime
    owner_name: str | None = None
    project_name: str | None = None


class ActionItemUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    owner_user_id: int | None = None
    due_date: date | None = None
    priority: str | None = None
    status: Literal["todo", "in_progress", "done", "blocked"] | None = None
    jira_issue_key: str | None = None


class RiskOut(ORMModel):
    id: int
    project_id: int
    meeting_id: int | None
    kind: str
    title: str
    description: str | None
    severity: str
    likelihood: str
    status: str
    owner_user_id: int | None
    owner_name_raw: str | None
    evidence_quote: str | None
    evidence_line_ids: list | None
    source_draft_id: int | None
    created_at: datetime
    updated_at: datetime


class RiskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    severity: Literal["low", "medium", "high", "critical"] | None = None
    likelihood: str | None = None
    status: Literal["open", "mitigated", "accepted", "closed"] | None = None
    owner_user_id: int | None = None


class ScopeChangeOut(ORMModel):
    id: int
    project_id: int
    meeting_id: int | None
    title: str
    description: str | None
    transcript_quote: str | None
    impact_assessment: str | None
    impact_supported: bool
    status: str
    evidence_line_ids: list | None
    source_draft_id: int | None
    decided_by: int | None
    decided_at: datetime | None
    created_at: datetime


class ScopeDecision(BaseModel):
    decision: Literal["approved", "rejected"]
    note: str | None = None


# --- Jira / GitHub ---------------------------------------------------------
class JiraIssueOut(ORMModel):
    id: int
    project_id: int
    issue_key: str
    summary: str
    description: str | None
    status: str
    assignee: str | None
    issue_type: str
    priority: str | None
    url: str | None
    source: str
    synced_at: datetime
    linked_action_items: int = 0
    activity_count: int = 0


class GitHubActivityOut(ORMModel):
    id: int
    project_id: int
    kind: str
    external_id: str
    title: str
    author: str | None
    url: str | None
    state: str | None
    branch: str | None
    occurred_at: datetime
    matched_jira_key: str | None
    match_confidence: float | None
    match_status: str
    source: str


class SyncResult(BaseModel):
    provider: str
    mode: str
    fetched: int
    created: int
    updated: int
    message: str


class IntegrationOut(ORMModel):
    id: int
    provider: str
    mode: str
    status: str
    config: dict | None
    last_error: str | None
    last_checked_at: datetime | None
    updated_at: datetime
    configured: bool = False
    required_env: list[str] = Field(default_factory=list)


class IntegrationUpdate(BaseModel):
    mode: Literal["mock", "live"] | None = None


# --- History / notifications / alerts --------------------------------------
class HistoryOut(ORMModel):
    id: int
    project_id: int | None
    entity_type: str
    entity_id: int | None
    action: str
    actor_id: int | None
    actor_label: str | None
    summary: str
    before: dict | None
    after: dict | None
    source: str
    created_at: datetime


class NotificationOut(ORMModel):
    id: int
    user_id: int
    project_id: int | None
    draft_id: int | None
    kind: str
    title: str
    body: str | None
    read_at: datetime | None
    created_at: datetime


class AlertOut(BaseModel):
    id: str
    kind: Literal["overdue", "due_soon", "deadline", "approval", "integration"]
    severity: Literal["low", "medium", "high", "critical"]
    title: str
    detail: str
    project_id: int | None = None
    project_name: str | None = None
    entity_type: str | None = None
    entity_id: int | None = None
    due_date: date | None = None
    days: int | None = None


# --- Dashboard -------------------------------------------------------------
class DashboardStats(BaseModel):
    total_projects: int
    active_tasks: int
    completed_tasks: int
    overdue_tasks: int
    pending_approvals: int
    open_risks: int
    scope_changes: int
    tasks_due_this_week: int
    avg_progress: int


class DashboardOut(BaseModel):
    stats: DashboardStats
    projects: list[ProjectSummary]
    recent_meetings: list[MeetingOut]
    upcoming_deadlines: list[ActionItemOut]
    recent_activity: list[GitHubActivityOut]
    pending_drafts: list[DraftOut]
    health_breakdown: list[dict[str, Any]]
    task_breakdown: list[dict[str, Any]]
    alerts: list[AlertOut]
    integrations: list[IntegrationOut]


class HealthOut(BaseModel):
    status: str
    environment: str
    ai_provider: str
    llm_configured: bool
    database: str


TokenResponse.model_rebuild()
AnalysisResultOut.model_rebuild()
DraftDetail.model_rebuild()
