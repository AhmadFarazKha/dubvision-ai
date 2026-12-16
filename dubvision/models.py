"""Core data models for DubVision AI.

The models are deliberately small, immutable-by-convention dataclasses so the
pipeline stays easy to test and to embed in other tools.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Segment:
    """One timed source segment plus its human/LLM-provided translation."""

    index: int
    start: float  # seconds
    end: float  # seconds
    source_text: str
    target_text: str = ""
    speaker: str = "NARRATOR"

    @property
    def duration(self) -> float:
        """Slot duration in seconds (never negative)."""
        return max(0.0, self.end - self.start)


@dataclass
class GlossaryTerm:
    """A required source -> target term mapping (names, brands, jargon)."""

    source: str
    target: str
    note: str = ""


@dataclass
class Suggestion:
    """A deterministic compression suggestion. Suggestions are advisory only."""

    kind: str  # drop_filler | number_spoken_form | split_segment | shorten_target
    detail: str
    proposed_text: str = ""
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        data = {"kind": self.kind, "detail": self.detail}
        if self.proposed_text:
            data["proposed_text"] = self.proposed_text
        if self.extra:
            data.update(self.extra)
        return data


@dataclass
class SegmentAssessment:
    """Isochrony assessment for one segment, with exact numbers."""

    segment: Segment
    source_estimated_seconds: float
    target_estimated_seconds: float
    expansion_ratio: float  # estimated target duration / slot duration
    verdict: str  # FIT | TIGHT | OVERFLOW | UNDERFLOW
    prosody_rate_percent: int
    target_chars: int
    target_words: int
    suggestions: list = field(default_factory=list)
    glossary_violations: list = field(default_factory=list)

    def to_dict(self) -> dict:
        seg = self.segment
        return {
            "index": seg.index,
            "speaker": seg.speaker,
            "start_seconds": round(seg.start, 3),
            "end_seconds": round(seg.end, 3),
            "slot_seconds": round(seg.duration, 3),
            "source_text": seg.source_text,
            "target_text": seg.target_text,
            "source_estimated_seconds": round(self.source_estimated_seconds, 3),
            "target_estimated_seconds": round(self.target_estimated_seconds, 3),
            "expansion_ratio": round(self.expansion_ratio, 4),
            "verdict": self.verdict,
            "prosody_rate_percent": self.prosody_rate_percent,
            "target_chars": self.target_chars,
            "target_words": self.target_words,
            "suggestions": [s.to_dict() for s in self.suggestions],
            "glossary_violations": self.glossary_violations,
        }
