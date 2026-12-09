"""Summary statistics and the frame-count sweep used by the charts."""

from __future__ import annotations

from fractions import Fraction
from typing import Dict, List, Sequence, Tuple

from prv.algorithms import ALGORITHMS, simulate
from prv.models import RunResult

MAX_SWEEP_FRAMES = 12


def hit_ratio(result: RunResult) -> Fraction:
    return Fraction(result.hits, result.references)


def fault_ratio(result: RunResult) -> Fraction:
    return Fraction(result.faults, result.references)


def percent(value: Fraction) -> str:
    return f"{float(value) * 100:.1f}%"


def summary(reference: Sequence[int], frame_count: int,
            algorithm: str) -> Dict[str, object]:
    result = simulate(reference, frame_count, algorithm)
    return {
        "algorithm": algorithm,
        "references": result.references,
        "hits": result.hits,
        "faults": result.faults,
        "hit_ratio": result.hit_ratio,
        "fault_ratio": result.fault_ratio,
    }


def frame_sweep(
    reference: Sequence[int],
    max_frames: int = MAX_SWEEP_FRAMES,
) -> Dict[str, List[Tuple[int, int]]]:
    """Page faults for each algorithm at every frame count from 1 to max_frames."""

    last = max(1, min(max_frames, MAX_SWEEP_FRAMES))
    sweep: Dict[str, List[Tuple[int, int]]] = {}
    for name in ALGORITHMS:
        sweep[name] = [
            (frames, simulate(reference, frames, name).faults)
            for frames in range(1, last + 1)
        ]
    return sweep
