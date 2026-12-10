"""The four comparison charts, built headless on bare matplotlib figures.

Nothing here touches pyplot, so the module works with any backend (including
the Qt backend the desktop app uses) and inside a display-less test run. Every
builder returns a :class:`matplotlib.figure.Figure` sized for the deck; the UI
agent embeds it and the report agent exports it with
:func:`prv.export.export_figure_png`.

Palette values are imported from :mod:`prv.theme` rather than duplicated, so
the charts follow the deck's ivory / terracotta / sage identity.
"""

from __future__ import annotations

from contextlib import contextmanager
from itertools import accumulate
from typing import Any, Dict, Iterator, Mapping, Optional, Sequence

import matplotlib
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.ticker import MaxNLocator

from prv import theme
from prv.models import RunResult
from prv.stats import frame_sweep

__all__ = [
    "build_cumulative_faults",
    "build_faults_per_algorithm",
    "build_faults_vs_frames",
    "build_hits_vs_faults",
]

#: Deck card size for every chart, in inches.
FIG_SIZE = (7.0, 3.6)

#: Consolas body size used for all chart text (matplotlib sizes are points).
FONT_SIZE = 9.0

#: One step above the body size, matching the deck's eyebrow/section rhythm.
TITLE_SIZE = 11.0

#: Bottom strip reserved for the caption-level note on the bar chart.
#: Two caption lines need more room than one, so 12% of the figure height
#: is kept clear below the axes.
CAPTION_RECT = (0.0, 0.12, 1.0, 0.88)

_CHART_RC = {
    "font.family": theme.FONT_MONO,
    "font.size": FONT_SIZE,
    "figure.facecolor": theme.CHART_FACE,
    "figure.titlesize": TITLE_SIZE,
    "axes.facecolor": theme.CHART_FACE,
    "axes.edgecolor": theme.ACCENT_ROSE,
    "axes.linewidth": 0.6,
    "axes.labelcolor": theme.TEXT_PRIMARY,
    "axes.labelsize": FONT_SIZE,
    "axes.titlecolor": theme.TEXT_PRIMARY,
    "axes.titlesize": TITLE_SIZE,
    "axes.grid": False,
    "grid.color": theme.CHART_GRID,
    "grid.linewidth": 0.6,
    "legend.fontsize": FONT_SIZE,
    "xtick.labelsize": FONT_SIZE,
    "ytick.labelsize": FONT_SIZE,
    "xtick.color": theme.TEXT_PRIMARY,
    "ytick.color": theme.TEXT_PRIMARY,
    "xtick.labelcolor": theme.TEXT_PRIMARY,
    "ytick.labelcolor": theme.TEXT_PRIMARY,
    "lines.linewidth": 1.5,
}


def _ordered(runs: Mapping[str, Any]) -> list:
    """Algorithm names in deck order: the required trio, then the extras."""

    names = [name for name in theme.REQUIRED_ALGORITHMS if name in runs]
    names += [
        name for name in theme.EXTRA_ALGORITHMS if name in runs and name not in names
    ]
    names += sorted(name for name in runs if name not in names)
    return names


@contextmanager
def _chart() -> Iterator[Figure]:
    """Yield a bare figure built under the chart rcParams.

    Artists inherit the deck typography because they are created inside the
    context; the caller draws the figure much later, after the context has
    closed, which is why every helper also sets the fonts explicitly.
    """

    with matplotlib.rc_context(rc=_CHART_RC):
        yield Figure(figsize=FIG_SIZE, constrained_layout=True)


def _style_axes(ax: Axes, grid_axis: str = "y") -> Axes:
    """Ivory panel, hairline rose spines, thin underlaid grid, no junk."""

    ax.set_facecolor(theme.CHART_FACE)
    ax.grid(True, axis=grid_axis, which="major")
    ax.set_axisbelow(True)
    for side in ("top", "right", "left", "bottom"):
        spine = ax.spines[side]
        spine.set_color(theme.ACCENT_ROSE)
        spine.set_linewidth(0.6)
        spine.set_visible(True)
    ax.tick_params(
        labelfontfamily=theme.FONT_MONO,
        labelsize=FONT_SIZE,
        labelcolor=theme.TEXT_PRIMARY,
        color=theme.ACCENT_ROSE,
        length=3,
        width=0.6,
    )
    return ax


