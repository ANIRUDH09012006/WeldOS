"""WeldOS left icon-rail navigation — shared by Home, Projects,
Robot Library and Settings (dark Project Hub design).

A narrow (~96 px) dark rail: one icon+label button per section,
the active section checked, and a tiny "v2.4" label pinned to the
bottom. Clicking a button reports the section through
callbacks["nav"] — this widget never switches screens itself.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QLabel, QToolButton, QVBoxLayout, QWidget,
)

from ui.icons import RAIL_ICON_SIZE, icon_for, icon_qsize

NAV_SECTIONS = ("Home", "Projects", "Robot Library", "Settings")

# Icons come from ui/icons.py (bundled Lucide) via icon_for().
# The old text glyphs (house / grid / robot emoji / gear) are gone.

# Display label per section — "Robot Library" is too wide for the
# narrow rail on one line, so it wraps to two.
NAV_LABELS = {
    "Home": "Home",
    "Projects": "Projects",
    "Robot Library": "Robot\nLibrary",
    "Settings": "Settings",
}


class IconRail(QWidget):
    """Narrow left navigation rail.

    callbacks: dict with key "nav" (called with the section name).
    active: the section shown checked initially.
    """

    def __init__(self, callbacks: dict, active: str = "Home"):
        super().__init__()
        self._callbacks = callbacks
        self._active = active
        self.setProperty("iconRail", True)
        # 96 px wide (was 72): a 32 px icon plus the two-line
        # "Robot\nLibrary" label clipped at 72 px even before the
        # icons grew; 96 px leaves ~84 px usable after the QSS
        # padding/border, so the longest label word ("Library")
        # fits on one line per row.
        self.setFixedWidth(96)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(4)
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self.buttons = {}
        for i, name in enumerate(NAV_SECTIONS):
            # QToolButton (not QPushButton): ToolButtonTextUnderIcon
            # puts the Lucide icon above the label, as the design
            # has it — a QPushButton lays icon + text side by side,
            # which clipped "Robot Library" in the 72 px rail.
            btn = QToolButton()
            btn.setText(NAV_LABELS.get(name, name))
            btn.setIcon(icon_for(name))
            btn.setIconSize(icon_qsize(RAIL_ICON_SIZE))
            # 32 px icon + two lines of 12 px label + 10 px top/bottom
            # QSS padding: ~84 px tall minimum, or the label clips.
            btn.setMinimumHeight(84)
            btn.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            btn.setProperty("iconNav", True)
            btn.setCheckable(True)
            btn.setChecked(name == active)
            btn.setCursor(Qt.PointingHandCursor)
            self._nav_group.addButton(btn, i)
            self.buttons[name] = btn
            btn.clicked.connect(
                lambda _c, n=name: self._on_nav(n))
            layout.addWidget(btn)
        # Stretch factor 1: a plain addStretch() (factor 0) did not
        # absorb the extra space in this Qt build.
        layout.addStretch(1)
        version = QLabel("v2.4")
        version.setProperty("muted", True)
        version.setAlignment(Qt.AlignCenter)
        layout.addWidget(version)

    def _on_nav(self, section: str):
        self._active = section
        self._callbacks.get("nav", lambda _s: None)(section)

    def set_active(self, section: str):
        """Mark a section checked (e.g. after a programmatic switch)."""
        if section in self.buttons:
            self._active = section
            self.buttons[section].setChecked(True)

    @property
    def active(self) -> str:
        return self._active
