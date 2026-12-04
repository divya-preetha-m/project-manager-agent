"""GitHub connector (REST API). Mock mode never claims to be GitHub."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...config import settings as default_settings
from ...models import GitHubActivity, JiraIssue, Project
from .base import IntegrationError, mode_for, utcnow

logger = logging.getLogger("pm_agent.github")


class GitHubAdapter:
    provider = "github"

    def __init__(self, db: Session, project: Project, settings=default_settings) -> None:
        self.db = db
        self.project = project
        self.settings = settings
        self.mode = mode_for(db, project.organisation_id, self.provider, settings.github_configured())
        self.owner = settings.github_owner
        self.repo = settings.github_repo

    def _client(self) -> httpx.Client:
        return httpx.Client(
            base_url="https://api.github.com",
            headers={
                "Accept": "application/vnd.github+json",
                "Authorization": f"Bearer {self.settings.github_token}",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            timeout=25,
        )

    def fetch_activity(self) -> list[dict]:
        if self.mode == "mock":
            rows = self.db.scalars(
                select(GitHubActivity).where(GitHubActivity.project_id == self.project.id)
            ).all()
            return [
                {
                    "kind": row.kind,
                    "external_id": row.external_id,
                    "title": row.title,
                    "author": row.author,
                    "url": row.url,
                    "state": row.state,
                    "branch": row.branch,
                    "occurred_at": row.occurred_at,
                }
                for row in rows
            ]

        if not self.owner or not self.repo:
            raise IntegrationError("GITHUB_OWNER and GITHUB_REPO must be set for live mode.")

        activities: list[dict] = []
        with self._client() as client:
            commits = client.get(f"/repos/{self.owner}/{self.repo}/commits", params={"per_page": 30})
            if commits.status_code >= 400:
                raise IntegrationError(
                    f"GitHub commits failed ({commits.status_code}): {commits.text[:300]}"
                )
            for commit in commits.json():
                info = commit.get("commit", {})
                activities.append(
                    {
                        "kind": "commit",
                        "external_id": commit.get("sha", "")[:12],
                        "title": (info.get("message") or "").split("\n")[0][:280],
                        "author": (info.get("author") or {}).get("name"),
                        "url": commit.get("html_url"),
                        "state": "committed",
                        "branch": None,
                        "occurred_at": (info.get("author") or {}).get("date") or utcnow().isoformat(),
                    }
                )

            pulls = client.get(
                f"/repos/{self.owner}/{self.repo}/pulls", params={"state": "all", "per_page": 30}
            )
            if pulls.status_code >= 400:
                raise IntegrationError(f"GitHub pulls failed ({pulls.status_code}): {pulls.text[:300]}")
            for pull in pulls.json():
                activities.append(
                    {
                        "kind": "pull_request",
                        "external_id": str(pull.get("number")),
                        "title": pull.get("title", ""),
                        "author": (pull.get("user") or {}).get("login"),
                        "url": pull.get("html_url"),
                        "state": pull.get("state"),
                        "branch": (pull.get("head") or {}).get("ref"),
                        "occurred_at": pull.get("updated_at") or utcnow().isoformat(),
                    }
                )

            issues = client.get(
                f"/repos/{self.owner}/{self.repo}/issues", params={"state": "all", "per_page": 30}
            )
            if issues.status_code >= 400:
                raise IntegrationError(
                    f"GitHub issues failed ({issues.status_code}): {issues.text[:300]}"
                )
            for issue in issues.json():
                if issue.get("pull_request"):
                    continue
                activities.append(
                    {
                        "kind": "issue",
                        "external_id": str(issue.get("number")),
                        "title": issue.get("title", ""),
                        "author": (issue.get("user") or {}).get("login"),
                        "url": issue.get("html_url"),
                        "state": issue.get("state"),
                        "branch": None,
                        "occurred_at": issue.get("updated_at") or utcnow().isoformat(),
                    }
                )
        return activities

    def sync(self) -> dict:
        activities = self.fetch_activity()
        issues = self.db.scalars(
            select(JiraIssue).where(JiraIssue.project_id == self.project.id)
        ).all()
        issue_dicts = [
            {"issue_key": issue.issue_key, "summary": issue.summary, "description": issue.description or ""}
            for issue in issues
        ]
        from ...agents.matching import build_match

        created = 0
        updated = 0
        for activity in activities:
            matched = build_match(activity, issue_dicts)
            existing = self.db.scalar(
                select(GitHubActivity).where(
                    GitHubActivity.project_id == self.project.id,
                    GitHubActivity.kind == matched["kind"],
                    GitHubActivity.external_id == matched["external_id"],
                )
            )
            occurred_at = _parse_datetime(matched.get("occurred_at"))
            if existing:
                existing.title = matched["title"]
                existing.match_confidence = matched["match_confidence"]
                existing.matched_jira_key = matched["matched_jira_key"]
                existing.match_status = matched["match_status"]
                existing.state = matched.get("state")
                existing.synced_at = utcnow()
                updated += 1
            else:
                self.db.add(
                    GitHubActivity(
                        project_id=self.project.id,
                        kind=matched["kind"],
                        external_id=matched["external_id"],
                        title=matched["title"],
                        author=matched.get("author"),
                        url=matched.get("url"),
                        state=matched.get("state"),
                        branch=matched.get("branch"),
                        occurred_at=occurred_at,
                        matched_jira_key=matched["matched_jira_key"],
                        match_confidence=matched["match_confidence"],
                        match_status=matched["match_status"],
                        source=self.mode,
                        synced_at=utcnow(),
                    )
                )
                created += 1
        self.db.flush()
        return {"fetched": len(activities), "created": created, "updated": updated}


def _parse_datetime(value: Any):
    from datetime import datetime, timezone

    if isinstance(value, datetime):
        return value
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError:
            pass
    return datetime.now(timezone.utc)
