"""WeldOS Home screen — dark Project Hub, from Anirudh's Figma design
(file SI8eqTFZrnXSvELKkTriZd, node 2-3).

Layout:
  Left    — shared IconRail (Home / Projects / Robot Library /
            Settings, "v2.4" at the bottom)
  Centre  — date line, time-of-day greeting, search box with a
            Ctrl+K hint chip, wide New Project card, Import CAD /
            Open Project secondary cards, Recent projects table
  Right   — CELL STATUS, ACTIVITY, LEARN (~280 px)

This is a pure view: it shows whatever the main window hands it
via set_recent / set_activity / set_cell_status, and reports every
click back through the callbacks dict. It never invents projects,
activity or robot state — with no data it shows an honest empty
state, and the cell status defaults to the simulated UR12e driver
with no physical controller connected (Part 1 has none).
"""
from PySide6.QtCore import QDate, Qt, QTime, Signal
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton,
    QSizePolicy, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from ui import theme as _theme
from ui.icon_rail import IconRail
from ui.icons import BUTTON_ICON_SIZE, icon, icon_qsize, pixmap

# Dark tokens from the brief. ui/theme.py is being rewritten with
# exactly these values; getattr keeps this screen working (with the
# same literal values) until that rewrite lands.
ACCENT_BLUE = getattr(_theme, "ACCENT_BLUE", "#0E70C0")
GREEN = getattr(_theme, "GREEN", "#22C55E")
AMBER = getattr(_theme, "AMBER", "#F59E0B")
TEXT_MUTED = getattr(_theme, "TEXT_MUTED", "#9AA0A6")
SELECT_ORANGE = getattr(_theme, "SELECT_ORANGE", "#F97316")

NAV_ITEMS = ("Home", "Projects", "Robot Library", "Settings")

