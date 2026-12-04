"""Agent 3 - Risks, assumptions, issues and dependencies."""

from __future__ import annotations

from . import heuristics
from .meeting_agent import draft


def run(context: dict) -> list[dict]:
    items = heuristics.extract_risks(context["lines"], context["existing_risks"])
    drafts: list[dict] = []
    for item in items:
        drafts.append(
            draft(
                "risk_issue_agent",
                "risk",
                item["title"],
                item["payload"],
                item["confidence"],
                item["evidence_quote"],
                item["evidence_line_ids"],
                item.get("notes"),
            )
        )
    return drafts
