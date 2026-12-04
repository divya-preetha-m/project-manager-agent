"""Matching GitHub activity to Jira issues and action items."""

from __future__ import annotations

import re
from typing import Sequence

ISSUE_KEY_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,9}-\d+)\b")
WORD_RE = re.compile(r"[a-zA-Z][a-zA-Z0-9]+")

MATCH_THRESHOLD = 0.6
UNCERTAIN_THRESHOLD = 0.4

STOPWORDS = {
    "the", "and", "for", "with", "from", "this", "that", "these", "those", "are", "was",
    "were", "will", "would", "could", "should", "have", "has", "had", "into", "your",
    "you", "our", "their", "its", "not", "but", "all", "any", "can", "new", "use",
    "using", "via", "per", "over", "under", "about", "after", "before", "then", "than",
    "them", "they", "she", "he", "his", "her", "who", "how", "why", "what", "when",
    "where", "which", "also", "more", "most", "some", "such", "only", "just", "out",
    "off", "onto", "set", "get", "got", "make", "made", "need", "needs", "may", "might",
    "must", "does", "did", "doing", "been", "being", "add", "added", "update", "updated",
}


def extract_issue_keys(text: str) -> list[str]:
    return sorted(set(ISSUE_KEY_RE.findall(text or "")))


def _keywords(text: str) -> set[str]:
    return {
        token
        for token in WORD_RE.findall((text or "").lower())
        if len(token) > 2 and token not in STOPWORDS
    }


def _coverage(activity: set[str], issue: set[str]) -> float:
    if not activity or not issue:
        return 0.0
    return len(activity & issue) / len(activity)


def score_match(activity_text: str, issue: dict) -> tuple[float, str]:
    """Return (confidence, rationale). Explicit issue keys beat text coverage."""
    keys = extract_issue_keys(activity_text)
    issue_key = issue.get("issue_key", "")
    if issue_key and issue_key.upper() in keys:
        return 0.97, f"Explicit issue key {issue_key} found in the activity"

    activity_tokens = _keywords(activity_text)
    issue_tokens = _keywords(f"{issue.get('summary', '')} {issue.get('description', '')}")
    coverage = _coverage(activity_tokens, issue_tokens)
    if coverage >= 0.75:
        return round(min(0.92, 0.72 + coverage * 0.2), 2), "Strong summary keyword coverage"
    if coverage >= 0.5:
        return round(0.6 + (coverage - 0.5) * 0.8, 2), "Moderate keyword overlap"
    if coverage >= 0.34:
        return round(0.4 + (coverage - 0.34) * 1.1, 2), "Partial keyword overlap - needs human review"
    return round(coverage * 0.6, 2), "No reliable match"


def best_issue_match(activity_text: str, issues: Sequence[dict]) -> tuple[str | None, float, str]:
    best_key: str | None = None
    best_conf = 0.0
    best_reason = "No candidate issues"
    for issue in issues:
        confidence, reason = score_match(activity_text, issue)
        if confidence > best_conf:
            best_key, best_conf, best_reason = issue.get("issue_key"), confidence, reason
    return best_key, best_conf, best_reason


def match_status(confidence: float | None) -> str:
    if confidence is None:
        return "unmatched"
    if confidence >= MATCH_THRESHOLD:
        return "matched"
    if confidence >= UNCERTAIN_THRESHOLD:
        return "uncertain"
    return "unmatched"


def build_match(activity: dict, issues: Sequence[dict]) -> dict:
    """Attach match metadata to a raw GitHub activity dict."""
    text = " ".join(
        str(part)
        for part in (
            activity.get("title", ""),
            activity.get("branch", ""),
            activity.get("body", ""),
        )
        if part
    )
    key, confidence, reason = best_issue_match(text, issues)
    status = match_status(confidence) if key else "unmatched"
    return {**activity, "matched_jira_key": key, "match_confidence": confidence, "match_status": status, "match_reason": reason}
