"""Demo dataset. Clearly separated from live Jira/GitHub data by `source='mock'`."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .agents.matching import build_match
from .agents.transcript import parse_attendees, parse_transcript
from .models import (
    ActionItem,
    GitHubActivity,
    Integration,
    JiraIssue,
    Meeting,
    Organisation,
    Project,
    ProjectMember,
    Risk,
    ScopeChangeRequest,
    TranscriptLine,
    User,
)
from .security import hash_password

logger = logging.getLogger("pm_agent.seed")

DEMO_PASSWORD = "demo1234"

DEMO_TRANSCRIPT = """[00:00:05] Anand Rao: Good morning everyone, thanks for joining the Atlas Platform weekly sync.
[00:00:20] Anand Rao: First, we decided to move the release to the 18th because the payments migration is not finished.
[00:00:45] Priya Sharma: I will finish the payments migration by Friday.
[00:01:10] Priya Sharma: There is a risk that the vendor sandbox stays unavailable over the weekend.
[00:01:35] Marcus Chen: I can review the API contract by Wednesday.
[00:02:00] Anand Rao: Marcus, can you also add the audit log export to the next sprint?
[00:02:20] Marcus Chen: Sure. Also we need a new requirement for SSO with Okta, it wasn't in the original scope.
[00:02:45] Priya Sharma: The dashboard latency bug is broken in staging, it is failing for large tenants.
[00:03:10] Anand Rao: We also need to update the onboarding documentation, but nobody owns that yet.
[00:03:35] Priya Sharma: We depend on the platform team for the new Kafka cluster.
[00:04:00] Anand Rao: Let's go with the canary deployment approach for the release.
[00:04:25] Marcus Chen: I'll prepare the rollback plan by end of week.
[00:04:50] Anand Rao: Please send the sponsor update tomorrow.
[00:05:10] Priya Sharma: Assuming the sandbox is back on Monday, we can finish testing by the 15th.
"""

DEMO_DESIGN_TRANSCRIPT = """[00:00:04] Marcus Chen: Welcome to the API design review.
[00:00:18] Marcus Chen: We agreed to version the public API under /v2 to avoid breaking existing clients.
[00:00:40] Priya Sharma: I'll document the pagination contract by tomorrow.
[00:01:05] Anand Rao: There is a concern that the rate limiter will not handle the launch traffic.
[00:01:30] Marcus Chen: We depend on the identity team for the new token format.
"""


def seed_if_empty(db: Session) -> bool:
    if db.scalar(select(Organisation.id)) is not None:
        return False
    seed_demo(db)
    logger.info("Seeded demo organisation, users, project and mock integration data")
    return True


def seed_demo(db: Session) -> None:
    today = date.today()
    now = datetime.now(timezone.utc)

    org = Organisation(name="Northwind Labs", slug="northwind-labs")
    db.add(org)
    db.flush()

    people = {
        "admin": User(
            organisation_id=org.id,
            email="admin@demo.io",
            full_name="Ananya Iyer",
            hashed_password=hash_password(DEMO_PASSWORD),
            role="admin",
            title="Head of Delivery",
        ),
        "pm": User(
            organisation_id=org.id,
            email="pm@demo.io",
            full_name="Anand Rao",
            hashed_password=hash_password(DEMO_PASSWORD),
            role="project_manager",
            title="Senior Project Manager",
        ),
        "dev": User(
            organisation_id=org.id,
            email="dev@demo.io",
            full_name="Priya Sharma",
            hashed_password=hash_password(DEMO_PASSWORD),
            role="team_member",
            title="Backend Engineer",
        ),
        "marcus": User(
            organisation_id=org.id,
            email="marcus@demo.io",
            full_name="Marcus Chen",
            hashed_password=hash_password(DEMO_PASSWORD),
            role="team_member",
            title="Staff Engineer",
        ),
        "sponsor": User(
            organisation_id=org.id,
            email="sponsor@demo.io",
            full_name="Dana Whitfield",
            hashed_password=hash_password(DEMO_PASSWORD),
            role="sponsor",
            title="VP Product",
        ),
    }
    for user in people.values():
        db.add(user)
    db.flush()

    atlas = Project(
        organisation_id=org.id,
        owner_id=people["pm"].id,
        key="ATLAS",
        name="Atlas Platform",
        description="Billing, payments and tenant platform modernisation for enterprise customers.",
        scope_statement=(
            "Migrate payments to the new provider, ship the public API v2 contract, add canary "
            "deployment and reduce dashboard latency for large tenants. SSO providers are out of scope."
        ),
        status="active",
        health="at_risk",
        start_date=today - timedelta(days=45),
        target_date=today + timedelta(days=30),
        jira_project_key="ATLAS",
        github_repo="northwind-labs/atlas-platform",
    )
    release = Project(
        organisation_id=org.id,
        owner_id=people["pm"].id,
        key="REL",
        name="Release Automation",
        description="Automate the release train, changelog and environment promotion workflows.",
        scope_statement="Automated release pipeline, changelog generation and rollback playbooks.",
        status="active",
        health="healthy",
        start_date=today - timedelta(days=20),
        target_date=today + timedelta(days=45),
        jira_project_key="REL",
        github_repo="northwind-labs/release-automation",
    )
    db.add_all([atlas, release])
    db.flush()

    memberships = [
        ProjectMember(project_id=atlas.id, user_id=people["pm"].id, project_role="manager"),
        ProjectMember(project_id=atlas.id, user_id=people["dev"].id, project_role="contributor"),
        ProjectMember(project_id=atlas.id, user_id=people["marcus"].id, project_role="contributor"),
        ProjectMember(project_id=atlas.id, user_id=people["sponsor"].id, project_role="sponsor"),
        ProjectMember(project_id=release.id, user_id=people["pm"].id, project_role="manager"),
        ProjectMember(project_id=release.id, user_id=people["dev"].id, project_role="contributor"),
        ProjectMember(project_id=release.id, user_id=people["sponsor"].id, project_role="sponsor"),
    ]
    db.add_all(memberships)
    db.flush()

    # --- Meetings ---------------------------------------------------------
    meeting = Meeting(
        project_id=atlas.id,
        title="Weekly delivery sync",
        meeting_date=now - timedelta(days=3),
        source="upload",
        original_filename="weekly-sync.txt",
        is_private=False,
        status="uploaded",
        created_by=people["pm"].id,
    )
    design = Meeting(
        project_id=atlas.id,
        title="API design review",
        meeting_date=now - timedelta(days=9),
        source="upload",
        original_filename="api-design-review.txt",
        is_private=False,
        status="uploaded",
        created_by=people["marcus"].id,
    )
    db.add_all([meeting, design])
    db.flush()

    for record, text in ((meeting, DEMO_TRANSCRIPT), (design, DEMO_DESIGN_TRANSCRIPT)):
        parsed = parse_transcript(text)
        record.transcript_text = text
        record.attendees = parse_attendees(parsed)
        record.duration_minutes = max(
            1, round((max((l.timestamp_seconds or 0) for l in parsed.lines) or 60) / 60)
        )
        for line in parsed.lines:
            db.add(
                TranscriptLine(
                    meeting_id=record.id,
                    line_number=line.line_number,
                    speaker=line.speaker,
                    timestamp_seconds=line.timestamp_seconds,
                    timestamp_label=line.timestamp_label,
                    text=line.text,
                )
            )

    # --- Work items -------------------------------------------------------
    tasks = [
        dict(
            title="Finish the payments migration",
            description="Complete the Stripe migration and verify webhook retries.",
            owner_user_id=people["dev"].id,
            due_date=today + timedelta(days=2),
            due_date_source="relative",
            priority="high",
            status="in_progress",
            jira_issue_key="ATLAS-101",
        ),
        dict(
            title="Review the API contract",
            description="Review and sign off the public API v2 contract.",
            owner_user_id=people["marcus"].id,
            due_date=today - timedelta(days=2),
            due_date_source="relative",
            priority="high",
            status="todo",
            jira_issue_key="ATLAS-102",
        ),
        dict(
            title="Prepare the rollback plan",
            description="Document rollback steps for the canary release.",
            owner_user_id=people["marcus"].id,
            due_date=today + timedelta(days=4),
            due_date_source="relative",
            priority="medium",
            status="todo",
            jira_issue_key=None,
        ),
        dict(
            title="Update the onboarding documentation",
            description="Refresh the onboarding guide for the new billing flows. No owner agreed yet.",
            owner_user_id=None,
            due_date=today - timedelta(days=1),
            due_date_source="missing",
            priority="medium",
            status="todo",
            jira_issue_key=None,
        ),
        dict(
            title="Fix dashboard latency for large tenants",
            description="Investigate the staging failures for tenants with more than 10k records.",
            owner_user_id=people["dev"].id,
            due_date=today + timedelta(days=9),
            due_date_source="relative",
            priority="high",
            status="in_progress",
            jira_issue_key="ATLAS-103",
        ),
        dict(
            title="Set up the canary deployment pipeline",
            description="Canary deployment for the billing service.",
            owner_user_id=people["dev"].id,
            due_date=today - timedelta(days=10),
            due_date_source="relative",
            priority="medium",
            status="done",
            jira_issue_key="ATLAS-104",
        ),
        dict(
            title="Draft the sponsor update",
            description="Monthly sponsor update covering scope, risks and timeline.",
            owner_user_id=people["pm"].id,
            due_date=today + timedelta(days=1),
            due_date_source="relative",
            priority="medium",
            status="todo",
            jira_issue_key=None,
        ),
    ]
    for task in tasks:
        db.add(ActionItem(project_id=atlas.id, meeting_id=meeting.id, **task))
    db.add(
        ActionItem(
            project_id=release.id,
            title="Automate changelog generation",
            description="Generate changelog from conventional commits.",
            owner_user_id=people["dev"].id,
            due_date=today + timedelta(days=6),
            status="in_progress",
            priority="medium",
            due_date_source="explicit",
        )
    )
    db.add(
        ActionItem(
            project_id=release.id,
            title="Document the rollback playbook",
            description="Write the rollback runbook for the release train.",
            owner_user_id=people["pm"].id,
            due_date=today + timedelta(days=12),
            status="todo",
            priority="low",
            due_date_source="explicit",
        )
    )

    db.add_all(
        [
            Risk(
                project_id=atlas.id,
                meeting_id=meeting.id,
                kind="risk",
                title="Vendor sandbox availability over the weekend",
                description="The payments vendor sandbox may stay unavailable, blocking end-to-end testing.",
                severity="high",
                likelihood="high",
                status="open",
                owner_user_id=people["dev"].id,
                evidence_quote="There is a risk that the vendor sandbox stays unavailable over the weekend.",
            ),
            Risk(
                project_id=atlas.id,
                meeting_id=meeting.id,
                kind="dependency",
                title="Kafka cluster depends on the platform team",
                description="The new Kafka cluster is owned by the platform team and is on their roadmap.",
                severity="medium",
                likelihood="medium",
                status="open",
                evidence_quote="We depend on the platform team for the new Kafka cluster.",
            ),
            Risk(
                project_id=atlas.id,
                meeting_id=meeting.id,
                kind="issue",
                title="Dashboard latency failing for large tenants",
                description="Staging is failing for tenants with more than 10k records.",
                severity="high",
                likelihood="high",
                status="open",
                owner_user_id=people["dev"].id,
                evidence_quote="The dashboard latency bug is broken in staging, it is failing for large tenants.",
            ),
        ]
    )

    db.add(
        ScopeChangeRequest(
            project_id=atlas.id,
            meeting_id=meeting.id,
            title="Add SSO with Okta",
            description="Marcus requested Okta SSO, which was not part of the agreed scope.",
            transcript_quote="Also we need a new requirement for SSO with Okta, it wasn't in the original scope.",
            impact_assessment=(
                "Impact cannot be assessed from the transcript: no effort, budget or schedule "
                "information was provided. Estimating this change requires input from the delivery team."
            ),
            impact_supported=False,
            status="proposed",
        )
    )

    # --- Jira mock data ---------------------------------------------------
    issues = [
        ("ATLAS-101", "Payments migration to the new provider", "In Progress", "Priya Sharma", "Story", "High"),
        ("ATLAS-102", "Public API v2 contract review", "To Do", "Marcus Chen", "Task", "High"),
        ("ATLAS-103", "Dashboard latency for large tenants", "In Progress", "Priya Sharma", "Bug", "High"),
        ("ATLAS-104", "Canary deployment pipeline", "Done", "Priya Sharma", "Story", "Medium"),
        ("REL-201", "Automate changelog generation", "In Progress", "Priya Sharma", "Task", "Medium"),
    ]
    for key, summary, status, assignee, issue_type, priority in issues:
        project = atlas if key.startswith("ATLAS") else release
        db.add(
            JiraIssue(
                project_id=project.id,
                issue_key=key,
                summary=summary,
                description=f"{summary}. Tracked in the mock Jira dataset for local development.",
                status=status,
                assignee=assignee,
                issue_type=issue_type,
                priority=priority,
                url=None,
                source="mock",
            )
        )
    db.flush()

    issue_dicts = [
        {
            "issue_key": issue.issue_key,
            "summary": issue.summary,
            "description": issue.description or "",
        }
        for issue in db.scalars(select(JiraIssue).where(JiraIssue.project_id == atlas.id)).all()
    ]
    activity = [
        dict(
            kind="commit",
            external_id="a1b2c3d4e5f6",
            title="ATLAS-101 add retry handling to Stripe webhooks",
            author="Priya Sharma",
            branch="feature/ATLAS-101-payments",
            state="committed",
            occurred_at=now - timedelta(days=1),
        ),
        dict(
            kind="pull_request",
            external_id="45",
            title="ATLAS-102 tighten API validation and error schema",
            author="Marcus Chen",
            branch="feature/ATLAS-102-api-contract",
            state="open",
            occurred_at=now - timedelta(days=1, hours=4),
        ),
        dict(
            kind="commit",
            external_id="b7c8d9e0f1a2",
            title="Improve dashboard query performance for large tenants",
            author="Priya Sharma",
            branch="main",
            state="committed",
            occurred_at=now - timedelta(days=2),
        ),
        dict(
            kind="issue",
            external_id="46",
            title="Add SSO provider support",
            author="Dana Whitfield",
            branch=None,
            state="open",
            occurred_at=now - timedelta(days=4),
        ),
        dict(
            kind="commit",
            external_id="c3d4e5f6a7b8",
            title="Add canary stage to release workflow",
            author="Priya Sharma",
            branch="main",
            state="committed",
            occurred_at=now - timedelta(days=6),
        ),
    ]
    for item in activity:
        matched = build_match(item, issue_dicts)
        db.add(
            GitHubActivity(
                project_id=atlas.id,
                kind=matched["kind"],
                external_id=matched["external_id"],
                title=matched["title"],
                author=matched.get("author"),
                branch=matched.get("branch"),
                state=matched.get("state"),
                occurred_at=matched["occurred_at"],
                matched_jira_key=matched["matched_jira_key"],
                match_confidence=matched["match_confidence"],
                match_status=matched["match_status"],
                source="mock",
            )
        )

    for provider, mode, status in (
        ("jira", "mock", "mock"),
        ("github", "mock", "mock"),
        ("teams", "mock", "not_configured"),
    ):
        db.add(
            Integration(
                organisation_id=org.id,
                provider=provider,
                mode=mode,
                status=status,
                config={"dataset": "local development", "note": "No live provider call is made."},
            )
        )

    db.flush()
