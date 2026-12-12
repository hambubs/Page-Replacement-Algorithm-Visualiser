"""Contract tests for the four chart builders.

The builders return bare :class:`~matplotlib.figure.Figure` objects, so these
tests never open a window: Agg is selected for the PNG save test only.
"""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # display-less save test; the builders ignore pyplot

import pytest
from matplotlib.figure import Figure

from prv import theme
from prv.charts import (
    build_cumulative_faults,
    build_faults_per_algorithm,
    build_faults_vs_frames,
    build_hits_vs_faults,
)
from prv.engine import compare
from prv.models import RunResult

SAMPLE = (7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2)
NAMES = ("FIFO", "LRU", "Optimal", "LFU", "MRU", "Clock")
SAMPLES_DIR = Path(__file__).resolve().parents[1] / "samples"


@pytest.fixture
def runs() -> dict:
    return compare(SAMPLE, 3)


def _bar_heights(figure: Figure) -> list:
    axe = figure.axes[0]
    return [patch.get_height() for patch in axe.patches]


def _hatches(figure: Figure) -> list:
    axe = figure.axes[0]
    return [patch.get_hatch() for patch in axe.patches]


def _lines(figure: Figure) -> list:
    return figure.axes[0].get_lines()


# --- faults per algorithm --------------------------------------------------

def test_faults_per_algorithm_single_axes_and_required_trio_first(runs):
    figure = build_faults_per_algorithm(runs)
    assert isinstance(figure, Figure)
    assert figure.get_size_inches().tolist() == [7.0, 3.6]
    assert figure.get_layout_engine() is not None
    assert len(figure.axes) == 1
    axe = figure.axes[0]
    labels = [tick.get_text() for tick in axe.get_xticklabels()]
    assert labels[:3] == list(theme.REQUIRED_ALGORITHMS)
    assert labels[3:] == list(theme.EXTRA_ALGORITHMS)


def test_faults_per_algorithm_values_and_labels(runs):
    figure = build_faults_per_algorithm(runs)
    axe = figure.axes[0]
    assert _bar_heights(figure) == [runs[name].faults for name in NAMES]
    assert axe.get_title() == "Page faults per algorithm"
    assert axe.get_ylabel() == "Page faults"
    assert axe.get_xlabel() == "Algorithm"
    value_labels = {
        text.get_text() for text in axe.texts if text.get_position()[1] > 0
    }
    for name in NAMES:
        assert str(runs[name].faults) in value_labels


def test_faults_per_algorithm_caption_mentions_the_whole_reference_string(runs):
    figure = build_faults_per_algorithm(runs)
    caption = " ".join(
        text.get_text() for text in figure.texts
    )
    assert "whole reference string" in caption


def test_charts_colours_come_from_the_theme(runs):
    figure = build_faults_per_algorithm(runs)
    axe = figure.axes[0]
    for patch, name in zip(axe.patches, NAMES):
        expected = matplotlib.colors.to_rgba(theme.series_colour(name))
        assert patch.get_facecolor() == expected
        assert theme.series_colour(name).upper() in (
            theme.SERIES_REQUIRED,
            theme.SERIES_EXTRA,
            theme.SERIES_EXTRA_2,
        )


# --- hits vs faults ---------------------------------------------------------

def test_hits_vs_faults_stacks_two_segments_per_algorithm(runs):
    figure = build_hits_vs_faults(runs)
    assert len(figure.axes) == 1
    patches = figure.axes[0].patches
    assert len(patches) == 2 * len(NAMES)
    for index, name in enumerate(NAMES):
        result = runs[name]
        hit_segment, fault_segment = patches[index], patches[index + len(NAMES)]
        assert hit_segment.get_height() == result.hits
        assert fault_segment.get_height() == result.faults
        # the fault block sits exactly on top of the hit block
        assert hit_segment.get_y() == 0
        assert fault_segment.get_y() == result.hits
        assert fault_segment.get_y() + fault_segment.get_height() == (
            result.references
        )
        assert hit_segment.get_width() == fault_segment.get_width()


def test_hits_vs_faults_segments_are_distinguishable_without_colour(runs):
    figure = build_hits_vs_faults(runs)
    hatches = _hatches(figure)
    assert all(hatch in (None, "") for hatch in hatches[: len(NAMES)])
    assert hatches[len(NAMES) :] == ["xx"] * len(NAMES)


def test_hits_vs_faults_legend_and_labels(runs):
    figure = build_hits_vs_faults(runs)
    axe = figure.axes[0]
    assert axe.get_title() == "Hits and page faults per algorithm"
    assert axe.get_ylabel() == "References"
    assert axe.get_xlabel() == "Algorithm"
    assert axe.get_legend() is not None
    labels = [text.get_text() for text in axe.get_legend().get_texts()]
    assert labels == ["Hits", "Faults"]


