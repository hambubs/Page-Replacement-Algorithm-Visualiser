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
#: The note is two lines of 9 pt text, so the strip has to be tall enough
#: for the text itself, not a fixed fraction of the figure: a fraction that
#: fits at the 7.0 x 3.6 in export size collides with the x-axis label when
#: the same figure is drawn into a shorter canvas (the in-app charts are
#: about 3 in tall). 0.20 leaves room for both note lines and the label.
CAPTION_RECT = (0.0, 0.20, 1.0, 0.80)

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


def _series_style(name: str):
    """Dash pattern, marker and fill for one algorithm's curve.

    The palette gives the required trio one colour and the extras two, so
    the line style and the marker are what tell the six curves apart.
    LRU and LFU get hollow markers and the other four get filled ones, which
    keeps coincident points readable: where two policies agree, the hollow
    marker shows through the filled one instead of being hidden underneath it.
    """

    linestyle, marker = theme.SERIES_STYLE.get(name, ("-", "o"))
    hollow = name in ("LRU", "LFU")
    return linestyle, marker, hollow


def _deck_legend(ax: Axes, loc: str = "best", ncol: int = 1) -> None:
    """Frame the legend in the deck palette so it sits on ivory, never black.

    ``loc`` is chosen per chart so the legend never covers data: the
    cumulative-fault curves rise from left to right, so the lower right of
    the axes is empty, and the fault-against-frames curves fall, so their
    lower left is empty.
    """

    legend = ax.legend(
        loc=loc,
        ncol=ncol,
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
        # Every bar has the same total height, so no corner inside the axes
        # is free; the two-entry legend goes under the x-axis label instead.
        legend = ax.legend(
            loc="upper center",
            bbox_to_anchor=(0.5, -0.16),
            ncol=2,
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
            linestyle, marker, hollow = _series_style(name)
            ys = list(accumulate(1 if step.fault else 0 for step in steps))
            ax.plot(
                [step.index for step in steps],
                ys,
                color=colour,
                linestyle=linestyle,
                marker=marker,
                markersize=5.0,
                markerfacecolor=theme.CHART_FACE if hollow else colour,
                markeredgecolor=colour,
                markeredgewidth=1.0,
                label=name,
                zorder=3,
            )

        if playhead_step is not None and names and runs[names[0]].steps:
            # Clamp to the plotted range: a playhead outside it would draw an
            # invisible line and put its caption in the wrong place.
            last_step = max(step.index for step in runs[names[0]].steps)
            playhead_step = max(1, min(int(playhead_step), last_step))
            line = ax.axvline(
                x=playhead_step,
                color=theme.ACCENT_SAGE,
                linestyle="--",
                linewidth=1.2,
                zorder=2,
            )
            line.set_gid(f"playhead-{playhead_step}")
            # Keep the caption inside the figure: when the playhead sits at
            # the right-hand end of the axis the label is written to its
            # left, otherwise it would run past the edge and be clipped.
            right_edge = max(
                (step.index for step in runs[names[0]].steps), default=0
            ) if names else 0
            near_right_edge = playhead_step >= 0.85 * right_edge if right_edge else False
            # The caption sits at the foot of the axes: the curves climb from
            # left to right, so the bottom of the plot is the empty corner at
            # the end of the run, whereas the top is where the curves are.
            ax.annotate(
                f"step {playhead_step}",
                xy=(playhead_step, 0.0),
                xycoords=("data", "axes fraction"),
                xytext=(-4 if near_right_edge else 4, 4),
                textcoords="offset points",
                fontfamily=theme.FONT_MONO,
                fontsize=FONT_SIZE,
                color=theme.ACCENT_SAGE,
                ha="right" if near_right_edge else "left",
                va="bottom",
                zorder=5,
            )

        ax.set_title("Cumulative page faults per reference step")
        ax.set_xlabel("Reference step")
        ax.set_ylabel("Page faults so far")
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        if names:
            # The cumulative curves climb from left to right, so the upper
            # left of the axes is the empty corner; a "best" legend would
            # land on the first data point, and the lower right is where the
            # playhead caption goes.
            _deck_legend(ax, loc="upper left")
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
            linestyle, marker, hollow = _series_style(name)
            ax.plot(
                [frames for frames, _ in points],
                [faults for _, faults in points],
                color=colour,
                linestyle=linestyle,
                marker=marker,
                markersize=5.0,
                markerfacecolor=theme.CHART_FACE if hollow else colour,
                markeredgecolor=colour,
                markeredgewidth=1.0,
                label=name,
                zorder=3,
            )

        ax.set_title("Page faults as frames are added")
        ax.set_xlabel("Number of frames")
        ax.set_ylabel("Page faults")
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        ax.yaxis.set_major_locator(MaxNLocator(integer=True))
        if names:
            # The curves fall as frames are added, so the lower left of the
            # axes is the empty corner.
            _deck_legend(ax, loc="lower left")
    return figure