"""WeldOS Settings screen — placeholder, dark design, brief section 4.

Left IconRail (active "Settings"), centre with the heading and a
"Return home" button. Settings themselves are not part of Part 1.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)

from ui.icon_rail import IconRail
from ui.icons import BUTTON_ICON_SIZE, ICON_ON_PRIMARY, icon, icon_qsize


class SettingsScreen(QWidget):
    """The WeldOS Settings placeholder screen.

    callbacks: dict with key "nav" (called with the section name).
    """

    def __init__(self, callbacks: dict):
        super().__init__()
        self._callbacks = callbacks
        self._build_ui()

    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self._icon_rail = IconRail(self._callbacks, active="Settings")
        self._nav_buttons = self._icon_rail.buttons
        root.addWidget(self._icon_rail, stretch=0)
        main = QWidget()
        main.setProperty("panel", True)
        layout = QVBoxLayout(main)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        heading = QLabel("Settings")
        heading.setProperty("title1", True)
        layout.addWidget(heading)
        sub = QLabel("Application, robot connection and workspace preferences.")
        sub.setProperty("muted", True)
        sub.setWordWrap(True)
        layout.addWidget(sub)
        self.home_button = QPushButton("Return home")
        self.home_button.setIcon(icon("arrow-left", color=ICON_ON_PRIMARY))
        self.home_button.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        self.home_button.setProperty("primary", True)
        self.home_button.setCursor(Qt.PointingHandCursor)
        self.home_button.clicked.connect(
            lambda _c: self._callbacks.get("nav", lambda _n: None)("Home"))
        layout.addWidget(self.home_button, alignment=Qt.AlignLeft)
        # Stretch factor 1: a plain addStretch() (factor 0) did not
        # absorb the extra space in this Qt build.
        layout.addStretch(1)
        root.addWidget(main, stretch=1)
