"""Deterministic extraction engine used by every agent.

Design rules:
* every extracted item keeps the sentence it came from as evidence;
* owner / due date are only filled when the transcript states them;
* relative dates are resolved against the meeting date;
* duplicates inside one transcript are collapsed.
"""

from __future__ import annotations

import hashlib
import re
from datetime import date
from typing import Iterable, Sequence

from .dates import resolve_due_date
from .evidence import normalize, token_overlap
from .matching import extract_issue_keys, score_match

ACTION_TRIGGERS = re.compile(
    r"\b(i'?ll|i will|i'?m going to|we'?ll|we will|we need to|we should|need to|needs to|"
    r"should|must|action item|action:|follow up|follow-up|take care of|take ownership|"
    r"assigned to|will (?:send|share|write|prepare|review|fix|update|create|set up|schedule|"
    r"draft|check|confirm|investigate|look into|deploy|test|document|book|ping|email|"
    r"reach out|sync|migrate|refactor|ship|add|remove|build|own)|can you|could you|"
    r"please|by (?:monday|tuesday|wednesday|thursday|friday|saturday|sunday|tomorrow|"
    r"end of|next week|eod|eow|eom)|due (?:on|by))\b",
    re.IGNORECASE,
)

DECISION_TRIGGERS = re.compile(
    r"\b(we (?:have )?decided|decision(?: is|:)|we agreed|agreed to|we'?re going with|"
    r"we'?ll go with|let'?s go with|final call|signed off|we chose|the plan is|"
    r"we will proceed with|approved to proceed)\b",
    re.IGNORECASE,
)

RISK_PATTERNS = {
    "dependency": re.compile(
        r"\b(depend(?:s|ing)? on|dependency|blocked by|waiting on|waiting for|"
        r"contingent on|prerequisite)\b",
        re.IGNORECASE,
    ),
    "assumption": re.compile(r"\b(assum(?:e|es|ing|ption)|we'?re counting on|presume)\b", re.IGNORECASE),
    "issue": re.compile(
        r"\b(is broken|broken|bug|bugs|failing|failure|outage|not working|issue with|"
        r"problem with|incident|error|defect|regression)\b",
        re.IGNORECASE,
    ),
    "risk": re.compile(
        r"\b(risk|concern|concerned|worried|at risk|might slip|may slip|could slip|"
        r"slip(?:ping)?|delay(?:ed|s)?|behind schedule|cutting it close|tight timeline|"
        r"single point of failure)\b",
        re.IGNORECASE,
    ),
}

SCOPE_TRIGGERS = re.compile(
    r"\b(also (?:add|need|want|include)|can we (?:also )?add|could we (?:also )?add|"
    r"additional (?:requirement|feature|work|scope|integration)|new requirement|"
    r"new feature|out of scope|scope change|scope creep|not in (?:the )?(?:original )?scope|"
    r"wasn'?t in (?:the )?(?:original )?scope|extra work|extend (?:the )?scope|"
    r"one more thing|another thing we need)\b",
    re.IGNORECASE,
)

FIRST_PERSON = re.compile(
    r"\b(i'?ll|i will|i'?m going to|i can|i need to|i should|i'?ll take|i own)\b", re.IGNORECASE
)
ASSIGNMENT = re.compile(
    r"^(?P<name>[A-Z][A-Za-z'\-]+(?:\s+[A-Z][A-Za-z'\-]+)?)\s*(?:,)?\s+"
    r"(?:can|could|would|will|should|please|needs to|is going to|to|owns|own|takes)\b"
)
THIRD_PERSON = re.compile(
    r"\b(?P<name>[A-Z][A-Za-z'\-]+(?:\s+[A-Z][A-Za-z'\-]+)?)\s+(?:will|is going to|"
    r"can|could|should|needs to|owns|is owning)\b"
)

EFFORT_HINT = re.compile(
    r"\b(one|two|three|four|five|\d+)\s+(day|days|week|weeks|sprint|sprints|month|months)\b",
    re.IGNORECASE,
)
BUDGET_HINT = re.compile(r"\b(budget|cost|invoice|licen[cs]e|contract|dollars?|\$\s?\d+)\b", re.I)
SCHEDULE_HINT = re.compile(
    r"\b(deadline|launch|go-?live|release date|timeline|milestone|phase)\b", re.IGNORECASE
)

SMALL_TALK = re.compile(
    r"^(hi|hello|hey|thanks|thank you|good morning|good afternoon|sounds good|okay|ok|"
    r"yeah|yep|right|sure|cool|great|awesome|no problem|bye)\b",
    re.IGNORECASE,
)

SPEAKER_MATCH_STOPWORDS = {"i", "we", "you", "they", "he", "she", "it"}


