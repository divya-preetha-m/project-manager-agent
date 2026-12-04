"""Microsoft Teams (Graph) connector for meeting transcripts.

Graph transcript access requires application permissions
(OnlineMeetingTranscript.Read.All) and an organiser user id. When credentials
are absent the connector is explicitly disabled and the UI directs the user to
transcript upload instead.
"""

from __future__ import annotations

import logging

import httpx

from ...config import settings as default_settings
from .base import IntegrationError, IntegrationNotConfigured

logger = logging.getLogger("pm_agent.teams")


class TeamsAdapter:
    provider = "teams"

    def __init__(self, settings=default_settings) -> None:
        self.settings = settings

    @property
    def configured(self) -> bool:
        return self.settings.teams_configured()

    def _token(self) -> str:
        if not self.configured:
            raise IntegrationNotConfigured(
                "Microsoft Teams is not configured. Set TEAMS_TENANT_ID, TEAMS_CLIENT_ID and "
                "TEAMS_CLIENT_SECRET, or upload the transcript instead."
            )
        response = httpx.post(
            f"https://login.microsoftonline.com/{self.settings.teams_tenant_id}/oauth2/v2.0/token",
            data={
                "client_id": self.settings.teams_client_id,
                "client_secret": self.settings.teams_client_secret,
                "scope": "https://graph.microsoft.com/.default",
                "grant_type": "client_credentials",
            },
            timeout=20,
        )
        if response.status_code >= 400:
            raise IntegrationError(f"Teams token request failed ({response.status_code})")
        return response.json()["access_token"]

    def list_online_meetings(self, organiser_id: str) -> list[dict]:
        token = self._token()
        response = httpx.get(
            f"https://graph.microsoft.com/v1.0/users/{organiser_id}/onlineMeetings",
            headers={"Authorization": f"Bearer {token}"},
            timeout=20,
        )
        if response.status_code >= 400:
            raise IntegrationError(
                f"Teams meeting lookup failed ({response.status_code}): {response.text[:300]}"
            )
        return [
            {
                "id": item.get("id"),
                "subject": item.get("subject"),
                "start": (item.get("startDateTime") or ""),
                "end": (item.get("endDateTime") or ""),
                "join_url": item.get("joinWebUrl"),
            }
            for item in response.json().get("value", [])
        ]

    def get_transcript(self, meeting_id: str) -> str:
        token = self._token()
        headers = {"Authorization": f"Bearer {token}"}
        listing = httpx.get(
            f"https://graph.microsoft.com/v1.0/onlineMeetings/{meeting_id}/transcripts",
            headers=headers,
            timeout=20,
        )
        if listing.status_code >= 400:
            raise IntegrationError(
                f"Teams transcript listing failed ({listing.status_code}): {listing.text[:300]}"
            )
        items = listing.json().get("value", [])
        if not items:
            raise IntegrationError("No transcripts are available for this Teams meeting.")
        transcript_id = items[0].get("id")
        content = httpx.get(
            f"https://graph.microsoft.com/v1.0/onlineMeetings/{meeting_id}/transcripts/{transcript_id}/content",
            headers={**headers, "Accept": "text/vtt"},
            timeout=30,
        )
        if content.status_code >= 400:
            raise IntegrationError(
                f"Teams transcript download failed ({content.status_code}): {content.text[:300]}"
            )
        return content.text

    def check(self) -> dict:
        if not self.configured:
            return {
                "provider": "teams",
                "mode": "disabled",
                "status": "not_configured",
                "message": "Credentials missing; transcript upload remains available.",
            }
        try:
            self._token()
            return {"provider": "teams", "mode": "live", "status": "connected", "message": "Token acquired."}
        except IntegrationError as exc:
            return {"provider": "teams", "mode": "live", "status": "error", "message": str(exc)}
