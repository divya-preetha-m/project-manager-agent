"""Jira connector.

Live mode talks to the Atlassian Cloud REST API v3 with email + API token
basic auth. Mock mode is an explicitly labelled local adapter used for
development before credentials are supplied; it never claims to be Jira.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...config import settings as default_settings
from ...models import JiraIssue, Project
from .base import IntegrationError, IntegrationNotConfigured, mode_for, project_jira_key, utcnow

logger = logging.getLogger("pm_agent.jira")


def _adf_to_text(node: Any) -> str:
    if isinstance(node, dict):
        if node.get("type") == "text":
            return node.get("text", "")
        return " ".join(_adf_to_text(child) for child in node.get("content", []) or [])
    if isinstance(node, list):
        return " ".join(_adf_to_text(child) for child in node)
    return ""


def _text_to_adf(text: str) -> dict:
    return {
        "type": "doc",
        "version": 1,
        "content": [
            {"type": "paragraph", "content": [{"type": "text", "text": text[:30000]}]}
        ],
    }


class JiraAdapter:
    provider = "jira"

    def __init__(self, db: Session, project: Project, settings=default_settings) -> None:
        self.db = db
        self.project = project
        self.settings = settings
        self.mode = mode_for(db, project.organisation_id, self.provider, settings.jira_configured())

    # --- helpers -----------------------------------------------------------
    @property
    def project_key(self) -> str | None:
        return project_jira_key(self.project)

    def _client(self) -> httpx.Client:
        if not self.settings.jira_configured():
            raise IntegrationNotConfigured(
                "Jira credentials are missing. Set JIRA_BASE_URL, JIRA_EMAIL and JIRA_API_TOKEN."
            )
        return httpx.Client(
            base_url=self.settings.jira_base_url.rstrip("/"),
            auth=(self.settings.jira_email, self.settings.jira_api_token),
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            timeout=25,
        )

    def _require_key(self) -> str:
        if not self.project_key:
            raise IntegrationError(
                "This project has no Jira project key. Set one in project settings before writing to Jira."
            )
        return self.project_key

    # --- reads -------------------------------------------------------------
    def fetch_issues(self) -> list[dict]:
        if self.mode == "mock":
            rows = self.db.scalars(
                select(JiraIssue).where(JiraIssue.project_id == self.project.id)
            ).all()
            return [
                {
                    "issue_key": issue.issue_key,
                    "summary": issue.summary,
                    "description": issue.description,
                    "status": issue.status,
                    "assignee": issue.assignee,
                    "issue_type": issue.issue_type,
                    "priority": issue.priority,
                    "url": issue.url,
                }
                for issue in rows
            ]

        jql = f"project={self._require_key()} ORDER BY updated DESC"
        with self._client() as client:
            response = client.get(
                "/rest/api/3/search/jql",
                params={
                    "jql": jql,
                    "maxResults": 50,
                    "fields": "summary,description,status,assignee,issuetype,priority",
                },
            )
            if response.status_code >= 400:
                raise IntegrationError(f"Jira returned {response.status_code}: {response.text[:300]}")
            payload = response.json()

        issues: list[dict] = []
        for item in payload.get("issues", []):
            fields = item.get("fields", {})
            issues.append(
                {
                    "issue_key": item.get("key"),
                    "summary": fields.get("summary", "(no summary)"),
                    "description": _adf_to_text(fields.get("description")),
                    "status": (fields.get("status") or {}).get("name", "Unknown"),
                    "assignee": (fields.get("assignee") or {}).get("displayName"),
                    "issue_type": (fields.get("issuetype") or {}).get("name", "Task"),
                    "priority": (fields.get("priority") or {}).get("name"),
                    "url": f"{self.settings.jira_base_url.rstrip('/')}/browse/{item.get('key')}",
                }
            )
        return issues

    # --- writes ------------------------------------------------------------
    def create_issue(
        self, *, summary: str, description: str, issue_type: str = "Task", priority: str | None = None
    ) -> dict:
        if self.mode == "mock":
            return self._mock_create(summary, description, issue_type)

        project_key = self._require_key()
        body: dict[str, Any] = {
            "fields": {
                "project": {"key": project_key},
                "summary": summary[:255],
                "description": _text_to_adf(description),
                "issuetype": {"name": issue_type},
            }
        }
        if priority:
            body["fields"]["priority"] = {"name": priority}
        with self._client() as client:
            response = client.post("/rest/api/3/issue", json=body)
            if response.status_code >= 400:
                raise IntegrationError(f"Jira create failed ({response.status_code}): {response.text[:300]}")
            data = response.json()
        return {
            "issue_key": data.get("key"),
            "status": "To Do",
            "url": f"{self.settings.jira_base_url.rstrip('/')}/browse/{data.get('key')}",
            "mode": "live",
        }

    def update_status(self, issue_key: str, status_name: str) -> dict:
        if self.mode == "mock":
            return self._mock_update_status(issue_key, status_name)

        with self._client() as client:
            transitions = client.get(f"/rest/api/3/issue/{issue_key}/transitions")
            if transitions.status_code >= 400:
                raise IntegrationError(
                    f"Jira transitions failed ({transitions.status_code}): {transitions.text[:300]}"
                )
            available = transitions.json().get("transitions", [])
            match = next(
                (t for t in available if t.get("name", "").lower() == status_name.lower()), None
            )
            if match is None:
                names = ", ".join(t.get("name", "") for t in available)
                raise IntegrationError(
                    f"Jira has no transition to '{status_name}' for {issue_key}. Available: {names}"
                )
            response = client.post(
                f"/rest/api/3/issue/{issue_key}/transitions",
                json={"transition": {"id": match["id"]}},
            )
            if response.status_code >= 400:
                raise IntegrationError(
                    f"Jira transition failed ({response.status_code}): {response.text[:300]}"
                )
        return {"issue_key": issue_key, "status": status_name, "mode": "live"}

    def add_comment(self, issue_key: str, body: str) -> dict:
        if self.mode == "mock":
            issue = self._find_mock_issue(issue_key)
            return {"issue_key": issue.issue_key, "comment": body, "mode": "mock"}
        with self._client() as client:
            response = client.post(
                f"/rest/api/3/issue/{issue_key}/comment", json={"body": _text_to_adf(body)}
            )
            if response.status_code >= 400:
                raise IntegrationError(
                    f"Jira comment failed ({response.status_code}): {response.text[:300]}"
                )
        return {"issue_key": issue_key, "comment": body, "mode": "live"}

    # --- mock adapter ------------------------------------------------------
    def _mock_create(self, summary: str, description: str, issue_type: str) -> dict:
        prefix = self.project_key or "DEMO"
        count = self.db.scalar(
            select(func.count(JiraIssue.id)).where(JiraIssue.project_id == self.project.id)
        ) or 0
        key = f"{prefix}-{100 + count + 1}"
        issue = JiraIssue(
            project_id=self.project.id,
            issue_key=key,
            summary=summary[:300],
            description=description,
            status="To Do",
            issue_type=issue_type,
            source="mock",
            synced_at=utcnow(),
        )
        self.db.add(issue)
        self.db.flush()
        return {"issue_key": key, "status": "To Do", "url": None, "mode": "mock"}

    def _find_mock_issue(self, issue_key: str) -> JiraIssue:
        issue = self.db.scalar(
            select(JiraIssue).where(
                JiraIssue.project_id == self.project.id, JiraIssue.issue_key == issue_key
            )
        )
        if issue is None:
            raise IntegrationError(f"{issue_key} does not exist in this project's synced issues.")
        return issue

    def _mock_update_status(self, issue_key: str, status_name: str) -> dict:
        issue = self._find_mock_issue(issue_key)
        issue.status = status_name
        issue.synced_at = utcnow()
        self.db.flush()
        return {"issue_key": issue_key, "status": status_name, "mode": "mock"}
