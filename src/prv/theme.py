"""Design tokens and the Qt stylesheet.

The warm ivory / terracotta / sage identity is inherited from the four existing
HTML dashboards. Four small-text shades were darkened so WCAG AA contrast holds
at 11-18 px; the ratios are computed by :func:`contrast_ratio` and asserted in
tests/test_theme_contrast.py.

Font roles use Windows-native faces because the deck's webfonts are not
installed on the target machine: Georgia (display), Segoe UI (body), Consolas
(mono).
"""

from __future__ import annotations

from string import Template

# --- deck tokens, copied verbatim -------------------------------------------
BG_PRIMARY = "#FAF5F0"
BG_SECONDARY = "#F5EDE6"
BG_CODE = "#F0EAE2"
BG_PRACTICE = "#E8F0EB"
ACCENT_ROSE = "#C9A396"
ACCENT_SAGE = "#7D9B8A"
ACCENT_GOLD = "#D4B896"
ACCENT_TERRACOTTA = "#A67563"
TEXT_PRIMARY = "#3D3232"
TEXT_SECONDARY = "#8B7D75"
TEXT_ON_DARK = "#FAF5F0"

# --- accessibility-adjusted variants (reported, not hidden) ------------------
TEXT_SECONDARY_AA = "#6E625B"   # 5.44:1 on #FAF5F0
TEXT_TERRA_AA = "#8A5A48"       # 4.99:1 on #F5EDE6
BUTTON_PRIMARY = "#8F5F4F"      # white 5.36:1
BUTTON_PRIMARY_HOVER = "#7A4F41"
HIT_FILL = "#5F7D6C"            # white 4.53:1
FAULT_FILL = "#C23A3A"          # white 5.30:1
FAULT_CHART = "#E05252"         # chart marker only

# --- console -----------------------------------------------------------------
CONSOLE_BG = "#2D2828"
CONSOLE_TX = "#D4B896"
CONSOLE_RX = "#7D9B8A"
CONSOLE_ERR = "#E0A0A0"

# --- chart series ------------------------------------------------------------
SERIES_REQUIRED = "#A67563"
SERIES_EXTRA = "#B98A2F"
SERIES_EXTRA_2 = "#9C5B33"
CHART_GRID = "#F0EAE2"
CHART_FACE = "#FAF5F0"

# --- type --------------------------------------------------------------------
FONT_DISPLAY = "Georgia"
FONT_BODY = "Segoe UI"
FONT_MONO = "Consolas"

REQUIRED_ALGORITHMS = ("FIFO", "LRU", "Optimal")
EXTRA_ALGORITHMS = ("LFU", "MRU", "Clock")

_SERIES_COLOURS = {
    "FIFO": SERIES_REQUIRED,
    "LRU": SERIES_REQUIRED,
    "Optimal": SERIES_REQUIRED,
    "LFU": SERIES_EXTRA,
    "MRU": SERIES_EXTRA,
    "Clock": SERIES_EXTRA_2,
}

#: Line style and marker for each algorithm.  Six curves share only three
#: colours, so the dash pattern and the marker carry the identity: the
#: required trio is terracotta, the extras are gold and burnt brown.  The
#: patterns are also distinct in greyscale, which keeps the charts readable
#: when they are printed in black and white.
SERIES_STYLE = {
    "FIFO": ("-", "o"),
    "LRU": ("--", "s"),
    "Optimal": ("-.", "^"),
    "LFU": (":", "D"),
    "MRU": ((0, (5, 2)), "v"),
    "Clock": ((0, (3, 1, 1, 1, 1, 1)), "P"),
}


def series_colour(algorithm: str) -> str:
    return _SERIES_COLOURS.get(algorithm, SERIES_EXTRA)


def group_of(algorithm: str) -> str:
    return "required" if algorithm in REQUIRED_ALGORITHMS else "extra"