# --- cumulative faults ------------------------------------------------------

def test_cumulative_faults_draws_six_lines(runs):
    figure = build_cumulative_faults(runs)
    lines = _lines(figure)
    assert len(lines) == len(NAMES)
    axe = figure.axes[0]
    assert axe.get_title() == "Cumulative page faults per reference step"
    assert axe.get_xlabel() == "Reference step"
    assert axe.get_ylabel() == "Page faults so far"
    labels = [text.get_text() for text in axe.get_legend().get_texts()]
    assert labels == list(NAMES)


def test_cumulative_faults_line_data_ends_at_the_total(runs):
    figure = build_cumulative_faults(runs)
    for line, name in zip(_lines(figure), NAMES):
        x_values, y_values = line.get_xdata(), line.get_ydata()
        assert list(x_values) == list(range(1, len(SAMPLE) + 1))
        assert list(y_values) == sorted(y_values)
        assert y_values[-1] == runs[name].faults
        assert line.get_color() == theme.series_colour(name)


def test_cumulative_faults_without_playhead_has_no_extra_line(runs):
    figure = build_cumulative_faults(runs, playhead_step=None)
    assert len(_lines(figure)) == len(NAMES)


def test_cumulative_faults_playhead_adds_a_labelled_sage_line(runs):
    figure = build_cumulative_faults(runs, playhead_step=5)
    lines = _lines(figure)
    assert len(lines) == len(NAMES) + 1
    playhead = lines[-1]
    assert list(playhead.get_xdata()) == [5, 5]
    assert float(playhead.get_ydata()[0]) == 0.0
    assert playhead.get_color() == theme.ACCENT_SAGE
    axe = figure.axes[0]
    annotations = [text.get_text() for text in axe.texts]
    assert "step 5" in annotations


@pytest.mark.parametrize(
    "requested, expected",
    [(0, 1), (-7, 1), (999, 13), (13, 13), (1, 1)],
)
def test_cumulative_faults_playhead_is_clamped_to_the_plotted_range(
    runs, requested, expected
):
    """An out-of-range playhead must not draw outside the data or mislabel it."""

    figure = build_cumulative_faults(runs, playhead_step=requested)
    playhead = _lines(figure)[-1]
    assert list(playhead.get_xdata()) == [expected, expected]
    annotations = [text.get_text() for text in figure.axes[0].texts]
    assert f"step {expected}" in annotations


# --- faults vs frames -------------------------------------------------------

def test_faults_vs_frames_plots_every_frame_count(runs):
    figure = build_faults_vs_frames(SAMPLE, max_frames=8)
    axe = figure.axes[0]
    assert axe.get_title() == "Page faults as frames are added"
    assert axe.get_xlabel() == "Number of frames"
    assert axe.get_ylabel() == "Page faults"
    labels = [text.get_text() for text in axe.get_legend().get_texts()]
    assert labels == list(NAMES)
    for line, name in zip(_lines(figure), NAMES):
        x_values, y_values = line.get_xdata(), line.get_ydata()
        assert list(x_values) == list(range(1, 9))
        # not monotone: that is exactly Belady's anomaly for FIFO
        assert y_values[0] == len(SAMPLE)
        assert len(list(y_values)) == 8
        assert line.get_color() == theme.series_colour(name)


def test_faults_vs_frames_matches_the_engine_sweep():
    from prv.stats import frame_sweep

    figure = build_faults_vs_frames(SAMPLE, max_frames=6)
    sweep = frame_sweep(SAMPLE, 6)
    for line, name in zip(_lines(figure), NAMES):
        assert list(line.get_ydata()) == [faults for _, faults in sweep[name]]


def test_faults_vs_frames_defaults_to_twelve():
    figure = build_faults_vs_frames(SAMPLE)
    assert list(_lines(figure)[0].get_xdata()) == list(range(1, 13))


# --- legibility regressions (visual audit, 11 Dec 2026) -----------------------


def _renderer(figure):
    """A renderer for a bare figure, drawing it into an Agg canvas."""

    from matplotlib.backends.backend_agg import FigureCanvasAgg

    canvas = FigureCanvasAgg(figure)
    canvas.draw()
    return canvas.get_renderer()


