"""Run the DubVision sample pipeline and render demo evidence images.

Pillow is the only third-party dependency, and only for these images; the
``dubvision`` package itself is pure standard library.

Outputs (in ``outputs/``):
- the full production package from ``python -m dubvision plan``
- ``qc_chart.png``    -- per-segment expansion ratio vs the fit band
- ``cli_output.png``  -- the real CLI stdout, rendered as a terminal card
- ``measured.json``   -- exact measured numbers from this run
"""

from __future__ import annotations

import json
import subprocess
import sys
import textwrap
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"

BG = (13, 20, 36)
PANEL = (22, 32, 54)
GRID = (52, 68, 96)
TEXT = (235, 241, 250)
MUTED = (148, 168, 196)
COLORS = {
    "FIT": (45, 212, 160),
    "TIGHT": (251, 191, 36),
    "OVERFLOW": (248, 96, 96),
    "UNDERFLOW": (96, 165, 250),
}
FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
]


def font(size: int, *, bold: bool = False, mono: bool = False) -> ImageFont.FreeTypeFont:
    """Load a DejaVu font if present, else Pillow's bundled default."""
    name = "DejaVuSansMono" if mono else "DejaVuSans"
    if bold:
        name += "-Bold"
    path = f"/usr/share/fonts/truetype/dejavu/{name}.ttf"
    try:
        return ImageFont.truetype(path, size)
    except OSError:
        return ImageFont.load_default()


def rounded(draw: ImageDraw.ImageDraw, box, radius, **kwargs) -> None:
    draw.rounded_rectangle(box, radius=radius, **kwargs)


def draw_chart(qc: dict, summary: dict) -> Path:
    """Bar chart: expansion ratio per segment against the fit/tight bands."""
    width, height = 1600, 900
    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)
    draw.text((64, 48), "DubVision AI — Isochrony QC", font=font(44, bold=True),
              fill=TEXT)
    draw.text((64, 108),
              "English -> Urdu product demo  •  expansion ratio = estimated "
              "target speech / source slot",
              font=font(24), fill=MUTED)

    left, right, top, bottom = 120, 1536, 210, 700
    y_max = 1.70

    def y_of(ratio: float) -> float:
        return bottom - (ratio / y_max) * (bottom - top)

    # Verdict bands behind the bars.
    draw.rectangle([left, y_of(1.70), right, y_of(1.12)], fill=(58, 28, 34))
    draw.rectangle([left, y_of(1.12), right, y_of(1.00)], fill=(62, 50, 22))
    draw.rectangle([left, y_of(1.00), right, y_of(0.70)], fill=(18, 52, 44))
    draw.rectangle([left, y_of(0.70), right, bottom], fill=(24, 38, 62))
    for label, ratio in (("OVERFLOW > 1.12", 1.12), ("TIGHT 1.00-1.12", 1.00),
                         ("FIT 0.70-1.00", 0.70), ("UNDERFLOW < 0.70", 0.0)):
        y = y_of(ratio)
        draw.line([left, y, right, y], fill=GRID, width=1)
    for tick in (0.0, 0.5, 1.0, 1.5):
        y = y_of(tick)
        draw.text((52, y - 12), f"{tick:.1f}", font=font(20), fill=MUTED)

    segments = qc["segments"]
    slot_w = (right - left) / len(segments)
    bar_w = slot_w * 0.58
    for i, seg in enumerate(segments):
        ratio = seg["expansion_ratio"]
        cx = left + slot_w * i + slot_w / 2
        x0, x1 = cx - bar_w / 2, cx + bar_w / 2
        y0 = y_of(ratio)
        rounded(draw, [x0, y0, x1, bottom], 8, fill=COLORS[seg["verdict"]])
        label = f"{ratio:.2f}"
        tw = draw.textlength(label, font=font(20, bold=True))
        draw.text((cx - tw / 2, y0 - 32), label, font=font(20, bold=True),
                  fill=TEXT)
        num = str(seg["index"])
        nw = draw.textlength(num, font=font(20))
        draw.text((cx - nw / 2, bottom + 14), num, font=font(20), fill=MUTED)
    draw.text(((left + right) / 2 - 90, bottom + 48), "Segment",
              font=font(21), fill=MUTED)

    chip_x = 64
    for label, verdict in (("FIT 0.70-1.00", "FIT"),
                           ("TIGHT 1.00-1.12", "TIGHT"),
                           ("OVERFLOW > 1.12", "OVERFLOW"),
                           ("UNDERFLOW < 0.70", "UNDERFLOW")):
        tw = draw.textlength(label, font=font(19, bold=True))
        rounded(draw, [chip_x, 150, chip_x + tw + 52, 190], 10, fill=PANEL)
        rounded(draw, [chip_x + 14, 161, chip_x + 36, 179], 5,
                fill=COLORS[verdict])
        draw.text((chip_x + 46, 159), label, font=font(19, bold=True),
                  fill=TEXT)
        chip_x += int(tw) + 72

    legend_x = 64
    for verdict in ("FIT", "TIGHT", "OVERFLOW", "UNDERFLOW"):
        count = summary[verdict.lower()]
        rounded(draw, [legend_x, 796, legend_x + 26, 822], 6,
                fill=COLORS[verdict])
        text = f"{verdict} {count}"
        draw.text((legend_x + 38, 796), text, font=font(23, bold=True),
                  fill=TEXT)
        legend_x += 38 + int(draw.textlength(text, font=font(23, bold=True))) + 56
    footer = (f"Mean ratio {summary['mean_expansion_ratio']}  •  "
              f"glossary violations {summary['glossary_violations']}  •  "
              f"readiness {summary['readiness']}")
    draw.text((64, 842), footer, font=font(23), fill=MUTED)

    path = OUT / "qc_chart.png"
    image.save(path)
    return path


