"""The six page-replacement policies and the trace generator."""

from __future__ import annotations

from bisect import bisect_right
from collections import defaultdict
from typing import Dict, List, Optional, Sequence

from prv.models import RunResult, Step
from prv.validation import InputError, parse_frames

REQUIRED_ALGORITHMS = ("FIFO", "LRU", "Optimal")
EXTRA_ALGORITHMS = ("LFU", "MRU", "Clock")


class ReferenceIndex:
    """Answers 'when is this page next used after step N?' in O(log n)."""

    def __init__(self, reference: Sequence[int]) -> None:
        positions: Dict[int, List[int]] = defaultdict(list)
        for zero_based, page in enumerate(reference):
            positions[page].append(zero_based)
        self._positions = positions

    def next_use(self, page: int, after_step: int) -> Optional[int]:
        """Return the next 1-based step number strictly after ``after_step``."""

        positions = self._positions.get(page, ())
        index = bisect_right(positions, after_step - 1)
        if index >= len(positions):
            return None
        return positions[index] + 1


class _Policy:
    """Base class. A policy owns only its metadata; the engine owns the frames."""

    name = "policy"

    def __init__(self, frame_count: int) -> None:
        self.frame_count = frame_count

    def on_hit(self, page: int, slot: int, step: int) -> None:
        pass

    def on_load(self, page: int, slot: int, step: int) -> None:
        pass

    def on_evict(self, page: int, slot: int, step: int) -> None:
        pass

    def choose_victim(self, frames: Sequence[Optional[int]], step: int,
                      index: ReferenceIndex) -> int:
        """Return the slot to evict.

        Precondition: every slot in ``frames`` holds a page (no ``None``).
        The engine calls this only after it has filled every empty frame, so
        implementations may index ``frames[slot]`` without a ``None`` guard.
        """

        raise NotImplementedError


class FIFO(_Policy):
    name = "FIFO"

    def __init__(self, frame_count: int) -> None:
        super().__init__(frame_count)
        self._queue: List[int] = []

    def on_load(self, page: int, slot: int, step: int) -> None:
        self._queue.append(page)

    def on_evict(self, page: int, slot: int, step: int) -> None:
        if page in self._queue:
            self._queue.remove(page)

    def choose_victim(self, frames, step, index) -> int:
        return frames.index(self._queue[0])


class LRU(_Policy):
    name = "LRU"

    def __init__(self, frame_count: int) -> None:
        super().__init__(frame_count)
        self._last: Dict[int, int] = {}

    def on_hit(self, page: int, slot: int, step: int) -> None:
        self._last[page] = step

    def on_load(self, page: int, slot: int, step: int) -> None:
        self._last[page] = step

    def choose_victim(self, frames, step, index) -> int:
        return min(
            range(len(frames)),
            key=lambda slot: (self._last[frames[slot]], frames[slot]),
        )


class Optimal(_Policy):
    name = "Optimal"

    def choose_victim(self, frames, step, index) -> int:
        best_slot = 0
        best_key = None
        for slot, page in enumerate(frames):
            nxt = index.next_use(page, step)
            # Prefer a page that is never used again; then the farthest next
            # use; break ties with the lowest page number.
            key = (1 if nxt is None else 0, nxt if nxt is not None else 0, -page)
            if best_key is None or key > best_key:
                best_key = key
                best_slot = slot
        return best_slot


class LFU(_Policy):
    name = "LFU"

    def __init__(self, frame_count: int) -> None:
        super().__init__(frame_count)
        self._count: Dict[int, int] = {}
        self._last: Dict[int, int] = {}

    def on_hit(self, page: int, slot: int, step: int) -> None:
        self._count[page] = self._count.get(page, 0) + 1
        self._last[page] = step

    def on_load(self, page: int, slot: int, step: int) -> None:
        self._count[page] = 1
        self._last[page] = step

    def choose_victim(self, frames, step, index) -> int:
        return min(
            range(len(frames)),
            key=lambda slot: (
                self._count[frames[slot]],
                self._last[frames[slot]],
                frames[slot],
            ),
        )


class MRU(_Policy):
    name = "MRU"

    def __init__(self, frame_count: int) -> None:
        super().__init__(frame_count)
        self._last: Dict[int, int] = {}

    def on_hit(self, page: int, slot: int, step: int) -> None:
        self._last[page] = step

    def on_load(self, page: int, slot: int, step: int) -> None:
        self._last[page] = step

    def choose_victim(self, frames, step, index) -> int:
        return max(
            range(len(frames)),
            key=lambda slot: (self._last[frames[slot]], -frames[slot]),
        )


class Clock(_Policy):
    name = "Clock"

    def __init__(self, frame_count: int) -> None:
        super().__init__(frame_count)
        self._ref = [0] * frame_count
        self._pointer = 0

    def on_hit(self, page: int, slot: int, step: int) -> None:
        self._ref[slot] = 1

    def on_load(self, page: int, slot: int, step: int) -> None:
        self._ref[slot] = 1
        self._pointer = (slot + 1) % self.frame_count

    def choose_victim(self, frames, step, index) -> int:
        for _ in range(2 * self.frame_count + 1):
            slot = self._pointer
            if self._ref[slot] == 0:
                self._pointer = (slot + 1) % self.frame_count
                return slot
            self._ref[slot] = 0
            self._pointer = (slot + 1) % self.frame_count
        raise RuntimeError("Clock policy failed to find a victim")


ALGORITHMS = {
    "FIFO": FIFO,
    "LRU": LRU,
    "Optimal": Optimal,
    "LFU": LFU,
    "MRU": MRU,
    "Clock": Clock,
}


def simulate(reference: Sequence[int], frame_count: int, algorithm: str) -> RunResult:
    """Run one algorithm over a reference string and return the full trace."""

    frames_count = parse_frames(frame_count)
    if not reference:
        raise InputError("Enter at least one page reference.")
    try:
        policy = ALGORITHMS[algorithm](frames_count)
    except KeyError:
        raise InputError(f"Unknown algorithm: {algorithm}") from None

    index = ReferenceIndex(reference)
    frames: List[Optional[int]] = [None] * frames_count
    steps: List[Step] = []

    for step_number, page in enumerate(reference, start=1):
        hit = page in frames
        if hit:
            slot = frames.index(page)
            policy.on_hit(page, slot, step_number)
            evicted = None
            note = f"hit in frame {slot + 1}"
        else:
            empty_slot = next(
                (slot for slot, value in enumerate(frames) if value is None), None
            )
            if empty_slot is not None:
                slot = empty_slot
                evicted = None
                note = f"loaded into empty frame {slot + 1}"
            else:
                slot = policy.choose_victim(frames, step_number, index)
                evicted = frames[slot]
                policy.on_evict(evicted, slot, step_number)
                note = f"evicted page {evicted} from frame {slot + 1}"
            frames[slot] = page
            policy.on_load(page, slot, step_number)

        next_use = tuple(
            index.next_use(value, step_number) if value is not None else None
            for value in frames
        )
        steps.append(
            Step(
                index=step_number,
                page=page,
                frames=tuple(frames),
                hit=hit,
                fault=not hit,
                evicted=evicted,
                slot=slot,
                note=note,
                next_use=next_use,
            )
        )

    return RunResult(
        algorithm=algorithm,
        reference=tuple(reference),
        frame_count=frames_count,
        steps=tuple(steps),
    )
