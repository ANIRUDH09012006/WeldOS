"""WeldOS left icon-rail navigation — shared by Home, Projects,
Robot Library and Settings (dark Project Hub design).

A narrow (~64 px) dark rail: one icon+label button per section,
the active section checked, and a tiny "v2.4" label pinned to the
bottom. Clicking a button reports the section through
callbacks["nav"] — this widget never switches screens itself.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup, QPushButton, QVBoxLayout, QLabel, QWidget,
)

NAV_SECTIONS = ("Home", "Projects", "Robot Library", "Settings")

# Small glyph shown above each label; kept text-only on purpose.
NAV_GLYPHS = {
    "Home": "\u2302",
    "Projects": "\u25a4",
    "Robot Library": "\U0001f916",
    "Settings": "\u2699",
}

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
        self.setFixedWidth(72)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(4)
        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        self.buttons = {}
        for i, name in enumerate(NAV_SECTIONS):
            btn = QPushButton(f"{NAV_GLYPHS.get(name, '')}\n{NAV_LABELS.get(name, name)}")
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
