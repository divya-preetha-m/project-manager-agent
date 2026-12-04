"""Agent 2 - Action Item extraction with owners, dates and Jira links."""

from __future__ import annotations

from datetime import date

from . import heuristics
from .meeting_agent import draft


def run(context: dict) -> list[dict]:
    meeting_date = date.fromisoformat(context["meeting"]["meeting_date"])
    items = heuristics.extract_action_items(
        context["lines"],
        context["members"],
        meeting_date,
        context["jira_issues"],
    )
    drafts: list[dict] = []
    for item in items:
        payload = item["payload"]
        notes = list(item.get("notes") or [])
        if payload.get("owner_name") and not payload.get("owner_confirmed"):
            notes.append("Owner is not confirmed - resolve to a project member before approving.")
        if not payload.get("due_date"):
            notes.append("No due date in the transcript - add one during review if required.")
        drafts.append(
            draft(
                "action_item_agent",
                "action_item",
                item["title"],
                payload,
                item["confidence"],
                item["evidence_quote"],
                item["evidence_line_ids"],
                notes,
            )
        )
    return drafts
