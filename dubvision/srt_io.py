"""Robust SRT parsing and writing.

Supports ``HH:MM:SS,mmm`` and ``HH:MM:SS.mmm`` timestamps, multi-line cues,
optional numeric cue indices, and ``[SPEAKER]`` tags at the start of a cue.
"""

from __future__ import annotations

import re

from .models import Segment

_TIMESTAMP_RE = re.compile(
    r"(?P<h>\d{1,3}):(?P<m>[0-5]\d):(?P<s>[0-5]\d)[,.](?P<ms>\d{1,3})"
)
_SPEAKER_RE = re.compile(r"^\[([A-Za-z][A-Za-z0-9 _\-]{0,40})\]\s*")


def parse_timestamp(value: str) -> float:
    """Parse an SRT timestamp into seconds. Raises ``ValueError`` if invalid."""
    match = _TIMESTAMP_RE.fullmatch(value.strip())
    if not match:
        raise ValueError(f"Invalid SRT timestamp: {value!r}")
    ms = match.group("ms").ljust(3, "0")
    return (
        int(match.group("h")) * 3600
        + int(match.group("m")) * 60
        + int(match.group("s"))
        + int(ms) / 1000.0
    )


def format_timestamp(seconds: float) -> str:
    """Format seconds as an SRT ``HH:MM:SS,mmm`` timestamp."""
    if seconds < 0:
        raise ValueError("Timestamp cannot be negative")
    total_ms = int(round(seconds * 1000))
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def parse_srt(text: str) -> list[Segment]:
    """Parse SRT text into segments, extracting ``[SPEAKER]`` tags."""
    normalised = text.replace("\r\n", "\n").replace("\r", "\n").strip()
    if not normalised:
        return []
    segments: list[Segment] = []
    for block in re.split(r"\n\s*\n", normalised):
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        if not lines:
            continue
        # Optional numeric cue index.
        if lines[0].isdigit():
            lines = lines[1:]
        if not lines or "-->" not in lines[0]:
            raise ValueError(f"Malformed SRT cue (missing timing line): {block!r}")
        start_raw, _, end_raw = lines[0].partition("-->")
        # Timing lines may carry position metadata after the end time.
        end_token = end_raw.strip().split()[0] if end_raw.strip() else ""
        start = parse_timestamp(start_raw.strip())
        end = parse_timestamp(end_token)
        if end <= start:
            raise ValueError(f"SRT cue ends before it starts: {block!r}")
        body = " ".join(lines[1:]).strip()
        speaker = "NARRATOR"
        speaker_match = _SPEAKER_RE.match(body)
        if speaker_match:
            speaker = speaker_match.group(1).strip().upper().replace(" ", "_")
            body = body[speaker_match.end():].strip()
        segments.append(
            Segment(
                index=len(segments) + 1,
                start=start,
                end=end,
                source_text=body,
                speaker=speaker,
            )
        )
    return segments


def write_srt(segments: list[Segment], *, use_target: bool = True,
              include_speaker: bool = False) -> str:
    """Render segments as SRT text (target text by default)."""
    blocks = []
    for seg in segments:
        text = seg.target_text if use_target else seg.source_text
        if include_speaker:
            text = f"[{seg.speaker}] {text}"
        blocks.append(
            f"{seg.index}\n"
            f"{format_timestamp(seg.start)} --> {format_timestamp(seg.end)}\n"
            f"{text}"
        )
    return "\n\n".join(blocks) + ("\n" if blocks else "")