def split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z0-9\"'])", text.strip())
    cleaned = [p.strip() for p in parts if len(p.strip()) > 3]
    return cleaned or ([text.strip()] if text.strip() else [])


def _sentences_for(lines: Sequence[dict]) -> Iterable[tuple[dict, str]]:
    for line in sorted(lines, key=lambda item: item.get("line_number", 0)):
        for sentence in split_sentences(line.get("text", "")):
            yield line, sentence


def _resolve_member(name: str | None, members: Sequence[dict]) -> dict | None:
    if not name:
        return None
    needle = name.strip().lower()
    for member in members:
        full = member["name"].lower()
        email_local = member.get("email", "").split("@")[0].lower()
        if needle == full or needle == email_local:
            return member
    for member in members:
        full = member["name"].lower().split()
        if full and needle == full[0]:
            return member
    return None


def detect_owner(sentence: str, speaker: str | None, members: Sequence[dict]) -> dict:
    """Identify an owner only when the transcript is explicit about it."""
    notes: list[str] = []

    for pattern in (ASSIGNMENT, THIRD_PERSON):
        match = pattern.search(sentence)
        if match:
            name = match.group("name").strip()
            if name.lower() in SPEAKER_MATCH_STOPWORDS:
                continue
            member = _resolve_member(name, members)
            if member:
                return {
                    "owner_name": member["name"],
                    "owner_user_id": member["id"],
                    "owner_confirmed": True,
                    "notes": notes,
                }
            notes.append(
                f"'{name}' was named in the transcript but is not a project member; owner needs confirmation."
            )
            return {
                "owner_name": name,
                "owner_user_id": None,
                "owner_confirmed": False,
                "notes": notes,
            }

    if FIRST_PERSON.search(sentence) and speaker:
        member = _resolve_member(speaker, members)
        if member:
            return {
                "owner_name": member["name"],
                "owner_user_id": member["id"],
                "owner_confirmed": True,
                "notes": notes,
            }
        notes.append(
            f"The speaker '{speaker}' is not linked to a project member; owner needs confirmation."
        )
        return {
            "owner_name": speaker,
            "owner_user_id": None,
            "owner_confirmed": False,
            "notes": notes,
        }

    if re.search(r"\b(we|the team|someone|somebody)\b", sentence, re.IGNORECASE):
        notes.append("The task was described as shared ('we' / team); a single owner must be assigned.")
    else:
        notes.append("No owner was stated in the transcript.")
    return {"owner_name": None, "owner_user_id": None, "owner_confirmed": False, "notes": notes}


def derive_title(sentence: str, owner_name: str | None = None) -> str:
    title = sentence.strip().rstrip(".!,; ")
    title = re.sub(
        r"^(so|okay|ok|and|then|also|yeah|right|well|now)[,\s]+", "", title, flags=re.IGNORECASE
    )
    title = re.sub(
        r"^(i'?ll|i will|i'?m going to|we'?ll|we will|we need to|we should|let'?s|please|"
        r"action item[:\s]*)\s+",
        "",
        title,
        flags=re.IGNORECASE,
    )
    if owner_name:
        title = re.sub(
            rf"^{re.escape(owner_name)}\s*,?\s*(will|can|could|should|needs to|is going to|to)\s+",
            "",
            title,
            flags=re.IGNORECASE,
        )
    title = re.sub(
        r"\s+(by|before|due|on)\s+(monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
        r"tomorrow|today|next week|end of (?:the )?(?:week|day|month)|eod|eow|eom|"
        r"the \d{1,2}(?:st|nd|rd|th)).*$",
        "",
        title,
        flags=re.IGNORECASE,
    )
    title = re.sub(r"\s+", " ", title).strip(" ,;:-")
    if len(title) < 8:
        title = sentence.strip().rstrip(".!? ")
    if len(title) > 150:
        title = title[:147].rstrip() + "..."
    return title[:1].upper() + title[1:] if title else sentence[:150]


def priority_for(text: str) -> str:
    lowered = text.lower()
    if re.search(r"\b(urgent|asap|critical|blocker|immediately|today|eod)\b", lowered):
        return "high"
    if re.search(r"\b(low priority|nice to have|later|whenever|backlog)\b", lowered):
        return "low"
    return "medium"


def _dedupe_key(*parts: str) -> str:
    return normalize(" ".join(parts))


def fingerprint_for(kind: str, title: str) -> str:
    tokens = sorted({t for t in normalize(title).split() if len(t) > 3})
    digest = hashlib.sha256(f"{kind}:{' '.join(tokens[:10])}".encode()).hexdigest()
    return digest[:32]


