"""Transcript ingestion: plain text, Teams-style speaker lines, VTT and SRT."""

from __future__ import annotations

import re
from dataclasses import dataclass, field

SPEAKER_LINE = re.compile(
    r"^(?:\[(?P<ts>\d{1,2}:\d{2}(?::\d{2})?)\]\s*)?"
    r"(?P<speaker>[A-Z][A-Za-z0-9 .'\-]{0,40}):\s+(?P<text>.+)$"
)
INLINE_TS = re.compile(r"^\[(?P<ts>\d{1,2}:\d{2}(?::\d{2})?)\]\s*(?P<rest>.*)$")
CUE_TIME = re.compile(
    r"^(?P<ts>\d{1,2}:\d{2}(?::\d{2})?[.,]\d{1,3}|\d{1,2}:\d{2}(?::\d{2})?)\s*-->\s*"
)
VOICE_TAG = re.compile(r"<v(?:\s+([^>]+))?>(.*?)(?:</v>)?$", re.IGNORECASE)
HTML_TAG = re.compile(r"<[^>]+>")

# Words that look like "Speaker:" but are labels, not people.
NON_SPEAKER_LABELS = {
    "risk",
    "risks",
    "decision",
    "decisions",
    "action",
    "action item",
    "actions",
    "note",
    "notes",
    "summary",
    "question",
    "answer",
    "todo",
    "to do",
    "blocker",
    "status",
    "update",
    "agenda",
    "context",
    "owner",
    "due",
    "topic",
    "attendees",
    "date",
}


@dataclass
class ParsedLine:
    line_number: int
    speaker: str | None
    timestamp_seconds: int | None
    timestamp_label: str | None
    text: str
    raw: str = ""


@dataclass
class ParsedTranscript:
    lines: list[ParsedLine] = field(default_factory=list)
    speakers: list[str] = field(default_factory=list)
    format: str = "text"

    @property
    def text(self) -> str:
        return "\n".join(line.raw or line.text for line in self.lines)


def parse_timestamp(value: str | None) -> tuple[int | None, str | None]:
    if not value:
        return None, None
    cleaned = value.replace(",", ".").strip()
    parts = cleaned.split(":")
    try:
        if len(parts) == 2:
            seconds = int(parts[0]) * 60 + int(float(parts[1]))
            label = f"{int(parts[0]):02d}:{int(float(parts[1])):02d}"
        else:
            seconds = int(parts[0]) * 3600 + int(parts[1]) * 60 + int(float(parts[2]))
            label = f"{int(parts[0]):02d}:{int(parts[1]):02d}:{int(float(parts[2])):02d}"
    except (ValueError, IndexError):
        return None, None
    return seconds, label


def _clean_text(text: str) -> str:
    text = HTML_TAG.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def _speaker_from_voice(block: str) -> tuple[str | None, str]:
    match = VOICE_TAG.search(block)
    if match:
        speaker = (match.group(1) or "").strip()
        return (speaker or None), _clean_text(match.group(2))
    return None, _clean_text(block)


def _parse_cue_format(raw: str) -> ParsedTranscript:
    """WEBVTT / SRT: cue timing line followed by one or more text lines."""
    result = ParsedTranscript(format="vtt")
    blocks = re.split(r"\n\s*\n", raw.strip())
    counter = 0
    for block in blocks:
        lines = [ln for ln in block.splitlines() if ln.strip()]
        if not lines or lines[0].strip().upper().startswith("WEBVTT"):
            if len(lines) <= 1:
                continue
            lines = lines[1:]
        time_index = next((i for i, ln in enumerate(lines) if CUE_TIME.match(ln.strip())), None)
        if time_index is None:
            continue
        ts_match = CUE_TIME.match(lines[time_index].strip())
        seconds, label = parse_timestamp(ts_match.group("ts") if ts_match else None)
        body_lines = lines[time_index + 1 :]
        if not body_lines:
            continue
        speaker = None
        if body_lines[0] and ":" in body_lines[0] and not body_lines[0].startswith("<"):
            candidate, _, rest = body_lines[0].partition(":")
            if candidate.strip().lower() not in NON_SPEAKER_LABELS and len(candidate) <= 40:
                speaker, body_lines = candidate.strip(), [rest.strip(), *body_lines[1:]]
        body = _clean_text(" ".join(body_lines))
        if body_lines and body_lines[0].startswith("<v"):
            speaker, body = _speaker_from_voice(" ".join(body_lines))
        if not body:
            continue
        counter += 1
        result.lines.append(
            ParsedLine(
                line_number=counter,
                speaker=speaker,
                timestamp_seconds=seconds,
                timestamp_label=label,
                text=body,
                raw=f"[{label or '--:--'}] {speaker or 'Speaker'}: {body}",
            )
        )
    return result


def parse_transcript(raw: str) -> ParsedTranscript:
    if not raw or not raw.strip():
        return ParsedTranscript()

    stripped = raw.strip()
    if stripped.upper().startswith("WEBVTT") or "-->" in stripped[:5000]:
        parsed = _parse_cue_format(stripped)
        if parsed.lines:
            parsed.speakers = _speakers(parsed.lines)
            return parsed

    result = ParsedTranscript(format="speaker_text")
    counter = 0
    for raw_line in stripped.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        timestamp_seconds = None
        timestamp_label = None
        inline = INLINE_TS.match(line)
        if inline:
            timestamp_seconds, timestamp_label = parse_timestamp(inline.group("ts"))
            line = inline.group("rest").strip()
        speaker = None
        text = line
        match = SPEAKER_LINE.match(line)
        if match and match.group("speaker").strip().lower() not in NON_SPEAKER_LABELS:
            speaker = match.group("speaker").strip()
            text = match.group("text").strip()
            if timestamp_seconds is None:
                timestamp_seconds, timestamp_label = parse_timestamp(match.group("ts"))
        text = _clean_text(text)
        if not text:
            continue
        counter += 1
        label = timestamp_label or _synthetic_label(counter)
        result.lines.append(
            ParsedLine(
                line_number=counter,
                speaker=speaker,
                timestamp_seconds=timestamp_seconds,
                timestamp_label=label,
                text=text,
                raw=raw_line.strip(),
            )
        )

    if not any(line.speaker for line in result.lines):
        result.format = "text"
    result.speakers = _speakers(result.lines)
    return result


def _speakers(lines: list[ParsedLine]) -> list[str]:
    seen: list[str] = []
    for line in lines:
        if line.speaker and line.speaker not in seen:
            seen.append(line.speaker)
    return seen


def _synthetic_label(index: int) -> str:
    minutes, seconds = divmod(index * 15, 60)
    return f"{minutes:02d}:{seconds:02d}"


def parse_attendees(transcript: ParsedTranscript, provided: list[str] | None = None) -> list[str]:
    attendees = list(provided or [])
    for speaker in transcript.speakers:
        if speaker not in attendees:
            attendees.append(speaker)
    return attendees
