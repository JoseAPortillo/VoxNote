"""QSS theming engine: dark and light palettes with a single apply helper.

No external dependencies: plain Qt Style Sheets + QPalette.
"""

from string import Template

from PySide6.QtCore import QSettings
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

# -- settings ----------------------------------------------------------------
_SETTINGS_ORG = "VoxNote"
_SETTINGS_APP = "VoxNote"
# The product was called Transcript until the rename. The Qt registry key is
# derived from these two strings, so renaming them orphans the old key: without
# this fallback the user's theme silently resets on first launch after a rename.
_LEGACY_ORG = "Transcript"
_LEGACY_APP = "Transcript"
_DARK_KEY = "ui/dark"


def load_dark_setting() -> bool:
    """Return the persisted dark-mode preference (default: dark)."""
    settings = QSettings(_SETTINGS_ORG, _SETTINGS_APP)
    if settings.contains(_DARK_KEY):
        value = settings.value(_DARK_KEY)
    else:
        legacy = QSettings(_LEGACY_ORG, _LEGACY_APP)
        if not legacy.contains(_DARK_KEY):
            return True
        value = legacy.value(_DARK_KEY)
        # Migrate forward once so the legacy key is only ever read again by a
        # build that predates the rename.
        settings.setValue(_DARK_KEY, value)
    if isinstance(value, str):
        return value.strip().lower() in ("1", "true", "yes")
    return bool(value)


def save_dark_setting(dark: bool) -> None:
    """Persist the dark-mode preference."""
    settings = QSettings(_SETTINGS_ORG, _SETTINGS_APP)
    settings.setValue(_DARK_KEY, bool(dark))


# -- palettes ----------------------------------------------------------------
DARK: dict[str, str] = {
    "bg": "#1b1d23",
    "surface": "#24262e",
    "surface_alt": "#2a2c35",
    "border": "#3a3c47",
    "border_hover": "#4e5060",
    "text": "#e8eaef",
    "text_muted": "#9b9eaa",
    "disabled": "#6c6f7b",
    "button_bg": "#33353f",
    "hover": "#3e414d",
    "pressed": "#2a2c34",
    "accent": "#4f8cff",
    "accent_hover": "#6da3ff",
    "accent_pressed": "#3b74db",
    "accent_text": "#ffffff",
    "selection": "rgba(79, 140, 255, 0.35)",
    "input_bg": "#171920",
    "scrollbar": "#4d505c",
    "scrollbar_hover": "#636675",
    "tooltip_bg": "#2e303a",
    "tooltip_text": "#e8eaef",
    # Section (group) rows in the media tree. Custom painting in
    # ``app.ui.media_list`` draws the band and the label, so the colors travel
    # as application properties like the marks below.
    "section_bg": "#d9dce3",
    "section_text": "#1e2026",
    # In/out mark shading, published to the widgets as application properties
    # because it is custom painting that QSS cannot reach (see apply_theme).
    # These two are read back through QColor, which rejects a CSS rgba() string,
    # so they are #AARRGGBB rather than the rgba() form used above.
    "mark_fill": "#47ffc46b",  # amber at 28% over the dark groove
    "mark_edge": "#ffc46b",
}