def _jira_link(text: str, jira_issues: Sequence[dict]) -> tuple[str | None, float | None]:
    if not jira_issues:
        return None, None
    explicit = extract_issue_keys(text)
    if explicit:
        known = {issue["issue_key"] for issue in jira_issues}
        for key in explicit:
            if key in known:
                return key, 0.95
    best_key, best_conf = None, 0.0
    for issue in jira_issues:
        confidence, _ = score_match(text, issue)
        if confidence > best_conf:
            best_key, best_conf = issue["issue_key"], confidence
    if best_key and best_conf >= 0.6:
        return best_key, round(best_conf, 2)
    return None, None


# --- extractors ------------------------------------------------------------
def extract_decisions(lines: Sequence[dict]) -> list[dict]:
    seen: set[str] = set()
    decisions: list[dict] = []
    for line, sentence in _sentences_for(lines):
        if not DECISION_TRIGGERS.search(sentence):
            continue
        key = _dedupe_key(sentence)[:160]
        if key in seen:
            continue
        seen.add(key)
        rationale = None
        if " because " in sentence.lower():
            rationale = sentence.split(" because ", 1)[1].strip().rstrip(".")
        decisions.append(
            {
                "title": derive_title(sentence)[:140],
                "payload": {
                    "text": sentence.rstrip(),
                    "rationale": rationale,
                    "evidence_quote": sentence,
                    "evidence_line_ids": [line["id"]],
                },
                "confidence": 0.82,
                "evidence_quote": sentence,
                "evidence_line_ids": [line["id"]],
            }
        )
    return decisions


def extract_action_items(
    lines: Sequence[dict],
    members: Sequence[dict],
    meeting_date: date,
    jira_issues: Sequence[dict] | None = None,
) -> list[dict]:
    jira_issues = jira_issues or []
    seen: set[str] = set()
    items: list[dict] = []
    for line, sentence in _sentences_for(lines):
        if not ACTION_TRIGGERS.search(sentence):
            continue
        if sentence.endswith("?") and not re.search(r"\b(can you|could you|will you)\b", sentence, re.I):
            continue
        owner = detect_owner(sentence, line.get("speaker"), members)
        due_date, due_source = resolve_due_date(sentence, meeting_date)
        notes = list(owner["notes"])
        if due_date is None:
            notes.append("No due date was stated in the transcript.")

        title = derive_title(sentence, owner["owner_name"])
        key = _dedupe_key(title)
        if key in seen or len(key) < 6:
            continue
        seen.add(key)

        jira_key, jira_confidence = _jira_link(sentence, jira_issues)
        confidence = 0.6
        if owner["owner_confirmed"]:
            confidence += 0.18
        if due_date is not None:
            confidence += 0.12
        if jira_key:
            confidence += 0.05
        if not owner["owner_name"] or due_date is None:
            confidence = min(confidence, 0.62)
        confidence = round(min(confidence, 0.95), 2)

        priority = priority_for(sentence)
        items.append(
            {
                "title": title,
                "payload": {
                    "title": title,
                    "description": sentence,
                    "owner_name": owner["owner_name"],
                    "owner_user_id": owner["owner_user_id"],
                    "owner_confirmed": owner["owner_confirmed"],
                    "due_date": due_date.isoformat() if due_date else None,
                    "due_date_source": due_source,
                    "priority": priority,
                    "jira_issue_key": jira_key,
                    "jira_match_confidence": jira_confidence,
                    "notes": notes,
                    "evidence_quote": sentence,
                    "evidence_line_ids": [line["id"]],
                },
                "confidence": confidence,
                "evidence_quote": sentence,
                "evidence_line_ids": [line["id"]],
                "notes": notes,
            }
        )
    return items


def _risk_kind(sentence: str) -> str:
    for kind in ("dependency", "assumption", "issue", "risk"):
        if RISK_PATTERNS[kind].search(sentence):
            return kind
    return "risk"


def _severity(sentence: str) -> str:
    lowered = sentence.lower()
    if re.search(r"\b(critical|severe|blocks? (?:the )?release|outage|data loss|security)\b", lowered):
        return "critical"
    if re.search(r"\b(slip|delay|overdue|behind|high|major|significant|losing)\b", lowered):
        return "high"
    if re.search(r"\b(minor|small|low|negligible)\b", lowered):
        return "low"
    return "medium"


