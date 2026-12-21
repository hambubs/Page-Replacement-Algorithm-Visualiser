"""Input parsing and validation.

The UI and the engine share these rules so the GUI cannot accept a reference
string the engine would misinterpret.
"""

from __future__ import annotations

import re
from typing import Tuple

MIN_FRAMES = 1
MAX_FRAMES = 12
_NON_NEGATIVE_INT = re.compile(r"\d+\Z")


class InputError(ValueError):
    """Raised when a user-supplied reference string or frame count is invalid."""


def parse_reference(text: str) -> Tuple[int, ...]:
    """Parse a whitespace/comma/semicolon separated list of page numbers.

    Page numbers must be non-negative integers. Empty input, negative numbers,
    decimals, stray words and empty fields such as "1,,2" all raise InputError
    with a readable message.
    """

    if text is None:
        raise InputError("Enter a reference string.")
    stripped = text.strip()
    if not stripped:
        raise InputError("Enter at least one page reference.")

    tokens: list[str] = []
    for part in re.split(r"[,;]", stripped):
        words = part.split()
        if not words:
            raise InputError(
                "Empty page reference. Remove the extra comma or semicolon."
            )
        tokens.extend(words)
    if not tokens:
        raise InputError("Enter at least one page reference.")

    values = []
    for token in tokens:
        if not _NON_NEGATIVE_INT.fullmatch(token):
            raise InputError(
                f"\u201c{token}\u201d is not a valid page number. "
                "Use non-negative whole numbers separated by spaces or commas."
            )
        values.append(int(token))
    return tuple(values)


def parse_frames(value) -> int:
    """Validate a frame count. Accepts an int-like value or numeric string."""

    if isinstance(value, bool):
        raise InputError("Frame count must be a whole number.")
    try:
        frames = int(str(value).strip())
    except (TypeError, ValueError):
        raise InputError("Frame count must be a whole number.") from None
    if frames < MIN_FRAMES or frames > MAX_FRAMES:
        raise InputError(
            f"Frame count must be between {MIN_FRAMES} and {MAX_FRAMES}."
        )
    return frames
