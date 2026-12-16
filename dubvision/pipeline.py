"""Job loading, validation, assessment, and output-package writing."""

from __future__ import annotations

import json
from pathlib import Path

from .compress import suggest_compressions
from .glossary import check_glossary
from .manifests import BACKENDS, build_ffmpeg_manifest, build_lip_sync_jobs
from .models import GlossaryTerm, Segment, SegmentAssessment
from .qc import render_markdown, summarise
from .srt_io import parse_srt, write_srt
from .ssml import build_ssml
from .timing import (
    classify,
    count_speech_units,
    estimate_seconds,
    get_rate,
    prosody_rate_percent,
)


def load_job(job_path: str | Path) -> dict:
    """Load a job JSON file. Raises ``ValueError`` on malformed JSON."""
    path = Path(job_path)
    try:
        job = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"Job file is not valid JSON: {exc}") from exc
    if not isinstance(job, dict):
        raise ValueError("Job file must contain a JSON object")
    job["_job_dir"] = str(path.resolve().parent)
    return job


def _load_source_segments(job: dict) -> list[Segment]:
    """Load source segments from ``source_srt`` or inline ``segments``."""
    if job.get("source_srt"):
        raw = Path(str(job["source_srt"]))
        candidates = [raw, Path(job.get("_job_dir", ".")) / raw]
        for candidate in candidates:
            if candidate.is_file():
                return parse_srt(candidate.read_text(encoding="utf-8"))
        raise ValueError(f"Source SRT not found: {job['source_srt']}")
    inline = job.get("segments")
    if isinstance(inline, list) and inline:
        segments = []
        for i, item in enumerate(inline, start=1):
            segments.append(Segment(
                index=int(item.get("index", i)),
                start=float(item["start"]),
                end=float(item["end"]),
                source_text=str(item.get("source_text", item.get("text", ""))),
                speaker=str(item.get("speaker", "NARRATOR")).upper(),
            ))
        return segments
    raise ValueError("Job must provide 'source_srt' or inline 'segments'")


def _glossary(job: dict) -> list[GlossaryTerm]:
    terms = []
    for item in job.get("glossary", []):
        if isinstance(item, dict):
            terms.append(GlossaryTerm(
                source=str(item.get("source", "")),
                target=str(item.get("target", "")),
                note=str(item.get("note", "")),
            ))
    return terms


def validate_job(job: dict) -> list[str]:
    """Return a list of validation problems (empty means the job is valid)."""
    problems: list[str] = []
    for field_name in ("source_language", "target_language"):
        if not job.get(field_name):
            problems.append(f"Missing required field: {field_name}")
        else:
            try:
                get_rate(str(job[field_name]))
            except ValueError as exc:
                problems.append(str(exc))
    try:
        segments = _load_source_segments(job)
    except (ValueError, KeyError, TypeError) as exc:
        problems.append(str(exc))
        return problems
    if not segments:
        problems.append("No source segments found")
    previous_end = 0.0
    for seg in segments:
        if seg.end <= seg.start:
            problems.append(f"Segment {seg.index}: end must be after start")
        if seg.start < previous_end - 1e-9:
            problems.append(f"Segment {seg.index}: overlaps the previous segment")
        if not seg.source_text.strip():
            problems.append(f"Segment {seg.index}: empty source text")
        previous_end = max(previous_end, seg.end)
    translations = job.get("translations")
    if not isinstance(translations, list) or not translations:
        problems.append("Missing 'translations' list")
    else:
        by_index = {}
        for item in translations:
            if isinstance(item, dict) and "index" in item:
                by_index[int(item["index"])] = str(item.get("text", ""))
        for seg in segments:
            if seg.index not in by_index:
                problems.append(f"Segment {seg.index}: missing translation")
            elif not by_index[seg.index].strip():
                problems.append(f"Segment {seg.index}: empty translation")
    for term in _glossary(job):
        if not term.source or not term.target:
            problems.append("Glossary entries need non-empty source and target")
    for backend in job.get("lip_sync_backends", list(BACKENDS)):
        if backend not in BACKENDS:
            problems.append(f"Unknown lip-sync backend: {backend}")
    return problems


