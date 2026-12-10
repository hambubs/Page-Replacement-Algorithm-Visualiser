"""Render the four comparison charts used by the report and the app.

Run from the repository root:

    python tools/make_charts.py

The figures are built from the bundled sample workloads so the numbers in the
charts are reproducible from the same engine the application uses.  Nothing
here touches pyplot, so the script works without a display.
"""

from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from prv.charts import (  # noqa: E402  (path setup must run first)
    build_cumulative_faults,
    build_faults_per_algorithm,
    build_faults_vs_frames,
    build_hits_vs_faults,
)
from prv.engine import compare, run  # noqa: E402
from prv.export import export_figure_png  # noqa: E402
from prv.validation import parse_frames, parse_reference  # noqa: E402

WORKLOADS = ROOT / "samples" / "workloads.csv"
OUT_DIR = ROOT / "artifacts" / "charts"


def load_workloads() -> list[tuple[str, tuple[int, ...], int]]:
    """Read the bundled workloads as (name, reference, frame_count)."""

    rows: list[tuple[str, tuple[int, ...], int]] = []
    with WORKLOADS.open(newline="", encoding="utf-8-sig") as handle:
        for row in csv.DictReader(handle):
            rows.append(
                (
                    row["name"],
                    parse_reference(row["reference"]),
                    parse_frames(row["frames"]),
                )
            )
    return rows


def main() -> int:
    workloads = load_workloads()
    if not workloads:
        print(f"No workloads found in {WORKLOADS}", file=sys.stderr)
        return 1

    name, reference, frame_count = workloads[0]
    runs = compare(reference, frame_count)

    figures = {
        "faults_per_algorithm": build_faults_per_algorithm(runs),
        "hits_vs_faults": build_hits_vs_faults(runs),
        "cumulative_faults": build_cumulative_faults(
            runs, playhead_step=len(reference)
        ),
        "faults_vs_frames": build_faults_vs_frames(reference, max_frames=12),
    }

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for stem, figure in figures.items():
        path = export_figure_png(figure, OUT_DIR / f"{stem}.png", dpi=200)
        print(f"wrote {path} ({path.stat().st_size} bytes)")

    print(
        f"source workload: {name!r} "
        f"({len(reference)} references, {frame_count} frames)"
    )
    for algorithm, result in runs.items():
        print(f"  {algorithm:<8} faults={result.faults} hits={result.hits}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