def extract_risks(lines: Sequence[dict], existing_risks: Sequence[dict] | None = None) -> list[dict]:
    existing = list(existing_risks or [])
    by_fingerprint = {risk.get("fingerprint"): risk for risk in existing if risk.get("fingerprint")}
    seen: set[str] = set()
    items: list[dict] = []
    for line, sentence in _sentences_for(lines):
        kind = _risk_kind(sentence)
        any_pattern = any(pattern.search(sentence) for pattern in RISK_PATTERNS.values())
        if not any_pattern:
            continue
        title = derive_title(sentence)[:150]
        fingerprint = fingerprint_for(kind, title)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)

        match = by_fingerprint.get(fingerprint)
        if match is None:
            for candidate in existing:
                if token_overlap(candidate.get("title", ""), title) >= 0.75:
                    match = candidate
                    break

        notes: list[str] = []
        if match:
            notes.append(f"Updates existing {match.get('kind', 'risk')} #{match.get('id')} instead of creating a duplicate.")
        severity = _severity(sentence)
        items.append(
            {
                "title": f"Update: {title}" if match else title,
                "payload": {
                    "kind": kind,
                    "title": title,
                    "description": sentence,
                    "severity": severity,
                    "likelihood": "high" if severity in ("high", "critical") else "medium",
                    "owner_name": None,
                    "update_of": match.get("id") if match else None,
                    "notes": notes,
                    "evidence_quote": sentence,
                    "evidence_line_ids": [line["id"]],
                },
                "confidence": 0.78 if match else 0.7,
                "evidence_quote": sentence,
                "evidence_line_ids": [line["id"]],
                "notes": notes,
            }
        )
    return items


def extract_scope_changes(lines: Sequence[dict], scope_statement: str | None = None) -> list[dict]:
    seen: set[str] = set()
    items: list[dict] = []
    for line, sentence in _sentences_for(lines):
        if not SCOPE_TRIGGERS.search(sentence):
            continue
        title = derive_title(sentence)[:150]
        key = _dedupe_key(sentence)[:160]
        if key in seen:
            continue
        seen.add(key)

        supported = False
        impact_parts: list[str] = []
        effort = EFFORT_HINT.search(sentence)
        if effort:
            supported = True
            impact_parts.append(f"the transcript mentions {effort.group(1)} {effort.group(2)} of effort")
        if BUDGET_HINT.search(sentence):
            supported = True
            impact_parts.append("the transcript mentions a budget or licensing impact")
        if SCHEDULE_HINT.search(sentence):
            supported = True
            impact_parts.append("the transcript mentions a schedule or milestone dependency")

        if supported:
            impact = (
                "Potential impact supported by the transcript: "
                + "; ".join(impact_parts)
                + ". A follow-up estimate from the delivery team is still required."
            )
        else:
            impact = (
                "Impact cannot be assessed from the transcript: no effort, budget or schedule "
                "information was provided. Estimating this change requires input from the delivery team."
            )

        notes: list[str] = []
        if scope_statement and token_overlap(scope_statement, sentence) >= 0.5:
            notes.append(
                "This request overlaps the agreed scope statement; confirm whether it is a clarification or new scope."
            )

        items.append(
            {
                "title": title,
                "payload": {
                    "title": title,
                    "description": sentence,
                    "transcript_quote": sentence,
                    "impact_assessment": impact,
                    "impact_supported": supported,
                    "evidence_quote": sentence,
                    "evidence_line_ids": [line["id"]],
                },
                "confidence": 0.72 if supported else 0.66,
                "evidence_quote": sentence,
                "evidence_line_ids": [line["id"]],
                "notes": notes,
            }
        )
    return items


def discussion_points(lines: Sequence[dict], limit: int = 8) -> list[str]:
    candidates = []
    for line in sorted(lines, key=lambda item: item.get("line_number", 0)):
        text = (line.get("text") or "").strip()
        if len(text.split()) < 8 or SMALL_TALK.match(text):
            continue
        candidates.append(text)
    if len(candidates) <= limit:
        return candidates
    step = max(len(candidates) // limit, 1)
    return candidates[::step][:limit]


def summarize(
    meeting_title: str,
    lines: Sequence[dict],
    speakers: Sequence[str],
    decisions: Sequence[dict],
    actions: Sequence[dict],
) -> dict:
    points = discussion_points(lines)
    topics = ", ".join(points[:3]) if points else "no substantive discussion lines were detected"
    summary = (
        f"{meeting_title}: {len(speakers)} participant(s) across {len(lines)} transcript line(s). "
        f"The meeting covered: {topics}. {len(decisions)} decision(s) and {len(actions)} action item(s) "
        f"were identified from the transcript and are awaiting project manager review."
    )
    evidence_ids = [line["id"] for line in lines[: min(len(lines), 6)]]
    quote = points[0] if points else (lines[0]["text"] if lines else "")
    return {
        "summary": summary,
        "discussion_points": points,
        "speakers": list(speakers),
        "decisions": [
            {
                "text": decision["payload"]["text"],
                "rationale": decision["payload"].get("rationale"),
                "evidence_quote": decision.get("evidence_quote", ""),
                "evidence_line_ids": decision.get("evidence_line_ids", []),
            }
            for decision in decisions
        ],
        "evidence_line_ids": evidence_ids,
        "evidence_quote": quote,
    }
