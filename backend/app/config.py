"""Application configuration loaded from environment variables / .env."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "AI Project Manager Agent"
    environment: str = "development"
    secret_key: str = "dev-only-insecure-secret-change-me"
    access_token_expire_minutes: int = 720
    database_url: str = "sqlite:///./pm_agent.db"
    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    ai_provider: Literal["heuristic", "openai", "bedrock"] = "heuristic"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"
    openai_base_url: str = "https://api.openai.com/v1"
    aws_region: str = "us-east-1"
    bedrock_model_id: str = "anthropic.claude-3-5-sonnet-20240620-v1:0"

    jira_base_url: str = ""
    jira_email: str = ""
    jira_api_token: str = ""
    jira_default_project_key: str = ""

    github_token: str = ""
    github_owner: str = ""
    github_repo: str = ""

    teams_tenant_id: str = ""
    teams_client_id: str = ""
    teams_client_secret: str = ""

    mcp_servers: list[dict[str, Any]] = Field(default_factory=list)
    seed_demo_data: bool = True

    @field_validator("mcp_servers", mode="before")
    @classmethod
    def _parse_mcp_servers(cls, value: Any) -> Any:
        if value in (None, ""):
            return []
        if isinstance(value, str):
            try:
                parsed = json.loads(value)
            except json.JSONDecodeError:
                return []
            return parsed if isinstance(parsed, list) else []
        return value

    @property
    def origins(self) -> list[str]:
        return [o.strip() for o in self.allowed_origins.split(",") if o.strip()]

    # --- Connector readiness -------------------------------------------------
    def jira_configured(self) -> bool:
        return bool(self.jira_base_url and self.jira_email and self.jira_api_token)

    def github_configured(self) -> bool:
        return bool(self.github_token and self.github_owner and self.github_repo)

    def teams_configured(self) -> bool:
        return bool(self.teams_tenant_id and self.teams_client_id and self.teams_client_secret)

    @property
    def llm_configured(self) -> bool:
        if self.ai_provider == "openai":
            return bool(self.openai_api_key)
        if self.ai_provider == "bedrock":
            return True  # boto3 credential chain
        return False


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
