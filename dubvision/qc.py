"""QC report generation: JSON data plus a human-readable Markdown report."""

from __future__ import annotations

import statistics

from .models import SegmentAssessment


def summarise(assessments: list[SegmentAssessment]) -> dict:
    """Compute summary statistics and the overall readiness verdict."""
    counts = {"FIT": 0, "TIGHT": 0, "OVERFLOW": 0, "UNDERFLOW": 0}
    for assessment in assessments:
        counts[assessment.verdict] += 1
    ratios = [a.expansion_ratio for a in assessments]
    violations = [v for a in assessments for v in a.glossary_violations]
    worst = sorted(assessments, key=lambda a: a.expansion_ratio, reverse=True)[:3]
    total = len(assessments)
    ready = counts["OVERFLOW"] == 0 and not violations
    return {
        "segments": total,
        "fit": counts["FIT"],
        "tight": counts["TIGHT"],
        "overflow": counts["OVERFLOW"],
        "underflow": counts["UNDERFLOW"],
        "fit_percent": round(100.0 * counts["FIT"] / total, 1) if total else 0.0,
        "mean_expansion_ratio": round(statistics.fmean(ratios), 4) if ratios else 0.0,
        "max_expansion_ratio": round(max(ratios), 4) if ratios else 0.0,
        "glossary_violations": len(violations),
        "worst_offenders": [
            {"index": a.segment.index, "verdict": a.verdict,
             "expansion_ratio": round(a.expansion_ratio, 4)}
            for a in worst
        ],
        "readiness": "READY" if ready else "NOT READY",
        "readiness_reason": (
            "No overflow segments and no glossary violations."
            if ready else
            f"{counts['OVERFLOW']} overflow segment(s) and "
            f"{len(violations)} glossary violation(s) must be fixed first."
        ),
    }


def render_markdown(job_title: str, source_language: str, target_language: str,
                    assessments: list[SegmentAssessment], summary: dict) -> str:
    """Render the QC report as Markdown with a per-segment table."""
    lines = [
        f"# DubVision QC Report — {job_title}",
        "",
        f"- Direction: `{source_language}` -> `{target_language}`",
        f"- Segments: **{summary['segments']}** "
        f"(FIT {summary['fit']}, TIGHT {summary['tight']}, "
        f"OVERFLOW {summary['overflow']}, UNDERFLOW {summary['underflow']})",
        f"- Fit rate: **{summary['fit_percent']}%**",
        f"- Mean expansion ratio: **{summary['mean_expansion_ratio']}** "
        f"(max {summary['max_expansion_ratio']})",
        f"- Glossary violations: **{summary['glossary_violations']}**",
        f"- Readiness: **{summary['readiness']}** — {summary['readiness_reason']}",
        "",
        "| # | Speaker | Slot (s) | Est. target (s) | Ratio | Verdict | SSML rate |",
        "|---|---------|----------|-----------------|-------|---------|-----------|",
    ]
    for a in assessments:
        seg = a.segment
        lines.append(
            f"| {seg.index} | {seg.speaker} | {seg.duration:.2f} | "
            f"{a.target_estimated_seconds:.2f} | {a.expansion_ratio:.2f} | "
            f"{a.verdict} | {a.prosody_rate_percent}% |"
        )
    lines += ["", "## Worst offenders", ""]
    for offender in summary["worst_offenders"]:
        lines.append(
            f"- Segment {offender['index']}: {offender['verdict']} "
            f"at ratio {offender['expansion_ratio']}"
        )
    lines += ["", "## Fixes required", ""]
    fixes = []
    for a in assessments:
        for suggestion in a.suggestions:
            fixes.append(f"- Segment {a.segment.index} "
                         f"`{suggestion.kind}`: {suggestion.detail}")
        for violation in a.glossary_violations:
            if violation.get("kind") == "missing_required_term":
                fixes.append(
                    f"- Segment {a.segment.index} glossary: source term "
                    f"'{violation['source_term']}' requires target term "
                    f"'{violation['required_target_term']}', which is missing."
                )
            else:
                fixes.append(
                    f"- Segment {a.segment.index} glossary: forbidden term "
                    f"'{violation.get('forbidden_term', '')}' was used."
                )
    lines += fixes or ["- None."]
    lines += [
        "",
        "_Expansion ratio = estimated target speech seconds / source slot "
        "seconds. Suggestions are advisory; DubVision never rewrites meaning._",
        "",
    ]
    return "\n".join(lines)
