"""Unit tests for DubVision AI (stdlib unittest, no third-party deps)."""

import json
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from dubvision.compress import suggest_compressions
from dubvision.glossary import check_glossary
from dubvision.manifests import build_ffmpeg_manifest, build_lip_sync_jobs
from dubvision.models import GlossaryTerm, Segment
from dubvision.pipeline import assess_job, load_job, plan_job, validate_job
from dubvision.qc import render_markdown, summarise
from dubvision.srt_io import format_timestamp, parse_srt, parse_timestamp, write_srt
from dubvision.ssml import build_ssml
from dubvision.timing import classify, estimate_seconds, prosody_rate_percent

ROOT = Path(__file__).resolve().parents[1]
SAMPLE_JOB = ROOT / "examples" / "sample_job.json"


def make_job(**overrides):
    job = {
        "title": "Test job",
        "source_language": "en",
        "target_language": "ur",
        "segments": [
            {"index": 1, "start": 0.0, "end": 4.0,
             "source_text": "Welcome to VisionGuard today.",
             "speaker": "NARRATOR"},
        ],
        "translations": [{"index": 1, "text": "ویژن گارڈ میں خوش آمدید۔"}],
        "glossary": [{"source": "VisionGuard", "target": "ویژن گارڈ"}],
        "lip_sync_backends": ["wav2lip", "musetalk", "sadtalker"],
        "video": {"input": "input.mp4"},
    }
    job.update(overrides)
    return job


class TestSrtIo(unittest.TestCase):
    def test_parse_timestamp_comma_and_dot(self):
        self.assertAlmostEqual(parse_timestamp("01:02:03,250"), 3723.25)
        self.assertAlmostEqual(parse_timestamp("00:00:05.500"), 5.5)

    def test_parse_timestamp_rejects_garbage(self):
        with self.assertRaises(ValueError):
            parse_timestamp("not-a-time")

    def test_format_timestamp_round_trip(self):
        self.assertEqual(format_timestamp(3723.25), "01:02:03,250")
        self.assertAlmostEqual(parse_timestamp(format_timestamp(61.007)), 61.007)

    def test_parse_srt_extracts_speaker_and_multiline(self):
        text = ("1\n00:00:00,500 --> 00:00:04,000\n"
                "[MANAGER] Hello there,\nwelcome back.\n\n"
                "2\n00:00:04,250 --> 00:00:07,000\nPlain line.\n")
        segments = parse_srt(text)
        self.assertEqual(len(segments), 2)
        self.assertEqual(segments[0].speaker, "MANAGER")
        self.assertEqual(segments[0].source_text, "Hello there, welcome back.")
        self.assertEqual(segments[1].speaker, "NARRATOR")
        self.assertAlmostEqual(segments[0].duration, 3.5)

    def test_parse_srt_rejects_end_before_start(self):
        with self.assertRaises(ValueError):
            parse_srt("1\n00:00:05,000 --> 00:00:04,000\nBackwards.\n")

    def test_write_srt_uses_target_text(self):
        seg = Segment(index=1, start=0.5, end=4.0, source_text="Hello",
                      target_text="سلام")
        rendered = write_srt([seg])
        self.assertIn("00:00:00,500 --> 00:00:04,000", rendered)
        self.assertIn("سلام", rendered)
        self.assertNotIn("Hello", rendered)


class TestTiming(unittest.TestCase):
    def test_estimate_seconds_positive_and_language_specific(self):
        english = estimate_seconds("Welcome to the store today everyone", "en")
        urdu = estimate_seconds("آج دکان میں سب کا خوش آمدید ہے", "ur")
        self.assertGreater(english, 0)
        self.assertGreater(urdu, 0)
        self.assertEqual(estimate_seconds("", "en"), 0.0)

    def test_estimate_rejects_unknown_language(self):
        with self.assertRaises(ValueError):
            estimate_seconds("Bonjour le monde", "fr")

    def test_classify_bands(self):
        self.assertEqual(classify(0.50), "UNDERFLOW")
        self.assertEqual(classify(0.70), "FIT")
        self.assertEqual(classify(1.00), "FIT")
        self.assertEqual(classify(1.06), "TIGHT")
        self.assertEqual(classify(1.12), "TIGHT")
        self.assertEqual(classify(1.30), "OVERFLOW")

    def test_prosody_rate_clamped_to_safe_band(self):
        self.assertEqual(prosody_rate_percent(0.60), 90)
        self.assertEqual(prosody_rate_percent(1.06), 106)
        self.assertEqual(prosody_rate_percent(1.52), 110)


