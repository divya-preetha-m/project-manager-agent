"""Action item, risk and scope extraction behaviour."""

from __future__ import annotations

from datetime import date

from app.agents import heuristics

MONDAY = date(2026, 3, 2)

MEMBERS = [
    {"id": 10, "name": "Priya Sharma", "email": "priya@example.com"},
    {"id": 11, "name": "Marcus Chen", "email": "marcus@example.com"},
]

LINES = [
    {
        "id": 1,
        "line_number": 1,
        "speaker": "Priya Sharma",
        "text": "I will finish the payments migration by Friday.",
    },
    {
        "id": 2,
        "line_number": 2,
        "speaker": "Anand Rao",
        "text": "We need to update the onboarding documentation, but nobody owns that yet.",
    },
    {
        "id": 3,
        "line_number": 3,
        "speaker": "Marcus Chen",
        "text": "I can review the API contract by Wednesday.",
    },
    {
        "id": 4,
        "line_number": 4,
        "speaker": "Anand Rao",
        "text": "Marcus, can you also add the audit log export to the next sprint?",
    },
    {
        "id": 5,
        "line_number": 5,
        "speaker": "Priya Sharma",
        "text": "The dashboard latency bug is broken in staging, it is failing for large tenants.",
    },
    {
        "id": 6,
        "line_number": 6,
        "speaker": "Priya Sharma",
        "text": "There is a risk that the vendor sandbox stays unavailable over the weekend.",
    },
    {
        "id": 7,
        "line_number": 7,
        "speaker": "Priya Sharma",
        "text": "We depend on the platform team for the new Kafka cluster.",
    },
    {
        "id": 8,
        "line_number": 8,
        "speaker": "Marcus Chen",
        "text": "Also we need a new requirement for SSO with Okta, it wasn't in the original scope.",
    },
    {
        "id": 9,
        "line_number": 9,
        "speaker": "Anand Rao",
        "text": "We decided to move the release to the 18th because the payments migration is not finished.",
    },
]


def _by_title(items, fragment):
    return next(item for item in items if fragment.lower() in item["title"].lower())


def test_action_item_owner_and_relative_date():
    items = heuristics.extract_action_items(LINES, MEMBERS, MONDAY)
    payments = _by_title(items, "payments migration")
    payload = payments["payload"]
    assert payload["owner_user_id"] == 10
    assert payload["owner_confirmed"] is True
    assert payload["due_date"] == "2026-03-06"
    assert payload["due_date_source"] == "relative"
    assert payload["evidence_line_ids"] == [1]


def test_named_assignment_resolves_project_member():
    items = heuristics.extract_action_items(LINES, MEMBERS, MONDAY)
    audit = _by_title(items, "audit log export")
    assert audit["payload"]["owner_user_id"] == 11


def test_missing_owner_and_due_date_are_never_guessed():
    items = heuristics.extract_action_items(LINES, MEMBERS, MONDAY)
    docs = _by_title(items, "onboarding documentation")
    assert docs["payload"]["owner_user_id"] is None
    assert docs["payload"]["owner_name"] is None
    assert docs["payload"]["due_date"] is None
    assert docs["payload"]["due_date_source"] == "missing"
    assert any("owner" in note.lower() for note in docs["payload"]["notes"])
    assert any("due date" in note.lower() for note in docs["payload"]["notes"])


def test_relative_dates_use_meeting_date():
    items = heuristics.extract_action_items(LINES, MEMBERS, MONDAY)
    api = _by_title(items, "api contract")
    assert api["payload"]["due_date"] == "2026-03-04"


def test_risk_kinds_and_evidence():
    items = heuristics.extract_risks(LINES)
    kinds = {item["payload"]["kind"] for item in items}
    assert {"risk", "issue", "dependency"}.issubset(kinds)
    for item in items:
        assert item["evidence_quote"]
        assert item["payload"]["evidence_line_ids"]
        assert item["payload"]["evidence_quote"] == item["evidence_quote"]


def test_risk_updates_existing_entry_instead_of_duplicating():
    first = heuristics.extract_risks(LINES)
    target = _by_title(first, "vendor sandbox")
    fingerprint = heuristics.fingerprint_for(
        target["payload"]["kind"], target["payload"]["title"]
    )
    second = heuristics.extract_risks(
        LINES,
        [{"id": 99, "kind": "risk", "title": target["payload"]["title"], "fingerprint": fingerprint, "status": "open"}],
    )
    update = _by_title(second, "vendor sandbox")
    assert update["payload"]["update_of"] == 99
    assert update["title"].startswith("Update:")


def test_scope_change_has_quote_and_honest_impact():
    items = heuristics.extract_scope_changes(LINES, "Public API v2 and payments migration")
    sso = _by_title(items, "sso with okta")
    payload = sso["payload"]
    assert "wasn't in the original scope" in payload["transcript_quote"]
    assert payload["impact_supported"] is False
    assert "cannot be assessed" in payload["impact_assessment"].lower()
    assert payload["evidence_line_ids"] == [8]


def test_scope_change_marks_supported_impact_when_transcript_has_effort():
    lines = [
        {
            "id": 20,
            "line_number": 1,
            "speaker": "Priya Sharma",
            "text": "This is a new requirement and it will take two weeks of extra work.",
        }
    ]
    items = heuristics.extract_scope_changes(lines, "Payments migration")
    assert items[0]["payload"]["impact_supported"] is True
    assert "two weeks" in items[0]["payload"]["impact_assessment"]


def test_decisions_are_extracted_with_rationale():
    decisions = heuristics.extract_decisions(LINES)
    decision = _by_title(decisions, "move the release")
    assert decision["payload"]["rationale"]
    assert decision["evidence_line_ids"] == [9]