LEARN_TOPICS = (
    "01 Creating your first weld path — 6 min guide",
    "02 Robot cell calibration — 12 min tutorial",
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

# Status dot colour, by state text (badge is the fallback).
STATUS_COLOURS = {
    "SIMULATED": ACCENT_BLUE,
    "READY": GREEN,
    "OFFLINE": TEXT_MUTED,
    "DRAFT": AMBER,
}
BADGE_COLOURS = {
    "blue": ACCENT_BLUE,
    "green": GREEN,
    "grey": TEXT_MUTED,
    "orange": SELECT_ORANGE,
    "red": "#DC2626",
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


def _status_colour(item: dict) -> str:
    state = str(item.get("state", "")).upper()
    if state in STATUS_COLOURS:
        return STATUS_COLOURS[state]
    return BADGE_COLOURS.get(item.get("badge", "grey"), TEXT_MUTED)


class HomeScreen(QWidget):
    """The WeldOS Home / Project Hub screen.

    callbacks: dict with keys "new_project", "import_cad",
    "open_project", "open_recent" (called with the file path),
    "load_sample", "learn" (called with the topic string) and
    "nav" (called with the section name: "Projects",
    "Robot Library" or "Settings").
    """

    def __init__(self, callbacks: dict, user_name: str = "Anirudh"):
        super().__init__()
        self._callbacks = callbacks
        self._user_name = user_name
        self._recent: list = []
        self._build_ui()
        self.set_cell_status(list(DEFAULT_CELL_STATUS))
        self.set_activity([])
        self.set_recent([])

    # -- layout ---------------------------------------------------------
    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self._icon_rail = IconRail(self._callbacks, active="Home")
        self._nav_buttons = self._icon_rail.buttons
        root.addWidget(self._icon_rail, stretch=0)
        root.addWidget(self._build_main(), stretch=1)
        root.addWidget(self._build_right_sidebar(), stretch=0)

    def _build_main(self) -> QWidget:
        main = QWidget()
        main.setProperty("panel", True)
        layout = QVBoxLayout(main)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        self.date_label = QLabel(
            QDate.currentDate().toString("dddd, d MMMM").upper())
        self.date_label.setProperty("eyebrow", True)
        layout.addWidget(self.date_label)
        self.greeting_label = QLabel(self._greeting_text())
        self.greeting_label.setProperty("title1", True)
        layout.addWidget(self.greeting_label)
        sub = QLabel("Pick up where you left off, or start something new.")
        sub.setProperty("muted", True)
        layout.addWidget(sub)
        search_row = QHBoxLayout()
        self.search_box = QLineEdit()
        self.search_box.addAction(icon("search"), QLineEdit.LeadingPosition)
        self.search_box.setPlaceholderText("Search projects")
        self.search_box.textChanged.connect(self._apply_filter)
        search_row.addWidget(self.search_box, stretch=1)
        hint = QLabel("Ctrl+K")
        hint.setProperty("muted", True)
        search_row.addWidget(hint)
        layout.addLayout(search_row)
        layout.addLayout(self._build_action_cards())
        heading_row = QHBoxLayout()
        self.recent_heading = QLabel("Recent projects — 0 projects")
        self.recent_heading.setProperty("heading", True)
        heading_row.addWidget(self.recent_heading)
        heading_row.addStretch(1)
        view_all = QPushButton("View all")
        view_all.setIcon(icon("chevron-right"))
        view_all.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        view_all.setFlat(True)
        view_all.setCursor(Qt.PointingHandCursor)
        view_all.setStyleSheet(
            f"text-align: right; color: {ACCENT_BLUE}; border: none;")
        view_all.clicked.connect(
            lambda _c: self._callbacks.get("nav", lambda _n: None)("Projects"))
        heading_row.addWidget(view_all)
        layout.addLayout(heading_row)
        self.empty_label = QLabel(
            "No recent projects yet — import a CAD model to get started.")
        self.empty_label.setProperty("muted", True)
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)
        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(
            ["PROJECT", "ROBOT", "WELDS", "MODIFIED", "STATUS"])
        self._table.setShowGrid(False)
        self._table.setEditTriggers(QTableWidget.NoEditTriggers)
        self._table.setSelectionBehavior(QTableWidget.SelectRows)
        self._table.verticalHeader().setVisible(False)
        header = self._table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        for col in range(1, 5):
            header.setSectionResizeMode(col, QHeaderView.ResizeToContents)
        self._table.cellClicked.connect(self._on_row_clicked)
        layout.addWidget(self._table, stretch=1)
        # Stretch factor 1: a plain addStretch() (factor 0) did not
        # absorb the extra space in this Qt build.
        layout.addStretch(1)
        return main

    def _build_action_cards(self) -> QVBoxLayout:
        """Wide New Project card, then Import CAD / Open Project."""
        column = QVBoxLayout()
        column.setSpacing(12)
        self._action_cards = {}
        new_card = _ClickableFrame()
        new_card.setProperty("actionCard", True)
        new_card.setCursor(Qt.PointingHandCursor)
        new_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        new_card.setFixedHeight(96)
        card_layout = QHBoxLayout(new_card)
        card_layout.setContentsMargins(16, 12, 16, 12)
        card_layout.setSpacing(12)
        plus = QLabel()
        plus.setAlignment(Qt.AlignCenter)
        # 48 px tile for the 40 px plus pixmap (was 40 px tile / 24 px
        # pixmap): a 40 px pixmap in a 40 px tile would sit edge to
        # edge, so the tile grows to keep a 4 px margin.
        plus.setFixedSize(48, 48)
        plus.setPixmap(pixmap("plus", 40, color="#FFFFFF"))
        plus.setStyleSheet(
            f"background: {ACCENT_BLUE}; border-radius: 6px;")
        card_layout.addWidget(plus)
        text_col = QVBoxLayout()
        text_col.setSpacing(2)
        title = QLabel("New Project")
        title.setStyleSheet("font-weight: bold; font-size: 13px;")
        text_col.addWidget(title)
        desc = QLabel("Set up a robot cell and create a weld path")
        desc.setProperty("muted", True)
        desc.setWordWrap(True)
        text_col.addWidget(desc)
        card_layout.addLayout(text_col, stretch=1)
        chevron = QLabel()
        chevron.setPixmap(pixmap("chevron-right", 28))
        card_layout.addWidget(chevron)
        new_card.clicked.connect(
            self._callbacks.get("new_project", lambda: None))
        self._action_cards["new_project"] = new_card
        column.addWidget(new_card)
        row = QHBoxLayout()
        row.setSpacing(12)
        for title_text, shortcut, desc_text, key in (
            ("Import CAD", "Ctrl I",
             "STEP, IGES, SolidWorks, Parasolid, STL up to 500 MB.",
             "import_cad"),
            ("Open Project", "Ctrl O",
             "Browse local disk, network share or WeldOS Cloud.",
             "open_project"),
        ):
            card = _ClickableFrame()
            card.setProperty("actionCard", True)
            card.setCursor(Qt.PointingHandCursor)
            card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            card.setFixedHeight(96)
            card_layout = QVBoxLayout(card)
            card_layout.setContentsMargins(12, 10, 12, 10)
            title_row = QHBoxLayout()
            title_icon = QLabel()
            # Small decorative title icon, raised 18 -> 32 px; the
            # 96 px card row has room for it without a height change.
            title_icon.setPixmap(pixmap(
                "folder-open" if key == "import_cad" else "folder", 32))
            title_row.addWidget(title_icon)
            title_label = QLabel(title_text)
            title_label.setStyleSheet("font-weight: bold; font-size: 13px;")
            title_row.addWidget(title_label)
            title_row.addStretch(1)
            shortcut_label = QLabel(shortcut)
            shortcut_label.setProperty("muted", True)
            title_row.addWidget(shortcut_label)
            card_layout.addLayout(title_row)
            desc_label = QLabel(desc_text)
            desc_label.setWordWrap(True)
            desc_label.setProperty("muted", True)
            card_layout.addWidget(desc_label)
            card_layout.addStretch(1)
            card.clicked.connect(self._callbacks.get(key, lambda: None))
            self._action_cards[key] = card
            row.addWidget(card)
        column.addLayout(row)
        return column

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
            # Two lines: the full "01 … — 6 min guide" string is too
            # wide for the 280 px sidebar on one line and would clip.
            link = QPushButton(topic.replace(" — ", "\n"))
            link.setIcon(icon("book-open"))
            link.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
            link.setFlat(True)
            link.setCursor(Qt.PointingHandCursor)
            link.setStyleSheet(
                f"text-align: left; color: {ACCENT_BLUE}; padding: 2px 0; "
                "border: none;")
            link.clicked.connect(
                lambda _c, t=topic: self._callbacks.get(
                    "learn", lambda _t: None)(t))
            layout.addWidget(link)
        layout.addStretch(1)
        return sidebar

    # -- data -----------------------------------------------------------
    def _greeting_text(self) -> str:
        return f"{_greeting_for_hour(QTime.currentTime().hour())}, {self._user_name}"

    def focus_search(self):
        """Focus the search box (Ctrl+K from the main window)."""
        self.search_box.setFocus()
        self.search_box.selectAll()

    def set_recent(self, recent: list):
        """Replace the recent-projects table.

        Each item: path, name, format, size_mb, edges, robot, state,
        badge ("blue"/"green"/"grey"/"orange"), modified_label.
        """
        self._recent = list(recent)
        self._rebuild_table()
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
            top.addStretch(1)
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

    # -- recent table -----------------------------------------------------
    def _rebuild_table(self):
        self._table.setRowCount(0)
        for item in self._recent:
            row = self._table.rowCount()
            self._table.insertRow(row)
            self._table.setItem(row, 0, QTableWidgetItem(str(item["name"])))
            self._table.setItem(row, 1,
                                QTableWidgetItem(str(item.get("robot", "UR12e"))))
            self._table.setItem(row, 2,
                                QTableWidgetItem(str(item.get("edges", 0))))
            self._table.setItem(row, 3, QTableWidgetItem(
                str(item.get("modified_label", ""))))
            self._table.setCellWidget(row, 4, self._status_cell(item))
        self._rebuild_sample_card()

    def _status_cell(self, item: dict) -> QWidget:
        """Coloured dot + state text, e.g. blue dot + SIMULATED."""
        cell = QWidget()
        layout = QHBoxLayout(cell)
        layout.setContentsMargins(4, 0, 4, 0)
        layout.setSpacing(6)
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {_status_colour(item)};")
        layout.addWidget(dot)
        text = QLabel(str(item.get("state", "")))
        layout.addWidget(text)
        layout.addStretch(1)
        return cell

    def _rebuild_sample_card(self):
        """Load Sample card exists only while the recent list is empty."""
        if self._recent:
            if hasattr(self, "load_sample_card"):
                self.load_sample_card.hide()
                self.load_sample_card.deleteLater()
                del self.load_sample_card
            return
        if hasattr(self, "load_sample_card"):
            return
        sample = _ClickableFrame()
        sample.setProperty("actionCard", True)
        sample.setCursor(Qt.PointingHandCursor)
        sample.setFixedHeight(96)
        sample_layout = QVBoxLayout(sample)
        sample_layout.setContentsMargins(12, 10, 12, 10)
        sample_title_row = QHBoxLayout()
        sample_icon = QLabel()
        sample_icon.setPixmap(pixmap("puzzle", 28))
        sample_title_row.addWidget(sample_icon)
        title = QLabel("Load Sample")
        title.setStyleSheet("font-weight: bold; font-size: 13px;")
        sample_title_row.addWidget(title)
        sample_title_row.addStretch(1)
        sample_layout.addLayout(sample_title_row)
        desc = QLabel("Two plates, 200 mm joint — 16 edges to try "
                      "selection and export on.")
        desc.setWordWrap(True)
        desc.setProperty("muted", True)
        sample_layout.addWidget(desc)
        sample.clicked.connect(
            self._callbacks.get("load_sample", lambda: None))
        self.load_sample_card = sample
        # Place it under the table: the main layout's table is followed
        # by the stretch, so insert the card just before that stretch.
        main_layout = self._table.parentWidget().layout()
        main_layout.insertWidget(main_layout.count() - 1, sample)

    def _on_row_clicked(self, row: int, _column: int):
        if 0 <= row < len(self._recent):
            path = self._recent[row]["path"]
            self._callbacks.get("open_recent", lambda _p: None)(path)

    def _apply_filter(self):
        """Live-filter the recent table by name / path / robot / format."""
        query = self.search_box.text().strip().lower()
        visible = 0
        for row, item in enumerate(self._recent):
            haystack = " ".join([
                str(item.get("name", "")),
                str(item.get("path", "")),
                str(item.get("robot", "")),
                str(item.get("format", "")),
            ]).lower()
            show = query in haystack if query else True
            self._table.setRowHidden(row, not show)
            if show:
                visible += 1
        noun = "project" if visible == 1 else "projects"
        self.recent_heading.setText(f"Recent projects — {visible} {noun}")
        self.empty_label.setVisible(not self._recent)