LIGHT: dict[str, str] = {
    "bg": "#f4f5f8",
    "surface": "#ffffff",
    "surface_alt": "#eceef3",
    "border": "#d6d8df",
    "border_hover": "#b6b9c4",
    "text": "#1e2026",
    "text_muted": "#5f636e",
    "disabled": "#a1a4ae",
    "button_bg": "#ffffff",
    "hover": "#f0f1f5",
    "pressed": "#e3e5eb",
    "accent": "#2f6fed",
    "accent_hover": "#4a84f5",
    "accent_pressed": "#2559c8",
    "accent_text": "#ffffff",
    "selection": "rgba(47, 111, 237, 0.22)",
    "input_bg": "#ffffff",
    "scrollbar": "#c6c9d2",
    "scrollbar_hover": "#a9acb7",
    "tooltip_bg": "#ffffff",
    "tooltip_text": "#1e2026",
    # Section bands stay a light gray a step darker than ``surface_alt`` so
    # they read as a header strip over the white list.
    "section_bg": "#e3e6ec",
    "section_text": "#1e2026",
    # Amber stays readable on the light groove. The light groove is $border
    # (#d6d8df), much lighter than the dark one, so the same 28% amber that
    # measures 1.86 against the dark groove collapses to 1.21 here -- a mark
    # you cannot see. Both values below were CHOSEN BY MEASURING RENDERED
    # PIXELS (grab the slider offscreen, read the pixels, WCAG ratio against
    # the groove pixel), not by picking a hex and hoping:
    #   mark_fill  #4dde8f18 -> 1.21  (invisible)   #b35c3700 -> 3.73
    #   mark_edge  #a86400   -> 2.48  (too weak)    #5c3700   -> 5.40
    # 70% alpha is deliberate: the band must stay translucent so the played
    # sub-page and the handle both still read through it, which is why the
    # colour is darker rather than the alpha higher.
    #
    # REVISED FOR THE SLICE, and the revision is the point of the two numbers.
    # Those 70% values were measured for a translucent MARK sitting alone on
    # the groove. The slice stacks an OPAQUE handle bar in mark_edge directly on
    # top of that same translucent band, and mark_edge was the SAME hue as
    # mark_fill's -- separated only by alpha. Composited, the band landed at
    # #806742 and the bar at #5c3700: measured 1.97:1, i.e. the grip vanished
    # into the range it is supposed to be the edge of. A handle you cannot pick
    # out of its own band is not a handle.
    #
    # So the handle is now its own, much darker amber and the band alpha came
    # down just enough to separate them. All THREE ratios have to hold at once,
    # because the END handle overhangs the band's right edge and part of it sits
    # on the bare groove -- handle vs groove cannot be traded for handle vs band:
    #   band   vs groove  #a65c3700 -> #876f4e ->  3.34:1
    #   handle vs groove  #2e1b00              -> 11.59:1
    #   handle vs band                        ->  3.47:1
    # 65% alpha is still deliberately translucent: the played sub-page has to
    # read through the band, which is why the hue stays dark instead of the alpha
    # going to 100%.
    "mark_fill": "#a65c3700",  # rendered 3.34:1 against the light groove
    "mark_edge": "#2e1b00",  # rendered 3.47:1 against that band, 11.59:1 vs groove
}

# -- seek slider geometry ----------------------------------------------------
# Single source of truth for the painted seek slider, shared by the stylesheet
# below (which is generated from these numbers) and by
# ``SeekSlider.groove_rect()``. Keeping one definition is what stops the groove
# the style paints and the groove the widget assumes from drifting apart.
#
# MEASURED, not guessed: PySide6 6.11.2, Fusion, this stylesheet applied, a
# 678x15 SeekSlider with range 0..1000 and the value at max. The groove paints
# on rows 5..9 -- SEEK_GROOVE_HEIGHT_PX tall, vertically centred in 15 px --
# and spans the full widget width with no horizontal inset for the handle.
# The handle is SEEK_HANDLE_SIZE_PX square and overhangs the groove vertically
# by SEEK_HANDLE_MARGIN_Y_PX, which is why it is never clipped away by it.
SEEK_GROOVE_HEIGHT_PX = 5
SEEK_HANDLE_SIZE_PX = 14
SEEK_HANDLE_MARGIN_Y_PX = 5

_SEEK_GEOMETRY_QSS: dict[str, str] = {
    "seek_groove_height": str(SEEK_GROOVE_HEIGHT_PX),
    "seek_handle_size": str(SEEK_HANDLE_SIZE_PX),
    "seek_handle_margin_y": str(SEEK_HANDLE_MARGIN_Y_PX),
}

