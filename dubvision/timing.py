"""Isochrony (timing-fit) estimation for dubbed speech.

Dubbing lives or dies on isochrony: the translated line must occupy roughly
the same time slot as the original. DubVision estimates spoken duration from
language-specific speaking rates and classifies every segment.

Rates are conservative broadcast-delivery estimates, blended from character
and word rates so that short-word languages (Urdu) and long-word languages
(English) are both scored fairly::

    estimated_seconds = mean(chars / chars_per_sec, words / words_per_sec)

Punctuation and whitespace are excluded from the character count.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class SpeakingRate:
    """Speaking-rate profile for one language."""

    code: str
    name: str
    chars_per_sec: float
    words_per_sec: float
    ssml_locale: str


# English ~156 wpm presenter delivery; Urdu ~144 wpm with shorter average
# words, hence a lower character rate. Both are deliberately mid-range:
# QC should flag risk, not flatter the script.
SPEAKING_RATES: dict[str, SpeakingRate] = {
    "en": SpeakingRate("en", "English", chars_per_sec=15.0, words_per_sec=2.6,
                       ssml_locale="en-US"),
    "ur": SpeakingRate("ur", "Urdu", chars_per_sec=12.5, words_per_sec=2.4,
                       ssml_locale="ur-PK"),
}

# Verdict bands on expansion_ratio = estimated target seconds / slot seconds.
UNDERFLOW_MAX = 0.70
FIT_MAX = 1.00
TIGHT_MAX = 1.12

# Safe TTS prosody adjustment window. Beyond +/-10% most voices sound
# rushed or dragged, so overflow past this must be fixed in the text.
PROSODY_MIN_PERCENT = 90
PROSODY_MAX_PERCENT = 110


def get_rate(language: str) -> SpeakingRate:
    """Return the speaking-rate profile, raising ``ValueError`` if unknown."""
    key = language.strip().lower().split("-")[0]
    if key not in SPEAKING_RATES:
        supported = ", ".join(sorted(SPEAKING_RATES))
        raise ValueError(f"Unsupported language {language!r}; supported: {supported}")
    return SPEAKING_RATES[key]


def count_speech_units(text: str) -> tuple[int, int]:
    """Return ``(spoken_chars, words)`` ignoring punctuation and whitespace."""
    chars = sum(
        1 for ch in text
        if not ch.isspace() and not unicodedata.category(ch).startswith("P")
    )
    words = len([w for w in re.split(r"\s+", text.strip()) if w])
    return chars, words


def estimate_seconds(text: str, language: str) -> float:
    """Estimate how long ``text`` takes to speak in ``language``."""
    rate = get_rate(language)
    chars, words = count_speech_units(text)
    if chars == 0 or words == 0:
        return 0.0
    return (chars / rate.chars_per_sec + words / rate.words_per_sec) / 2.0


def classify(expansion_ratio: float) -> str:
    """Classify an expansion ratio as FIT, TIGHT, OVERFLOW, or UNDERFLOW."""
    if expansion_ratio < UNDERFLOW_MAX:
        return "UNDERFLOW"
    if expansion_ratio <= FIT_MAX:
        return "FIT"
    if expansion_ratio <= TIGHT_MAX:
        return "TIGHT"
    return "OVERFLOW"


def prosody_rate_percent(expansion_ratio: float) -> int:
    """TTS rate (%) that would fit the slot, clamped to the safe 90-110% band."""
    needed = round(expansion_ratio * 100)
    return max(PROSODY_MIN_PERCENT, min(PROSODY_MAX_PERCENT, needed))
