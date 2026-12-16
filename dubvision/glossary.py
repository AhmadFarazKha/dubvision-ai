"""Glossary enforcement: required names/brands must survive translation."""

from __future__ import annotations

from .models import GlossaryTerm, Segment


def check_glossary(segment: Segment, glossary: list[GlossaryTerm],
                   forbidden_terms: list[str] | None = None) -> list[dict]:
    """Flag required terms missing from the target and forbidden terms used."""
    violations: list[dict] = []
    source_lower = segment.source_text.lower()
    for term in glossary:
        if term.source.lower() in source_lower and term.target not in segment.target_text:
            violations.append({
                "segment_index": segment.index,
                "kind": "missing_required_term",
                "source_term": term.source,
                "required_target_term": term.target,
                "note": term.note,
            })
    for forbidden in forbidden_terms or []:
        if forbidden and forbidden in segment.target_text:
            violations.append({
                "segment_index": segment.index,
                "kind": "forbidden_term_used",
                "forbidden_term": forbidden,
            })
    return violations
