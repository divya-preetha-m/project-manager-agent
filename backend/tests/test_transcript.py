"""Transcript parsing, relative date conversion and evidence validation."""

from __future__ import annotations

from datetime import date

import pytest

from app.agents.dates import resolve_due_date
from app.agents.evidence import find_evidence
from app.agents.transcript import parse_transcript

MONDAY = date(2026, 3, 2)


def test_parses_speakers_and_timestamps():
    parsed = parse_transcript(
        "[00:00:05] Anand Rao: Good morning everyone.\n"
        "Priya Sharma: I will finish the payments migration by Friday.\n"
    )
    assert len(parsed.lines) == 2
    assert parsed.lines[0].speaker == "Anand Rao"
    assert parsed.lines[0].timestamp_seconds == 5
    assert parsed.lines[1].speaker == "Priya Sharma"
    assert parsed.speakers == ["Anand Rao", "Priya Sharma"]


def test_parses_teams_vtt():
    vtt = """WEBVTT

00:00:01.000 --> 00:00:04.000
<v Anand Rao>Welcome to the weekly sync.</v>

00:00:05.000 --> 00:00:08.000
<v Priya Sharma>I will finish the migration by Friday.</v>
"""
    parsed = parse_transcript(vtt)
    assert [line.speaker for line in parsed.lines] == ["Anand Rao", "Priya Sharma"]
    assert parsed.lines[0].text == "Welcome to the weekly sync."
    assert parsed.lines[1].timestamp_seconds == 5


def test_labels_are_not_speakers():
    parsed = parse_transcript("Risk: the vendor sandbox is unavailable.\nAction: send the update.")
    assert all(line.speaker is None for line in parsed.lines)


def test_plain_text_without_speakers():
    parsed = parse_transcript("We decided to move the release.\nPriya will update the plan.")
    assert len(parsed.lines) == 2
    assert parsed.format == "text"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("I will do it by Friday", date(2026, 3, 6)),
        ("finish it tomorrow", date(2026, 3, 3)),
        ("send by end of week", date(2026, 3, 6)),
        ("send by end of month", date(2026, 3, 31)),
        ("deliver in 2 days", date(2026, 3, 4)),
        ("deliver in 2 weeks", date(2026, 3, 16)),
        ("due by the 15th", date(2026, 3, 15)),
        ("due by March 20", date(2026, 3, 20)),
        ("ship next week", date(2026, 3, 9)),
        ("next Friday", date(2026, 3, 13)),
    ],
)
def test_relative_dates_anchor_to_meeting_date(text, expected):
    resolved, source = resolve_due_date(text, MONDAY)
    assert resolved == expected
    assert source in ("relative", "explicit")


def test_missing_date_is_not_invented():
    resolved, source = resolve_due_date("I will look into the latency problem", MONDAY)
    assert resolved is None
    assert source == "missing"


def test_evidence_must_exist_in_transcript():
    lines = [
        {"id": 7, "line_number": 1, "text": "I will finish the payments migration by Friday."},
        {"id": 8, "line_number": 2, "text": "We decided to move the release to the 18th."},
    ]
    found, ids = find_evidence(lines, "finish the payments migration")
    assert found is True and ids == [7]

    found, ids = find_evidence(lines, "We decided to move the release to the 18th.")
    assert found is True and ids == [8]

    found, ids = find_evidence(lines, "we will hire two more engineers in June")
    assert found is False and ids == []


def test_evidence_spanning_two_lines():
    lines = [
        {"id": 1, "line_number": 1, "text": "There is a risk that the vendor sandbox"},
        {"id": 2, "line_number": 2, "text": "stays unavailable over the weekend."},
    ]
    found, ids = find_evidence(lines, "vendor sandbox stays unavailable over the weekend")
    assert found is True
    assert ids == [1, 2]