def draw_cli(command: str, stdout: str) -> Path:
    """Render the real CLI stdout as a polished terminal card."""
    width, height = 1600, 900
    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)
    draw.text((64, 48), "DubVision AI — CLI", font=font(44, bold=True), fill=TEXT)
    draw.text((64, 108), "Real output from the sample job run below",
              font=font(24), fill=MUTED)
    rounded(draw, [64, 170, width - 64, height - 64], 22, fill=(10, 15, 26),
            outline=GRID, width=2)
    for i, color in enumerate(((248, 96, 96), (251, 191, 36), (45, 212, 160))):
        cx = 112 + i * 44
        draw.ellipse([cx - 13, 197, cx + 13, 223], fill=color)
    draw.text((width // 2 - 120, 196), "dubvision — terminal",
              font=font(21), fill=MUTED)
    raw_lines = [f"$ {command}", ""] + stdout.rstrip("\n").split("\n")
    lines = []
    for raw in raw_lines:
        lines.extend(textwrap.wrap(raw, width=76,
                                   subsequent_indent="    ") or [""])
    y = 268
    for line in lines:
        color = COLORS["FIT"] if line.startswith("$") else TEXT
        if "NOT READY" in line or "overflow=2" in line:
            color = COLORS["OVERFLOW"]
        draw.text((112, y), line, font=font(27, mono=True), fill=color)
        y += 50
    path = OUT / "cli_output.png"
    image.save(path)
    return path


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    command = "python -m dubvision plan examples/sample_job.json --out outputs"
    started = time.perf_counter()
    result = subprocess.run(
        [sys.executable, "-m", "dubvision", "plan",
         "examples/sample_job.json", "--out", "outputs"],
        cwd=ROOT, capture_output=True, text=True, check=False)
    runtime_ms = round((time.perf_counter() - started) * 1000, 1)
    print(result.stdout, end="")
    if result.returncode != 0:
        print(result.stderr, file=sys.stderr)
        return result.returncode

    qc = json.loads((OUT / "qc_report.json").read_text(encoding="utf-8"))
    summary = qc["summary"]
    chart = draw_chart(qc, summary)
    cli_image = draw_cli(command, result.stdout)
    measured = {
        "segments": summary["segments"],
        "fit": summary["fit"],
        "tight": summary["tight"],
        "overflow": summary["overflow"],
        "underflow": summary["underflow"],
        "fit_percent": summary["fit_percent"],
        "mean_expansion_ratio": summary["mean_expansion_ratio"],
        "max_expansion_ratio": summary["max_expansion_ratio"],
        "glossary_violations": summary["glossary_violations"],
        "jobs_emitted": summary["jobs_emitted"],
        "ssml_files": summary["ssml_files"],
        "readiness": summary["readiness"],
        "runtime_ms": runtime_ms,
    }
    (OUT / "measured.json").write_text(
        json.dumps(measured, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {chart.relative_to(ROOT)}, {cli_image.relative_to(ROOT)}, "
          f"outputs/measured.json")
    print(json.dumps(measured, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
