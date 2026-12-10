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