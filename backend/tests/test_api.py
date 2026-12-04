"""API endpoints, authentication and role-based access control."""

from __future__ import annotations

from .conftest import login


def test_health_and_root(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    body = health.json()
    assert body["status"] == "ok"
    assert body["ai_provider"] == "heuristic"
    assert client.get("/api").json()["approval_required"] is True


def test_login_rejects_bad_password(client):
    response = client.post("/api/auth/login", json={"email": "pm@demo.io", "password": "wrong"})
    assert response.status_code == 401


def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_me_returns_role(client, pm_headers):
    response = client.get("/api/auth/me", headers=pm_headers)
    assert response.json()["role"] == "project_manager"


def test_projects_are_scoped_to_membership(client, sponsor_headers):
    projects = client.get("/api/projects", headers=sponsor_headers).json()
    assert {project["key"] for project in projects} == {"ATLAS", "REL"}
    assert all("scope_statement" in project for project in projects)


def test_team_member_cannot_create_project(client, dev_headers):
    response = client.post(
        "/api/projects",
        headers=dev_headers,
        json={"key": "NOPE", "name": "Not allowed"},
    )
    assert response.status_code == 403


def test_admin_can_create_user(client, admin_headers):
    response = client.post(
        "/api/users",
        headers=admin_headers,
        json={
            "email": "new.pm@demo.io",
            "full_name": "New Manager",
            "password": "securepass123",
            "role": "project_manager",
        },
    )
    assert response.status_code == 201, response.text
    assert response.json()["role"] == "project_manager"


def test_non_admin_cannot_create_user(client, pm_headers):
    response = client.post(
        "/api/users",
        headers=pm_headers,
        json={"email": "x@demo.io", "full_name": "X", "password": "securepass123"},
    )
    assert response.status_code == 403


def test_action_items_are_limited_to_own_work_for_team_members(client, dev_headers, pm_headers):
    dev_items = client.get("/api/action-items", headers=dev_headers).json()
    me = client.get("/api/auth/me", headers=dev_headers).json()
    assert dev_items
    assert all(item["owner_user_id"] == me["id"] for item in dev_items)

    pm_items = client.get("/api/action-items", headers=pm_headers).json()
    assert len(pm_items) > len(dev_items)


def test_team_member_can_only_update_own_status(client, dev_headers, pm_headers, atlas_id):
    dev_item = client.get("/api/action-items", headers=dev_headers).json()[0]
    ok = client.patch(
        f"/api/action-items/{dev_item['id']}", headers=dev_headers, json={"status": "in_progress"}
    )
    assert ok.status_code == 200
    forbidden = client.patch(
        f"/api/action-items/{dev_item['id']}", headers=dev_headers, json={"title": "Renamed"}
    )
    assert forbidden.status_code == 403

    all_items = client.get(f"/api/action-items?project_id={atlas_id}", headers=pm_headers).json()
    unowned = next(item for item in all_items if item["owner_user_id"] != dev_item["owner_user_id"])
    denied = client.patch(
        f"/api/action-items/{unowned['id']}", headers=dev_headers, json={"status": "done"}
    )
    assert denied.status_code == 403


def test_sponsor_is_read_only(client, sponsor_headers, atlas_id):
    item = client.get(f"/api/action-items?project_id={atlas_id}", headers=sponsor_headers).json()[0]
    response = client.patch(
        f"/api/action-items/{item['id']}", headers=sponsor_headers, json={"status": "done"}
    )
    assert response.status_code == 403


def test_dashboard_shape(client, pm_headers):
    response = client.get("/api/dashboard", headers=pm_headers)
    assert response.status_code == 200, response.text
    data = response.json()
    for key in (
        "stats",
        "projects",
        "recent_meetings",
        "upcoming_deadlines",
        "recent_activity",
        "pending_drafts",
        "alerts",
        "integrations",
    ):
        assert key in data
    assert data["stats"]["total_projects"] == 2
    assert data["stats"]["overdue_tasks"] >= 1


def test_alerts_include_overdue_work(client, pm_headers):
    alerts = client.get("/api/alerts", headers=pm_headers).json()
    assert any(alert["kind"] == "overdue" for alert in alerts)


def test_integrations_are_labelled_mock(client, admin_headers):
    integrations = client.get("/api/integrations", headers=admin_headers).json()
    assert {item["provider"] for item in integrations} == {"jira", "github", "teams"}
    jira = next(item for item in integrations if item["provider"] == "jira")
    assert jira["mode"] == "mock"
    assert jira["configured"] is False
    assert "JIRA_API_TOKEN" in jira["required_env"]


def test_admin_cannot_force_live_without_credentials(client, admin_headers):
    response = client.patch("/api/integrations/jira", headers=admin_headers, json={"mode": "live"})
    assert response.status_code == 400
    assert "credentials" in response.json()["detail"].lower()


def test_non_admin_cannot_change_integrations(client, pm_headers):
    response = client.patch("/api/integrations/jira", headers=pm_headers, json={"mode": "mock"})
    assert response.status_code == 403


def test_drafts_are_manager_only(client, dev_headers, sponsor_headers):
    assert client.get("/api/drafts", headers=dev_headers).status_code == 403
    assert client.get("/api/drafts", headers=sponsor_headers).status_code == 403


def test_settings_exposes_no_secrets(client, admin_headers):
    data = client.get("/api/settings", headers=admin_headers).json()
    serialized = str(data).lower()
    assert "api_key" not in serialized
    assert data["privacy"]["private_meetings_processed"] is False
    assert data["privacy"]["training_on_customer_data"] is False


def test_history_is_org_scoped(client, dev_headers):
    response = client.get("/api/history", headers=dev_headers)
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_unauthenticated_endpoints_are_rejected(client):
    assert client.get("/api/projects").status_code == 401
    assert client.get("/api/dashboard").status_code == 401
