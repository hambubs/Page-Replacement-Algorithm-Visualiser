"""Verify the six evidence screenshots numerically.

The report makes claims about what each screenshot shows.  This tool checks
those claims against the pixels of the PNG files themselves, so the claims
can be re-tested by anyone with the repository:

    python tools/verify_screenshots.py

Checks performed
----------------
1. Every capture is 1280 x 1000 pixels.
2. The Step Table capture shows thirteen numbered rows (the whole textbook
   trace) -- counted from the rendered row-number glyph bands.
3. The Comparison capture shows all six algorithm rows in the table below
   the charts -- counted from the rendered algorithm-name glyph bands.
4. The semantic colours are present: the fault fill, the gold selection
   border, the dashed eviction outline, the hit row, the console background
   and the warning-badge pair.
5. No scrollbar groove is painted with an off-palette colour (the earlier
   1-pixel white/pink checkerboard).

Exit status is 0 only when every check passes.
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path
from typing import Dict, List, Tuple

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "artifacts" / "screenshots"

EXPECTED = [
    "01_launch_empty.png",
    "02_simulation_fault_step.png",
    "03_step_table.png",
    "04_comparison_charts.png",
    "05_summary_console.png",
    "06_invalid_input.png",
]

EXPECTED_SIZE = (1280, 1000)

#: Colours the interface is allowed to paint.
PALETTE = {
    "FAF5F0": "app background",
    "F5EDE6": "card",
    "C9A396": "rose border",
    "F0EAE2": "code surface",
    "E8F0EB": "practice / hit fill",
    "A67563": "terracotta",
    "7D9B8A": "sage",
    "D4B896": "gold",
    "3D3232": "text",
    "8A5A48": "terracotta text",
    "6E625B": "secondary text",
    "5F7D6C": "hit fill",
    "C23A3A": "fault fill",
    "B98A2F": "eviction outline",
    "F6E3E3": "warn badge fill",
    "8A4A4A": "warn badge text",
    "2D2828": "console background",
    "E0A0A0": "console error",
    "FFFFFF": "white",
}

rgb_to_name: Dict[Tuple[int, int, int], str] = {
    tuple(int(key[i : i + 2], 16) for i in (0, 2, 4)): name
    for key, name in PALETTE.items()
}


def glyph_bands(
    image: Image.Image, x0: int, x1: int, y0: int, y1: int, threshold: int = 140
) -> List[Tuple[int, int]]:
    """Find horizontal bands of dark text pixels in a column strip.

    Returns a list of ``(top, bottom)`` bands.  Each rendered text row of a
    table produces one band, so the number of bands is the number of visible
    text rows.
    """

    strip = image.crop((x0, y0, x1, y1)).convert("L")
    width, height = strip.size
    pixels = strip.load()
    bands: List[Tuple[int, int]] = []
    current_top: int | None = None
    for y in range(height):
        dark = False
        for x in range(width):
            if pixels[x, y] < threshold:
                dark = True
                break
        if dark and current_top is None:
            current_top = y
        elif not dark and current_top is not None:
            bands.append((current_top + y0, y - 1 + y0))
            current_top = None
    if current_top is not None:
        bands.append((current_top + y0, height - 1 + y0))
    # Merge bands separated by a hairline (a glyph with a gap).
    merged: List[Tuple[int, int]] = []
    for band in bands:
        if merged and band[0] - merged[-1][1] <= 3:
            merged[-1] = (merged[-1][0], band[1])
        else:
            merged.append(band)
    return merged


def longest_even_run(
    bands: List[Tuple[int, int]], spacing: int = 30, tolerance: int = 3
) -> List[Tuple[int, int]]:
    """Longest run of bands whose vertical spacing is constant.

    A table renders its rows on a fixed pitch, so the longest evenly spaced
    run of text bands is the set of visible table rows.  This finds the rows
    from the picture itself instead of from hard-coded pixel coordinates.
    """

    if len(bands) < 2:
        return bands
    best: List[Tuple[int, int]] = []
    for start in range(len(bands) - 1):
        run = [bands[start], bands[start + 1]]
        pitch = bands[start + 1][0] - bands[start][0]
        for band in bands[start + 2 :]:
            if abs((band[0] - run[-1][0]) - pitch) <= tolerance:
                run.append(band)
            else:
                break
        if len(run) > len(best):
            best = run
    return best


def main() -> int:
    failures: List[str] = []

    print("=== size and dominant colours ===")
    for name in EXPECTED:
        path = SHOTS / name
        if not path.is_file():
            failures.append(f"{name}: missing")
            print(f"{name}: MISSING")
            continue
        image = Image.open(path).convert("RGB")
        print(f"{name}: {image.width}x{image.height} {path.stat().st_size} bytes")
        if (image.width, image.height) != EXPECTED_SIZE:
            failures.append(
                f"{name}: size {image.width}x{image.height} != "
                f"{EXPECTED_SIZE[0]}x{EXPECTED_SIZE[1]}"
            )
        counter = Counter(image.getdata())
        for colour, count in counter.most_common(4):
            label = rgb_to_name.get(colour, "ANTIALIASED/UNKNOWN")
            print(
                f"    #{colour[0]:02X}{colour[1]:02X}{colour[2]:02X} {label:<22}"
                f" {count:>8} px"
            )

    print()
    print("=== visible rows ===")
    step_image = Image.open(SHOTS / "03_step_table.png").convert("RGB")
    # The first column of the step table holds the row numbers.  The table
    # body is found from the evenly spaced row bands themselves.
    bands = glyph_bands(step_image, 40, 240, 300, 860)
    rows = longest_even_run(bands)
    print(
        f"03_step_table.png: {len(rows)} evenly spaced text rows in the "
        f"Step column (bands {rows[:2]} ... {rows[-2:]})"
    )
    if len(rows) != 13:
        failures.append(
            f"03_step_table.png: {len(rows)} visible numbered rows, expected 13"
        )

    comparison_image = Image.open(SHOTS / "04_comparison_charts.png").convert("RGB")
    bands = glyph_bands(comparison_image, 40, 240, 640, 850)
    rows = longest_even_run(bands)
    print(
        f"04_comparison_charts.png: {len(rows)} evenly spaced text rows in the "
        f"algorithm column (bands {rows[:2]} ... {rows[-2:]})"
    )
    if len(rows) != 6:
        failures.append(
            f"04_comparison_charts.png: {len(rows)} visible algorithm rows, "
            "expected 6"
        )

    # The Summary tab's fault ledger must list all six algorithms too; the
    # report states that it does.
    summary_image = Image.open(SHOTS / "05_summary_console.png").convert("RGB")
    bands = glyph_bands(summary_image, 45, 130, 380, 650)
    rows = longest_even_run(bands)
    print(
        f"05_summary_console.png: {len(rows)} evenly spaced text rows in the "
        f"ledger (bands {rows[:2]} ... {rows[-2:]})"
    )
    if len(rows) != 6:
        failures.append(
            f"05_summary_console.png: {len(rows)} visible ledger rows, expected 6"
        )

    print()
    print("=== semantic colours ===")
    checks = [
        ("02_simulation_fault_step.png", (0xC2, 0x3A, 0x3A), "fault fill #C23A3A", 500),
        ("02_simulation_fault_step.png", (0xD4, 0xB8, 0x96), "gold selection #D4B896", 200),
        ("02_simulation_fault_step.png", (0xB9, 0x8A, 0x2F), "dashed eviction outline #B98A2F", 100),
        ("03_step_table.png", (0xE8, 0xF0, 0xEB), "hit row fill #E8F0EB", 200),
        ("05_summary_console.png", (0x2D, 0x28, 0x28), "console background #2D2828", 5000),
        ("06_invalid_input.png", (0xF6, 0xE3, 0xE3), "warn badge fill #F6E3E3", 500),
        ("06_invalid_input.png", (0x8A, 0x4A, 0x4A), "warn badge text #8A4A4A", 100),
        ("06_invalid_input.png", (0xE0, 0xA0, 0xA0), "console error text #E0A0A0", 200),
    ]
    for name, colour, label, minimum in checks:
        image = Image.open(SHOTS / name).convert("RGB")
        count = Counter(image.getdata())[colour]
        ok = count >= minimum
        if not ok:
            failures.append(f"{name}: {label} only {count} px (min {minimum})")
        print(
            f"  {'PASS' if ok else 'FAIL'}  {name:<34} {label:<32} "
            f"{count:>8} px (min {minimum})"
        )

    print()
    print("=== scrollbar groove ===")
    for name in ("03_step_table.png", "04_comparison_charts.png"):
        image = Image.open(SHOTS / name).convert("RGB")
        # The right-hand 14-pixel strip of the table area.
        strip = image.crop((image.width - 14, 300, image.width, image.height))
        colours = Counter(strip.getdata())
        off_palette = {
            colour: count
            for colour, count in colours.items()
            if colour not in rgb_to_name
        }
        white = colours.get((255, 255, 255), 0)
        ok = white < 20 and sum(off_palette.values()) < 200
        if not ok:
            failures.append(
                f"{name}: scrollbar strip shows {white} white px and "
                f"{sum(off_palette.values())} off-palette px"
            )
        print(
            f"  {'PASS' if ok else 'FAIL'}  {name:<34} white px {white:>6}  "
            f"off-palette px {sum(off_palette.values()):>6}"
        )

    print()
    if failures:
        print(f"RESULT: {len(failures)} check(s) FAILED")
        for failure in failures:
            print(f"  - {failure}")
        return 1
    print("RESULT: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
