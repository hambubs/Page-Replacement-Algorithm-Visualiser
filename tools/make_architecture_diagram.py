"""Generate the project architecture diagram without requiring a display.

Run from the project root with::

    python tools/make_architecture_diagram.py

The diagram uses the same ivory, terracotta, sage and rose palette as the
application.  It is built on a bare matplotlib ``Figure`` and saved directly;
no pyplot window or interactive backend is involved.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import matplotlib

# Keep the generator headless even when the machine's default matplotlib
# backend is a GUI backend such as qtagg.
matplotlib.use("Agg")

from matplotlib.figure import Figure
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from matplotlib.path import Path as MplPath

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from prv.theme import (  # noqa: E402
    ACCENT_GOLD,
    ACCENT_ROSE,
    ACCENT_SAGE,
    ACCENT_TERRACOTTA,
    BG_PRIMARY,
    BG_SECONDARY,
    CHART_FACE,
    FONT_DISPLAY,
    FONT_MONO,
    TEXT_PRIMARY,
)


def _card(
    axis,
    x: float,
    y: float,
    width: float,
    height: float,
    title: str,
    lines: tuple[str, ...],
    body_size: float = 9.3,
) -> None:
    """Draw one rounded architecture block; ``y`` is its bottom edge."""

    patch = FancyBboxPatch(
        (x, y),
        width,
        height,
        boxstyle="round,pad=0.035,rounding_size=0.13",
        linewidth=1.5,
        edgecolor=ACCENT_ROSE,
        facecolor=BG_SECONDARY,
        zorder=2,
    )
    axis.add_patch(patch)

    axis.text(
        x + width / 2,
        y + height - 0.39,
        title,
        ha="center",
        va="center",
        color=ACCENT_TERRACOTTA,
        fontfamily=FONT_MONO,
        fontsize=11.3,
        fontweight="bold",
        zorder=3,
    )

    first_line = y + height - 0.86
    spacing = 0.34 if len(lines) > 2 else 0.39
    for index, line in enumerate(lines):
        axis.text(
            x + width / 2,
            first_line - index * spacing,
            line,
            ha="center",
            va="center",
            color=TEXT_PRIMARY,
            fontfamily=FONT_MONO,
            fontsize=body_size,
            zorder=3,
        )


def _orthogonal_path(start: tuple[float, float], end: tuple[float, float]) -> MplPath:
    """Return an axis-aligned route between two points.

    Horizontal and vertical routes stay straight.  A route whose endpoints are
    on both axes uses a two-segment right-angle elbow.
    """

    x1, y1 = start
    x2, y2 = end
    if abs(x2 - x1) < 1e-9:
        vertices = [(x1, y1), (x2, y2)]
    elif abs(y2 - y1) < 1e-9:
        vertices = [(x1, y1), (x2, y2)]
    else:
        middle_x = (x1 + x2) / 2
        vertices = [(x1, y1), (middle_x, y1), (middle_x, y2), (x2, y2)]

    codes = [MplPath.MOVETO] + [MplPath.LINETO] * (len(vertices) - 1)
    return MplPath(vertices, codes)


def _arrow(
    axis,
    start: tuple[float, float],
    end: tuple[float, float],
    label: str | None = None,
    label_offset: tuple[float, float] = (0.0, 0.15),
) -> None:
    """Draw an orthogonal arrow with a visible arrowhead."""

    arrow = FancyArrowPatch(
        path=_orthogonal_path(start, end),
        arrowstyle="-|>",
        mutation_scale=16,
        linewidth=1.65,
        color=ACCENT_SAGE,
        shrinkA=0,
        shrinkB=0,
        zorder=4,
    )
    axis.add_patch(arrow)

    if label:
        axis.text(
            (start[0] + end[0]) / 2 + label_offset[0],
            (start[1] + end[1]) / 2 + label_offset[1],
            label,
            ha="center",
            va="bottom",
            color=ACCENT_SAGE,
            fontfamily=FONT_MONO,
            fontsize=8.2,
            fontweight="bold",
            zorder=5,
        )


def build_figure() -> Figure:
    """Build and return the full architecture figure."""

    figure = Figure(figsize=(16, 9.4), facecolor=BG_PRIMARY)
    axis = figure.add_axes((0, 0, 1, 1))
    axis.set_xlim(0, 16)
    axis.set_ylim(0, 9.4)
    axis.set_facecolor(CHART_FACE)
    axis.axis("off")

    axis.text(
        8,
        8.88,
        "Page Replacement Algorithm Visualiser — architecture",
        ha="center",
        va="center",
        color=ACCENT_TERRACOTTA,
        fontfamily=FONT_DISPLAY,
        fontsize=24,
        fontweight="bold",
    )
    axis.text(
        8,
        8.42,
        "validated input  →  deterministic simulation  →  shared traces  →  interface and outputs",
        ha="center",
        va="center",
        color=ACCENT_SAGE,
        fontfamily=FONT_MONO,
        fontsize=10.5,
    )

    main_y = 5.55
    main_width = 2.55
    main_height = 2.0
    main_x = (0.45, 3.55, 6.65, 9.75, 12.85)
    main_cards = (
        ("User input", ("reference string", "+ frame count")),
        ("Validation", ("prv.validation", "parse + bounds")),
        (
            "Simulation engine",
            ("prv.engine / prv.algorithms", "FIFO · LRU · Optimal", "LFU · MRU · Clock"),
        ),
        (
            "Trace + statistics",
            ("prv.models / prv.stats", "Step · RunResult", "hits · faults · ratios"),
        ),
        ("PyQt5 interface", ("prv.ui", "interactive trace", "controls + timeline")),
    )
    for x, (title, lines) in zip(main_x, main_cards):
        _card(axis, x, main_y, main_width, main_height, title, lines)

    arrow_y = main_y + main_height / 2
    for index, label in enumerate(("raw", "validated", "steps", "results")):
        left = main_x[index] + main_width
        right = main_x[index + 1]
        _arrow(axis, (left + 0.05, arrow_y), (right - 0.05, arrow_y), label)

    output_y = 1.35
    output_width = 3.25
    output_height = 2.05
    output_x = (0.55, 4.45, 8.35, 12.25)
    output_cards = (
        (
            "Page-fault table",
            ("per-reference frame state", "hit / fault · evicted"),
        ),
        ("Comparison charts", ("prv.charts", "four comparison views")),
        ("CSV export", ("prv.export", "trace + summary data")),
        ("DOCX report", ("formatted evidence", "tables · charts · findings")),
    )
    for x, (title, lines) in zip(output_x, output_cards):
        _card(axis, x, output_y, output_width, output_height, title, lines)

    # The interface feeds a common output bus.  Every segment is horizontal
    # or vertical, so the route is orthogonal rather than diagonal.
    bus_y = 4.55
    interface_centre = main_x[-1] + main_width / 2
    output_centres = [x + output_width / 2 for x in output_x]
    axis.plot(
        [interface_centre, interface_centre],
        [main_y, bus_y],
        color=ACCENT_SAGE,
        linewidth=1.65,
        solid_capstyle="butt",
        zorder=1,
    )
    axis.plot(
        [output_centres[0], interface_centre],
        [bus_y, bus_y],
        color=ACCENT_SAGE,
        linewidth=1.65,
        solid_capstyle="butt",
        zorder=1,
    )
    for centre in output_centres:
        _arrow(axis, (centre, bus_y), (centre, output_y + output_height + 0.03))

    axis.text(
        8,
        4.72,
        "the same RunResult traces drive every output",
        ha="center",
        va="bottom",
        color=ACCENT_SAGE,
        fontfamily=FONT_MONO,
        fontsize=9.7,
        fontweight="bold",
    )

    axis.plot(
        [5.05, 10.95],
        [0.73, 0.73],
        color=ACCENT_GOLD,
        linewidth=2.1,
        solid_capstyle="round",
    )
    axis.text(
        8,
        0.35,
        "one validated reference string · six policies · consistent results",
        ha="center",
        va="center",
        color=TEXT_PRIMARY,
        fontfamily=FONT_MONO,
        fontsize=9.8,
    )
    return figure


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "docs" / "architecture_diagram.png",
        help="PNG destination (default: docs/architecture_diagram.png)",
    )
    args = parser.parse_args()
    output = args.out.expanduser().resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    figure = build_figure()
    figure.savefig(
        output,
        dpi=200,
        facecolor=figure.get_facecolor(),
        edgecolor="none",
    )
    print(f"Saved architecture diagram: {output}")


if __name__ == "__main__":
    main()
