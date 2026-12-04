"""Agent 4 - Scope change detection against the agreed project scope."""

from __future__ import annotations

from . import heuristics
from .meeting_agent import draft


def run(context: dict) -> list[dict]:
    items = heuristics.extract_scope_changes(
        context["lines"], context["project"].get("scope_statement")
    )
    drafts: list[dict] = []
    for item in items:
        drafts.append(
            draft(
                "scope_change_agent",
                "scope_change",
                item["title"],
                item["payload"],
                item["confidence"],
                item["evidence_quote"],
                item["evidence_line_ids"],
                item.get("notes"),
            )
        )
    return drafts
