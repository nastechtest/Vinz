#!/usr/bin/env python3
"""Compare captured lock-screen screenshots to the unchanged 1.8.3.1 baselines."""

from collections import Counter
from pathlib import Path
import os

from PIL import Image, ImageChops

ROOT = Path(__file__).resolve().parents[2]
ACTUAL = ROOT / "app/build/lockscreen/look"
GOLDEN = ROOT / "app/src/test/resources/lockscreen"
OUTPUT = ROOT / "app/build/lockscreen/diagnostics"
NAMES = ("cover", "full", "lyrics", "quiet", "performance")


def bbox_by_row(mask):
    """Group adjacent rows with differences and report each band's combined bounds."""
    width, height = mask.size
    pix = mask.load()
    bands = []
    active = None
    for y in range(height):
        xs = [x for x in range(width) if pix[x, y]]
        if not xs:
            if active is not None:
                bands.append(active)
                active = None
            continue
        row = (y, min(xs), max(xs), len(xs))
        if active is None:
            active = [y, y, min(xs), max(xs), len(xs)]
        else:
            active[1] = y
            active[2] = min(active[2], min(xs))
            active[3] = max(active[3], max(xs))
            active[4] += len(xs)
    if active is not None:
        bands.append(active)
    return bands


def analyze(name):
    actual_path = ACTUAL / f"off-{name}.png"
    golden_path = GOLDEN / f"off-{name}.png" if name != "performance" else GOLDEN / "off-quiet.png"
    if not actual_path.exists():
        return f"### off-{name}\n\n**No actual image** at `{actual_path.relative_to(ROOT)}`. The test may have failed before capture.\n"
    if not golden_path.exists():
        return f"### off-{name}\n\n**No golden image** at `{golden_path.relative_to(ROOT)}`.\n"

    with Image.open(actual_path) as im:
        actual = im.convert("RGB")
    with Image.open(golden_path) as im:
        golden = im.convert("RGB")
    lines = [f"### off-{name}", "", f"- Actual: `{actual_path.relative_to(ROOT)}` ({actual.width}x{actual.height})",
             f"- Golden: `{golden_path.relative_to(ROOT)}` ({golden.width}x{golden.height})"]
    if actual.size != golden.size:
        lines.append("- **DIMENSION MISMATCH**; pixel-by-pixel comparison skipped.")
        return "\n".join(lines) + "\n"

    diff = ImageChops.difference(actual, golden)
    mask = diff.convert("L").point(lambda p: 255 if p else 0)
    pixels = list(mask.get_flattened_data())
    changed = sum(p != 0 for p in pixels)
    total = actual.width * actual.height
    box = mask.getbbox()
    lines.append(f"- Different pixels: **{changed:,}/{total:,} ({100 * changed / total:.2f}%)**")
    lines.append(f"- Union bounding box: `{box}`" if box else "- Union bounding box: none (pixel-identical)")

    bands = bbox_by_row(mask)
    if bands:
        lines.append("- Changed row bands (y-start..end, x-min..max, pixel-count):")
        lines.extend(f"  - `{y0}..{y1}, {x0}..{x1}, {count:,}`" for y0, y1, x0, x1, count in bands[:40])
        if len(bands) > 40:
            lines.append(f"  - ... {len(bands) - 40} additional bands")

    if changed:
        pairs = Counter(zip(actual.getdata(), golden.getdata()))
        lines.append("- Most common changed (actual RGB → golden RGB) color pairs:")
        lines.extend(f"  - `{a} → {g}`: {n:,} px" for (a, g), n in pairs.most_common(5) if a != g)
    diff_path = OUTPUT / f"off-{name}-diff.png"
    diff.save(diff_path)
    lines.append(f"- Pixel-difference image: `{diff_path.relative_to(ROOT)}`")
    return "\n".join(lines) + "\n"


OUTPUT.mkdir(parents=True, exist_ok=True)
report = "# Lock-screen screenshot diagnostics\n\n" + "\n".join(analyze(name) for name in NAMES)
print(report)
summary = os.environ.get("GITHUB_STEP_SUMMARY")
if summary:
    with open(summary, "a", encoding="utf-8") as stream:
        stream.write(report)
