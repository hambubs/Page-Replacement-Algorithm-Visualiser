"""Report WCAG AA contrast for the colour pairs used by the interface.

The script prints a readable table, writes ``artifacts/contrast_report.csv``
and exits with status 1 when a required pair misses the 4.5:1 AA-normal
threshold.  Optional legacy-token checks are reported but do not change the
exit status.
"""

from __future__ import annotations

import csv
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from prv import theme

AA_NORMAL = 4.5
AA_LARGE = 3.0
OUTPUT = ROOT / "artifacts" / "contrast_report.csv"


@dataclass(frozen=True)
class Pair:
    """One foreground/background contrast check."""

    name: str
    foreground: str
    background: str
    required: bool = True


PAIRS = (
    # Required text/background combinations from the UI specification.
    Pair("TEXT_PRIMARY on BG_PRIMARY", theme.TEXT_PRIMARY, theme.BG_PRIMARY),
    Pair("TEXT_PRIMARY on BG_SECONDARY", theme.TEXT_PRIMARY, theme.BG_SECONDARY),
    Pair("TEXT_SECONDARY_AA on BG_PRIMARY", theme.TEXT_SECONDARY_AA, theme.BG_PRIMARY),
    Pair("TEXT_SECONDARY_AA on BG_SECONDARY", theme.TEXT_SECONDARY_AA, theme.BG_SECONDARY),
    Pair("TEXT_TERRA_AA on BG_PRIMARY", theme.TEXT_TERRA_AA, theme.BG_PRIMARY),
    Pair("TEXT_TERRA_AA on BG_SECONDARY", theme.TEXT_TERRA_AA, theme.BG_SECONDARY),
    Pair("#FFFFFF on BUTTON_PRIMARY", "#FFFFFF", theme.BUTTON_PRIMARY),
    Pair("#FFFFFF on HIT_FILL", "#FFFFFF", theme.HIT_FILL),
    Pair("#FFFFFF on FAULT_FILL", "#FFFFFF", theme.FAULT_FILL),
    Pair("TEXT_PRIMARY on ACCENT_GOLD", theme.TEXT_PRIMARY, theme.ACCENT_GOLD),
    Pair("TEXT_PRIMARY on BG_CODE", theme.TEXT_PRIMARY, theme.BG_CODE),
    Pair("TEXT_PRIMARY on BG_PRACTICE", theme.TEXT_PRIMARY, theme.BG_PRACTICE),
    Pair("#4A6B5C on #E8F0EB", "#4A6B5C", "#E8F0EB"),
    Pair("#8A4A4A on #F6E3E3", "#8A4A4A", "#F6E3E3"),
    # Additional colours used by buttons, disabled controls and the console.
    Pair("TEXT_PRIMARY on ACCENT_ROSE", theme.TEXT_PRIMARY, theme.ACCENT_ROSE),
    Pair("TEXT_SECONDARY_AA on BG_CODE", theme.TEXT_SECONDARY_AA, theme.BG_CODE),
    Pair("TEXT_ON_DARK on CONSOLE_BG", theme.TEXT_ON_DARK, theme.CONSOLE_BG),
    Pair("CONSOLE_TX on CONSOLE_BG", theme.CONSOLE_TX, theme.CONSOLE_BG),
    Pair("ACCENT_SAGE on CONSOLE_BG", theme.ACCENT_SAGE, theme.CONSOLE_BG),
    # The original secondary token remains a chart-caption colour.  Keep it
    # visible as an informational regression check rather than hiding it.
    Pair(
        "TEXT_SECONDARY on BG_PRIMARY (legacy chart caption)",
        theme.TEXT_SECONDARY,
        theme.BG_PRIMARY,
        required=False,
    ),
    Pair(
        "TEXT_SECONDARY on BG_SECONDARY (legacy chart caption)",
        theme.TEXT_SECONDARY,
        theme.BG_SECONDARY,
        required=False,
    ),
)


def _verdict(ratio: float, threshold: float) -> str:
    return "PASS" if ratio >= threshold else "FAIL"


def main() -> int:
    rows = []
    for pair in PAIRS:
        ratio = theme.contrast_ratio(pair.foreground, pair.background)
        rows.append(
            (
                pair,
                ratio,
                _verdict(ratio, AA_NORMAL),
                _verdict(ratio, AA_LARGE),
            )
        )

    name_width = max(len("Pair"), *(len(pair.name) for pair, *_ in rows))
    header = (
        f"{'Pair':<{name_width}}  {'FG':<9}  {'BG':<9}  {'Ratio':>9}  "
        f"{'AA-normal':<9}  {'AA-large':<8}  {'Required':<8}"
    )
    print(header)
    print("-" * len(header))
    for pair, ratio, normal, large in rows:
        print(
            f"{pair.name:<{name_width}}  {pair.foreground:<9}  {pair.background:<9}  "
            f"{ratio:>8.3f}:1  {normal:<9}  {large:<8}  "
            f"{'yes' if pair.required else 'no':<8}"
        )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, lineterminator="\n")
        writer.writerow(
            ("pair", "foreground", "background", "ratio", "aa_normal", "aa_large", "required")
        )
        for pair, ratio, normal, large in rows:
            writer.writerow(
                (
                    pair.name,
                    pair.foreground,
                    pair.background,
                    f"{ratio:.6f}",
                    normal,
                    large,
                    "yes" if pair.required else "no",
                )
            )

    normal_failures = [
        (pair, ratio) for pair, ratio, normal, _ in rows if normal == "FAIL"
    ]
    required_failures = [
        (pair, ratio)
        for pair, ratio, normal, _ in rows
        if pair.required and normal == "FAIL"
    ]

    print(f"\nSaved contrast report: {OUTPUT}")
    if normal_failures:
        print("AA-normal failures (4.5:1):")
        for pair, ratio in normal_failures:
            scope = "required" if pair.required else "optional"
            print(f"  - {pair.name}: {ratio:.3f}:1 ({scope})")
    if required_failures:
        print(
            f"FAIL: {len(required_failures)} required pair(s) miss AA normal "
            "(4.5:1)."
        )
        return 1

    required_count = sum(pair.required for pair, *_ in rows)
    print(
        f"PASS: all {required_count} required pairs meet AA normal (4.5:1)."
    )
    optional_failures = len(normal_failures) - len(required_failures)
    if optional_failures:
        print(
            f"NOTE: {optional_failures} optional pair(s) fail AA normal; "
            "they do not affect the required exit status."
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
