"""GitHub activity to Jira issue matching."""

from __future__ import annotations

from app.agents.matching import best_issue_match, build_match, match_status, score_match

ISSUES = [
    {
        "issue_key": "ATLAS-101",
        "summary": "Payments migration to the new provider",
        "description": "Stripe migration, webhooks, retries",
    },
    {
        "issue_key": "ATLAS-103",
        "summary": "Dashboard latency for large tenants",
        "description": "Slow dashboard queries for enterprise tenants",
    },
]


def test_explicit_issue_key_is_high_confidence():
    confidence, _ = score_match("ATLAS-101 add retry handling to Stripe webhooks", ISSUES[0])
    assert confidence >= 0.95


def test_keyword_match_is_moderate_confidence():
    key, confidence, reason = best_issue_match(
        "Improve dashboard query performance for large tenants", ISSUES
    )
    assert key == "ATLAS-103"
    assert 0.5 <= confidence < 0.95
    assert "overlap" in reason.lower()


def test_unrelated_activity_is_not_matched():
    key, confidence, _ = best_issue_match("Update the logo on the marketing site", ISSUES)
    assert confidence < 0.6
    assert match_status(confidence) in ("uncertain", "unmatched")


def test_build_match_sets_status_fields():
    match = build_match(
        {"kind": "commit", "external_id": "abc123", "title": "ATLAS-101 webhooks", "branch": "feature/ATLAS-101"},
        ISSUES,
    )
    assert match["matched_jira_key"] == "ATLAS-101"
    assert match["match_status"] == "matched"
    assert match["match_confidence"] >= 0.9


def test_uncertain_match_requires_review():
    assert match_status(0.5) == "uncertain"
    assert match_status(0.65) == "matched"
    assert match_status(None) == "unmatched"
