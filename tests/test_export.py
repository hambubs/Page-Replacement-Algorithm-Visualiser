"""Contract tests for the CSV / PNG exporters."""

import csv
from fractions import Fraction
from pathlib import Path

import pytest

from prv.charts import build_faults_per_algorithm, build_hits_vs_faults
from prv.engine import compare, run
from prv.export import (
    export_comparison_csv,
    export_figure_png,
    export_trace_csv,
    export_workload_csv,
)
from prv.models import RunResult

SAMPLE = (7, 0, 1, 2, 0, 3, 0, 4, 2, 3, 0, 3, 2)
NAMES = ("FIFO", "LRU", "Optimal", "LFU", "MRU", "Clock")
SAMPLES_DIR = Path(__file__).resolve().parents[1] / "samples"


def _read_rows(path: Path) -> list:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.reader(handle))


# --- trace CSV --------------------------------------------------------------

def test_trace_csv_header_and_rows(tmp_path):
    result = run(SAMPLE, 3, "Optimal")
    path = export_trace_csv(result, tmp_path / "trace.csv")
    assert path == tmp_path / "trace.csv"
    rows = _read_rows(path)
    assert rows[0] == [
        "step",
        "reference",
        "frame_1",
        "frame_2",
        "frame_3",
        "result",
        "evicted",
        "next_use",
    ]
    assert len(rows) == 1 + len(result.steps)
    assert [row[0] for row in rows[1:]] == [str(step.index) for step in result.steps]
    assert [row[1] for row in rows[1:]] == [str(step.page) for step in result.steps]
    assert [row[5] for row in rows[1:]] == [
        "hit" if step.hit else "fault" for step in result.steps
    ]


def test_trace_csv_is_utf8_with_lf_endings(tmp_path):
    result = run(SAMPLE, 3, "FIFO")
    path = export_trace_csv(result, tmp_path / "out" / "trace.csv")
    raw = path.read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"\n")
    assert b"\xef\xbb\xbf" not in raw
    assert raw.decode("utf-8")


def test_trace_csv_frame_columns_and_evictions(tmp_path):
    result = run(SAMPLE, 3, "Optimal")
    path = export_trace_csv(result, tmp_path / "trace.csv")
    rows = _read_rows(path)
    for row, step in zip(rows[1:], result.steps):
        assert row[2:5] == ["" if page is None else str(page) for page in step.frames]
        assert row[6] == ("" if step.evicted is None else str(step.evicted))
        expected_next = ";".join(
            "" if value is None else str(value) for value in step.next_use
        )
        assert row[7] == expected_next


def test_trace_csv_empty_frame_and_missing_values_use_empty_string(tmp_path):
    result = run(SAMPLE, 4, "FIFO")
    path = export_trace_csv(result, tmp_path / "trace.csv")
    rows = _read_rows(path)
    assert rows[0] == [
        "step",
        "reference",
        "frame_1",
        "frame_2",
        "frame_3",
        "frame_4",
        "result",
        "evicted",
        "next_use",
    ]
    first = rows[1]  # step 1 pages 7: one used slot, three empty slots
    assert first[2] == "7"
    assert first[3:5] == ["", ""]
    assert first[6] == "fault"
    assert first[7] == ""  # nothing evicted on a compulsory miss


def test_trace_csv_creates_parent_directories(tmp_path):
    result = run(SAMPLE, 3, "FIFO")
    nested = tmp_path / "artifacts" / "traces" / "deep" / "trace.csv"
    assert not nested.parent.exists()
    assert export_trace_csv(result, nested) == nested
    assert nested.is_file()


# --- comparison CSV ---------------------------------------------------------

def test_comparison_csv_header_and_row_count(tmp_path):
    runs = compare(SAMPLE, 3)
    path = export_comparison_csv(runs, tmp_path / "comparison.csv")
    rows = _read_rows(path)
    assert rows[0] == [
        "algorithm",
        "references",
        "hits",
        "faults",
        "hit_ratio",
        "fault_rate",
    ]
    assert len(rows) == 1 + len(runs)
    assert [row[0] for row in rows[1:]] == [
        "FIFO",
        "LRU",
        "Optimal",
        "LFU",
        "MRU",
        "Clock",
    ]


def test_comparison_csv_counts_match_the_engine(tmp_path):
    runs = compare(SAMPLE, 3)
    path = export_comparison_csv(runs, tmp_path / "comparison.csv")
    rows = _read_rows(path)[1:]
    for row, name in zip(rows, NAMES):
        result = runs[name]
        assert row[1] == str(result.references)
        assert row[2] == str(result.hits)
        assert row[3] == str(result.faults)
        assert int(row[2]) + int(row[3]) == int(row[1])


def test_comparison_csv_ratios_match_fractions_to_four_places(tmp_path):
    runs = compare(SAMPLE, 3)
    path = export_comparison_csv(runs, tmp_path / "comparison.csv")
    rows = _read_rows(path)[1:]
    for row, name in zip(rows, NAMES):
        result = runs[name]
        assert row[4] == f"{float(result.hit_ratio):.4f}"
        assert row[5] == f"{float(result.fault_ratio):.4f}"
        assert Fraction(row[4]) == round(result.hit_ratio, 4)
        assert Fraction(row[5]) == round(result.fault_ratio, 4)
        assert Fraction(row[4]) + Fraction(row[5]) == 1