def _deck_legend(ax: Axes) -> None:
    """Frame the legend in the deck palette so it sits on ivory, never black."""

    legend = ax.legend(
        loc="best",
        frameon=True,
        facecolor=theme.CHART_FACE,
        edgecolor=theme.ACCENT_ROSE,
        framealpha=1.0,
        borderpad=0.4,
        handlelength=1.8,
    )
    for text in legend.get_texts():
        text.set_color(theme.TEXT_PRIMARY)
        text.set_fontfamily(theme.FONT_MONO)
        text.set_fontsize(FONT_SIZE)


def _note(figure: Figure, text: str) -> None:
    """Caption-level note in secondary text at the foot of the figure.

    ``text`` may contain newlines; the note is wrapped here so that it never
    runs past the right-hand edge of the figure.
    """

    figure.text(
        0.015,
        0.015,
        text,
        fontfamily=theme.FONT_MONO,
        fontsize=FONT_SIZE,
        color=theme.TEXT_SECONDARY_AA,
        ha="left",
        va="bottom",
        linespacing=1.4,
    )


def build_faults_per_algorithm(runs: Dict[str, RunResult]) -> Figure:
    """Vertical bars of total page faults, required trio first."""

    names = _ordered(runs)
    totals = [runs[name].faults for name in names]
    note = "Counts are totals over the whole reference string."
    if names:
        note += (
            f"\n{runs[names[0]].references} references, "
            "same string for every algorithm"
        )

    with _chart() as figure:
        figure.get_layout_engine().set(rect=CAPTION_RECT)
        ax = figure.add_subplot()
        _style_axes(ax)

        positions = list(range(len(names)))
        ax.bar(
            positions,
            totals,
            width=0.62,
            color=[theme.series_colour(name) for name in names],
            edgecolor=[theme.series_colour(name) for name in names],
            linewidth=0.6,
            zorder=3,
        )
        for position, total in zip(positions, totals):
            ax.text(
                position,
                total,
                str(total),
                ha="center",
                va="bottom",
                fontfamily=theme.FONT_MONO,
                fontsize=FONT_SIZE,
                color=theme.TEXT_PRIMARY,
                zorder=4,
            )
        if positions:
            ax.set_xticks(positions)
            ax.set_xticklabels(
                names, fontfamily=theme.FONT_MONO, fontsize=FONT_SIZE
            )
            ax.set_xlim(-0.6, len(names) - 0.4)
            ax.set_ylim(0, max(totals) * 1.18)
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_title("Page faults per algorithm")
        ax.set_xlabel("Algorithm")
        ax.set_ylabel("Page faults")
        _note(figure, note)
    return figure


