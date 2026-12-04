"""End-to-end workflow: transcript upload -> AI drafts -> approval -> Jira -> history."""

from __future__ import annotations

from .conftest import login

TRANSCRIPT = """[00:00:05] Marcus Chen: I'll prepare the rollback plan by end of week.
[00:00:30] Priya Sharma: There is a risk that the vendor sandbox stays unavailable over the weekend.
[00:01:00] Anand Rao: We also need a new requirement for SSO with Okta, it wasn't in the original scope.
[00:01:30] Anand Rao: We decided to keep the API versioned under /v2.
"""

EVIDENCE_TYPES = {"meeting_summary", "decision", "action_item", "risk", "scope_change"}


def _upload(client, headers, project_id, *, title="Rollout planning", private=False):
    response = client.post(
        "/api/meetings/upload",
        headers=headers,
        data={
            "project_id": str(project_id),
            "title": title,
            "meeting_date": "2026-03-02T10:00:00+00:00",
            "attendees": "Marcus Chen, Priya Sharma",
            "is_private": "true" if private else "false",
        },
        files={"file": ("rollout.txt", TRANSCRIPT, "text/plain")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_full_workflow_from_upload_to_jira(client, pm_headers, dev_headers, atlas_id):
    meeting = _upload(client, pm_headers, atlas_id)
    assert meeting["line_count"] == 4

    jira_before = client.get(
        f"/api/integrations/jira/issues?project_id={atlas_id}", headers=pm_headers
    ).json()
    risk_before = client.get(f"/api/risks?project_id={atlas_id}", headers=pm_headers).json()

    analysis = client.post(
        f"/api/meetings/{meeting['id']}/analyze", headers=pm_headers, json={}
    )
    assert analysis.status_code == 200, analysis.text
    body = analysis.json()
    assert body["engine"] == "deterministic"
    assert body["orchestration"] in ("langgraph", "sequential")
    assert body["drafts_created"] > 0
    assert body["validation"]["accepted"] == body["drafts_created"]

    drafts = body["drafts"]
    for draft in drafts:
        if draft["draft_type"] in EVIDENCE_TYPES:
            assert draft["evidence_line_ids"], draft["title"]
            assert draft["evidence_quote"], draft["title"]

    action = next(
        draft
        for draft in drafts
        if draft["draft_type"] == "action_item" and draft["payload"]["owner_user_id"]
    )
    assert action["payload"]["due_date"] == "2026-03-06"
    assert action["payload"]["owner_name"] == "Marcus Chen"

    approved = client.post(f"/api/drafts/{action['id']}/approve", headers=pm_headers, json={})
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "approved"
    assert approved.json()["applied_entity_type"] == "action_item"

    items = client.get(f"/api/action-items?project_id={atlas_id}", headers=pm_headers).json()
    created = next(item for item in items if item["source_draft_id"] == action["id"])
    assert created["jira_issue_key"], "approved action item should be written to the Jira adapter"
    assert created["evidence_line_ids"]

    jira_after = client.get(
        f"/api/integrations/jira/issues?project_id={atlas_id}", headers=pm_headers
    ).json()
    assert len(jira_after) == len(jira_before) + 1

    # Re-approving is idempotent: no duplicate action item or Jira issue.
    again = client.post(f"/api/drafts/{action['id']}/approve", headers=pm_headers, json={})
    assert again.status_code == 200
    items_after = client.get(f"/api/action-items?project_id={atlas_id}", headers=pm_headers).json()
    jira_again = client.get(
        f"/api/integrations/jira/issues?project_id={atlas_id}", headers=pm_headers
    ).json()
    assert len(items_after) == len(items)
    assert len(jira_again) == len(jira_after)

    # The owner (Marcus) is notified only after approval.
    marcus_headers = login(client, "marcus@demo.io")
    notifications = client.get("/api/notifications", headers=marcus_headers).json()
    assert any("action item" in note["title"].lower() for note in notifications)

    history = client.get(f"/api/history?project_id={atlas_id}", headers=pm_headers).json()
    actions = {entry["action"] for entry in history}
    assert "draft.approved.action_item" in actions

    # Rejecting a risk draft leaves the risk log unchanged.
    risk_draft = next(draft for draft in drafts if draft["draft_type"] == "risk")
    rejected = client.post(f"/api/drafts/{risk_draft['id']}/reject", headers=pm_headers, json={"note": "Duplicate"})
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "rejected"
    risk_after = client.get(f"/api/risks?project_id={atlas_id}", headers=pm_headers).json()
    assert len(risk_after) == len(risk_before)


def test_team_member_cannot_analyze_or_approve(client, pm_headers, dev_headers, atlas_id):
    meeting = _upload(client, pm_headers, atlas_id, title="Permissions check")
    analyze = client.post(f"/api/meetings/{meeting['id']}/analyze", headers=dev_headers, json={})
    assert analyze.status_code == 403

    analysis = client.post(
        f"/api/meetings/{meeting['id']}/analyze", headers=pm_headers, json={}
    ).json()
    draft = analysis["drafts"][0]
    approve = client.post(f"/api/drafts/{draft['id']}/approve", headers=dev_headers, json={})
    assert approve.status_code == 403


def test_edit_then_approve_records_change(client, pm_headers, atlas_id):
    meeting = _upload(client, pm_headers, atlas_id, title="Edit flow")
    analysis = client.post(
        f"/api/meetings/{meeting['id']}/analyze", headers=pm_headers, json={}
    ).json()
    action = next(draft for draft in analysis["drafts"] if draft["draft_type"] == "action_item")
    edited = client.patch(
        f"/api/drafts/{action['id']}",
        headers=pm_headers,
        json={
            "payload": {"title": "Prepare and socialise the rollback plan", "due_date": "2026-03-10"},
            "review_note": "Clarified scope",
        },
    )
    assert edited.status_code == 200, edited.text
    assert edited.json()["status"] == "edited"
    assert edited.json()["payload"]["title"] == "Prepare and socialise the rollback plan"

    approved = client.post(f"/api/drafts/{action['id']}/approve", headers=pm_headers, json={})
    assert approved.status_code == 200
    item = next(
        item
        for item in client.get(f"/api/action-items?project_id={atlas_id}", headers=pm_headers).json()
        if item["source_draft_id"] == action["id"]
    )
    assert item["due_date"] == "2026-03-10"


def test_private_meetings_are_never_processed_or_exposed(client, pm_headers, dev_headers, atlas_id):
    meeting = _upload(client, pm_headers, atlas_id, title="Leadership review", private=True)
    response = client.post(f"/api/meetings/{meeting['id']}/analyze", headers=pm_headers, json={})
    assert response.status_code == 409
    assert "private" in response.json()["detail"].lower()

    assert client.get(f"/api/meetings/{meeting['id']}", headers=dev_headers).status_code == 404
    visible = client.get("/api/meetings", headers=dev_headers).json()
    assert all(item["id"] != meeting["id"] for item in visible)
    assert all(item["is_private"] is False for item in visible)


def test_invalid_evidence_is_rejected_before_apply(client, pm_headers, atlas_id):
    meeting = _upload(client, pm_headers, atlas_id, title="Evidence validation")
    analysis = client.post(
        f"/api/meetings/{meeting['id']}/analyze", headers=pm_headers, json={}
    ).json()
    action = next(draft for draft in analysis["drafts"] if draft["draft_type"] == "action_item")
    edited = client.patch(
        f"/api/drafts/{action['id']}",
        headers=pm_headers,
        json={"payload": {"evidence_quote": "The budget was approved for two more engineers."}},
    )
    assert edited.status_code == 200
    approve = client.post(f"/api/drafts/{action['id']}/approve", headers=pm_headers, json={})
    assert approve.status_code == 422
    assert "evidence" in str(approve.json()["detail"]).lower()
