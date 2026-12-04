"""Agent 6 - Project status, health and sponsor-facing reporting."""

from __future__ import annotations

from datetime import date, timedelta

from .meeting_agent import draft


def compute_metrics(context: dict) -> dict:
    tasks = context["tasks"]
    today = date.today()
    total = len(tasks)
    done = sum(1 for task in tasks if task["status"] == "done")
    overdue = 0
    due_soon = 0
    blocked = 0
    for task in tasks:
        if task["status"] == "done":
            continue
        if task["status"] == "blocked":
            blocked += 1
        if not task.get("due_date"):
            continue
        try:
            due = date.fromisoformat(task["due_date"])
        except (ValueError, TypeError):
            continue
        if due < today:
            overdue += 1
        elif due <= today + timedelta(days=7):
            due_soon += 1

    progress = round(done / total * 100) if total else 0
    target = context["project"].get("target_date")
    target_risk = False
    days_to_target = None
    if target:
        try:
            target_date = date.fromisoformat(target)
            days_to_target = (target_date - today).days
            target_risk = days_to_target < 14 and progress < 80
        except ValueError:
            pass

    open_risks = [
        risk for risk in context.get("existing_risks", []) if risk.get("status", "open") == "open"
    ]
    if overdue or blocked or target_risk:
        health = "at_risk"
    elif total and progress >= 70:
        health = "healthy"
    elif total:
        health = "on_track"
    else:
        health = "unknown"
    if overdue >= 5 or (target_risk and progress < 40):
        health = "critical"

    return {
        "total": total,
        "done": done,
        "overdue": overdue,
        "due_soon": due_soon,
        "blocked": blocked,
        "progress": progress,
        "days_to_target": days_to_target,
        "target_risk": target_risk,
        "open_risks": len(open_risks),
        "health": health,
    }


def run(context: dict) -> list[dict]:
    metrics = compute_metrics(context)
    project = context["project"]
    summary = (
        f"{project['name']} is {metrics['progress']}% complete with {metrics['total']} tracked action "
        f"item(s): {metrics['done']} done, {metrics['overdue']} overdue and {metrics['blocked']} blocked. "
        f"{metrics['open_risks']} open risk/issue entr(ies) are logged."
    )
    if project.get("target_date"):
        summary += (
            f" Target date is {project['target_date']}"
            + (f" ({metrics['days_to_target']} days remaining)." if metrics["days_to_target"] is not None else ".")
        )
    if metrics["health"] in ("at_risk", "critical"):
        summary += " The project needs attention: overdue or blocked work is putting the deadline at risk."
    else:
        summary += " Delivery is currently on track."

    recommendations = []
    if metrics["overdue"]:
        recommendations.append(f"Re-plan or escalate the {metrics['overdue']} overdue action item(s).")
    if metrics["blocked"]:
        recommendations.append(f"Resolve blockers on {metrics['blocked']} task(s) this week.")
    if metrics["target_risk"]:
        recommendations.append("Review the target date with the sponsor; progress is behind the deadline.")
    if metrics["open_risks"]:
        recommendations.append("Review the open risk log and confirm mitigations with owners.")
    if not recommendations:
        recommendations.append("Continue the current plan; no corrective action is required this week.")

    sponsor_report = (
        f"Sponsor update - {project['name']}\n"
        f"Health: {metrics['health'].replace('_', ' ')}\n"
        f"Progress: {metrics['progress']}% ({metrics['done']}/{metrics['total']} action items complete)\n"
        f"Overdue: {metrics['overdue']} | Due this week: {metrics['due_soon']} | Blocked: {metrics['blocked']}\n"
        f"Open risks/issues: {metrics['open_risks']}\n\n"
        f"{summary}\n\nRecommended next steps:\n"
        + "\n".join(f"- {item}" for item in recommendations)
    )

    payload = {
        "health": metrics["health"],
        "progress_percent": metrics["progress"],
        "total_tasks": metrics["total"],
        "completed_tasks": metrics["done"],
        "overdue_tasks": metrics["overdue"],
        "summary": summary,
        "risks": [risk["title"] for risk in context.get("existing_risks", [])[:5]],
        "recommendations": recommendations,
        "sponsor_report": sponsor_report,
    }
    return [
        draft(
            "project_status_agent",
            "project_status",
            f"Project status report - {project['name']}",
            payload,
            0.9,
            "",
            [],
            ["Status report is calculated from tracked action items, deadlines and the risk log."],
        )
    ]
