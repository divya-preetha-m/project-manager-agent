"""Agent 5 - Jira / GitHub consistency: status suggestions and mismatch detection."""

from __future__ import annotations

from datetime import date, timedelta

from .meeting_agent import draft

DONE_STATES = {"done", "closed", "resolved", "completed"}
ACTIVE_STATES = {"to do", "todo", "open", "backlog", "in progress", "in review", "selected for development"}


def _activity_for(issue_key: str, activity: list[dict]) -> list[dict]:
    return [
        item
        for item in activity
        if item.get("matched_jira_key") == issue_key and item.get("match_status") == "matched"
    ]


def run(context: dict) -> list[dict]:
    issues = context["jira_issues"]
    activity = context["github_activity"]
    if not issues:
        return []

    drafts: list[dict] = []
    for issue in issues:
        related = _activity_for(issue["issue_key"], activity)
        recent = [
            item
            for item in related
            if _within_days(item.get("occurred_at"), 21)
        ]
        status = (issue.get("status") or "").strip().lower()
        evidence_quote = recent[0]["title"] if recent else ""
        supporting = [f"{item['kind']} {item['external_id']}: {item['title']}" for item in related[:5]]

        if status in DONE_STATES and not related:
            drafts.append(
                draft(
                    "jira_github_agent",
                    "jira_status",
                    f"Verify Jira status for {issue['issue_key']}",
                    {
                        "issue_key": issue["issue_key"],
                        "current_status": issue["status"],
                        "proposed_status": "In Review",
                        "rationale": (
                            f"{issue['issue_key']} is marked '{issue['status']}' but no matching commit, "
                            "pull request or GitHub issue was found. Reported progress does not match "
                            "the code activity, so the status needs human verification."
                        ),
                        "supporting_activity": [],
                        "mismatch": True,
                        "evidence_quote": "",
                        "evidence_line_ids": [],
                    },
                    0.5,
                    "",
                    [],
                    ["Reported progress and GitHub activity disagree - review before any Jira update."],
                )
            )
            continue

        if status in DONE_STATES and related:
            open_prs = [item for item in related if item["kind"] == "pull_request" and item.get("state") == "open"]
            if open_prs:
                drafts.append(
                    draft(
                        "jira_github_agent",
                        "jira_status",
                        f"Move {issue['issue_key']} back to In Progress",
                        {
                            "issue_key": issue["issue_key"],
                            "current_status": issue["status"],
                            "proposed_status": "In Progress",
                            "rationale": (
                                f"{issue['issue_key']} is marked '{issue['status']}' but pull request "
                                f"#{open_prs[0]['external_id']} is still open. The work is not merged yet."
                            ),
                            "supporting_activity": supporting,
                            "mismatch": True,
                            "evidence_quote": "",
                            "evidence_line_ids": [],
                        },
                        0.78,
                        "",
                        [],
                    )
                )
            continue

        if status in {"to do", "todo", "open", "backlog"} and recent:
            drafts.append(
                draft(
                    "jira_github_agent",
                    "jira_status",
                    f"Advance {issue['issue_key']} to In Progress",
                    {
                        "issue_key": issue["issue_key"],
                        "current_status": issue["status"],
                        "proposed_status": "In Progress",
                        "rationale": (
                            f"{len(recent)} matching GitHub activity item(s) exist for {issue['issue_key']} "
                            f"while Jira still shows '{issue['status']}'."
                        ),
                        "supporting_activity": supporting,
                        "mismatch": True,
                        "evidence_quote": "",
                        "evidence_line_ids": [],
                    },
                    0.82,
                    "",
                    [],
                )
            )

    uncertain = [item for item in activity if item.get("match_status") == "uncertain"]
    if uncertain:
        sample = uncertain[0]
        drafts.append(
            draft(
                "jira_github_agent",
                "jira_status",
                "Uncertain GitHub to Jira matches need review",
                {
                    "issue_key": sample.get("matched_jira_key") or "UNMATCHED",
                    "current_status": "",
                    "proposed_status": "No change",
                    "rationale": (
                        f"{len(uncertain)} GitHub activity item(s) only partially match a Jira issue. "
                        "Confirm the correct issue before proposing any status change."
                    ),
                    "supporting_activity": [
                        f"{item['kind']} {item['external_id']}: {item['title']}" for item in uncertain[:5]
                    ],
                    "mismatch": True,
                    "evidence_quote": "",
                    "evidence_line_ids": [],
                },
                0.4,
                "",
                [],
                ["Low confidence - requires human matching."],
            )
        )

    return drafts


def _within_days(value: str | None, days: int) -> bool:
    if not value:
        return False
    try:
        occurred = date.fromisoformat(value[:10])
    except ValueError:
        return False
    return occurred >= date.today() - timedelta(days=days)
