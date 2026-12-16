"""SSML generation for TTS engines, with slot-fitting prosody rates."""

from __future__ import annotations

from xml.sax.saxutils import escape

from .models import SegmentAssessment
from .timing import get_rate


def build_ssml(assessment: SegmentAssessment, target_language: str,
               voice_name: str = "dubvision-default") -> str:
    """Build one SSML document whose prosody rate fits the segment slot.

    The rate is clamped to the safe 90-110% band by the timing layer; an
    OVERFLOW segment therefore still needs a text fix, which the QC report
    states explicitly instead of hiding it behind extreme speed-up.
    """
    rate = get_rate(target_language)
    seg = assessment.segment
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        f'<speak version="1.0" xmlns="http://www.w3.org/2001/10/synthesis" '
        f'xml:lang="{rate.ssml_locale}">\n'
        f'  <!-- segment {seg.index} speaker={seg.speaker} '
        f'slot={seg.duration:.2f}s verdict={assessment.verdict} -->\n'
        f'  <voice name="{escape(voice_name, {chr(34): "&quot;"})}">\n'
        f'    <prosody rate="{assessment.prosody_rate_percent}%">'
        f'{escape(seg.target_text)}</prosody>\n'
        "  </voice>\n"
        "</speak>\n"
    )
