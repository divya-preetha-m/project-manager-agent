"""Integration adapters. Every adapter exposes its real mode so the UI can be honest."""

from .base import IntegrationError, IntegrationNotConfigured
from .github import GitHubAdapter
from .jira import JiraAdapter
from .mcp import MCPRegistry
from .teams import TeamsAdapter

__all__ = [
    "IntegrationError",
    "IntegrationNotConfigured",
    "JiraAdapter",
    "GitHubAdapter",
    "TeamsAdapter",
    "MCPRegistry",
]
