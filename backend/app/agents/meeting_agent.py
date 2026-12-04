"""Agent 1 - Meeting Analysis: summary, discussion points and decisions."""

from __future__ import annotations

from . import heuristics
from .llm import LLMClient
from ..schemas_ai import MeetingSummaryPayload


def draft(agent: str, draft_type: str, title: str, payload: dict, confidence: float,
          quote: str, line_ids: list[int], notes: list[str] | None = None) -> dict:
    return {
        "agent": agent,
        "draft_type": draft_type,
        "title": title,
        "payload": payload,
        "confidence": confidence,
        "evidence_quote": quote,
        "evidence_line_ids": line_ids,
        "validation_notes": notes or [],
    }


def run(context: dict, llm: LLMClient | None = None) -> list[dict]:
    lines = context["lines"]
    meeting = context["meeting"]
    decisions = heuristics.extract_decisions(lines)
    actions = heuristics.extract_action_items(
        lines,
        context["members"],
        _meeting_date(context),
        context["jira_issues"],
    )
    summary_data = heuristics.summarize(
        meeting["title"], lines, [l["speaker"] for l in lines if l.get("speaker")], decisions, actions
    )

    engine = "deterministic"
    llm = llm or LLMClient()
    if llm.available and lines:
        transcript = "\n".join(
            f"[{line.get('timestamp_label') or '--:--'}] {line.get('speaker') or 'Speaker'}: {line['text']}"
            for line in lines[:120]
        )
        generated = llm.complete_json(
            "Meeting title: {}\nMeeting date: {}\n\nTranscript:\n{}".format(
                meeting["title"], meeting["meeting_date"], transcript
            )
        )
        if generated:
            try:
                parsed = MeetingSummaryPayload.model_validate(
                    {
                        **generated,
                        "decisions": summary_data.get("decisions", []),
                    }
                )
                if parsed.summary.strip():
                    summary_data["summary"] = parsed.summary.strip()
                    if parsed.discussion_points:
                        summary_data["discussion_points"] = parsed.discussion_points
                    engine = f"llm:{llm.provider}"
            except Exception:  # invalid JSON shape -> keep deterministic summary
                pass

    drafts = [
        draft(
            "meeting_analysis_agent",
            "meeting_summary",
            f"Meeting summary - {meeting['title']}",
            {
                "summary": summary_data["summary"],
                "discussion_points": summary_data["discussion_points"],
                "speakers": summary_data["speakers"],
                "decisions": summary_data["decisions"],
                "line_count": len(lines),
            },
            0.88 if engine.startswith("llm") else 0.8,
            summary_data["evidence_quote"],
            summary_data["evidence_line_ids"],
            [f"Analysis engine: {engine}"],
        )
    ]
    drafts[0]["analysis_engine"] = engine

    for decision in decisions:
        drafts.append(
            draft(
                "meeting_analysis_agent",
                "decision",
                decision["title"],
                decision["payload"],
                decision["confidence"],
                decision["evidence_quote"],
                decision["evidence_line_ids"],
            )
        )
    return drafts


def _meeting_date(context: dict):
    from datetime import date

    return date.fromisoformat(context["meeting"]["meeting_date"])