# -- stylesheet ---------------------------------------------------------------
_QSS = Template(
    """
/* ===== Global ===== */
QMainWindow { background-color: $bg; }
QWidget#central { background-color: $bg; }
QWidget { color: $text; }
QLabel { background: transparent; }
QDialog, QMessageBox { background-color: $bg; }

/* ===== Labels ===== */
QLabel#hintLabel {
    color: $text_muted;
    font-size: 12px;
    padding: 2px;
}
QLabel#paneLabel {
    color: $text_muted;
    font-size: 12px;
    font-weight: 600;
    padding: 2px;
}

/* ===== Buttons ===== */
QPushButton {
    background-color: $button_bg;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 6px 16px;
    min-height: 20px;
}
QPushButton:hover { background-color: $hover; border-color: $border_hover; }
QPushButton:pressed { background-color: $pressed; }
QPushButton:disabled {
    background-color: $surface_alt;
    color: $disabled;
    border-color: $surface_alt;
}
QPushButton#primaryButton {
    background-color: $accent;
    border-color: $accent;
    color: $accent_text;
    font-weight: 600;
}
QPushButton#primaryButton:hover {
    background-color: $accent_hover;
    border-color: $accent_hover;
}
QPushButton#primaryButton:pressed {
    background-color: $accent_pressed;
    border-color: $accent_pressed;
}
QPushButton#primaryButton:disabled {
    background-color: $surface_alt;
    border-color: $surface_alt;
    color: $disabled;
    font-weight: 400;
}
QPushButton#themeButton {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 4px 10px;
    font-size: 15px;
}
QPushButton#themeButton:hover { background: $hover; border-color: $border; }
QPushButton#themeButton:pressed { background: $pressed; }

/* ===== Checkbox ===== */
QCheckBox { spacing: 8px; }
QCheckBox:disabled { color: $disabled; }
QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border: 1px solid $border;
    border-radius: 4px;
    background: $input_bg;
}
QCheckBox::indicator:hover { border-color: $accent; }
QCheckBox::indicator:checked { background: $accent; border-color: $accent; }
QCheckBox::indicator:checked:hover {
    background: $accent_hover;
    border-color: $accent_hover;
}
QCheckBox::indicator:disabled {
    background: $surface_alt;
    border-color: $border;
}

/* ===== List ===== */
QListWidget {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 4px;
    outline: none;
}
QListWidget::item {
    padding: 7px 10px;
    border-radius: 6px;
}
QListWidget::item:hover { background-color: $hover; }
QListWidget::item:selected { background-color: $selection; color: $text; }
QListWidget::item:selected:!active {
    background-color: $selection;
    color: $text;
}
QListWidget::item:disabled { color: $disabled; }

/* ===== Tree (media list) ===== */
QTreeWidget {
    background-color: $surface;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 4px;
    outline: none;
}
QTreeWidget::item {
    padding: 7px 10px;
    border-radius: 6px;
}
QTreeWidget::item:hover { background-color: $hover; }
QTreeWidget::item:selected { background-color: $selection; color: $text; }
QTreeWidget::item:selected:!active {
    background-color: $selection;
    color: $text;
}
QTreeWidget::item:disabled { color: $disabled; }

/* ===== Header (tree columns) ===== */
QHeaderView::section {
    background-color: $surface_alt;
    border: 1px solid $border;
    color: $text_muted;
    padding: 6px 8px;
    font-weight: 600;
}

/* ===== Progress bar ===== */
QProgressBar {
    background-color: $surface_alt;
    border: 1px solid $border;
    border-radius: 6px;
    text-align: center;
    color: $text;
    height: 20px;
    font-size: 12px;
}
QProgressBar::chunk {
    background-color: $accent;
    border-radius: 5px;
}

/* ===== Seek slider ===== */
/* The groove/handle metrics come from SEEK_GROOVE_HEIGHT_PX and friends, which
   SeekSlider.groove_rect() also reads, so the painting and the mark bands
   cannot disagree about where the groove is. */
QSlider::groove:horizontal {
    height: ${seek_groove_height}px;
    background: $surface_alt;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: $accent;
    border-radius: 2px;
}
QSlider::add-page:horizontal {
    background: $border;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: $accent;
    width: ${seek_handle_size}px;
    height: ${seek_handle_size}px;
    margin: -${seek_handle_margin_y}px 0;
    border-radius: 7px;
}
QSlider::handle:horizontal:hover { background: $accent_hover; }
QSlider:disabled::handle:horizontal { background: $disabled; }

/* ===== Video player window ===== */
QWidget#videoPlayerWindow { background-color: $bg; }
QWidget#videoControls { background-color: $surface; }
QVideoWidget { background-color: #000000; }

QPushButton#playButton {
    background-color: $button_bg;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 4px 8px;
    min-width: 28px;
    min-height: 20px;
}
QPushButton#playButton:hover { background-color: $hover; border-color: $border_hover; }
QPushButton#playButton:pressed { background-color: $pressed; }
/* Active (playing): accent surface; the icon is recolored white by the
   window itself so it reads on the accent background. */
QPushButton#playButton:checked {
    background-color: $accent;
    border-color: $accent;
}
QPushButton#playButton:checked:hover {
    background-color: $accent_hover;
    border-color: $accent_hover;
}
QPushButton#playButton:checked:pressed {
    background-color: $accent_pressed;
    border-color: $accent_pressed;
}

/* Slice loop. Same accent surface as the play button's "playing" state, so "on"
   reads identically in both windows. The glyph is recolored through QSS here
   instead of in code, unlike the play button's icon, which is a QIcon the window
   rebuilds. The :checked rule is not optional decoration: without it the control
   toggles with no visible change at all, and the user cannot tell whether the
   slice is looping. Disabled is declared after :checked on purpose, so a checked
   loop with no slice to loop reads as unavailable rather than active. */
QPushButton#loopButton {
    background-color: $button_bg;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 4px 8px;
    min-width: 28px;
    min-height: 20px;
}
QPushButton#loopButton:hover { background-color: $hover; border-color: $border_hover; }
QPushButton#loopButton:pressed { background-color: $pressed; }
QPushButton#loopButton:checked {
    background-color: $accent;
    border-color: $accent;
    color: $accent_text;
}
QPushButton#loopButton:checked:hover {
    background-color: $accent_hover;
    border-color: $accent_hover;
}
QPushButton#loopButton:checked:pressed {
    background-color: $accent_pressed;
    border-color: $accent_pressed;
}
QPushButton#loopButton:disabled {
    background-color: $surface_alt;
    color: $disabled;
    border-color: $surface_alt;
}

QLabel#videoTimeLabel {
    color: $text_muted;
    font-size: 12px;
    font-family: "Consolas", "Cascadia Mono", "Courier New", monospace;
    padding: 2px 4px;
}

/* ===== Output ===== */
QPlainTextEdit, QTextEdit {
    background-color: $input_bg;
    border: 1px solid $border;
    border-radius: 8px;
    padding: 8px;
    selection-background-color: $selection;
    selection-color: $text;
}
QAbstractScrollArea::corner { background: transparent; }

/* ===== Splitter (media list / notes) ===== */
QSplitter::handle {
    background-color: transparent;
}
QSplitter::handle:hover {
    background-color: $hover;
    border-radius: 4px;
}

/* ===== Line edit (dialogs) ===== */
QLineEdit {
    background: $input_bg;
    border: 1px solid $border;
    border-radius: 6px;
    padding: 6px 8px;
    selection-background-color: $selection;
    selection-color: $text;
}
QLineEdit:focus { border-color: $accent; }
QLineEdit:disabled { background: $surface_alt; color: $disabled; }

/* ===== Menus ===== */
QMenuBar {
    background-color: $surface;
    border-bottom: 1px solid $border;
    padding: 2px 6px;
}
QMenuBar::item {
    padding: 6px 10px;
    background: transparent;
    border-radius: 4px;
}
QMenuBar::item:selected { background: $hover; }
QMenuBar::item:pressed { background: $pressed; }
QMenu {
    background-color: $surface;
    border: 1px solid $border;
    padding: 4px;
}
QMenu::item {
    padding: 6px 24px 6px 20px;
    border-radius: 4px;
    margin: 1px 2px;
}
QMenu::item:selected { background-color: $accent; color: $accent_text; }
QMenu::item:disabled { color: $disabled; }
QMenu::separator {
    height: 1px;
    background: $border;
    margin: 4px 8px;
}

/* ===== Tooltips ===== */
QToolTip {
    background-color: $tooltip_bg;
    color: $tooltip_text;
    border: 1px solid $border;
    padding: 6px 8px;
    border-radius: 4px;
    font-size: 12px;
}

/* ===== Scrollbars ===== */
QScrollBar:vertical {
    background: $surface_alt;
    width: 12px;
    margin: 0;
    border-left: 1px solid $border;
}
QScrollBar::handle:vertical {
    background: $scrollbar;
    min-height: 32px;
    border-radius: 5px;
    margin: 2px;
}
QScrollBar::handle:vertical:hover { background: $scrollbar_hover; }
QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical {
    height: 0;
    width: 0;
    background: transparent;
}
QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal {
    background: $surface_alt;
    height: 12px;
    margin: 0;
    border-top: 1px solid $border;
}
QScrollBar::handle:horizontal {
    background: $scrollbar;
    min-width: 32px;
    border-radius: 5px;
    margin: 2px;
}
QScrollBar::handle:horizontal:hover { background: $scrollbar_hover; }
QScrollBar::add-line:horizontal,
QScrollBar::sub-line:horizontal {
    height: 0;
    width: 0;
    background: transparent;
}
QScrollBar::add-page:horizontal,
QScrollBar::sub-page:horizontal { background: transparent; }
QScrollBar::corner { background: transparent; }
"""
)


