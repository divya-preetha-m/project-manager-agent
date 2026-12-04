"""Transcript evidence validation.

Every AI-generated draft must point at the transcript lines that support it.
Quotes that cannot be found in the transcript are rejected instead of being
stored as if they were evidence.
"""

from __future__ import annotations

import re
from typing import Iterable, Sequence

_NON_WORD = re.compile(r"[^a-z0-9 ]+")
_WS = re.compile(r"\s+")


def normalize(text: str) -> str:
    lowered = (text or "").lower()
    cleaned = _NON_WORD.sub(" ", lowered)
    return _WS.sub(" ", cleaned).strip()


def _tokens(text: str) -> set[str]:
    return {t for t in normalize(text).split() if len(t) > 2}


def token_overlap(a: str, b: str) -> float:
    ta, tb = _tokens(a), _tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def find_evidence(
    lines: Sequence[dict], quote: str, *, min_overlap: float = 0.8
) -> tuple[bool, list[int]]:
    """Return (found, [transcript_line_ids]).

    Priority: exact normalized substring inside a single line, then inside a
    window of up to three consecutive lines, then a high token-overlap match.
    """
    quote_norm = normalize(quote)
    if not quote_norm or not lines:
        return False, []

    ordered = sorted(lines, key=lambda line: line.get("line_number", 0))
    for line in ordered:
        if quote_norm in normalize(line.get("text", "")):
            return True, [line["id"]]

    joined = ""
    for size in (2, 3):
        for start in range(0, max(len(ordered) - size + 1, 0)):
            window = ordered[start : start + size]
            joined = normalize(" ".join(line.get("text", "") for line in window))
            if quote_norm in joined:
                return True, [line["id"] for line in window]

    best_line = None
    best_score = 0.0
    for line in ordered:
        score = token_overlap(line.get("text", ""), quote)
        if score > best_score:
            best_line, best_score = line, score
    if best_line is not None and best_score >= min_overlap:
        return True, [best_line["id"]]
    return False, []


def line_ids_for_quote(lines: Sequence[dict], quote: str) -> list[int]:
    found, ids = find_evidence(lines, quote)
    return ids if found else []


def validate_line_ids(lines: Iterable[dict], ids: Sequence[int] | None) -> tuple[bool, list[int]]:
    """Ensure referenced line ids exist and belong to this transcript."""
    valid = {line["id"] for line in lines}
    cleaned = [int(i) for i in (ids or []) if int(i) in valid]
    return bool(cleaned), cleaned
