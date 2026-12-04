"""Relative date resolution ("by Friday") anchored to the meeting date.

The resolver only returns a date when the transcript contains an explicit
temporal expression. It never invents a due date for an item that has none.
"""

from __future__ import annotations

import calendar
import re
from datetime import date, timedelta

WEEKDAYS = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
    "mon": 0,
    "tue": 1,
    "tues": 1,
    "wed": 2,
    "thu": 3,
    "thur": 3,
    "thurs": 3,
    "fri": 4,
    "sat": 5,
    "sun": 6,
}

MONTHS = {name.lower(): idx for idx, name in enumerate(calendar.month_name) if name}
MONTHS.update({name.lower(): idx for idx, name in enumerate(calendar.month_abbr) if name})

_WEEKDAY_RE = re.compile(
    r"\b(?P<next>next\s+)?(?:by\s+|on\s+|before\s+|due\s+)?"
    r"(?P<day>monday|tuesday|wednesday|thursday|friday|saturday|sunday|"
    r"mon|tue|tues|wed|thu|thur|thurs|fri|sat|sun)\b",
    re.IGNORECASE,
)
_IN_N_RE = re.compile(r"\bin\s+(\d{1,2})\s+(day|days|week|weeks|month|months)\b", re.IGNORECASE)
_WITHIN_RE = re.compile(r"\bwithin\s+(\d{1,2})\s+(day|days|week|weeks)\b", re.IGNORECASE)
_MONTH_DAY_RE = re.compile(
    r"\b(?:by|on|before|due)?\s*(?P<month>january|february|march|april|may|june|july|august|"
    r"september|october|november|december|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|nov|dec)"
    r"\s+(?P<day>\d{1,2})(?:st|nd|rd|th)?\b",
    re.IGNORECASE,
)
_DAY_MONTH_RE = re.compile(
    r"\b(?P<day>\d{1,2})(?:st|nd|rd|th)?\s+of\s+"
    r"(?P<month>january|february|march|april|may|june|july|august|september|october|"
    r"november|december)\b",
    re.IGNORECASE,
)
_ORDINAL_RE = re.compile(r"\b(?:by|on|before)\s+the\s+(\d{1,2})(?:st|nd|rd|th)?\b", re.IGNORECASE)
_ISO_RE = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
_EOD_RE = re.compile(r"\b(end of day|eod|cob|close of business)\b", re.IGNORECASE)
_EOW_RE = re.compile(r"\b(end of (the )?week|eow)\b", re.IGNORECASE)
_EOM_RE = re.compile(r"\b(end of (the )?month|eom)\b", re.IGNORECASE)
_NEXT_MONTH_RE = re.compile(r"\b(next month)\b", re.IGNORECASE)
_NEXT_WEEK_RE = re.compile(r"\bnext week\b", re.IGNORECASE)
_TODAY_RE = re.compile(r"\b(today|tonight|right away|immediately)\b", re.IGNORECASE)
_TOMORROW_RE = re.compile(r"\b(tomorrow)\b", re.IGNORECASE)


def _next_weekday(anchor: date, weekday: int, force_next: bool = False) -> date:
    delta = (weekday - anchor.weekday()) % 7
    if delta == 0:
        delta = 7
    elif force_next and delta < 7:
        delta += 7
    return anchor + timedelta(days=delta)


def _end_of_month(anchor: date, offset_months: int = 0) -> date:
    month_index = anchor.month - 1 + offset_months
    year = anchor.year + month_index // 12
    month = month_index % 12 + 1
    return date(year, month, calendar.monthrange(year, month)[1])


def _safe_date(year: int, month: int, day: int, anchor: date) -> date | None:
    try:
        candidate = date(year, month, day)
    except ValueError:
        return None
    if candidate <= anchor:
        if month == 12:
            candidate = _safe_date(year + 1, 1, day, anchor)
        else:
            candidate = _safe_date(year, month + 1, day, anchor)
    return candidate


def resolve_due_date(text: str, anchor: date) -> tuple[date | None, str]:
    """Return (due_date, source) where source is explicit / relative / missing."""
    if not text:
        return None, "missing"

    match = _ISO_RE.search(text)
    if match:
        try:
            return date(int(match.group(1)), int(match.group(2)), int(match.group(3))), "explicit"
        except ValueError:
            pass

    match = _MONTH_DAY_RE.search(text)
    if match:
        month = MONTHS.get(match.group("month").lower())
        day = int(match.group("day"))
        if month:
            candidate = _safe_date(anchor.year, month, day, anchor)
            if candidate:
                return candidate, "explicit"

    match = _DAY_MONTH_RE.search(text)
    if match:
        month = MONTHS.get(match.group("month").lower())
        day = int(match.group("day"))
        if month:
            candidate = _safe_date(anchor.year, month, day, anchor)
            if candidate:
                return candidate, "explicit"

    match = _IN_N_RE.search(text)
    if match:
        amount = int(match.group(1))
        unit = match.group(2).lower()
        if unit.startswith("day"):
            return anchor + timedelta(days=amount), "relative"
        if unit.startswith("week"):
            return anchor + timedelta(weeks=amount), "relative"
        return _end_of_month(anchor, offset_months=amount), "relative"

    match = _WITHIN_RE.search(text)
    if match:
        amount = int(match.group(1))
        unit = match.group(2).lower()
        delta = timedelta(days=amount) if unit.startswith("day") else timedelta(weeks=amount)
        return anchor + delta, "relative"

    if _EOD_RE.search(text) or _TODAY_RE.search(text):
        return anchor, "relative"
    if _TOMORROW_RE.search(text):
        return anchor + timedelta(days=1), "relative"
    if _EOW_RE.search(text):
        end_of_week = anchor + timedelta(days=(4 - anchor.weekday()) % 7)
        if end_of_week <= anchor:
            end_of_week += timedelta(days=7)
        return end_of_week, "relative"
    if _EOM_RE.search(text):
        return _end_of_month(anchor), "relative"
    if _NEXT_MONTH_RE.search(text):
        return _end_of_month(anchor, offset_months=1), "relative"
    if _NEXT_WEEK_RE.search(text):
        return _next_weekday(anchor, 0), "relative"

    weekday_match = _WEEKDAY_RE.search(text)
    if weekday_match:
        weekday = WEEKDAYS[weekday_match.group("day").lower()]
        force_next = bool(weekday_match.group("next"))
        return _next_weekday(anchor, weekday, force_next=force_next), "relative"

    ordinal = _ORDINAL_RE.search(text)
    if ordinal:
        candidate = _safe_date(anchor.year, anchor.month, int(ordinal.group(1)), anchor)
        if candidate:
            return candidate, "relative"

    return None, "missing"


def describe(anchor: date, due: date | None) -> str:
    if due is None:
        return "No due date stated"
    delta = (due - anchor).days
    if delta == 0:
        return "Due the day of the meeting"
    if delta > 0:
        return f"Due in {delta} day(s) ({due.isoformat()})"
    return f"Due {-delta} day(s) before the meeting ({due.isoformat()})"
