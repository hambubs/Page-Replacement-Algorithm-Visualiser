"""Cross-check the production engine against an independent reference model.

The production engine in :mod:`prv.algorithms` is written for clarity and
speed. This module contains a second, deliberately naive implementation of the
same documented specification, written in a different style (plain lists and
dicts, no shared helpers, no incremental state tricks). If the two disagree on
a single frame, the specification is ambiguous and the engine is wrong.

Both implementations must agree on the full frame state after every reference,
not merely on the fault count, so that slot placement and eviction choices are
checked too.

Documented specification
------------------------
FIFO    evict the resident page with the oldest *load* time.
LRU     evict the resident page with the oldest *last reference* time.
Optimal evict the resident page whose next use is farthest in the future; a
        page that is never used again counts as infinitely far; ties are
        broken by the lowest page number.
LFU     evict the resident page with the lowest reference count; ties are
        broken by oldest last reference, then by lowest page number.
MRU     evict the resident page with the newest last reference; ties are
        broken by the lowest page number.
Clock   second chance: every frame owns a reference bit. A hit sets the bit
        of the referenced frame. A load sets the bit of the loaded frame and
        leaves the hand pointing at the next slot clockwise. On a fault the
        hand scans clockwise, clearing every bit of 1 it passes, and evicts
        the first frame whose bit is 0; the loaded page then gets bit 1 and
        the hand advances past that slot.
"""

from __future__ import annotations

import random
from typing import Dict, List, Optional, Sequence, Tuple

import pytest

from prv.algorithms import ALGORITHMS
from prv.engine import run

MAX_PAGES = 7
MAX_LENGTH = 22
MAX_FRAMES = 6
SEEDS = range(40)


# --------------------------------------------------------------------------
# Naive reference implementations
# --------------------------------------------------------------------------
def _reference_fifo(reference: Sequence[int], capacity: int):
    frames: List[Optional[int]] = [None] * capacity
    load_order: List[int] = []
    last: Dict[int, int] = {}
    for step, page in enumerate(reference, start=1):
        if page in frames:
            last[page] = step
            yield tuple(frames)
            continue
        if None in frames:
            slot = frames.index(None)
        else:
            victim = min(load_order, key=lambda p: (load_order.index(p), p))
            slot = frames.index(victim)
            load_order.remove(victim)
        frames[slot] = page
        load_order.append(page)
        last[page] = step
        yield tuple(frames)


def _reference_lru(reference: Sequence[int], capacity: int):
    frames: List[Optional[int]] = [None] * capacity
    last: Dict[int, int] = {}
    for step, page in enumerate(reference, start=1):
        if page in frames:
            last[page] = step
            yield tuple(frames)
            continue
        if None in frames:
            slot = frames.index(None)
        else:
            victim = min((p for p in frames if p is not None),
                         key=lambda p: (last[p], p))
            slot = frames.index(victim)
        frames[slot] = page
        last[page] = step
        yield tuple(frames)


def _reference_optimal(reference: Sequence[int], capacity: int):
    frames: List[Optional[int]] = [None] * capacity
    for step, page in enumerate(reference, start=1):
        if page in frames:
            yield tuple(frames)
            continue
        if None in frames:
            slot = frames.index(None)
        else:
            future = list(reference[step:])
            distances = {}
            for resident in frames:
                if resident is None:
                    continue
                if resident in future:
                    distances[resident] = future.index(resident)
                else:
                    distances[resident] = len(future) + 1
            victim = max(distances.items(), key=lambda kv: (kv[1], -kv[0]))[0]
            slot = frames.index(victim)
        frames[slot] = page
        yield tuple(frames)


def _reference_lfu(reference: Sequence[int], capacity: int):
    frames: List[Optional[int]] = [None] * capacity
    count: Dict[int, int] = {}
    last: Dict[int, int] = {}
    for step, page in enumerate(reference, start=1):
        if page in frames:
            count[page] += 1
            last[page] = step
            yield tuple(frames)
            continue
        if None in frames:
            slot = frames.index(None)
        else:
            victim = min((p for p in frames if p is not None),
                         key=lambda p: (count[p], last[p], p))
            slot = frames.index(victim)
        frames[slot] = page
        count[page] = 1
        last[page] = step
        yield tuple(frames)


def _reference_mru(reference: Sequence[int], capacity: int):
    frames: List[Optional[int]] = [None] * capacity
    last: Dict[int, int] = {}
    for step, page in enumerate(reference, start=1):
        if page in frames:
            last[page] = step
            yield tuple(frames)
            continue
        if None in frames:
            slot = frames.index(None)
        else:
            victim = max((p for p in frames if p is not None),
                         key=lambda p: (last[p], -p))
            slot = frames.index(victim)
        frames[slot] = page
        last[page] = step
        yield tuple(frames)


def _reference_clock(reference: Sequence[int], capacity: int):
    pages: List[Optional[int]] = [None] * capacity
    bits: List[int] = [0] * capacity
    hand = 0
    for step, page in enumerate(reference, start=1):
        if page in pages:
            bits[pages.index(page)] = 1
            yield tuple(pages)
            continue
        if None in pages:
            slot = pages.index(None)
        else:
            while True:
                if bits[hand] == 0:
                    slot = hand
                    break
                bits[hand] = 0
                hand = (hand + 1) % capacity
            hand = (hand + 1) % capacity
        pages[slot] = page
        bits[slot] = 1
        yield tuple(pages)


REFERENCE = {
    "FIFO": _reference_fifo,
    "LRU": _reference_lru,
    "Optimal": _reference_optimal,
    "LFU": _reference_lfu,
    "MRU": _reference_mru,
    "Clock": _reference_clock,
}


def _workload(seed: int) -> Tuple[Tuple[int, ...], int]:
    rng = random.Random(seed)
    length = rng.randrange(3, MAX_LENGTH)
    reference = tuple(rng.randrange(0, MAX_PAGES) for _ in range(length))
    return reference, rng.randrange(1, MAX_FRAMES)


@pytest.mark.parametrize("seed", SEEDS)
def test_engine_matches_reference_frame_by_frame(seed):
    reference, frame_count = _workload(seed)
    for algorithm in ALGORITHMS:
        engine = run(reference, frame_count, algorithm)
        expected_frames = list(REFERENCE[algorithm](reference, frame_count))
        assert [step.frames for step in engine.steps] == expected_frames, algorithm
        assert engine.hits + engine.faults == len(reference)


@pytest.mark.parametrize("seed", SEEDS)
def test_engine_hit_and_fault_flags_match_the_reference_frames(seed):
    """A step is a hit exactly when the referenced page was already resident."""

    reference, frame_count = _workload(seed)
    for algorithm in ALGORITHMS:
        engine = run(reference, frame_count, algorithm)
        expected_frames = list(REFERENCE[algorithm](reference, frame_count))
        previous: Tuple[Optional[int], ...] = tuple([None] * frame_count)
        for step, frames, page in zip(engine.steps, expected_frames, reference):
            assert step.hit == (page in previous), (algorithm, seed, step.index)
            assert step.fault == (not step.hit)
            assert step.frames == frames
            previous = frames
        assert engine.hits == sum(1 for step in engine.steps if step.hit)
        assert engine.faults == sum(1 for step in engine.steps if step.fault)

