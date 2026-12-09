"""Engine facade: run one algorithm or compare all six."""

from __future__ import annotations

from typing import Dict, Iterable, Sequence

from prv.algorithms import ALGORITHMS, simulate
from prv.models import RunResult


def run(reference: Sequence[int], frame_count: int, algorithm: str) -> RunResult:
    return simulate(reference, frame_count, algorithm)


def compare(
    reference: Sequence[int],
    frame_count: int,
    algorithms: Iterable[str] | None = None,
) -> Dict[str, RunResult]:
    names = tuple(algorithms) if algorithms is not None else tuple(ALGORITHMS)
    return {name: simulate(reference, frame_count, name) for name in names}