class TestCompressionAndGlossary(unittest.TestCase):
    def test_overflow_suggestions_are_labelled(self):
        seg = Segment(
            index=9, start=0.0, end=4.0, source_text="Privacy stays on site.",
            target_text=("دراصل رازداری آپ کی جگہ پر محفوظ رہتی ہے اور ویڈیو "
                         "اجازت کے بغیر باہر نہیں جاتی۔"))
        kinds = [s.kind for s in suggest_compressions(seg, "ur", 1.52)]
        self.assertIn("drop_filler", kinds)
        self.assertIn("shorten_target", kinds)
        self.assertIn("split_segment", kinds)

    def test_number_spoken_form_flagged(self):
        seg = Segment(index=5, start=0.0, end=3.8,
                      source_text="Setup takes ten minutes.",
                      target_text="تنصیب 10 منٹ سے کم میں ہو جاتی ہے اور ماہر کی ضرورت نہیں پڑتی۔")
        kinds = [s.kind for s in suggest_compressions(seg, "ur", 1.32)]
        self.assertIn("number_spoken_form", kinds)

    def test_split_suggestion_has_new_timings(self):
        seg = Segment(
            index=1, start=10.0, end=14.0, source_text="Long line.",
            target_text=("دراصل رازداری آپ کی جگہ پر محفوظ رہتی ہے اور ویڈیو "
                         "اجازت کے بغیر باہر نہیں جاتی۔"))
        split = [s for s in suggest_compressions(seg, "ur", 1.5)
                 if s.kind == "split_segment"][0]
        self.assertEqual(split.extra["part_a"]["start_seconds"], 10.0)
        self.assertEqual(split.extra["part_b"]["end_seconds"], 14.0)
        self.assertLess(split.extra["part_a"]["end_seconds"], 14.0)

    def test_glossary_missing_and_forbidden_terms(self):
        seg = Segment(index=2, start=0.0, end=4.0,
                      source_text="It works in real time.",
                      target_text="یہ فوری کام کرتا ہے۔")
        violations = check_glossary(
            seg, [GlossaryTerm("real time", "ریئل ٹائم")],
            forbidden_terms=["فوری"])
        kinds = {v["kind"] for v in violations}
        self.assertEqual(kinds, {"missing_required_term", "forbidden_term_used"})

    def test_glossary_passes_when_term_present(self):
        seg = Segment(index=1, start=0.0, end=4.0,
                      source_text="Welcome to VisionGuard.",
                      target_text="ویژن گارڈ میں خوش آمدید۔")
        self.assertEqual(
            check_glossary(seg, [GlossaryTerm("VisionGuard", "ویژن گارڈ")]), [])


class TestPipeline(unittest.TestCase):
    def test_sample_job_validates(self):
        self.assertEqual(validate_job(load_job(SAMPLE_JOB)), [])

    def test_sample_job_catches_two_overflows(self):
        assessments = assess_job(load_job(SAMPLE_JOB))
        summary = summarise(assessments)
        self.assertEqual(summary["segments"], 12)
        self.assertEqual(summary["overflow"], 2)
        self.assertEqual(summary["fit"], 8)
        self.assertEqual(summary["tight"], 1)
        self.assertEqual(summary["underflow"], 1)
        self.assertEqual(summary["glossary_violations"], 1)
        self.assertEqual(summary["readiness"], "NOT READY")
        overflow_indexes = [a.segment.index for a in assessments
                            if a.verdict == "OVERFLOW"]
        self.assertEqual(overflow_indexes, [5, 9])

    def test_validate_flags_missing_translation(self):
        job = make_job(translations=[])
        self.assertTrue(any("translations" in p for p in validate_job(job)))

    def test_validate_flags_overlap(self):
        job = make_job(
            segments=[
                {"index": 1, "start": 0.0, "end": 5.0, "source_text": "One."},
                {"index": 2, "start": 4.0, "end": 8.0, "source_text": "Two."},
            ],
            translations=[{"index": 1, "text": "ایک۔"},
                          {"index": 2, "text": "دو۔"}],
        )
        self.assertTrue(any("overlaps" in p for p in validate_job(job)))

    def test_plan_writes_full_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            summary = plan_job(load_job(SAMPLE_JOB), tmp)
            out = Path(tmp)
            for name in ("target_subtitles.srt", "qc_report.json",
                         "qc_report.md", "dub_plan.json",
                         "lip_sync_jobs.json", "ffmpeg_manifest.json"):
                self.assertTrue((out / name).is_file(), name)
            self.assertEqual(len(list((out / "ssml").glob("*.ssml"))), 12)
            self.assertEqual(summary["jobs_emitted"], 36)
            qc = json.loads((out / "qc_report.json").read_text(encoding="utf-8"))
            self.assertEqual(qc["summary"]["overflow"], 2)


class TestOutputs(unittest.TestCase):
    def test_ssml_is_valid_xml_with_prosody(self):
        assessment = assess_job(make_job())[0]
        ssml = build_ssml(assessment, "ur", "test-voice")
        root = ET.fromstring(ssml)
        self.assertTrue(root.tag.endswith("speak"))
        self.assertIn(f'rate="{assessment.prosody_rate_percent}%"', ssml)
        self.assertIn("ur-PK", ssml)

    def test_lip_sync_manifest_shapes(self):
        assessments = assess_job(make_job())
        jobs = build_lip_sync_jobs(
            assessments, ["wav2lip", "musetalk", "sadtalker"], "input.mp4")
        self.assertIn("face_video", jobs["wav2lip"][0])
        self.assertIn("video_path", jobs["musetalk"][0])
        self.assertIn("driven_audio", jobs["sadtalker"][0])
        with self.assertRaises(ValueError):
            build_lip_sync_jobs(assessments, ["unknown"], "input.mp4")

    def test_ffmpeg_manifest_places_audio(self):
        manifest = build_ffmpeg_manifest(assess_job(make_job()), "input.mp4")
        commands = " ".join(c["command"] for c in manifest["commands"])
        self.assertIn("adelay=", commands)
        self.assertIn("amix=inputs=1", commands)
        self.assertIn("dubbed_output.mp4", commands)

    def test_qc_markdown_has_table_and_verdict(self):
        assessments = assess_job(load_job(SAMPLE_JOB))
        markdown = render_markdown("Sample", "en", "ur", assessments,
                                   summarise(assessments))
        self.assertIn("| # | Speaker |", markdown)
        self.assertIn("NOT READY", markdown)
        self.assertIn("OVERFLOW", markdown)


if __name__ == "__main__":
    unittest.main()
