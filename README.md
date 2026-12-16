# DubVision AI — English ⇄ Urdu Dubbing Production & QC Layer

**Speech / audio AI + multimodal localization tooling by Ahmad Faraz Khan.**

DubVision AI takes a source SRT plus human- or LLM-provided translated lines
and makes them **dub-ready**: it scores every line for timing fit
(isochrony), flags lines that are too long for their slot, enforces a
glossary of names/brands, and emits the full production package a render
step needs — SSML for TTS, target subtitles, lip-sync job manifests, an
ffmpeg assembly manifest, and a QC report with an explicit readiness verdict.

> **Honest scope:** DubVision does **not** translate with a model and does
> **not** clone voices. Translation quality stays with the human/LLM who
> wrote the lines; DubVision is the production/QC layer that catches the
> timing and terminology problems that normally surface only after expensive
> TTS and GPU lip-sync rendering.

![Isochrony QC chart](outputs/qc_chart.png)

![CLI output](outputs/cli_output.png)

## The problem

Dubbing fails on timing, not just translation. A faithful Urdu line can take
50% longer to speak than the English original, so it overflows its slot,
breaks lip-sync, and forces re-recording. Typical pipelines discover this
*after* synthesis. DubVision moves that check to before synthesis:

- **Isochrony fit scoring** per segment with exact numbers
- **Compression suggestions** that never silently rewrite meaning
- **Glossary enforcement** so product names survive translation
- **Render-ready manifests** so TTS + lip-sync + ffmpeg run unchanged

## Features

- **SRT parser/writer** — robust `HH:MM:SS,mmm` / `.mmm` timestamps,
  multi-line cues, optional cue indices, `[SPEAKER]` tags
- **Isochrony scoring** — language-specific speaking rates (chars/sec +
  words/sec, blended), expansion ratio, verdict per segment:
  `FIT` / `TIGHT` / `OVERFLOW` / `UNDERFLOW`
- **Compression suggestions** for overflow lines, each labelled by kind:
  `drop_filler`, `number_spoken_form`, `shorten_target` (exact char/word
  budget), `split_segment` (clause split with new timings)
- **Glossary enforcement** — required source→target term mappings and
  forbidden terms, violations flagged per segment
- **SSML generation** per segment with prosody rate adjusted inside the
  safe 90–110% band to fit the slot
- **Target-language subtitle SRT** on the original timings
- **Lip-sync job manifests** in Wav2Lip, MuseTalk, and SadTalker input shapes
- **ffmpeg assembly manifest** — `adelay` + `amix` timeline placement, mux,
  optional subtitle burn-in
- **QC report** — JSON + Markdown, per-segment table, summary stats
  (fit %, mean/max expansion, worst offenders), readiness verdict
- **Pure Python standard library**, zero runtime dependencies, Python 3.10+

### Speaking-rate model

| Language | Chars/sec | Words/sec | SSML locale |
|----------|-----------|-----------|-------------|
| English  | 15.0      | 2.6       | `en-US`     |
| Urdu     | 12.5      | 2.4       | `ur-PK`     |

`estimated_seconds = mean(chars / chars_per_sec, words / words_per_sec)`
(punctuation excluded). Blending character and word rates keeps scoring fair
across long-word English and short-word Urdu.

### Verdict bands (expansion ratio = estimated target seconds / slot seconds)

| Ratio        | Verdict    | Meaning                                  |
|--------------|------------|------------------------------------------|
| `< 0.70`     | UNDERFLOW  | Line ends early; dead air                |
| `0.70–1.00`  | FIT        | Speaks comfortably inside the slot       |
| `1.00–1.12`  | TIGHT      | Fits with SSML rate up to 110%           |
| `> 1.12`     | OVERFLOW   | Must shorten/split before recording      |

## Architecture

```mermaid
flowchart LR
    A[Source SRT<br/>speaker tags] --> D[Segment model]
    B[Translated lines<br/>job JSON] --> D
    C[Glossary<br/>required terms] --> E[Glossary check]
    D --> F[Isochrony scoring<br/>speaking-rate model]
    F --> G{Overflow?}
    G -->|yes| H[Compression suggestions<br/>labelled, advisory]
    G -->|no| I[SSML per segment<br/>prosody 90-110%]
    E --> J[QC report<br/>JSON + Markdown]
    H --> J
    I --> K[TTS engine<br/>external]
    F --> L[Lip-sync manifests<br/>Wav2Lip / MuseTalk / SadTalker]
    F --> M[ffmpeg manifest<br/>adelay + amix + mux]
    F --> N[Target subtitles SRT]
```

## Measured results (sample job)

The sample is an original 12-segment English product-demo script with Urdu
translations written for this project. Segments 5 and 9 are deliberately
over-long, and segment 2 deliberately breaks one glossary term, so the QC
layer has real defects to catch:

| Metric | Measured |
|--------|----------|
| Segments | 12 |
| FIT / TIGHT / OVERFLOW / UNDERFLOW | 8 / 1 / 2 / 1 |
| Fit rate | 66.7% |
| Mean expansion ratio | 0.9713 |
| Max expansion ratio | 1.5154 (segment 9) |
| Glossary violations | 1 (segment 2, `real time`) |
| Lip-sync jobs emitted | 36 (12 segments × 3 backends) |
| SSML files emitted | 12 |
| Readiness | **NOT READY** — correctly blocked until fixes land |
| Pipeline runtime | ~0.1–0.4 s (see `outputs/measured.json`; reruns vary) |
| Tests | 24 unit tests, all passing |