def test_cumulative_legend_sits_where_no_curve_runs(runs):
    """The legend must not cover the first data point of the curves.

    The cumulative curves climb from left to right, so the upper left of the
    axes is the empty corner; a "best" legend landed on the first point.
    """

    figure = build_cumulative_faults(runs)
    axe = figure.axes[0]
    legend = axe.get_legend()
    assert legend is not None

    # The legend sits in the upper-left corner of the axes ...
    renderer = _renderer(figure)
    legend_box = legend.get_window_extent(renderer)
    axes_box = axe.bbox
    assert legend_box.y1 > axes_box.y0 + 0.5 * axes_box.height
    assert legend_box.x0 < axes_box.x0 + 0.5 * axes_box.width

    # ... and the first data point of every curve is low in the axes, so the
    # legend cannot cover it.
    first_point = axe.transData.transform((1, 1))
    assert first_point[1] < legend_box.y0


def test_cumulative_markers_are_large_enough_to_tell_apart(runs):
    """Six curves share three colours, so the markers must be distinct."""

    figure = build_cumulative_faults(runs)
    for line, name in zip(_lines(figure), NAMES):
        assert line.get_markersize() >= 5.0
        assert line.get_marker() == theme.SERIES_STYLE[name][1]

    # Filled and hollow markers are alternated, so a coincident point shows
    # the marker underneath instead of hiding it.
    faces = [line.get_markerfacecolor() for line in _lines(figure)]
    assert len(set(faces)) > 1


def test_playhead_caption_sits_below_the_curves(runs):
    """The playhead caption must not be printed over a curve."""

    figure = build_cumulative_faults(runs, playhead_step=len(SAMPLE))
    axe = figure.axes[0]
    captions = [text for text in axe.texts if text.get_text().startswith("step ")]
    assert len(captions) == 1
    caption = captions[0]
    assert caption.xy[1] == 0.0  # anchored at the bottom of the axes
    assert caption.get_va() == "bottom"

    # At the last step every curve is high, so the bottom of the axes is free.
    highest = max(max(line.get_ydata()) for line in _lines(figure))
    assert axe.transData.transform((len(SAMPLE), highest))[1] > 0.5 * axe.bbox.height


def test_bar_chart_caption_never_overlaps_the_axis_label(runs):
    """The caption note and the x-axis label must not collide.

    The in-app canvas is shorter than the export size, so the caption strip
    has to be reserved in a way that survives a short canvas.
    """

    figure = build_faults_per_algorithm(runs)
    figure.set_size_inches(5.0, 3.0)  # a short canvas, as in the app
    renderer = _renderer(figure)

    axe = figure.axes[0]
    label_box = axe.xaxis.label.get_window_extent(renderer)
    note_boxes = [text.get_window_extent(renderer) for text in figure.texts]
    assert note_boxes
    for box in note_boxes:
        overlap = not (
            label_box.x1 < box.x0
            or box.x1 < label_box.x0
            or label_box.y1 < box.y0
            or box.y1 < label_box.y0
        )
        assert not overlap, (label_box, box)


# --- saving -----------------------------------------------------------------
@pytest.mark.parametrize(
    "builder",
    [
        build_faults_per_algorithm,
        build_hits_vs_faults,
        build_cumulative_faults,
    ],
)
def test_builders_save_png_without_a_display(builder, runs, tmp_path):
    matplotlib.use("Agg")  # explicit even though the module already set it
    target = builder(runs)
    path = tmp_path / "nested" / "chart.png"
    from prv.export import export_figure_png

    written = export_figure_png(target, path, dpi=100)
    assert written == path
    assert path.is_file() and path.stat().st_size > 0
    assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


def test_faults_vs_frames_saves_png_without_a_display(tmp_path):
    figure = build_faults_vs_frames(SAMPLE, max_frames=4)
    path = tmp_path / "sweep.png"
    figure.savefig(path, dpi=100)
    assert path.read_bytes()[:4] == b"\x89PNG"


# --- golden samples ---------------------------------------------------------

def _sample_rows() -> list:
    path = SAMPLES_DIR / "expected_faults.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_samples_expected_faults_cover_every_workload_and_algorithm():
    rows = _sample_rows()
    assert len(rows) == 5 * len(NAMES)
    workloads = {row["name"] for row in rows}
    assert workloads == {"textbook", "belady3", "belady4", "repeated", "single"}
    for workload in workloads:
        algorithms = {row["algorithm"] for row in rows if row["name"] == workload}
        assert algorithms == set(NAMES)


@pytest.mark.parametrize("row", _sample_rows(), ids=lambda row: f"{row['name']}-{row['algorithm']}")
def test_samples_agree_with_the_engine(row):
    with (SAMPLES_DIR / "workloads.csv").open(encoding="utf-8", newline="") as handle:
        workloads = {
            entry["name"]: entry
            for entry in csv.DictReader(handle)
        }
    entry = workloads[row["name"]]
    reference = tuple(int(page) for page in entry["reference"].split())
    result: RunResult = compare(reference, int(entry["frames"]))[row["algorithm"]]
    assert result.faults == int(row["faults"])
    assert result.hits == result.references - result.faults