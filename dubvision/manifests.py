"""Lip-sync and ffmpeg job manifests.

DubVision emits job *manifests* only; it ships no model weights and runs no
GPU inference. Each manifest follows the input shape of a well-known open
backend so a render machine can execute it unchanged. Verify each upstream
project's license before commercial use:

- Wav2Lip (Rudrabha/Wav2Lip) -- lip-sync from face video + audio; upstream
  restricts its released weights, check the repository terms.
- MuseTalk (TMElyralab/MuseTalk) -- real-time lip-sync inpainting.
- SadTalker (OpenTalker/SadTalker) -- talking-head animation from a still
  image + audio (a different shot type; included for presenter inserts).
- FFmpeg (ffmpeg.org) -- assembly/muxing; license depends on build options.
"""

from __future__ import annotations

from .models import SegmentAssessment

BACKENDS = ("wav2lip", "musetalk", "sadtalker")


def _segment_audio(index: int) -> str:
    return f"audio/segment_{index:03d}.wav"


def build_lip_sync_jobs(assessments: list[SegmentAssessment],
                        backends: list[str], video_input: str) -> dict:
    """Build per-backend job lists, one job per segment per backend."""
    unknown = [b for b in backends if b not in BACKENDS]
    if unknown:
        raise ValueError(f"Unknown lip-sync backend(s): {', '.join(unknown)}; "
                         f"supported: {', '.join(BACKENDS)}")
    jobs: dict[str, list[dict]] = {backend: [] for backend in backends}
    for assessment in assessments:
        seg = assessment.segment
        audio = _segment_audio(seg.index)
        if "wav2lip" in jobs:
            jobs["wav2lip"].append({
                "backend": "wav2lip",
                "segment_index": seg.index,
                "face_video": video_input,
                "audio": audio,
                "outfile": f"lipsync/wav2lip_segment_{seg.index:03d}.mp4",
                "checkpoint": "wav2lip_gan.pth (user-supplied, not bundled)",
                "start_seconds": round(seg.start, 3),
                "end_seconds": round(seg.end, 3),
                "command_template": (
                    "python inference.py --checkpoint_path {checkpoint} "
                    "--face {face_video} --audio {audio} --outfile {outfile}"
                ),
            })
        if "musetalk" in jobs:
            jobs["musetalk"].append({
                "backend": "musetalk",
                "segment_index": seg.index,
                "video_path": video_input,
                "audio_path": audio,
                "bbox_shift": 0,
                "result_dir": "lipsync/musetalk",
                "outfile": f"lipsync/musetalk_segment_{seg.index:03d}.mp4",
                "start_seconds": round(seg.start, 3),
                "end_seconds": round(seg.end, 3),
            })
        if "sadtalker" in jobs:
            jobs["sadtalker"].append({
                "backend": "sadtalker",
                "segment_index": seg.index,
                "driven_audio": audio,
                "source_image": "presenter.png (user-supplied still)",
                "result_dir": "lipsync/sadtalker",
                "still": True,
                "preprocess": "full",
                "outfile": f"lipsync/sadtalker_segment_{seg.index:03d}.mp4",
                "start_seconds": round(seg.start, 3),
                "end_seconds": round(seg.end, 3),
            })
    return jobs


def build_ffmpeg_manifest(assessments: list[SegmentAssessment],
                          video_input: str) -> dict:
    """Build the ffmpeg assembly plan: place dubbed audio, then mux.

    Commands are a manifest for the render step, not executed here. Segment
    audio files are expected from the TTS step (one WAV per segment).
    """
    delays = []
    inputs = []
    for i, assessment in enumerate(assessments):
        seg = assessment.segment
        inputs.append(f"-i {_segment_audio(seg.index)}")
        delay_ms = int(round(seg.start * 1000))
        delays.append(f"[{i}:a]adelay={delay_ms}|{delay_ms}[a{i}]")
    mix_labels = "".join(f"[a{i}]" for i in range(len(assessments)))
    filtergraph = (
        ";".join(delays)
        + f";{mix_labels}amix=inputs={len(assessments)}:normalize=0[dubbed]"
    )
    return {
        "tool": "ffmpeg (user-installed; not bundled)",
        "video_input": video_input,
        "segment_audio": [_segment_audio(a.segment.index) for a in assessments],
        "commands": [
            {
                "step": "place_segment_audio_on_timeline",
                "command": (
                    "ffmpeg -y " + " ".join(inputs)
                    + f' -filter_complex "{filtergraph}"'
                    + " -map \"[dubbed]\" dubbed_audio.wav"
                ),
            },
            {
                "step": "mux_dubbed_audio_with_video",
                "command": (
                    f"ffmpeg -y -i {video_input} -i dubbed_audio.wav "
                    "-map 0:v -map 1:a -c:v copy -c:a aac -shortest dubbed_output.mp4"
                ),
            },
            {
                "step": "optional_burn_target_subtitles",
                "command": (
                    "ffmpeg -y -i dubbed_output.mp4 "
                    "-vf \"subtitles=target_subtitles.srt\" "
                    "-c:a copy dubbed_output_subtitled.mp4"
                ),
            },
        ],
        "notes": [
            "Segment WAVs come from your TTS engine rendering the SSML files.",
            "adelay places each line at its original slot start; amix sums them.",
            "Check loudness (e.g. loudnorm) on the render machine before publish.",
        ],
    }
