"""CSV and PNG exporters for traces, comparisons, workloads and charts.

Everything is written as UTF-8 with a header row and LF line endings so the
files diff cleanly on any platform. Missing values are empty strings, never the
em dash the notes rail uses, and parent directories are created on demand so
the UI can export straight into ``artifacts/``.
"""

from __future__ import annotations

import csv
from fractions import Fraction
from pathlib import Path
from typing import Any, Dict, Iterable, List, Sequence, Union

from prv.models import RunResult

__all__ = [
    "export_comparison_csv",
    "export_figure_png",
    "export_trace_csv",
    "export_workload_csv",
]

PathLike = Union[Path, str]


def _ordered(runs: Dict[str, RunResult]) -> list:
    """Algorithm names in deck order: the required trio, then the extras."""

    from prv import theme

    names = [name for name in theme.REQUIRED_ALGORITHMS if name in runs]
    names += [
        name for name in theme.EXTRA_ALGORITHMS if name in runs and name not in names
    ]
    names += sorted(name for name in runs if name not in names)
    return names


def _target(path: PathLike) -> Path:
    """Resolve a path and create its parent directory."""

    target = Path(path)
    if str(target.parent):
        target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _write_csv(path: PathLike, header: Sequence[str], rows: Iterable[Sequence[Any]]) -> Path:
    """Write a UTF-8, LF-terminated CSV with a header row."""

    target = _target(path)
    with target.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        if header:
            writer.writerow(list(header))
        for row in rows:
            writer.writerow(["" if value is None else value for value in row])
    return target


def _cell(value: Optional[int]) -> str:
    """Frame slot / eviction values as CSV cells (empty string when absent)."""

    return "" if value is None else str(value)


def _ratio_text(value: Fraction) -> str:
    """A Fraction as a decimal fraction rounded to four places."""

    return f"{float(value):.4f}"


def export_trace_csv(result: RunResult, path: PathLike) -> Path:
    """One row per reference step with the frame contents and the outcome."""

    frame_columns = [f"frame_{slot}" for slot in range(1, result.frame_count + 1)]
    header = ["step", "reference", *frame_columns, "result", "evicted", "next_use"]
    rows: List[List[str]] = []
    for step in result.steps:
        frames = [_cell(page) for page in step.frames]
        # One entry per frame slot, semicolon separated; a slot never used
        # again is an empty entry (e.g. ";12;3").
        next_use = ";".join(_cell(frame_next) for frame_next in step.next_use)
        rows.append(
            [
                step.index,
                _cell(step.page),
                *frames,
                "hit" if step.hit else "fault",
                _cell(step.evicted),
                next_use,
            ]
        )
    return _write_csv(path, header, rows)


def export_comparison_csv(runs: Dict[str, RunResult], path: PathLike) -> Path:
    """One summary row per algorithm, ratios written as 4 dp decimals."""

    header = [
        "algorithm",
        "references",
        "hits",
        "faults",
        "hit_ratio",
        "fault_rate",
    ]
    rows = [
        [
            name,
            runs[name].references,
            runs[name].hits,
            runs[name].faults,
            _ratio_text(runs[name].hit_ratio),
            _ratio_text(runs[name].fault_ratio),
        ]
        for name in _ordered(runs)
    ]
    return _write_csv(path, header, rows)


def export_figure_png(figure, path: PathLike, dpi: int = 200) -> Path:
    """Save a matplotlib figure to PNG without touching the GUI backend."""

    target = _target(path)
    figure.savefig(target, dpi=dpi)
    return target


def export_workload_csv(rows: Iterable[Dict[str, Any]], path: PathLike) -> Path:
    """Generic helper: a list of dicts becomes a CSV over the union of keys."""

    records = list(rows)
    header: List[str] = []
    for record in records:
        for key in record:
            if key not in header:
                header.append(key)
    body = [[record.get(key, "") for key in header] for record in records]
    return _write_csv(path, header, body)