"""LangGraph orchestration of the six agents.

The graph runs meeting analysis -> action items -> risks -> scope changes ->
Jira/GitHub consistency -> project status -> evidence validation.

Node output is accumulated in `pending`; the validation node converts it into
the final, validated `drafts` list. If LangGraph is unavailable the same nodes
run sequentially and the response reports which engine was used.
"""

from __future__ import annotations

import logging
import operator
from typing import Annotated, TypedDict

from pydantic import ValidationError

from ..schemas_ai import validate_payload
from . import action_item_agent, integration_agent, meeting_agent, risk_agent, scope_agent, status_agent
from .evidence import find_evidence

logger = logging.getLogger("pm_agent.orchestrator")

EVIDENCE_REQUIRED = {"meeting_summary", "decision", "action_item", "risk", "scope_change"}


class AnalysisState(TypedDict, total=False):
    context: dict
    pending: Annotated[list[dict], operator.add]
    drafts: list[dict]
    validation: dict
    engine: str
    include_jira_github: bool
    include_project_status: bool


def _meeting_node(state: AnalysisState) -> dict:
    drafts = meeting_agent.run(state["context"])
    engine = next(
        (d.get("analysis_engine") for d in drafts if d.get("analysis_engine")), "deterministic"
    )
    return {"pending": drafts, "engine": engine}


def _action_node(state: AnalysisState) -> dict:
    return {"pending": action_item_agent.run(state["context"])}


def _risk_node(state: AnalysisState) -> dict:
    return {"pending": risk_agent.run(state["context"])}


def _scope_node(state: AnalysisState) -> dict:
    return {"pending": scope_agent.run(state["context"])}


def _integration_node(state: AnalysisState) -> dict:
    if not state.get("include_jira_github", True):
        return {"pending": []}
    return {"pending": integration_agent.run(state["context"])}


def _status_node(state: AnalysisState) -> dict:
    if not state.get("include_project_status", True):
        return {"pending": []}
    return {"pending": status_agent.run(state["context"])}


def _validation_node(state: AnalysisState) -> dict:
    accepted, summary = validate_drafts(state.get("pending", []), state["context"]["lines"])
    return {"drafts": accepted, "validation": summary}


def validate_drafts(drafts: list[dict], lines: list[dict]) -> tuple[list[dict], dict]:
    """Schema validation + evidence validation for every generated draft."""
    accepted: list[dict] = []
    errors: list[dict] = []
    evidence_checked = 0
    valid_ids = {line["id"] for line in lines}

    for item in drafts:
        try:
            payload = validate_payload(item["draft_type"], item["payload"]).model_dump(mode="json")
        except ValidationError as exc:
            first = exc.errors()[0]
            errors.append(
                {"title": item.get("title", "?"), "reason": f"Invalid structured output: {first.get('msg')}"}
            )
            continue

        if item["draft_type"] in EVIDENCE_REQUIRED:
            quote = payload.get("evidence_quote") or item.get("evidence_quote") or ""
            found, ids = find_evidence(lines, quote)
            if not found:
                errors.append(
                    {
                        "title": item.get("title", "?"),
                        "reason": "Evidence quote was not found in the transcript; draft discarded.",
                    }
                )
                continue
            evidence_checked += 1
            ids = [line_id for line_id in ids if line_id in valid_ids]
            payload["evidence_quote"] = quote
            payload["evidence_line_ids"] = ids
            item["evidence_line_ids"] = ids
            item["evidence_quote"] = quote
        else:
            ids = [int(i) for i in (item.get("evidence_line_ids") or []) if int(i) in valid_ids]
            item["evidence_line_ids"] = ids

        item["payload"] = payload
        item.setdefault("validation_notes", [])
        accepted.append(item)

    summary = {
        "generated": len(drafts),
        "accepted": len(accepted),
        "dropped": len(drafts) - len(accepted),
        "evidence_checked": evidence_checked,
        "errors": errors,
    }
    return accepted, summary


def _compile_graph():
    from langgraph.graph import END, START, StateGraph

    graph = StateGraph(AnalysisState)
    graph.add_node("meeting_analysis", _meeting_node)
    graph.add_node("action_items", _action_node)
    graph.add_node("risks", _risk_node)
    graph.add_node("scope_changes", _scope_node)
    graph.add_node("jira_github", _integration_node)
    graph.add_node("project_status", _status_node)
    graph.add_node("evidence_validation", _validation_node)

    graph.add_edge(START, "meeting_analysis")
    graph.add_edge("meeting_analysis", "action_items")
    graph.add_edge("action_items", "risks")
    graph.add_edge("risks", "scope_changes")
    graph.add_edge("scope_changes", "jira_github")
    graph.add_edge("jira_github", "project_status")
    graph.add_edge("project_status", "evidence_validation")
    graph.add_edge("evidence_validation", END)
    return graph.compile()


def _sequential(initial: AnalysisState) -> AnalysisState:
    state: AnalysisState = {**initial, "pending": [], "drafts": [], "validation": {}}
    for node in (
        _meeting_node,
        _action_node,
        _risk_node,
        _scope_node,
        _integration_node,
        _status_node,
    ):
        produced = node(state)
        state["pending"] = state.get("pending", []) + produced.get("pending", [])
        if "engine" in produced:
            state["engine"] = produced["engine"]
    validation = _validation_node(state)
    state["drafts"] = validation["drafts"]
    state["validation"] = validation["validation"]
    return state


def run_analysis(
    context: dict, *, include_jira_github: bool = True, include_project_status: bool = True
) -> dict:
    initial: AnalysisState = {
        "context": context,
        "pending": [],
        "drafts": [],
        "validation": {},
        "engine": "deterministic",
        "include_jira_github": include_jira_github,
        "include_project_status": include_project_status,
    }
    try:
        compiled = _compile_graph()
        result = compiled.invoke(initial)
        orchestration = "langgraph"
    except Exception as exc:  # pragma: no cover - defensive fallback
        logger.warning("LangGraph orchestration unavailable (%s); running sequential pipeline", exc)
        result = _sequential(initial)
        orchestration = "sequential"

    drafts = result.get("drafts", [])
    engine = result.get("engine", "deterministic")
    return {
        "drafts": drafts,
        "validation": result.get("validation", {}),
        "engine": engine,
        "orchestration": orchestration,
    }