def test_comparison_csv_ratio_is_a_decimal_fraction_not_a_percent(tmp_path):
    runs = compare(SAMPLE, 3)
    path = export_comparison_csv(runs, tmp_path / "comparison.csv")
    rows = _read_rows(path)[1:]
    for row in rows:
        assert 0.0 <= float(row[4]) <= 1.0
        assert 0.0 <= float(row[5]) <= 1.0


def test_comparison_csv_uses_lf_endings_and_utf8(tmp_path):
    runs = compare(SAMPLE, 3)
    path = export_comparison_csv(runs, tmp_path / "comparison.csv")
    raw = path.read_bytes()
    assert b"\r" not in raw
    assert raw.decode("utf-8")


# --- workload CSV -----------------------------------------------------------

def test_workload_csv_unions_keys_of_heterogeneous_rows(tmp_path):
    rows = [
        {"name": "textbook", "reference": "7 0 1", "frames": 3},
        {"name": "single", "reference": "7"},
        {"frames": 2, "name": "repeated", "note": "pinned"},
    ]
    path = export_workload_csv(rows, tmp_path / "workloads.csv")
    table = _read_rows(path)
    assert table[0] == ["name", "reference", "frames", "note"]
    assert table[1] == ["textbook", "7 0 1", "3", ""]
    assert table[2] == ["single", "7", "", ""]
    assert table[3] == ["repeated", "", "2", "pinned"]
    assert "\r" not in path.read_bytes().decode("utf-8")


def test_workload_csv_accepts_any_iterable_of_dicts(tmp_path):
    path = export_workload_csv(
        iter([{"a": 1}, {"a": 2, "b": 3}]), tmp_path / "gen.csv"
    )
    assert _read_rows(path) == [["a", "b"], ["1", ""], ["2", "3"]]


def test_workload_csv_creates_parent_directories(tmp_path):
    path = tmp_path / "samples" / "nested" / "workloads.csv"
    export_workload_csv([{"name": "x", "frames": 1}], path)
    assert path.is_file()


# --- figure PNG -------------------------------------------------------------

def test_export_figure_png_writes_a_png(tmp_path):
    runs = compare(SAMPLE, 3)
    figure = build_faults_per_algorithm(runs)
    path = tmp_path / "png" / "faults.png"
    written = export_figure_png(figure, path, dpi=150)
    assert written == path
    assert path.is_file()
    assert path.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert path.stat().st_size > 1000


def test_export_figure_png_default_dpi_produces_a_larger_image(tmp_path):
    runs = compare(SAMPLE, 3)
    figure = build_faults_per_algorithm(runs)
    small = export_figure_png(figure, tmp_path / "small.png", dpi=50)
    large = export_figure_png(figure, tmp_path / "large.png")
    from PIL import Image

    assert Image.open(small).size == (350, 180)
    assert Image.open(large).size == (1400, 720)


def test_export_figure_png_accepts_a_string_path(tmp_path):
    runs = compare(SAMPLE, 3)
    figure = build_hits_vs_faults(runs)
    written = export_figure_png(figure, str(tmp_path / "hits.png"))
    assert isinstance(written, Path)
    assert written.is_file()


# --- golden samples ---------------------------------------------------------

def _load_samples() -> list:
    """Every (workload, algorithm) sample row with its reference and frames."""

    workloads = {}
    with (SAMPLES_DIR / "workloads.csv").open(encoding="utf-8", newline="") as handle:
        for entry in csv.DictReader(handle):
            workloads[entry["name"]] = (
                tuple(int(page) for page in entry["reference"].split()),
                int(entry["frames"]),
            )
    with (SAMPLES_DIR / "expected_faults.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        entries = list(csv.DictReader(handle))
    return [
        {
            "name": entry["name"],
            "algorithm": entry["algorithm"],
            "faults": int(entry["faults"]),
            "reference": workloads[entry["name"]][0],
            "frames": workloads[entry["name"]][1],
        }
        for entry in entries
    ]


def _sample_id(row: dict) -> str:
    return f"{row['name']}-{row['algorithm']}"


@pytest.mark.parametrize("row", _load_samples(), ids=_sample_id)
def test_expected_faults_agree_with_the_engine(row):
    result: RunResult = run(row["reference"], row["frames"], row["algorithm"])
    assert result.faults == row["faults"], (
        f"{row['name']}/{row['algorithm']}: "
        f"engine {result.faults}, sample {row['faults']}"
    )
    assert result.hits == result.references - result.faults


def test_samples_consistency_check_passes():
    """The parametrised test above proves every sample row was checked."""
    rows = _load_samples()
    assert len(rows) == 5 * len(NAMES)
    assert {row["name"] for row in rows} == {
        "textbook",
        "belady3",
        "belady4",
        "repeated",
        "single",
    }
    assert all(row["reference"] and row["frames"] >= 1 for row in rows)