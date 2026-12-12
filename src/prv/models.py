"""Immutable data structures shared by the engine, GUI and report."""

from __future__ import annotations

from dataclasses import dataclass
from fractions import Fraction
from typing import Optional, Tuple

Frame = Optional[int]


@dataclass(frozen=True)
class Step:
    """The observable state after one reference has been processed."""

    index: int
    """1-based position in the reference string."""

    page: int
    """The page referenced at this step."""

    frames: Tuple[Frame, ...]
    """Slot-ordered frame contents after the access; None marks an empty slot."""

    hit: bool
    fault: bool
    evicted: Optional[int]
    slot: int
    note: str
    next_use: Tuple[Optional[int], ...] = ()
    """Absolute step number of each resident page's next use; None means never.

    Populated for every algorithm. The interface presents it for Optimal only,
    where the value is part of the replacement rule; the report's Appendix A
    includes it for every trace as supporting data.
    """


@dataclass(frozen=True)
class RunResult:
    """A complete trace for one algorithm over one reference string."""

    algorithm: str
    reference: Tuple[int, ...]
    frame_count: int
    steps: Tuple[Step, ...]

    @property
    def references(self) -> int:
        return len(self.reference)

    @property
    def hits(self) -> int:
        return sum(1 for step in self.steps if step.hit)

    @property
    def faults(self) -> int:
        return sum(1 for step in self.steps if step.fault)

    @property
    def hit_ratio(self) -> Fraction:
        return Fraction(self.hits, self.references)

    @property
    def fault_ratio(self) -> Fraction:
        return Fraction(self.faults, self.references)
