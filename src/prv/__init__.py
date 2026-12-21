"""Page Replacement Algorithm Visualiser.

The public engine API is deliberately small so the GUI, the tests, the notebook
and the assignment test cases all consume the same implementation.
"""

from prv.algorithms import ALGORITHMS, EXTRA_ALGORITHMS, REQUIRED_ALGORITHMS
from prv.engine import compare, run
from prv.models import RunResult, Step
from prv.validation import InputError, parse_frames, parse_reference

__all__ = [
    "ALGORITHMS",
    "EXTRA_ALGORITHMS",
    "REQUIRED_ALGORITHMS",
    "InputError",
    "RunResult",
    "Step",
    "compare",
    "parse_frames",
    "parse_reference",
    "run",
]
