"""WeldOS Projects screen — dark design, brief section 2.

Left IconRail (active "Projects"), centre with a heading, a
Grid/List toggle, a "New project" button and the user's real
recent projects — as cards in grid view or as the same table
Home uses in list view. Shows ONLY real projects handed in via
set_projects(); with none it shows an honest empty state.
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QHeaderView, QLabel,
    QLineEdit, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout,
    QWidget,
)

from ui.home_screen import BADGE_PROPS
from ui.icon_rail import IconRail
from ui.icons import BUTTON_ICON_SIZE, ICON_ON_PRIMARY, icon, icon_qsize


class _ClickableFrame(QFrame):
    """A QFrame that acts like a button — emits clicked on press."""

    clicked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class ProjectsScreen(QWidget):
    """The WeldOS Projects screen.

    callbacks: dict with keys "new_project", "open_recent"
    (called with the file path) and "nav" (called with the
    section name).
    """

    def __init__(self, callbacks: dict):
        super().__init__()
        self._callbacks = callbacks
        self._projects: list = []
        self._project_cards: list = []  # (frame, item dict)
        self._build_ui()
        self.set_projects([])

    # -- layout ---------------------------------------------------------
    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self._icon_rail = IconRail(self._callbacks, active="Projects")
        self._nav_buttons = self._icon_rail.buttons
        root.addWidget(self._icon_rail, stretch=0)
        root.addWidget(self._build_main(), stretch=1)

    def _build_main(self) -> QWidget:
        main = QWidget()
        main.setProperty("panel", True)
        layout = QVBoxLayout(main)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        heading = QLabel("Projects")
        heading.setProperty("title1", True)
        layout.addWidget(heading)
        sub = QLabel("Manage robot cells, CAD assemblies and weld programs")
        sub.setProperty("muted", True)
        layout.addWidget(sub)
        toolbar = QHBoxLayout()
        self.search_box = QLineEdit()
        self.search_box.addAction(icon("search"), QLineEdit.LeadingPosition)
        self.search_box.setPlaceholderText("Search projects")
        self.search_box.textChanged.connect(self._apply_filter)
        toolbar.addWidget(self.search_box, stretch=1)
        self._view_group = QButtonGroup(self)
        self._view_group.setExclusive(True)
        self.grid_btn = QPushButton("Grid")
        self.grid_btn.setIcon(icon("layout-grid"))
        self.grid_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        self.grid_btn.setCheckable(True)
        self.grid_btn.setChecked(True)
        self.list_btn = QPushButton("List")
        self.list_btn.setIcon(icon("list"))
        self.list_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        self.list_btn.setCheckable(True)
        self._view_group.addButton(self.grid_btn, 0)
        self._view_group.addButton(self.list_btn, 1)
        self.grid_btn.clicked.connect(lambda _c: self._show_view("grid"))
        self.list_btn.clicked.connect(lambda _c: self._show_view("list"))
        toolbar.addWidget(self.grid_btn)
        toolbar.addWidget(self.list_btn)
        new_btn = QPushButton("New project")
        new_btn.setIcon(icon("folder-plus", color=ICON_ON_PRIMARY))
        new_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        new_btn.setProperty("primary", True)
        new_btn.setCursor(Qt.PointingHandCursor)
        new_btn.clicked.connect(
            self._callbacks.get("new_project", lambda: None))
        toolbar.addWidget(new_btn)
        layout.addLayout(toolbar)
        self.empty_label = QLabel(
            "No projects yet — import a CAD model to get started.")
        self.empty_label.setProperty("muted", True)
        self.empty_label.setWordWrap(True)
        layout.addWidget(self.empty_label)
        self._grid_widget = QWidget()
        self._grid = QGridLayout(self._grid_widget)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(12)
        # Equal column stretches, or a lone card stretches to fill
        # the whole row (empty grid columns collapse to zero width).
        for col in range(3):
            self._grid.setColumnStretch(col, 1)
        # Pin rows to the top: without this the grid centres its
        # single row vertically in the tall widget.
        self._grid.setAlignment(Qt.AlignTop)
        layout.addWidget(self._grid_widget, stretch=1)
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
        self._table.hide()
        layout.addWidget(self._table, stretch=1)
        # Stretch factor 1: a plain addStretch() (factor 0) did not
        # absorb the extra space in this Qt build.
        layout.addStretch(1)
        return main

    # -- data -----------------------------------------------------------
    def set_projects(self, projects: list):
        """Replace the project list.

        Each item: path, name, format, size_mb, edges, robot, state,
        badge, modified_label — the same dicts as
        HomeScreen.set_recent.
        """
        self._projects = list(projects)
        self._rebuild_views()
        self._apply_filter()

    def _show_view(self, view: str):
        is_grid = view == "grid"
        self._grid_widget.setVisible(is_grid)
        self._table.setVisible(not is_grid)

    # -- views ------------------------------------------------------------
    def _rebuild_views(self):
        while self._grid.count():
            child = self._grid.takeAt(0)
            if child.widget() is not None:
                child.widget().hide()
                child.widget().deleteLater()
        self._project_cards = []
        self._table.setRowCount(0)
        for i, item in enumerate(self._projects):
            card = self._build_project_card(item)
            self._project_cards.append((card, item))
            self._grid.addWidget(card, i // 3, i % 3)
            row = self._table.rowCount()
            self._table.insertRow(row)
            self._table.setItem(row, 0, QTableWidgetItem(str(item["name"])))
            self._table.setItem(row, 1,
                                QTableWidgetItem(str(item.get("robot", "UR12e"))))
            self._table.setItem(row, 2,
                                QTableWidgetItem(str(item.get("edges", 0))))
            self._table.setItem(row, 3, QTableWidgetItem(
                str(item.get("modified_label", ""))))
            self._table.setItem(row, 4,
                                QTableWidgetItem(str(item.get("state", ""))))

    def _build_project_card(self, item: dict) -> QFrame:
        card = _ClickableFrame()
        card.setProperty("projectCard", True)
        card.setCursor(Qt.PointingHandCursor)
        card.setMinimumWidth(220)
        card.setFixedHeight(128)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)
        top = QHBoxLayout()
        name_label = QLabel(item["name"])
        name_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        top.addWidget(name_label)
        top.addStretch(1)
        badge = QLabel(item["state"])
        badge.setProperty(BADGE_PROPS.get(item.get("badge", "grey"),
                                          "badgeGrey"), True)
        top.addWidget(badge)
        layout.addLayout(top)
        file_label = QLabel(
            f"{item.get('format', '')} · {item.get('size_mb', 0):.1f} MB")
        file_label.setProperty("muted", True)
        layout.addWidget(file_label)
        meta = QLabel(
            f"{item.get('robot', 'UR12e')} · {item.get('edges', 0)} welds")
        meta.setProperty("muted", True)
        layout.addWidget(meta)
        time_label = QLabel(item.get("modified_label", ""))
        time_label.setProperty("muted", True)
        layout.addWidget(time_label)
        layout.addStretch(1)
        path = item["path"]
        card.clicked.connect(
            lambda: self._callbacks.get("open_recent",
                                        lambda _p: None)(path))
        return card

    def _on_row_clicked(self, row: int, _column: int):
        if 0 <= row < len(self._projects):
            path = self._projects[row]["path"]
            self._callbacks.get("open_recent", lambda _p: None)(path)

    def _apply_filter(self):
        """Live-filter both views by project name."""
        query = self.search_box.text().strip().lower()
        for card, item in self._project_cards:
            show = query in str(item.get("name", "")).lower() if query else True
            card.setVisible(show)
        for row, item in enumerate(self._projects):
            show = query in str(item.get("name", "")).lower() if query else True
            self._table.setRowHidden(row, not show)
        self.empty_label.setVisible(not self._projects)
