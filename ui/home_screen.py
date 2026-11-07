"""WeldOS Home screen — from Anirudh's Figma Make design.

Layout, like the design ("WeldOS CAD Welding Workspace"):
  Left    — sidebar (~200 px): Home / Projects / Robot Library /
            CAD Library / Settings, with the user card at the bottom
  Centre  — WORKSPACE eyebrow, time-of-day greeting, search box,
            three action cards (New Project / Import CAD / Open
            Project), RECENT PROJECTS grid (3 columns)
  Right   — CELL STATUS, ACTIVITY, LEARN (~280 px)

This is a pure view: it shows whatever the main window hands it
via set_recent / set_activity / set_cell_status, and reports every
click back through the callbacks dict. It never invents projects,
activity or robot state — with no data it shows an honest empty
state, and the cell status defaults to the simulated UR12e driver
with no physical controller connected (Part 1 has none).
"""
from PySide6.QtCore import Qt, QTime, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from ui.theme import ACCENT_BLUE

NAV_ITEMS = ("Home", "Projects", "Robot Library", "CAD Library", "Settings")

LEARN_TOPICS = (
    "Weld seam detection basics",
    "Collision-free path planning",
    "Deploying to UR controllers",
)

DEFAULT_CELL_STATUS = (
    {"name": "UR12e, Cell 02", "detail": "Simulated driver",
     "state": "SIMULATED", "badge": "blue"},
    {"name": "Controller", "detail": "No controller connected — Part 2",
     "state": "OFFLINE", "badge": "grey"},
)

BADGE_PROPS = {
    "blue": "badgeBlue",
    "green": "badgeGreen",
    "grey": "badgeGrey",
    "orange": "badgeOrange",
    "red": "badgeRed",
}


class _ClickableFrame(QFrame):
    """A QFrame that acts like a button — emits clicked on press."""

    clicked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


def _greeting_for_hour(hour: int) -> str:
    if hour < 12:
        return "Good morning"
    if hour < 17:
        return "Good afternoon"
    return "Good evening"


