"""Contrast checks for the colours the interface actually uses."""

import pytest

from prv.theme import (
    ACCENT_GOLD,
    ACCENT_ROSE,
    ACCENT_SAGE,
    BG_CODE,
    BG_PRIMARY,
    BG_SECONDARY,
    CONSOLE_BG,
    CONSOLE_TX,
    FAULT_FILL,
    HIT_FILL,
    TEXT_PRIMARY,
    TEXT_SECONDARY_AA,
    TEXT_TERRA_AA,
    BUTTON_PRIMARY,
    contrast_ratio,
)

AA_NORMAL = 4.5


@pytest.mark.parametrize(
    "foreground,background",
    [
        ("#FFFFFF", BUTTON_PRIMARY),
        ("#FFFFFF", HIT_FILL),
        ("#FFFFFF", FAULT_FILL),
        (TEXT_PRIMARY, BG_PRIMARY),
        (TEXT_PRIMARY, BG_SECONDARY),
        (TEXT_PRIMARY, ACCENT_GOLD),
        (TEXT_SECONDARY_AA, BG_PRIMARY),
        (TEXT_SECONDARY_AA, BG_SECONDARY),
        (TEXT_TERRA_AA, BG_SECONDARY),
        ("#4A6B5C", "#E8F0EB"),
        ("#8A4A4A", "#F6E3E3"),
        ("#FAF5F0", CONSOLE_BG),
        (CONSOLE_TX, CONSOLE_BG),
        (ACCENT_SAGE, CONSOLE_BG),
        (TEXT_PRIMARY, ACCENT_ROSE),
        (TEXT_PRIMARY, BG_CODE),
    ],
)
def test_text_pairs_meet_wcag_aa(foreground, background):
    ratio = contrast_ratio(foreground, background)
    assert ratio >= AA_NORMAL, f"{foreground} on {background} = {ratio:.2f}:1"


def test_series_colours_are_not_confused_with_fault_fill():
    from prv.theme import FAULT_CHART

    assert FAULT_CHART != HIT_FILL
    assert contrast_ratio(FAULT_CHART, BG_PRIMARY) >= 3.0