# -- helpers ------------------------------------------------------------------
def _build_palette(colors: dict[str, str]) -> QPalette:
    """Map a palette dict onto a QPalette for native (non-QSS) rendering."""
    pal = QPalette()
    text = QColor(colors["text"])
    disabled = QColor(colors["disabled"])
    accent = QColor(colors["accent"])

    pal.setColor(QPalette.ColorRole.Window, QColor(colors["bg"]))
    pal.setColor(QPalette.ColorRole.WindowText, text)
    pal.setColor(QPalette.ColorRole.Base, QColor(colors["surface"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(colors["surface_alt"]))
    pal.setColor(QPalette.ColorRole.Text, text)
    pal.setColor(QPalette.ColorRole.Button, QColor(colors["button_bg"]))
    pal.setColor(QPalette.ColorRole.ButtonText, text)
    pal.setColor(QPalette.ColorRole.BrightText, accent)
    pal.setColor(QPalette.ColorRole.Link, accent)
    pal.setColor(QPalette.ColorRole.LinkVisited, accent)
    pal.setColor(QPalette.ColorRole.Highlight, accent)
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(colors["accent_text"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(colors["tooltip_bg"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(colors["tooltip_text"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(colors["text_muted"]))

    for role in (
        QPalette.ColorRole.WindowText,
        QPalette.ColorRole.Text,
        QPalette.ColorRole.ButtonText,
    ):
        pal.setColor(QPalette.ColorGroup.Disabled, role, disabled)
    pal.setColor(
        QPalette.ColorGroup.Disabled,
        QPalette.ColorRole.Button,
        QColor(colors["surface_alt"]),
    )
    pal.setColor(
        QPalette.ColorGroup.Disabled,
        QPalette.ColorRole.Highlight,
        QColor(colors["surface_alt"]),
    )
    pal.setColor(QPalette.ColorGroup.Disabled, QPalette.ColorRole.HighlightedText, disabled)
    return pal


def apply_theme(app: QApplication, dark: bool = True) -> None:
    """Apply the dark or light theme (QPalette + QSS) to the whole app.

    The in/out mark shading is custom painting, which QSS cannot style, so its
    colors travel as application properties instead. They are read at paint
    time (see ``app.ui.seek_slider.theme_color``), and setting the style sheet
    repolishes every widget, so an open slider picks the new colors up on the
    next repaint without any extra wiring here.
    """
    if not app.property("_theme_fusion"):
        # Fusion renders QSS consistently across platforms/styles.
        app.setStyle("Fusion")
        app.setProperty("_theme_fusion", True)
    colors = DARK if dark else LIGHT
    app.setPalette(_build_palette(colors))
    app.setStyleSheet(_QSS.substitute({**colors, **_SEEK_GEOMETRY_QSS}))
    app.setProperty("markFillColor", colors["mark_fill"])
    app.setProperty("markEdgeColor", colors["mark_edge"])
    app.setProperty("sectionBgColor", colors["section_bg"])
    app.setProperty("sectionTextColor", colors["section_text"])