class HomeScreen(QWidget):
    """The WeldOS Home screen.

    callbacks: dict with keys "new_project", "import_cad",
    "open_project", "open_recent" (called with the file path),
    "load_sample", "learn" (called with the topic string) and
    "nav" (called with the section name: "Projects",
    "Robot Library", "CAD Library" or "Settings").
    """

    def __init__(self, callbacks: dict, user_name: str = "Anirudh"):
        super().__init__()
        self._callbacks = callbacks
        self._user_name = user_name
        self._recent: list = []
        self._project_cards: list = []  # (frame, item dict)
        self._build_ui()
        self.set_cell_status(list(DEFAULT_CELL_STATUS))
        self.set_activity([])
        self.set_recent([])

    # -- layout ---------------------------------------------------------
    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(self._build_sidebar(), stretch=0)
        root.addWidget(self._build_main(), stretch=1)
        root.addWidget(self._build_right_sidebar(), stretch=0)

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setProperty("homeSidebar", True)
        sidebar.setFixedWidth(200)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(0, 8, 0, 8)
        layout.setSpacing(2)
        self._nav_group = QButtonGroup(self)
        self._nav_buttons = {}
        for i, name in enumerate(NAV_ITEMS):
            btn = QPushButton(name)
            btn.setProperty("homeNav", True)
            btn.setCheckable(True)
            btn.setChecked(name == "Home")
            self._nav_group.addButton(btn, i)
            self._nav_buttons[name] = btn
            if name == "Home":
                btn.clicked.connect(lambda _c: None)
            else:
                btn.clicked.connect(
                    lambda _c, n=name: self._callbacks.get("nav", lambda _n: None)(n))
            layout.addWidget(btn)
        layout.addStretch()
        user_card = QFrame()
        user_card.setProperty("panel", True)
        card_layout = QVBoxLayout(user_card)
        card_layout.setContentsMargins(12, 8, 12, 8)
        name_label = QLabel(self._user_name)
        name_label.setStyleSheet("font-weight: bold;")
        card_layout.addWidget(name_label)
        sub = QLabel("WeldOS Part 1")
        sub.setProperty("muted", True)
        card_layout.addWidget(sub)
        layout.addWidget(user_card)
        return sidebar

    def _build_main(self) -> QWidget:
        main = QWidget()
        main.setProperty("panel", True)
        layout = QVBoxLayout(main)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        eyebrow = QLabel("WORKSPACE")
        eyebrow.setProperty("eyebrow", True)
        layout.addWidget(eyebrow)
        self.greeting_label = QLabel(self._greeting_text())
        self.greeting_label.setProperty("title1", True)
        layout.addWidget(self.greeting_label)
        search_row = QHBoxLayout()
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("Search projects and CAD files")
        self.search_box.textChanged.connect(self._apply_filter)
        search_row.addWidget(self.search_box, stretch=1)
        hint = QLabel("Ctrl K")
        hint.setProperty("muted", True)
        search_row.addWidget(hint)
        layout.addLayout(search_row)
        layout.addLayout(self._build_action_cards())
        self.recent_heading = QLabel("RECENT PROJECTS 0")
        self.recent_heading.setProperty("heading", True)
        layout.addWidget(self.recent_heading)
        self.empty_label = QLabel(
            "No recent projects yet — import a CAD model to get started.")
        self.empty_label.setProperty("muted", True)
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)
        # The recent list is at most 6 items (2 rows), so it needs no
        # scroll area — and a scroll area stretched the single row to
        # fill the window, leaving a tall empty card.
        grid_widget = QWidget()
        self._grid = QGridLayout(grid_widget)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(12)
        layout.addWidget(grid_widget)
        # Stretch factor 1: a plain addStretch() (factor 0) did not
        # absorb the extra space in this Qt build — the cards above
        # were stretched instead.
        layout.addStretch(1)
        return main

    def _build_action_cards(self) -> QHBoxLayout:
        row = QHBoxLayout()
        row.setSpacing(12)
        cards = (
            ("New Project", "Ctrl N",
             "Start from a CAD model, pick a cobot and fixture layout.",
             "new_project"),
            ("Import CAD", "Ctrl I",
             "STEP, IGES, SolidWorks, Parasolid, STL up to 500 MB.",
             "import_cad"),
            ("Open Project", "Ctrl O",
             "Browse local disk, network share or WeldOS Cloud.",
             "open_project"),
        )
        self._action_cards = {}
        for title, shortcut, desc, key in cards:
            card = _ClickableFrame()
            card.setProperty("actionCard", True)
            card.setCursor(Qt.PointingHandCursor)
            card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            card.setFixedHeight(96)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 10, 12, 10)
            title_row = QHBoxLayout()
            title_label = QLabel(title)
            title_label.setStyleSheet("font-weight: bold; font-size: 13px;")
            title_row.addWidget(title_label)
            title_row.addStretch()
            shortcut_label = QLabel(shortcut)
            shortcut_label.setProperty("muted", True)
            title_row.addWidget(shortcut_label)
            card_layout.addLayout(title_row)
            desc_label = QLabel(desc)
            desc_label.setWordWrap(True)
            desc_label.setProperty("muted", True)
            card_layout.addWidget(desc_label)
            card_layout.addStretch()
            callback = self._callbacks.get(key, lambda: None)
            card.clicked.connect(callback)
            self._action_cards[key] = card
            row.addWidget(card)
        return row

    def _build_right_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setProperty("homeSidebar", True)
        sidebar.setFixedWidth(280)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(8)
        head = QLabel("CELL STATUS")
        head.setProperty("heading", True)
        layout.addWidget(head)
        self._cell_layout = QVBoxLayout()
        self._cell_layout.setSpacing(8)
        layout.addLayout(self._cell_layout)
        layout.addSpacing(8)
        head = QLabel("ACTIVITY")
        head.setProperty("heading", True)
        layout.addWidget(head)
        self._activity_layout = QVBoxLayout()
        self._activity_layout.setSpacing(6)
        layout.addLayout(self._activity_layout)
        layout.addSpacing(8)
        head = QLabel("LEARN")
        head.setProperty("heading", True)
        layout.addWidget(head)
        for topic in LEARN_TOPICS:
            link = QPushButton(topic)
            link.setFlat(True)
            link.setCursor(Qt.PointingHandCursor)
            link.setStyleSheet(
                f"text-align: left; color: {ACCENT_BLUE}; padding: 2px 0; "
                "border: none;")
            link.clicked.connect(
                lambda _c, t=topic: self._callbacks.get(
                    "learn", lambda _t: None)(t))
            layout.addWidget(link)
        layout.addStretch()
        return sidebar

    # -- data -----------------------------------------------------------
    def _greeting_text(self) -> str:
        return f"{_greeting_for_hour(QTime.currentTime().hour())}, {self._user_name}"

    def focus_search(self):
        """Focus the search box (Ctrl+K from the main window)."""
        self.search_box.setFocus()
        self.search_box.selectAll()

    def set_recent(self, recent: list):
        """Replace the recent-projects grid.

        Each item: path, name, format, size_mb, edges, robot, state,
        badge ("blue"/"green"/"grey"/"orange"), modified_label.
        """
        self._recent = list(recent)
        self._rebuild_grid()
        self._apply_filter()

    def set_activity(self, items: list):
        """Show activity items, newest first, at most 6."""
        while self._activity_layout.count():
            child = self._activity_layout.takeAt(0)
            if child.widget() is not None:
                child.widget().hide()
                child.widget().deleteLater()
        shown = list(items)[:6]
        if not shown:
            label = QLabel("No activity yet.")
            label.setProperty("muted", True)
            self._activity_layout.addWidget(label)
            return
        for text in shown:
            label = QLabel(text)
            label.setWordWrap(True)
            self._activity_layout.addWidget(label)

    def set_cell_status(self, rows: list):
        """Replace the CELL STATUS rows.

        Each row: name, detail, state, badge ("blue"/"green"/"grey"/
        "orange"). Never claim a real controller is connected — the
        default rows say SIMULATED / OFFLINE.
        """
        while self._cell_layout.count():
            child = self._cell_layout.takeAt(0)
            if child.widget() is not None:
                child.widget().hide()
                child.widget().deleteLater()
        for row in rows:
            card = QFrame()
            card.setProperty("panel", True)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(10, 8, 10, 8)
            card_layout.setSpacing(2)
            top = QHBoxLayout()
            name_label = QLabel(row["name"])
            name_label.setStyleSheet("font-weight: bold;")
            top.addWidget(name_label)
            top.addStretch()
            badge = QLabel(row["state"])
            badge.setProperty(BADGE_PROPS.get(row.get("badge", "grey"),
                                              "badgeGrey"), True)
            top.addWidget(badge)
            card_layout.addLayout(top)
            detail = QLabel(row["detail"])
            detail.setProperty("muted", True)
            detail.setWordWrap(True)
            card_layout.addWidget(detail)
            self._cell_layout.addWidget(card)

    # -- recent grid ------------------------------------------------------
    def _rebuild_grid(self):
        while self._grid.count():
            child = self._grid.takeAt(0)
            if child.widget() is not None:
                child.widget().hide()
                child.widget().deleteLater()
        self._project_cards = []
        for i, item in enumerate(self._recent):
            card = self._build_project_card(item)
            self._project_cards.append((card, item))
            self._grid.addWidget(card, i // 3, i % 3)
        if not self._recent:
            sample = _ClickableFrame()
            sample.setProperty("actionCard", True)
            sample.setCursor(Qt.PointingHandCursor)
            sample.setFixedHeight(96)
            sample_layout = QVBoxLayout(sample)
            sample_layout.setContentsMargins(12, 10, 12, 10)
            title = QLabel("Load Sample")
            title.setStyleSheet("font-weight: bold; font-size: 13px;")
            sample_layout.addWidget(title)
            desc = QLabel("Two plates, 200 mm joint — 16 edges to try "
                          "selection and export on.")
            desc.setWordWrap(True)
            desc.setProperty("muted", True)
            sample_layout.addWidget(desc)
            sample.clicked.connect(
                self._callbacks.get("load_sample", lambda: None))
            self.load_sample_card = sample
            self._grid.addWidget(sample, 0, 0)

    def _build_project_card(self, item: dict) -> QFrame:
        card = _ClickableFrame()
        card.setProperty("projectCard", True)
        card.setCursor(Qt.PointingHandCursor)
        card.setMinimumWidth(220)
        # Fixed height: the grid row would otherwise stretch the card
        # to fill the scroll area, leaving a tall empty card.
        card.setFixedHeight(128)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)
        top = QHBoxLayout()
        name_label = QLabel(item["name"])
        name_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        top.addWidget(name_label)
        top.addStretch()
        badge = QLabel(item["state"])
        badge.setProperty(BADGE_PROPS.get(item.get("badge", "grey"),
                                          "badgeGrey"), True)
        top.addWidget(badge)
        layout.addLayout(top)
        file_label = QLabel(_file_line(item))
        file_label.setProperty("muted", True)
        layout.addWidget(file_label)
        meta = QLabel(
            f"{item.get('robot', 'UR12e')} · {item.get('edges', 0)} welds · "
            f"{item.get('size_mb', 0):.1f} MB")
        meta.setProperty("muted", True)
        layout.addWidget(meta)
        time_label = QLabel(item.get("modified_label", ""))
        time_label.setProperty("muted", True)
        layout.addWidget(time_label)
        layout.addStretch()
        path = item["path"]
        card.clicked.connect(
            lambda: self._callbacks.get("open_recent",
                                        lambda _p: None)(path))
        return card

    def _apply_filter(self):
        """Live-filter the recent cards by name / file / robot."""
        query = self.search_box.text().strip().lower()
        visible = 0
        for card, item in self._project_cards:
            haystack = " ".join([
                str(item.get("name", "")),
                str(item.get("path", "")),
                str(item.get("robot", "")),
                str(item.get("format", "")),
            ]).lower()
            show = query in haystack if query else True
            card.setVisible(show)
            if show:
                visible += 1
        self.recent_heading.setText(f"RECENT PROJECTS {visible}")
        self.empty_label.setVisible(not self._recent)


def _file_line(item: dict) -> str:
    """One-line file description for a project card."""
    import os
    name = os.path.basename(str(item.get("path", ""))) or item.get("name", "")
    fmt = item.get("format", "")
    return f"{name} · {fmt}" if fmt else name
