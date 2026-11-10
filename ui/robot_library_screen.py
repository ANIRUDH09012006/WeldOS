"""WeldOS Robot Library screen — dark design, brief section 3.

Left IconRail (active "Robot Library"), centre with a heading,
All / Cobots / Industrial filters and cards for 7 robots.
UR12e comes first: it is the configured WeldOS target, marked
"Configured" and pre-selected. The other six are library entries
from the design — listed, not claimed to be connected. Clicking
a card selects it; "Use selected (1)" reports the chosen model
through callbacks["select_robot"].
"""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (
    QButtonGroup, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton,
    QScrollArea, QVBoxLayout, QWidget,
)

from ui.icon_rail import IconRail
from ui.icons import BUTTON_ICON_SIZE, ICON_GREEN, ICON_ON_PRIMARY, icon, icon_qsize, pixmap

# reach_mm / payload_kg / repeatability_mm are the design's figures.
ROBOT_MODELS = (
    {"name": "UR12e", "reach_mm": 1300, "payload_kg": 12,
     "repeatability_mm": 0.05, "type": "Cobot", "configured": True},
    {"name": "UR10e", "reach_mm": 1300, "payload_kg": 12.5,
     "repeatability_mm": 0.05, "type": "Cobot"},
    {"name": "KUKA KR 10 R1100", "reach_mm": 1101, "payload_kg": 10,
     "repeatability_mm": 0.02, "type": "Industrial"},
    {"name": "ABB GoFa CRB 15000", "reach_mm": 1270, "payload_kg": 12,
     "repeatability_mm": 0.02, "type": "Cobot"},
    {"name": "FANUC CRX-10iA", "reach_mm": 1249, "payload_kg": 10,
     "repeatability_mm": 0.04, "type": "Cobot"},
    {"name": "UR20", "reach_mm": 1750, "payload_kg": 20,
     "repeatability_mm": 0.05, "type": "Cobot"},
    {"name": "KUKA LBR iisy 11", "reach_mm": 1300, "payload_kg": 11,
     "repeatability_mm": 0.05, "type": "Cobot"},
)


