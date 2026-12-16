"""Deterministic compression suggestions for overflow lines.

DubVision never silently rewrites meaning. Every suggestion is labelled by
kind and left for a human (or the translator) to accept or reject:

- ``drop_filler``        -- remove listed filler words/phrases
- ``number_spoken_form`` -- flag digits whose spoken form is longer
- ``shorten_target``     -- exact character/word budget the line must meet
- ``split_segment``      -- split at a clause boundary with new timings
"""

from __future__ import annotations

import re

from .models import Segment, Suggestion
from .timing import count_speech_units, estimate_seconds, get_rate

FILLERS: dict[str, list[str]] = {
    "en": [
        "as a matter of fact", "in fact", "actually", "basically",
        "literally", "really", "very", "just", "simply", "please note that",
    ],
    "ur": ["بنیادی طور پر", "اصل میں", "یعنی کہ", "دراصل", "ویسے"],
}

_DIGIT_RE = re.compile(r"\d[\d,\.]*%?")


def _drop_fillers(text: str, language: str) -> tuple[str, list[str]]:
    """Return text with known fillers removed, plus the fillers found."""
    found: list[str] = []
    result = text
    for filler in FILLERS.get(language, []):
        pattern = re.compile(re.escape(filler), re.IGNORECASE)
        if pattern.search(result):
            found.append(filler)
            result = pattern.sub("", result)
    result = re.sub(r"\s{2,}", " ", result).strip()
    result = re.sub(r"\s+([۔،؟!.,])", r"\1", result)
    return result, found


def _split_proposal(segment: Segment, language: str) -> Suggestion | None:
    """Propose splitting the target line into two timed sub-segments."""
    words = segment.target_text.split()
    if len(words) < 6:
        return None
    # Prefer a clause boundary (comma / Urdu comma) nearest the midpoint.
    midpoint = len(words) // 2
    split_at = midpoint
    best_distance = len(words)
    for i, word in enumerate(words[:-1]):
        if word.endswith(("،", ",", "؛", ";")) and abs(i + 1 - midpoint) < best_distance:
            best_distance = abs(i + 1 - midpoint)
            split_at = i + 1
    first = " ".join(words[:split_at]).rstrip("،,؛;")
    second = " ".join(words[split_at:])
    first_seconds = estimate_seconds(first, language)
    second_seconds = estimate_seconds(second, language)
    total = first_seconds + second_seconds or 1.0
    boundary = segment.start + segment.duration * (first_seconds / total)
    return Suggestion(
        kind="split_segment",
        detail=(
            "Split at a clause boundary; needs a visual cut or a longer "
            "slot because the two halves still exceed the original slot."
        ),
        proposed_text=f"{first} || {second}",
        extra={
            "part_a": {"text": first, "start_seconds": round(segment.start, 3),
                       "end_seconds": round(boundary, 3),
                       "estimated_seconds": round(first_seconds, 3)},
            "part_b": {"text": second, "start_seconds": round(boundary, 3),
                       "end_seconds": round(segment.end, 3),
                       "estimated_seconds": round(second_seconds, 3)},
        },
    )


def suggest_compressions(segment: Segment, target_language: str,
                         expansion_ratio: float) -> list[Suggestion]:
    """Build labelled compression suggestions for an overflow segment."""
    language = get_rate(target_language).code
    suggestions: list[Suggestion] = []

    shortened, fillers = _drop_fillers(segment.target_text, language)
    if fillers and shortened != segment.target_text:
        new_ratio = estimate_seconds(shortened, language) / segment.duration \
            if segment.duration else 0.0
        suggestions.append(Suggestion(
            kind="drop_filler",
            detail=(
                f"Remove filler(s) {', '.join(fillers)}; estimated ratio "
                f"improves from {expansion_ratio:.2f} to {new_ratio:.2f}."
            ),
            proposed_text=shortened,
        ))

    numbers = _DIGIT_RE.findall(segment.target_text)
    if numbers:
        suggestions.append(Suggestion(
            kind="number_spoken_form",
            detail=(
                f"Digit token(s) {', '.join(numbers)} will be spoken in full "
                "by TTS and usually take longer than they look; confirm the "
                "shortest natural spoken form before recording."
            ),
        ))

    rate = get_rate(language)
    chars, words = count_speech_units(segment.target_text)
    max_chars = int(segment.duration * rate.chars_per_sec)
    max_words = int(segment.duration * rate.words_per_sec)
    cut_chars = max(0, chars - max_chars)
    cut_words = max(0, words - max_words)
    suggestions.append(Suggestion(
        kind="shorten_target",
        detail=(
            f"Target budget for this {segment.duration:.2f}s slot is about "
            f"{max_chars} chars / {max_words} words; current line is "
            f"{chars} chars / {words} words, so cut roughly "
            f"{cut_chars} chars / {cut_words} words without changing meaning."
        ),
    ))

    split = _split_proposal(segment, language)
    if split is not None:
        suggestions.append(split)
    return suggestions