def _channel(value: int) -> float:
    c = value / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def relative_luminance(hex_colour: str) -> float:
    """WCAG 2.x relative luminance for a #RRGGBB colour."""

    value = hex_colour.lstrip("#")
    if len(value) != 6:
        raise ValueError(f"Expected #RRGGBB, got {hex_colour!r}")
    r, g, b = (int(value[i : i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _channel(r) + 0.7152 * _channel(g) + 0.0722 * _channel(b)


def contrast_ratio(foreground: str, background: str) -> float:
    """WCAG contrast ratio, 1.0 to 21.0."""

    a = relative_luminance(foreground)
    b = relative_luminance(background)
    lighter, darker = max(a, b), min(a, b)
    return (lighter + 0.05) / (darker + 0.05)


_QSS = Template(
    """
QMainWindow, QWidget#appRoot {
    background-color: $BG_PRIMARY;
}
QWidget {
    color: $TEXT_PRIMARY;
    font-family: "$FONT_BODY";
    font-size: 13px;
}
QWidget[page="true"] {
    background: transparent;
}
QFrame[cssClass="card"] {
    background-color: $BG_SECONDARY;
    border: 1px solid $ACCENT_ROSE;
    border-radius: 14px;
}
QLabel {
    background: transparent;
}
QLabel#titleLabel {
    font-family: "$FONT_DISPLAY";
    font-size: 26px;
    font-weight: bold;
    color: $TEXT_PRIMARY;
}
QLabel#sectionTitle {
    font-family: "$FONT_DISPLAY";
    font-size: 17px;
    font-weight: bold;
    color: $TEXT_PRIMARY;
}
QLabel#eyebrowLabel {
    font-family: "$FONT_MONO";
    font-size: 11px;
    font-weight: 600;
    color: $TEXT_TERRA_AA;
}
QLabel#noteLabel {
    font-size: 13px;
    color: $TEXT_SECONDARY_AA;
}
QFrame#noteRail {
    background: transparent;
    border-left: 3px solid $ACCENT_GOLD;
    border-top: none;
    border-right: none;
    border-bottom: none;
}
QFrame#noteRail QLabel {
    padding-left: 12px;
}
QFrame#statCell {
    background: $BG_PRIMARY;
    border: 1px solid $ACCENT_ROSE;
    border-radius: 10px;
}
QLabel#statValue {
    font-family: "$FONT_MONO";
    font-size: 18px;
    font-weight: bold;
    color: $TEXT_PRIMARY;
}
QLabel#statName {
    font-family: "$FONT_MONO";
    font-size: 10px;
    color: $TEXT_SECONDARY_AA;
}
QPushButton {
    border: 2px solid transparent;
    border-radius: 8px;
    padding: 6px 14px;
    font-family: "$FONT_BODY";
    font-size: 13px;
    font-weight: 600;
}
QPushButton[variant="primary"] {
    background-color: $BUTTON_PRIMARY;
    color: #FFFFFF;
}
QPushButton[variant="primary"]:hover {
    background-color: $BUTTON_PRIMARY_HOVER;
}
QPushButton[variant="ghost"] {
    background: transparent;
    border: 1px solid $ACCENT_ROSE;
    color: $TEXT_TERRA_AA;
    padding: 7px 15px;
}
QPushButton[variant="ghost"]:hover {
    background-color: $BG_CODE;
}
QPushButton[variant="danger"] {
    background-color: $ACCENT_ROSE;
    color: $TEXT_PRIMARY;
}
QPushButton:focus {
    border: 2px solid $TEXT_PRIMARY;
}
QPushButton:disabled {
    color: $TEXT_SECONDARY_AA;
    background-color: $BG_CODE;
    border: 2px dashed $ACCENT_ROSE;
}
QPushButton#stepChip {
    min-width: 26px;
    max-width: 26px;
    min-height: 26px;
    max-height: 26px;
    padding: 0;
    border-radius: 13px;
    border: 1px solid $ACCENT_ROSE;
    background: $BG_CODE;
    color: $TEXT_PRIMARY;
    font-family: "$FONT_MONO";
    font-size: 10px;
    font-weight: 600;
}
QPushButton#stepChip:hover {
    background: $BG_PRACTICE;
}
QPushButton#stepChip:checked {
    background: $ACCENT_GOLD;
    border: 2px solid $ACCENT_TERRACOTTA;
    color: $TEXT_PRIMARY;
}
QLabel[badge="ok"] {
    background: $BG_PRACTICE;
    border: 1px solid $ACCENT_SAGE;
    color: #4A6B5C;
    border-radius: 20px;
    padding: 2px 11px;
    font-family: "$FONT_MONO";
    font-size: 11px;
}
QLabel[badge="extra"] {
    background: $BG_PRIMARY;
    border: 1px solid $ACCENT_ROSE;
    color: $TEXT_TERRA_AA;
    border-radius: 20px;
    padding: 2px 11px;
    font-family: "$FONT_MONO";
    font-size: 11px;
}
QLabel[badge="warn"] {
    background: #F6E3E3;
    border: 1px solid #8A4A4A;
    color: #8A4A4A;
    border-radius: 20px;
    padding: 2px 11px;
    font-family: "$FONT_MONO";
    font-size: 11px;
}
QLabel[badge="hit"] {
    background: $HIT_FILL;
    border: 1px solid $HIT_FILL;
    color: #FFFFFF;
    border-radius: 20px;
    padding: 3px 12px;
    font-family: "$FONT_MONO";
    font-size: 11px;
    font-weight: 600;
}
QLabel[badge="fault"] {
    background: $FAULT_FILL;
    border: 1px solid $FAULT_FILL;
    color: #FFFFFF;
    border-radius: 20px;
    padding: 3px 12px;
    font-family: "$FONT_MONO";
    font-size: 11px;
    font-weight: 600;
}
QLineEdit, QSpinBox, QComboBox {
    background: $BG_PRIMARY;
    border: 2px solid $ACCENT_ROSE;
    border-radius: 8px;
    padding: 5px 9px;
    color: $TEXT_PRIMARY;
    font-family: "$FONT_MONO";
    font-size: 12px;
    selection-background-color: $ACCENT_GOLD;
    selection-color: $TEXT_PRIMARY;
}
QLineEdit:focus, QSpinBox:focus, QComboBox:focus {
    border: 2px solid $ACCENT_TERRACOTTA;
}
QComboBox QAbstractItemView {
    background: $BG_PRIMARY;
    color: $TEXT_PRIMARY;
    border: 1px solid $ACCENT_ROSE;
    selection-background-color: $BG_PRACTICE;
    selection-color: $TEXT_PRIMARY;
    font-family: "$FONT_MONO";
    font-size: 12px;
}
QComboBox QAbstractItemView::item {
    min-height: 26px;
}
QTabWidget::pane {
    border: 1px solid $ACCENT_ROSE;
    border-radius: 10px;
    top: -1px;
    background: $BG_SECONDARY;
}
QTabBar::tab {
    background: transparent;
    color: $TEXT_SECONDARY_AA;
    padding: 8px 16px;
    border-bottom: 3px solid transparent;
    font-size: 13px;
}
/* No font-weight here on purpose: the Qt 5 stylesheet engine sizes the tab
   from one font metric and paints the caption with another whenever a
   sub-control declares a weight, which clipped the leading glyph of the tab
   captions ("Simulation" rendered as "imulation").  The weight is applied to
   the tab bar font in code instead (see prv.ui.main_window._build_tabs). */
QTabBar::tab:selected {
    color: $TEXT_PRIMARY;
    border-bottom: 3px solid $ACCENT_GOLD;
}
QTabBar::tab:hover {
    color: $TEXT_PRIMARY;
}
QTableWidget {
    background: $BG_PRIMARY;
    gridline-color: $BG_CODE;
    color: $TEXT_PRIMARY;
    font-family: "$FONT_MONO";
    font-size: 12px;
    alternate-background-color: $BG_SECONDARY;
    selection-background-color: $ACCENT_GOLD;
    selection-color: $TEXT_PRIMARY;
    border: 1px solid $ACCENT_ROSE;
    border-radius: 8px;
}
QTableWidget::item {
    padding: 2px 6px;
}
QHeaderView::section {
    background: $BG_SECONDARY;
    color: $TEXT_TERRA_AA;
    border: none;
    border-bottom: 1px solid $ACCENT_ROSE;
    padding: 6px 8px;
    font-family: "$FONT_MONO";
    font-size: 11px;
    font-weight: 600;
}
QTableCornerButton::section {
    background: $BG_SECONDARY;
    border: none;
}
QScrollArea {
    border: none;
    background: $BG_SECONDARY;
}
QScrollArea > QWidget > QWidget {
    background: $BG_SECONDARY;
}
QScrollBar:vertical {
    background: $BG_SECONDARY;
    width: 10px;
}
QScrollBar::handle:vertical {
    background: $ACCENT_ROSE;
    border-radius: 5px;
    min-height: 24px;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: $BG_SECONDARY;
}
QScrollBar:horizontal {
    background: $BG_SECONDARY;
    height: 10px;
}
QScrollBar::handle:horizontal {
    background: $ACCENT_ROSE;
    border-radius: 5px;
    min-width: 24px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: $BG_SECONDARY;
}
QFrame#frameCell {
    background: $BG_CODE;
    border: 2px solid $ACCENT_ROSE;
    border-radius: 10px;
}
QFrame#frameCell[frameState="empty"] {
    background: $BG_PRIMARY;
    border: 1px dashed $ACCENT_ROSE;
}
QFrame#frameCell[frameState="past"] {
    background: $BG_PRACTICE;
}
QFrame#frameCell[frameState="hit"] {
    background: $HIT_FILL;
    border-color: $HIT_FILL;
}
QFrame#frameCell[frameState="fault"] {
    background: $FAULT_FILL;
    border-color: $FAULT_FILL;
}
QFrame#frameCell[selected="true"] {
    border: 2px solid $ACCENT_GOLD;
}
QFrame#frameCell QLabel {
    color: $TEXT_PRIMARY;
    background: transparent;
}
QFrame#frameCell[frameState="hit"] QLabel,
QFrame#frameCell[frameState="fault"] QLabel {
    color: #FFFFFF;
}
QFrame#frameCell QLabel#framePage {
    font-family: "$FONT_MONO";
    font-size: 18px;
    font-weight: bold;
}
QFrame#frameCell QLabel#frameState {
    font-family: "$FONT_MONO";
    font-size: 9px;
    font-weight: 600;
}
QListWidget#timelineList {
    background: transparent;
    border: none;
    font-family: "$FONT_MONO";
    font-size: 11px;
    color: $TEXT_PRIMARY;
    outline: none;
}
QListWidget#timelineList::item {
    padding: 5px 7px;
    border-bottom: 1px solid $BG_CODE;
}
QListWidget#timelineList::item:selected {
    background: $ACCENT_GOLD;
    color: $TEXT_PRIMARY;
}
QPlainTextEdit#consolePanel {
    background: $CONSOLE_BG;
    color: $TEXT_ON_DARK;
    border: none;
    border-radius: 10px;
    padding: 9px 12px;
    font-family: "$FONT_MONO";
    font-size: 12px;
    selection-background-color: #4A4343;
}
QToolTip {
    background: $BG_PRIMARY;
    color: $TEXT_PRIMARY;
    border: 1px solid $ACCENT_ROSE;
    padding: 4px 6px;
}
QMessageBox {
    background: $BG_PRIMARY;
}
"""
)


def qss() -> str:
    values = {k: v for k, v in globals().items() if k.isupper()}
    values.update(globals())
    return _QSS.substitute(values)