def build_hits_vs_faults(runs: Dict[str, RunResult]) -> Figure:
    """Stacked hits + faults per algorithm; the fault block is hatched."""

    names = _ordered(runs)
    hits = [runs[name].hits for name in names]
    faults = [runs[name].faults for name in names]

    with _chart() as figure:
        ax = figure.add_subplot()
        _style_axes(ax)

        positions = list(range(len(names)))
        ax.bar(
            positions,
            hits,
            width=0.62,
            color=theme.HIT_FILL,
            edgecolor=theme.HIT_FILL,
            linewidth=0.6,
            label="Hits",
            zorder=3,
        )
        ax.bar(
            positions,
            faults,
            width=0.62,
            bottom=hits,
            color=theme.FAULT_CHART,
            hatch="xx",
            edgecolor=theme.TEXT_PRIMARY,
            linewidth=0.8,
            label="Faults",
            zorder=3,
        )
        for position, hit, fault in zip(positions, hits, faults):
            if hit:
                ax.text(
                    position,
                    hit / 2,
                    str(hit),
                    ha="center",
                    va="center",
                    fontfamily=theme.FONT_MONO,
                    fontsize=FONT_SIZE,
                    color=theme.TEXT_ON_DARK,
                    zorder=4,
                )
            if fault:
                ax.text(
                    position,
                    hit + fault / 2,
                    str(fault),
                    ha="center",
                    va="center",
                    fontfamily=theme.FONT_MONO,
                    fontsize=FONT_SIZE,
                    color=theme.TEXT_ON_DARK,
                    zorder=4,
                )
            ax.text(
                position,
                hit + fault,
                str(hit + fault),
                ha="center",
                va="bottom",
                fontfamily=theme.FONT_MONO,
                fontsize=FONT_SIZE,
                color=theme.TEXT_PRIMARY,
                zorder=4,
            )
        if positions:
            ax.set_xticks(positions)
            ax.set_xticklabels(
                names, fontfamily=theme.FONT_MONO, fontsize=FONT_SIZE
            )
            ax.set_xlim(-0.6, len(names) - 0.4)
            tallest = max(h + f for h, f in zip(hits, faults)) if hits or faults else 0
            ax.set_ylim(0, tallest * 1.18 if tallest else 1)
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        ax.set_title("Hits and page faults per algorithm")
        ax.set_xlabel("Algorithm")
        ax.set_ylabel("References")
        _deck_legend(ax)
    return figure


def build_cumulative_faults(
    runs: Dict[str, RunResult], playhead_step: Optional[int] = None
) -> Figure:
    """Cumulative fault curves, optionally marked with a sage playhead line."""

    names = _ordered(runs)

    with _chart() as figure:
        ax = figure.add_subplot()
        _style_axes(ax)

        for name in names:
            steps = runs[name].steps
            colour = theme.series_colour(name)
            ys = list(accumulate(1 if step.fault else 0 for step in steps))
            ax.plot(
                [step.index for step in steps],
                ys,
                color=colour,
                marker="o",
                markersize=3.0,
                markerfacecolor=colour,
                markeredgecolor=theme.CHART_FACE,
                markeredgewidth=0.4,
                label=name,
                zorder=3,
            )

        if playhead_step is not None:
            line = ax.axvline(
                x=playhead_step,
                color=theme.ACCENT_SAGE,
                linestyle="--",
                linewidth=1.2,
                zorder=2,
            )
            line.set_gid(f"playhead-{playhead_step}")
            ax.annotate(
                f"step {playhead_step}",
                xy=(playhead_step, 1.0),
                xycoords=("data", "axes fraction"),
                xytext=(4, -3),
                textcoords="offset points",
                fontfamily=theme.FONT_MONO,
                fontsize=FONT_SIZE,
                color=theme.ACCENT_SAGE,
                ha="left",
                va="top",
                zorder=5,
            )

        ax.set_title("Cumulative page faults per reference step")
        ax.set_xlabel("Reference step")
        ax.set_ylabel("Page faults so far")
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        if names:
            _deck_legend(ax)
    return figure


def build_faults_vs_frames(
    reference: Sequence[int], max_frames: int = 12
) -> Figure:
    """One fault curve per algorithm as physical frames are added."""

    sweep = frame_sweep(reference, max_frames)
    names = _ordered(sweep)

    with _chart() as figure:
        ax = figure.add_subplot()
        _style_axes(ax)

        for name in names:
            points = sweep[name]
            colour = theme.series_colour(name)
            ax.plot(
                [frames for frames, _ in points],
                [faults for _, faults in points],
                color=colour,
                marker="o",
                markersize=3.0,
                markerfacecolor=colour,
                markeredgecolor=theme.CHART_FACE,
                markeredgewidth=0.4,
                label=name,
                zorder=3,
            )

        ax.set_title("Page faults as frames are added")
        ax.set_xlabel("Number of frames")
        ax.set_ylabel("Page faults")
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        if names:
            _deck_legend(ax)
    return figure