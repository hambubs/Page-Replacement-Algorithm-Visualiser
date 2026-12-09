"""Input validation shared by the GUI and the engine."""

import pytest

from prv.validation import InputError, parse_frames, parse_reference


@pytest.mark.parametrize(
    "text,expected",
    [
        ("7 0 1 2", (7, 0, 1, 2)),
        ("7,0,1,2", (7, 0, 1, 2)),
        (" 7 ; 0 ;1; 2 ", (7, 0, 1, 2)),
        ("7\n0\t1 2", (7, 0, 1, 2)),
        ("5", (5,)),
        ("0 0 0", (0, 0, 0)),
    ],
)
def test_parse_reference_accepts_valid_text(text, expected):
    assert parse_reference(text) == expected


@pytest.mark.parametrize(
    "text",
    ["", "   ", "1 2 x", "1.5 2", "-1 2", "1,,2", "one two"],
)
def test_parse_reference_rejects_invalid_text(text):
    with pytest.raises(InputError):
        parse_reference(text)


@pytest.mark.parametrize("value,expected", [("3", 3), (1, 1), (12, 12)])
def test_parse_frames_accepts_valid_counts(value, expected):
    assert parse_frames(value) == expected


@pytest.mark.parametrize("value", ["0", "-2", "13", "3.5", "x", True, None])
def test_parse_frames_rejects_invalid_counts(value):
    with pytest.raises(InputError):
        parse_frames(value)