class _ClickableFrame(QFrame):
    """A QFrame that acts like a button — emits clicked on press."""

    clicked = Signal()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class RobotLibraryScreen(QWidget):
    """The WeldOS Robot Library screen.

    callbacks: dict with keys "select_robot" (called with the
    selected model dict) and "nav" (called with the section name).
    """

    def __init__(self, callbacks: dict):
        super().__init__()
        self._callbacks = callbacks
        self._selected = ROBOT_MODELS[0]  # UR12e, the configured robot
        self._cards: list = []  # (frame, model dict, selected-label)
        self._filter = "All"
        self._build_ui()
        self._apply_filter()

    # -- layout ---------------------------------------------------------
    def _build_ui(self):
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self._icon_rail = IconRail(self._callbacks, active="Robot Library")
        self._nav_buttons = self._icon_rail.buttons
        root.addWidget(self._icon_rail, stretch=0)
        root.addWidget(self._build_main(), stretch=1)

    def _build_main(self) -> QWidget:
        main = QWidget()
        main.setProperty("panel", True)
        layout = QVBoxLayout(main)
        layout.setContentsMargins(24, 20, 24, 20)
        layout.setSpacing(12)
        heading = QLabel("Robot Library")
        heading.setProperty("title1", True)
        layout.addWidget(heading)
        sub = QLabel("Choose compatible collaborative robots")
        sub.setProperty("muted", True)
        layout.addWidget(sub)
        filters = QHBoxLayout()
        self._filter_group = QButtonGroup(self)
        self._filter_group.setExclusive(True)
        self._filter_buttons = {}
        for i, name in enumerate(("All", "Cobots", "Industrial")):
            btn = QPushButton(name)
            btn.setIcon(icon({"All": "list", "Cobots": "bot",
                             "Industrial": "box"}[name]))
            btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
            btn.setCheckable(True)
            btn.setChecked(name == "All")
            self._filter_group.addButton(btn, i)
            self._filter_buttons[name] = btn
            btn.clicked.connect(
                lambda _c, n=name: self._set_filter(n))
            filters.addWidget(btn)
        filters.addStretch(1)
        layout.addLayout(filters)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        # The scroll area viewport defaults to a white background.
        # Paint it dark via the palette: a setStyleSheet() background
        # on an ancestor would also override the cards' own
        # projectCard background, so the palette is the safe route.
        # The grid widget is painted the same way — with the app
        # stylesheet active it gets WA_StyledBackground and would
        # otherwise paint its default palette colour (#EFEFEF).
        dark = QColor("#121417")
        viewport = scroll.viewport()
        palette = viewport.palette()
        palette.setColor(QPalette.Window, dark)
        viewport.setPalette(palette)
        viewport.setAutoFillBackground(True)
        grid_widget = QWidget()
        grid_palette = grid_widget.palette()
        grid_palette.setColor(QPalette.Window, dark)
        grid_widget.setPalette(grid_palette)
        grid_widget.setAutoFillBackground(True)
        self._grid = QGridLayout(grid_widget)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(12)
        # Equal column stretches, or a lone card (e.g. after filtering)
        # stretches to fill the whole row.
        for col in range(3):
            self._grid.setColumnStretch(col, 1)
        for i, model in enumerate(ROBOT_MODELS):
            card = self._build_robot_card(model)
            self._cards.append(card)
            self._grid.addWidget(card[0], i // 3, i % 3)
        scroll.setWidget(grid_widget)
        layout.addWidget(scroll, stretch=1)
        self.use_button = QPushButton("Use selected (1)")
        self.use_button.setIcon(icon("check", color=ICON_ON_PRIMARY))
        self.use_button.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        self.use_button.setProperty("primary", True)
        self.use_button.setCursor(Qt.PointingHandCursor)
        self.use_button.clicked.connect(self._on_use_selected)
        layout.addWidget(self.use_button)
        return main

    def _build_robot_card(self, model: dict):
        card = _ClickableFrame()
        card.setProperty("projectCard", True)
        card.setCursor(Qt.PointingHandCursor)
        card.setMinimumWidth(220)
        card.setFixedHeight(128)
        layout = QVBoxLayout(card)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(4)
        top = QHBoxLayout()
        name_label = QLabel(model["name"])
        name_label.setStyleSheet("font-weight: bold; font-size: 13px;")
        top.addWidget(name_label)
        top.addStretch(1)
        if model.get("configured"):
            badge = QLabel("Configured")
            badge.setProperty("badgeBlue", True)
            top.addWidget(badge)
        layout.addLayout(top)
        type_label = QLabel(model["type"])
        type_label.setProperty("muted", True)
        layout.addWidget(type_label)
        specs = QLabel(
            f"Reach {model['reach_mm']} mm · Payload {model['payload_kg']} kg "
            f"· Repeatability ±{model['repeatability_mm']} mm")
        specs.setWordWrap(True)
        specs.setProperty("muted", True)
        layout.addWidget(specs)
        layout.addStretch(1)
        selected_row = QHBoxLayout()
        selected_row.setContentsMargins(0, 0, 0, 0)
        selected_row.setSpacing(6)
        selected_icon = QLabel()
        # Chose 24 px (BUTTON_ICON_SIZE), not the 20 px floor: the
        # selected row sits in a roomy 128 px card with a stretch
        # above it, so the larger mark fits without crowding.
        selected_icon.setPixmap(
            pixmap("check", BUTTON_ICON_SIZE, color=ICON_GREEN))
        selected_icon.setVisible(model is self._selected)
        selected_row.addWidget(selected_icon)
        selected_label = QLabel("Selected")
        selected_label.setStyleSheet("font-weight: bold;")
        selected_label.setVisible(model is self._selected)
        selected_row.addWidget(selected_label)
        selected_row.addStretch(1)
        # The icon label rides with the text label: _select()
        # toggles both via this attribute.
        selected_label._icon_label = selected_icon
        layout.addLayout(selected_row)
        card.clicked.connect(lambda m=model: self._select(m))
        return (card, model, selected_label)

    # -- selection / filter ----------------------------------------------
    def _select(self, model: dict):
        self._selected = model
        for _card, m, selected_label in self._cards:
            selected_label.setVisible(m is model)
            _icon_label = getattr(selected_label, "_icon_label", None)
            if _icon_label is not None:
                _icon_label.setVisible(m is model)

    def selected_model(self) -> dict:
        """The currently selected robot model dict."""
        return dict(self._selected)

    def _on_use_selected(self):
        self._callbacks.get("select_robot", lambda _m: None)(
            dict(self._selected))

    def _set_filter(self, name: str):
        self._filter = name
        self._apply_filter()

    def _apply_filter(self):
        for card, model, _label in self._cards:
            if self._filter == "All":
                show = True
            elif self._filter == "Cobots":
                show = model["type"] == "Cobot"
            else:  # Industrial
                show = model["type"] == "Industrial"
            card.setVisible(show)

    def visible_models(self) -> list:
        """Model dicts currently shown by the filter."""
        return [dict(m) for card, m, _l in self._cards if card.isVisible()]
