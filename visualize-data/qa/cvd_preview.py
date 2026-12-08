#!/usr/bin/env python3
"""Render hash-bound colour-vision-deficiency previews of a figure.

Why this exists: the standard defines NO colour rule at all. FIGURE_QA.md never names a
colourblind-safe palette, never mentions CVD simulation, and says nothing about
colorbars, so a figure whose entire result is encoded in red versus green text can pass
every check in this repository. Journal artwork specs do require it - ACS, for example:
"Avoid relying on color alone to represent information. Use indicators such as symbols,
text labels, or patterns to ensure the data is accessible to those with color vision
deficiency", with WCAG contrast of 4.5:1 for text and 3:1 for non-text.

All THREE deficiency types are rendered, not tritan alone. The most common chemical
colour convention - CPK - uses green for chlorine and red for oxygen, and that pair fails
the red/green axis, which tritanopia leaves intact (tritan is the blue/yellow axis). A
tritan-only check would therefore pass the one pair most readers cannot separate.

This produces EVIDENCE for human review. It does not and cannot prove a figure is
accessible: a simulation shows where colour carries information on its own, and the fix
is redundant encoding (a symbol, a pattern, a direct label), which no simulation can
apply for you. The manifest carries that limitation as a required field.

Usage:
  python qa/cvd_preview.py --input figure.png --output-dir _qa/cvd

Requires: numpy, Pillow, colorspacious  (see requirements.txt)
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from PIL import Image

DEFICIENCIES = (
    ("deutan", "deuteranomaly"),
    ("protan", "protanomaly"),
    ("tritan", "tritanomaly"),
)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="the delivered figure image")
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--stem", default=None, help="output stem; defaults to the input stem")
    parser.add_argument("--width", type=int, default=1400, help="preview width in pixels")
    parser.add_argument("--severity", type=int, default=100, help="0-100, 100 = full deficiency")
    args = parser.parse_args()
    if args.width < 200:
        raise ValueError("preview width must be at least 200 px")
    if not 0 <= args.severity <= 100:
        raise ValueError("severity must be between 0 and 100")

    from colorspacious import cspace_convert

    source = args.input.resolve()
    if not source.is_file():
        raise SystemExit(f"ERROR: input not found: {source}")
    stem = args.stem or source.stem
    args.output_dir.mkdir(parents=True, exist_ok=True)

    with Image.open(source) as image:
        height = round(image.height * args.width / image.width)
        rgb = np.asarray(
            image.convert("RGB").resize((args.width, height), Image.Resampling.LANCZOS)
        ) / 255

    normal_output = args.output_dir / f"{stem}_normal.png"
    Image.fromarray(np.rint(rgb * 255).astype(np.uint8)).save(normal_output)
    outputs = [{"path": normal_output.name, "sha256": sha256(normal_output)}]

    for name, kind in DEFICIENCIES:
        simulated = np.clip(
            cspace_convert(
                rgb,
                {"name": "sRGB1+CVD", "cvd_type": kind, "severity": args.severity},
                "sRGB1",
            ),
            0, 1,
        )
        output = args.output_dir / f"{stem}_{name}.png"
        Image.fromarray(np.rint(simulated * 255).astype(np.uint8)).save(output)
        outputs.append({"path": output.name, "sha256": sha256(output)})

    report = {
        "schema": "visualize-data.cvd-preview/v1",
        "input": {"path": str(source), "sha256": sha256(source)},
        "preview_width_px": args.width,
        "severity": args.severity,
        "deficiencies": [name for name, _ in DEFICIENCIES],
        "limitations": (
            "Simulated full-deficiency previews. These show where colour carries "
            "information on its own; they do not prove a figure is accessible, and they "
            "do not replace the required redundant encoding (symbol, pattern or direct "
            "label) for every colour-coded result."
        ),
        "outputs": outputs,
    }
    (args.output_dir / f"{stem}_cvd_manifest.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