def assess_job(job: dict) -> list[SegmentAssessment]:
    """Attach translations and assess every segment for isochrony fit."""
    problems = validate_job(job)
    if problems:
        raise ValueError("Invalid job: " + "; ".join(problems))
    segments = _load_source_segments(job)
    translations = {
        int(item["index"]): item for item in job["translations"]
        if isinstance(item, dict)
    }
    glossary = _glossary(job)
    forbidden = [str(t) for t in job.get("forbidden_terms", [])]
    assessments: list[SegmentAssessment] = []
    for seg in segments:
        item = translations[seg.index]
        seg.target_text = str(item.get("text", "")).strip()
        if item.get("speaker"):
            seg.speaker = str(item["speaker"]).upper()
        target_seconds = estimate_seconds(seg.target_text, job["target_language"])
        ratio = target_seconds / seg.duration if seg.duration else 0.0
        verdict = classify(ratio)
        chars, words = count_speech_units(seg.target_text)
        assessment = SegmentAssessment(
            segment=seg,
            source_estimated_seconds=estimate_seconds(
                seg.source_text, job["source_language"]),
            target_estimated_seconds=target_seconds,
            expansion_ratio=ratio,
            verdict=verdict,
            prosody_rate_percent=prosody_rate_percent(ratio),
            target_chars=chars,
            target_words=words,
            glossary_violations=check_glossary(seg, glossary, forbidden),
        )
        if verdict == "OVERFLOW":
            assessment.suggestions = suggest_compressions(
                seg, job["target_language"], ratio)
        assessments.append(assessment)
    return assessments


def plan_job(job: dict, out_dir: str | Path) -> dict:
    """Run the full pipeline and write the dubbing production package.

    Returns a summary dict (also written into ``qc_report.json``).
    """
    out = Path(out_dir)
    (out / "ssml").mkdir(parents=True, exist_ok=True)
    assessments = assess_job(job)
    summary = summarise(assessments)
    title = str(job.get("title", job.get("job_id", "Untitled dub job")))
    backends = list(job.get("lip_sync_backends", list(BACKENDS)))
    video_input = str(job.get("video", {}).get("input", "input.mp4"))
    voice_name = str(job.get("voice", {}).get("name", "dubvision-default"))

    segments = [a.segment for a in assessments]
    (out / "target_subtitles.srt").write_text(
        write_srt(segments, use_target=True), encoding="utf-8")

    ssml_index = []
    for assessment in assessments:
        name = f"segment_{assessment.segment.index:03d}.ssml"
        (out / "ssml" / name).write_text(
            build_ssml(assessment, job["target_language"], voice_name),
            encoding="utf-8")
        ssml_index.append({
            "segment_index": assessment.segment.index,
            "file": f"ssml/{name}",
            "prosody_rate_percent": assessment.prosody_rate_percent,
            "verdict": assessment.verdict,
        })

    lip_sync_jobs = build_lip_sync_jobs(assessments, backends, video_input)
    jobs_emitted = sum(len(v) for v in lip_sync_jobs.values())
    (out / "lip_sync_jobs.json").write_text(
        json.dumps(lip_sync_jobs, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "ffmpeg_manifest.json").write_text(
        json.dumps(build_ffmpeg_manifest(assessments, video_input),
                   ensure_ascii=False, indent=2), encoding="utf-8")

    summary = {**summary, "jobs_emitted": jobs_emitted,
               "ssml_files": len(ssml_index)}
    qc = {
        "job_id": job.get("job_id", ""),
        "title": title,
        "source_language": job["source_language"],
        "target_language": job["target_language"],
        "summary": summary,
        "segments": [a.to_dict() for a in assessments],
    }
    (out / "qc_report.json").write_text(
        json.dumps(qc, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / "qc_report.md").write_text(
        render_markdown(title, job["source_language"], job["target_language"],
                        assessments, summary),
        encoding="utf-8")
    (out / "dub_plan.json").write_text(
        json.dumps({**qc, "ssml_index": ssml_index,
                    "lip_sync_backends": backends},
                   ensure_ascii=False, indent=2), encoding="utf-8")
    return summary