Reproduce with `python scripts/run_demo.py` — it reruns the pipeline and
regenerates `outputs/qc_chart.png`, `outputs/cli_output.png`, and
`outputs/measured.json` from real output. A presenter-led demo walkthrough
(57.3s, English voiceover, burned-in captions, real QC chart/CLI output)
lives at `outputs/dubvision_presenter_demo.mp4` — a labelled pipeline
walkthrough, not a rendered dub.

## Setup

### Linux / macOS

```bash
git clone https://github.com/AhmadFarazKha/dubvision-ai.git
cd dubvision-ai
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt   # only Pillow, for demo images
```

### Windows (PowerShell)

```powershell
git clone https://github.com/AhmadFarazKha/dubvision-ai.git
cd dubvision-ai
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt   # only Pillow, for demo images
```

The core tool itself needs nothing beyond Python 3.10+.

## Usage

```bash
# Validate a job file (structure, timings, translations, glossary, backends)
python -m dubvision validate examples/sample_job.json

# Build the full dubbing production package
python -m dubvision plan examples/sample_job.json --out outputs

# Run the tests
python -m unittest discover -s tests -v

# Regenerate demo evidence (chart, CLI image, measured.json)
python scripts/run_demo.py
```

### Job file format

```json
{
  "job_id": "visionguard-demo-en-ur-001",
  "title": "VisionGuard product demo (English to Urdu)",
  "source_language": "en",
  "target_language": "ur",
  "source_srt": "source_en.srt",
  "video": { "input": "visionguard_demo_en.mp4" },
  "voice": { "name": "ur-PK-dubvision-narrator" },
  "lip_sync_backends": ["wav2lip", "musetalk", "sadtalker"],
  "glossary": [
    { "source": "VisionGuard", "target": "ویژن گارڈ", "note": "Product name" }
  ],
  "forbidden_terms": [],
  "translations": [
    { "index": 1, "text": "ویژن گارڈ میں خوش آمدید، یہ کیمرہ آپ کی دکان پر نظر رکھتا ہے۔" }
  ]
}
```

Inline `segments` (with `start`/`end`/`source_text`) can replace
`source_srt`. Both directions work: swap `source_language` and
`target_language` for Urdu→English.

### Output package

| File | Contents |
|------|----------|
| `outputs/qc_report.json` / `.md` | Per-segment scores, suggestions, violations, verdict |
| `outputs/dub_plan.json` | QC data + SSML index + backend list |
| `outputs/target_subtitles.srt` | Target subtitles on original timings |
| `outputs/ssml/segment_001.ssml` … | One SSML file per segment, slot-fitted rate |
| `outputs/lip_sync_jobs.json` | Per-backend job lists (36 jobs in the sample) |
| `outputs/ffmpeg_manifest.json` | Timeline assembly + mux commands |
| `outputs/measured.json` | Exact measured numbers from the demo run |

## Backends and licenses

DubVision ships **no model weights** and runs no GPU inference; it emits
manifests for tools you install and license yourself. Credit and check
upstream terms before commercial use:

- **Wav2Lip** (Rudrabha/Wav2Lip) — lip-sync from face video + audio;
  upstream restricts its released weights, check the repository terms.
- **MuseTalk** (TMElyralab/MuseTalk) — real-time lip-sync inpainting.
- **SadTalker** (OpenTalker/SadTalker) — talking-head animation from a still
  image + audio (presenter inserts, a different shot type).
- **FFmpeg** (ffmpeg.org) — assembly/muxing; license depends on build options.
- **Pillow** — demo images only (HPND license).

## Honest limitations

- **No machine translation** — translated lines are an input, not an output.
- **No voice cloning or TTS** — SSML is emitted; synthesis is your engine's job.
- **No GPU rendering** — lip-sync manifests are plans, not rendered video.
  The final dubbed video still needs a TTS pass plus a GPU render step.
- **Speaking rates are estimates** — broadcast-delivery averages, not a
  measurement of your actual voice. Calibrate against one recorded segment
  per voice for production use.
- **Suggestions are advisory** — filler removal and splits are deterministic
  and labelled; a human approves every wording change.
- Two languages today (English, Urdu); the rate table is built to extend.

## Roadmap

- Per-voice rate calibration from one recorded reference segment
- Hindi, Arabic, and Pashto speaking-rate profiles
- Forced-alignment feedback loop (compare rendered audio duration vs estimate)
- Batch mode for whole series/seasons with cross-episode glossary reuse
- Optional LLM rewrite adapter that proposes shortenings for human approval

## Author

**Ahmad Faraz Khan** — Senior Full-Stack AI Engineer, Islamabad, Pakistan.
AI/ML, computer vision, LLM/RAG systems, speech and multimodal AI.
Open to AI/ML roles in Islamabad/Rawalpindi, Pakistan, and remote worldwide.

## License

MIT — see [LICENSE](LICENSE).
