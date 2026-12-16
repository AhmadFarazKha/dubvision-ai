"""Command-line interface: ``python -m dubvision plan|validate ...``."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .pipeline import load_job, plan_job, validate_job


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dubvision",
        description="English<->Urdu dubbing production/QC layer: isochrony "
                    "fit scoring, glossary enforcement, SSML, lip-sync and "
                    "ffmpeg manifests. No MT model, no voice cloning.",
    )
    parser.add_argument("--version", action="version",
                        version=f"dubvision {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    plan = sub.add_parser("plan", help="Build the dubbing production package")
    plan.add_argument("job", help="Path to the job JSON file")
    plan.add_argument("--out", default="outputs",
                      help="Output directory (default: outputs)")

    validate = sub.add_parser("validate", help="Validate a job file only")
    validate.add_argument("job", help="Path to the job JSON file")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        job = load_job(args.job)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2

    if args.command == "validate":
        problems = validate_job(job)
        if problems:
            print(f"INVALID: {len(problems)} problem(s)")
            for problem in problems:
                print(f"  - {problem}")
            return 2
        print(f"VALID: {job.get('title', args.job)} "
              f"({job.get('source_language')} -> {job.get('target_language')}, "
              f"{len(job.get('translations', []))} translations)")
        return 0

    try:
        summary = plan_job(job, args.out)
    except (OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    print(f"DubVision plan written to {args.out}/")
    print(f"  segments={summary['segments']} fit={summary['fit']} "
          f"tight={summary['tight']} overflow={summary['overflow']} "
          f"underflow={summary['underflow']}")
    print(f"  fit_rate={summary['fit_percent']}% "
          f"mean_expansion={summary['mean_expansion_ratio']} "
          f"max_expansion={summary['max_expansion_ratio']}")
    print(f"  glossary_violations={summary['glossary_violations']} "
          f"lip_sync_jobs={summary['jobs_emitted']} "
          f"ssml_files={summary['ssml_files']}")
    print(f"  readiness={summary['readiness']} "
          f"({summary['readiness_reason']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
