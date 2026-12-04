"""Structured AI output models. Every agent payload is validated here."""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

RiskKind = Literal["risk", "assumption", "issue", "dependency"]


class Evidence(BaseModel):
    evidence_quote: str = ""
    evidence_line_ids: list[int] = Field(default_factory=list)


class DecisionDraft(Evidence):
    text: str
    rationale: str | None = None


class MeetingSummaryPayload(BaseModel):
    summary: str
    discussion_points: list[str] = Field(default_factory=list)
    speakers: list[str] = Field(default_factory=list)
    decisions: list[DecisionDraft] = Field(default_factory=list)


class ActionItemPayload(Evidence):
    title: str
    description: str | None = None
    owner_name: str | None = None
    owner_user_id: int | None = None
    owner_confirmed: bool = False
    due_date: date | None = None
    due_date_source: Literal["explicit", "relative", "missing"] = "missing"
    priority: Literal["low", "medium", "high"] = "medium"
    jira_issue_key: str | None = None
    jira_match_confidence: float | None = None
    notes: list[str] = Field(default_factory=list)

    @field_validator("title")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Action item title cannot be empty")
        return value


class RiskPayload(Evidence):
    kind: RiskKind = "risk"
    title: str
    description: str | None = None
    severity: Literal["low", "medium", "high", "critical"] = "medium"
    likelihood: Literal["low", "medium", "high"] = "medium"
    owner_name: str | None = None
    update_of: int | None = None
    notes: list[str] = Field(default_factory=list)


class ScopeChangePayload(Evidence):
    title: str
    description: str
    transcript_quote: str
    impact_assessment: str
    impact_supported: bool = False


class JiraStatusPayload(Evidence):
    issue_key: str
    current_status: str
    proposed_status: str
    rationale: str
    supporting_activity: list[str] = Field(default_factory=list)
    mismatch: bool = False


class ProjectStatusPayload(BaseModel):
    health: Literal["healthy", "at_risk", "critical", "unknown"] = "unknown"
    progress_percent: int = 0
    total_tasks: int = 0
    completed_tasks: int = 0
    overdue_tasks: int = 0
    summary: str
    risks: list[str] = Field(default_factory=list)
    recommendations: list[str] = Field(default_factory=list)
    sponsor_report: str = ""


PAYLOAD_MODELS = {
    "meeting_summary": MeetingSummaryPayload,
    "decision": DecisionDraft,
    "action_item": ActionItemPayload,
    "risk": RiskPayload,
    "scope_change": ScopeChangePayload,
    "jira_status": JiraStatusPayload,
    "project_status": ProjectStatusPayload,
}


def validate_payload(draft_type: str, payload: dict) -> BaseModel:
    model = PAYLOAD_MODELS.get(draft_type)
    if model is None:
        raise ValueError(f"Unknown draft type: {draft_type}")
    return model.model_validate(payload)
