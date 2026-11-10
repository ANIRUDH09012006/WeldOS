"""Flow screen — the 8-step workflow wizard from Anirudh's Figma
Make design ("WeldOS CAD Welding Workspace", 2026-11-06).

Steps: 1 CAD Import, 2 Weld Detection, 3 Robot Configuration,
4 Welding Parameters, 5 Path Generation, 6 Simulation,
7 Collision Detection, 8 Robot Deployment.

Every step shows its real Part 1 data through the controller
(MainWindow) and says plainly what comes in Part 2 — nothing is
faked. In particular:
  * Step 7 is a reachability check from the robot base, labelled
    as such — real collision checking needs the robot model (Part 2).
  * Step 8's script is the Part 1 preview (marked not for
    execution) and Deploy is disabled until the safety checkbox
    is ticked — and even then it explains that deployment needs
    the Part 2 robot connection.
"""
from pathlib import Path

from ui.icons import (
    BUTTON_ICON_SIZE, ICON_ON_PRIMARY, SMALL_ICON_SIZE, TRANSPORT_ICON_SIZE,
    icon, icon_qsize,
)

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDoubleSpinBox, QFrame, QHeaderView,
    QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QPlainTextEdit, QProgressBar,
    QPushButton, QSlider, QSpinBox, QSplitter, QStackedWidget,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

# Dark theme tokens (ui.theme is being rewritten dark with exactly
# these values; the fallback keeps this screen dark if that rewrite
# has not landed yet — the values are identical either way).
try:
    from ui.theme import (
        ACCENT_BLUE, AMBER, APP_BG, BORDER, CARD_BG, GREEN, HOVER_ORANGE,
        PANEL_GREY, PREVIEW_BG, RED, SELECT_ORANGE, TEXT_DARK, TEXT_MUTED,
        VIEWPORT_BG,
    )
except ImportError:  # pragma: no cover - theme.py dark rewrite pending
    ACCENT_BLUE = "#0E70C0"
    SELECT_ORANGE = "#F97316"
    HOVER_ORANGE = "#FB923C"
    PANEL_GREY = "#2D2D2D"
    VIEWPORT_BG = "#1A1D21"
    PREVIEW_BG = "#121417"
    APP_BG = "#121417"
    CARD_BG = "#1A1D21"
    TEXT_DARK = "#FFFFFF"
    TEXT_MUTED = "#9AA0A6"
    BORDER = "#2A2E33"
    GREEN = "#22C55E"
    RED = "#DC2626"
    AMBER = "#F59E0B"

STEP_NAMES = ("CAD Import", "Weld Detection", "Robot Configuration",
              "Welding Parameters", "Path Generation", "Simulation",
              "Collision Detection", "Robot Deployment")

ROBOT_MODELS = [
    ("Universal Robots UR12e", "12.5 kg / 1300 mm", True),
    ("FANUC CRX-10iA/L", "10 kg / 1418 mm", False),
    ("ABB GoFa CRB 15000", "5 kg / 950 mm", False),
    ("Doosan Robotics H2515", "25 kg / 1500 mm", False),
]


class WaveformWidget(QWidget):
    """MIG pulse waveform: blue pulses + orange dashed average line."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(70)
        self.avg_a = 180.0

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(PREVIEW_BG))
        w, h = self.width(), self.height()
        base = h - 12
        top = 10
        # Blue pulse blocks.
        painter.setBrush(QColor(ACCENT_BLUE))
        painter.setPen(Qt.NoPen)
        n = 6
        slot = w / n
        for i in range(n):
            x = int(i * slot + 4)
            painter.drawRect(x, top, int(slot * 0.45), base - top)
        # Orange dashed average line.
        painter.setPen(QPen(QColor(SELECT_ORANGE), 1, Qt.DashLine))
        avg_y = base - int((self.avg_a - 100) / 200 * (base - top))
        painter.drawLine(0, avg_y, w, avg_y)
        painter.setPen(QColor(TEXT_MUTED))
        painter.drawText(6, avg_y - 4, f"avg {self.avg_a:.0f} A")


class CrossSectionWidget(QWidget):
    """Fillet cross-section: base plate + vertical web, blue weld bead,
    torch at the work angle. Drawn from the selected seam's leg size."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumHeight(150)
        self.leg_mm = 4.0
        self.work_angle_deg = 45.0

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.fillRect(self.rect(), QColor(CARD_BG))
        w, h = self.width(), self.height()
        # Base plate (bottom) and vertical web (left).
        painter.setBrush(QColor(PANEL_GREY))
        painter.setPen(QColor(TEXT_MUTED))
        painter.drawRect(20, h - 50, w - 40, 30)          # base plate
        painter.drawRect(20, 20, 30, h - 70)              # web plate
        # Weld bead: blue triangle in the corner.
        import math

        leg = min(60, max(14, self.leg_mm * 8))
        painter.setBrush(QColor(ACCENT_BLUE))
        painter.setPen(Qt.NoPen)
        from PySide6.QtCore import QPointF

        painter.drawPolygon([
            QPointF(50, h - 50), QPointF(50 + leg, h - 50),
            QPointF(50, h - 50 - leg)])
        # Torch: a line at the work angle from the bead.
        angle = math.radians(self.work_angle_deg)
        x0, y0 = 50 + leg / 2, h - 50 - leg / 2
        x1 = x0 + 70 * math.cos(angle - math.pi / 2)
        y1 = y0 + 70 * math.sin(angle - math.pi / 2)
        painter.setPen(QPen(QColor(TEXT_DARK), 3))
        painter.drawLine(int(x0), int(y0), int(x1), int(y1))
        painter.setPen(QColor(SELECT_ORANGE))
        painter.drawText(60, h - 60, f"leg {self.leg_mm:.1f} mm")
        painter.setPen(QColor(TEXT_MUTED))
        painter.drawText(60, 30,
                         f"work angle {self.work_angle_deg:.0f}° / "
                         f"throat {self.leg_mm * 0.7:.1f} mm")


class FlowScreen(QWidget):
    def __init__(self, controller):
        super().__init__()
        self.controller = controller
        self._current = 0
        self._build()
        self._sim_timer = QTimer(self)
        self._sim_timer.setInterval(250)
        self._sim_timer.timeout.connect(self._refresh_simulation_live)
        self._sim_timer.start()

    # -- layout ---------------------------------------------------------
    def _build(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        # Top rail: back button + 8 steps.
        rail = QWidget()
        rail.setProperty("topBar", True)
        rail_layout = QHBoxLayout(rail)
        rail_layout.setContentsMargins(8, 0, 8, 0)
        rail_layout.setSpacing(4)
        back = QPushButton("Workspace")
        back.setIcon(icon("arrow-left"))
        back.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        back.setMinimumHeight(40)
        back.clicked.connect(lambda: self.controller.show_workspace("CAD"))
        rail_layout.addWidget(back)
        self._step_buttons = []
        for i, name in enumerate(STEP_NAMES):
            btn = QPushButton(f"{i + 1}. {name}")
            btn.setProperty("screenTab", True)
            btn.setCheckable(True)
            btn.clicked.connect(lambda _c, s=i: self.show_step(s))
            self._step_buttons.append(btn)
            rail_layout.addWidget(btn)
        rail_layout.addStretch()
        rail.setFixedHeight(56)
        layout.addWidget(rail)
        # Pages.
        self.stack = QStackedWidget()
        self._pages = [
            self._step_import(), self._step_detection(), self._step_robot(),
            self._step_weld_params(), self._step_path(), self._step_simulation(),
            self._step_collision(), self._step_deployment(),
        ]
        for page in self._pages:
            self.stack.addWidget(page)
        layout.addWidget(self.stack, stretch=1)
        # Footer.
        footer = QWidget()
        footer.setProperty("tabBar", True)
        footer_layout = QHBoxLayout(footer)
        footer_layout.setContentsMargins(8, 6, 8, 6)
        self.step_label = QLabel("Step 1 of 8")
        footer_layout.addWidget(self.step_label)
        footer_layout.addStretch()
        self.back_button = QPushButton("Back")
        self.back_button.setIcon(icon("arrow-left"))
        self.back_button.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        self.back_button.setMinimumHeight(40)
        self.back_button.clicked.connect(self._go_back)
        footer_layout.addWidget(self.back_button)
        self.next_button = QPushButton("Next: Weld Detection")
        self.next_button.setIcon(icon("arrow-right", color=ICON_ON_PRIMARY))
        self.next_button.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        self.next_button.setMinimumHeight(40)
        self.next_button.setProperty("primary", True)
        self.next_button.clicked.connect(self._go_next)
        footer_layout.addWidget(self.next_button)
        layout.addWidget(footer)

    def show_step(self, step: int):
        self._current = max(0, min(7, step))
        self.stack.setCurrentIndex(self._current)
        for i, btn in enumerate(self._step_buttons):
            btn.setChecked(i == self._current)
        self.step_label.setText(f"Step {self._current + 1} of 8")
        self.back_button.setEnabled(self._current > 0)
        if self._current < 7:
            self.next_button.setText(f"Next: {STEP_NAMES[self._current + 1]}")
        else:
            self.next_button.setText("Finish")
        self.refresh()

    def _go_back(self):
        self.show_step(self._current - 1)

    def _go_next(self):
        if self._current >= 7:
            self.controller.show_workspace("CAD")
        else:
            self.show_step(self._current + 1)

    # -- refresh --------------------------------------------------------
    def refresh(self):
        """Rebuild the current step from the controller's real state."""
        refreshers = (self._refresh_import, self._refresh_detection,
                      self._refresh_robot, self._refresh_weld_params,
                      self._refresh_path, self._refresh_simulation,
                      self._refresh_collision, self._refresh_deployment)
        try:
            refreshers[self._current]()
        except Exception:
            pass
        self._refresh_rail()

    def _refresh_rail(self):
        c = self.controller
        done = [
            c.current_file is not None,
            len(c.all_edges) > 0,
            True,  # robot configured: UR12e is the Part 1 robot
            self._params_ok(),
            len(c.flow_moves()) > 0,
            c.flow_simulation_state().get("played", False),
            len(c.flow_reach_results()) > 0,
            False,  # deployment never completes in Part 1
        ]
        for i, btn in enumerate(self._step_buttons):
            btn.setText(f"{i + 1}. {STEP_NAMES[i]}")
            # Done steps get a Lucide check icon; the current step
            # shows none, so the check never reads as "current".
            btn.setIcon(icon("check") if done[i] and i != self._current
                        else QIcon())
            btn.setIconSize(icon_qsize(SMALL_ICON_SIZE))

    def _params_ok(self) -> bool:
        try:
            self.controller._weld_params().validate()
            return True
        except Exception:
            return False

    @staticmethod
    def _set_badge(label, kind: str):
        """Set exactly one badge colour (green/blue/orange/grey/red)."""
        for name in ("badgeGreen", "badgeBlue", "badgeOrange",
                     "badgeGrey", "badgeRed"):
            label.setProperty(name, name == f"badge{kind.capitalize()}")
        label.style().unpolish(label)
        label.style().polish(label)

    # -- small builders -------------------------------------------------
    @staticmethod
    def _section(text: str) -> QLabel:
        label = QLabel(text)
        label.setProperty("sectionHead", True)
        return label

    @staticmethod
    def _note(text: str) -> QLabel:
        label = QLabel(text)
        label.setProperty("muted", True)
        label.setWordWrap(True)
        return label

    def _panel(self, title: str, width: int | None = None) -> tuple:
        frame = QFrame()
        frame.setProperty("panel", True)
        if width is not None:
            frame.setFixedWidth(width)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)
        if title:
            layout.addWidget(self._section(title))
        return frame, layout

    @staticmethod
    def _stat_tile(title: str, value: str) -> QFrame:
        frame = QFrame()
        frame.setProperty("statTile", True)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(8, 6, 8, 6)
        layout.setSpacing(2)
        t = QLabel(title)
        t.setProperty("muted", True)
        layout.addWidget(t)
        v = QLabel(value)
        v.setProperty("heading", True)
        layout.addWidget(v)
        return frame

    def _three_pane(self, left, centre, right) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(left)
        layout.addWidget(centre, stretch=1)
        layout.addWidget(right)
        return page

    # ==================================================================
    # Step 1 — CAD Import
    # ==================================================================
    def _step_import(self) -> QWidget:
        left, ll = self._panel("SOURCE", 300)
        browse = QPushButton("Browse…")
        browse.setIcon(icon("folder-open", color=ICON_ON_PRIMARY))
        browse.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        browse.setMinimumHeight(40)
        browse.setProperty("primary", True)
        browse.clicked.connect(self.controller.open_cad)
        ll.addWidget(browse)
        drop = QLabel("Drop CAD file here\nSTEP, IGES, SLDPRT, X_T, STL, 3MF")
        drop.setAlignment(Qt.AlignCenter)
        drop.setStyleSheet(f"border: 2px dashed {BORDER}; border-radius: 6px; "
                           f"padding: 18px 8px; color: {TEXT_MUTED};")
        ll.addWidget(drop)
        ll.addWidget(self._note("Tip: you can also drop a file onto the "
                                "main window — it loads the same way."))
        self.import_table = QTableWidget(0, 4)
        self.import_table.verticalHeader().setVisible(False)
        self.import_table.setHorizontalHeaderLabels(
            ["NAME", "FORMAT", "SIZE", "EDGES"])
        # Stretch the name column so all four fit the narrow panel
        # instead of the last column scrolling out of view.
        _header = self.import_table.horizontalHeader()
        _header.setSectionResizeMode(0, QHeaderView.Stretch)
        for _col in range(1, 4):
            _header.setSectionResizeMode(_col, QHeaderView.ResizeToContents)
        self.import_table.cellClicked.connect(self._import_table_clicked)
        ll.addWidget(self.import_table)
        ll.addStretch()

        centre, cl = self._panel("PREVIEW", None)
        self.import_preview_label = QLabel("No file loaded")
        self.import_preview_label.setProperty("heading", True)
        cl.addWidget(self.import_preview_label)
        cl.addWidget(self._note(
            "The 3D preview lives in the Workspace viewport — the same "
            "model, with its selectable edges drawn in blue."))
        cl.addStretch()

        right, rl = self._panel("IMPORT SETTINGS", 300)
        self.import_units = QComboBox()
        self.import_units.addItems(["mm", "in"])
        self.import_up = QComboBox()
        self.import_up.addItems(["Z up", "Y up"])
        self.import_scale = QDoubleSpinBox()
        self.import_scale.setRange(0.01, 1000.0)
        self.import_scale.setValue(1.0)
        self.import_heal = QCheckBox("Heal gaps")
        self.import_heal.setChecked(True)
        self.import_tol = QDoubleSpinBox()
        self.import_tol.setRange(0.001, 1.0)
        self.import_tol.setValue(0.01)
        self.import_tol.setSuffix(" mm")
        self.import_merge = QCheckBox("Merge bodies")
        self.import_tess = QComboBox()
        self.import_tess.addItems(["Fine", "Medium", "Coarse"])
        for name, w in (("Units", self.import_units), ("Up axis", self.import_up),
                        ("Scale", self.import_scale), ("Tolerance", self.import_tol),
                        ("Tessellation", self.import_tess)):
            rl.addWidget(QLabel(name))
            rl.addWidget(w)
        rl.addWidget(self.import_heal)
        rl.addWidget(self.import_merge)
        apply_btn = QPushButton("Apply settings")
        apply_btn.setIcon(icon("check"))
        apply_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        apply_btn.setMinimumHeight(40)
        apply_btn.clicked.connect(self._apply_import_settings)
        rl.addWidget(apply_btn)
        rl.addWidget(self._section("MODEL STATISTICS"))
        self.import_stats_label = QLabel("—")
        self.import_stats_label.setWordWrap(True)
        rl.addWidget(self.import_stats_label)
        rl.addWidget(self._section("VALIDATION"))
        self.import_validation_label = QLabel("—")
        self.import_validation_label.setWordWrap(True)
        rl.addWidget(self.import_validation_label)
        rl.addStretch()
        return self._three_pane(left, centre, right)

    def _apply_import_settings(self):
        self.controller.flow_set_import_settings({
            "units": self.import_units.currentText(),
            "up_axis": self.import_up.currentText(),
            "scale": self.import_scale.value(),
            "heal_gaps": self.import_heal.isChecked(),
            "tolerance": self.import_tol.value(),
            "merge_bodies": self.import_merge.isChecked(),
            "tessellation": self.import_tess.currentText(),
        })
        self.controller.statusBar().showMessage("Import settings saved.")

    def _import_table_clicked(self, row, _col):
        item = self.import_table.item(row, 0)
        if item is None:
            return
        path = item.data(Qt.UserRole)
        if path:
            self.controller._home_open_recent(str(path))

    def _refresh_import(self):
        c = self.controller
        files = c.flow_recent_files()
        self.import_table.setRowCount(len(files))
        for i, f in enumerate(files):
            for j, key in enumerate(("name", "format", "size_mb", "edges")):
                value = f[key]
                text = f"{value:.1f} MB" if key == "size_mb" else str(value)
                item = QTableWidgetItem(text)
                if j == 0:
                    item.setData(Qt.UserRole, f["path"])
                self.import_table.setItem(i, j, item)
        stats = c.flow_model_stats()
        if c.current_file is not None:
            self.import_preview_label.setText(
                f"{c.current_file.name} preview")
        if stats is None:
            self.import_stats_label.setText("No model loaded.")
            self.import_validation_label.setText("—")
            return
        vol = f"{stats['volume_l']} L" if stats["volume_l"] is not None else "—"
        mass = f"{stats['mass_kg']} kg" if stats["mass_kg"] is not None else "—"
        self.import_stats_label.setText(
            f"Bodies {stats['bodies']} · Faces {stats['faces']} · "
            f"Edges {stats['edges']}\n"
            f"Bounding box {' × '.join(str(v) for v in stats['bbox'])} mm\n"
            f"Volume {vol} · Mass (S355) {mass}")
        self.import_validation_label.setText("\n".join(
            f"{'OK' if ok else 'FAIL'}: {text}" for ok, text in stats["checks"]))

    # ==================================================================
    # Step 2 — Weld Detection
    # ==================================================================
    def _step_detection(self) -> QWidget:
        left, ll = self._panel("DETECTION PARAMETERS", 300)
        self.detect_angle = QDoubleSpinBox()
        self.detect_angle.setRange(5, 90)
        self.detect_angle.setValue(25)
        self.detect_angle.setSuffix(" deg")
        self.detect_length = QDoubleSpinBox()
        self.detect_length.setRange(1, 500)
        self.detect_length.setValue(20)
        self.detect_length.setSuffix(" mm")
        self.detect_gap = QDoubleSpinBox()
        self.detect_gap.setRange(0.1, 5.0)
        self.detect_gap.setValue(0.5)
        self.detect_gap.setSuffix(" mm")
        for name, w in (("Min angle", self.detect_angle),
                        ("Min length", self.detect_length),
                        ("Gap tolerance", self.detect_gap)):
            ll.addWidget(QLabel(name))
            ll.addWidget(w)
        ll.addWidget(self._section("JOINT TYPES"))
        self.detect_joints = {}
        for joint in ("Fillet, T-joint", "Fillet, corner", "Butt", "Lap"):
            check = QCheckBox(joint)
            check.setChecked(joint in ("Fillet, T-joint", "Fillet, corner"))
            self.detect_joints[joint] = check
            ll.addWidget(check)
        run_btn = QPushButton("Run detection")
        run_btn.setIcon(icon("scan-search", color=ICON_ON_PRIMARY))
        run_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        run_btn.setMinimumHeight(40)
        run_btn.setProperty("primary", True)
        run_btn.clicked.connect(self._run_detection)
        ll.addWidget(run_btn)
        ll.addStretch()

        centre, cl = self._panel("DETECTED SEAMS", None)
        self.detect_total_label = QLabel("Total seam length —")
        self.detect_total_label.setProperty("heading", True)
        cl.addWidget(self.detect_total_label)
        self.detect_list = QListWidget()
        self.detect_list.itemClicked.connect(self._detect_list_clicked)
        cl.addWidget(self.detect_list)
        cl.addWidget(self._note(
            "Detection scores each edge by how sharp it is — sharper "
            "edges score higher. STEP edges score 99 because they come "
            "from the CAD model itself."))
        cl.addStretch()

        right, rl = self._panel("DETECTED SEAMS", 300)
        self.detect_found_label = QLabel("0 FOUND")
        self.detect_found_label.setProperty("badgeBlue", True)
        rl.addWidget(self.detect_found_label)
        self.detect_table = QTableWidget(0, 4)
        self.detect_table.verticalHeader().setVisible(False)
        self.detect_table.setHorizontalHeaderLabels(["ID", "TYPE", "LEN", "CONF."])
        _header = self.detect_table.horizontalHeader()
        _header.setSectionResizeMode(0, QHeaderView.Stretch)
        for _col in range(1, 4):
            _header.setSectionResizeMode(_col, QHeaderView.ResizeToContents)
        self.detect_table.cellClicked.connect(self._detect_table_clicked)
        rl.addWidget(self.detect_table)
        self.detect_note = QLabel("")
        self.detect_note.setWordWrap(True)
        self.detect_note.setProperty("muted", True)
        rl.addWidget(self.detect_note)
        rl.addStretch()
        return self._three_pane(left, centre, right)

    def _run_detection(self):
        joints = {name: check.isChecked()
                  for name, check in self.detect_joints.items()}
        self.controller.flow_set_detection_params({
            "min_angle": self.detect_angle.value(),
            "min_length": self.detect_length.value(),
            "gap_tolerance": self.detect_gap.value(),
            "joints": joints,
        })
        self.controller.flow_run_detection()
        self.refresh()

    def _detect_list_clicked(self, item):
        edge_id = item.data(Qt.UserRole)
        if edge_id:
            self.controller.select_edge(edge_id)

    def _detect_table_clicked(self, row, _col):
        item = self.detect_table.item(row, 0)
        if item is not None:
            self._detect_list_clicked(item)

    def _refresh_detection(self):
        c = self.controller
        params = c.flow_detection_params()
        self.detect_angle.blockSignals(True)
        self.detect_angle.setValue(params["min_angle"])
        self.detect_angle.blockSignals(False)
        self.detect_length.blockSignals(True)
        self.detect_length.setValue(params["min_length"])
        self.detect_length.blockSignals(False)
        self.detect_gap.blockSignals(True)
        self.detect_gap.setValue(params["gap_tolerance"])
        self.detect_gap.blockSignals(False)
        for name, check in self.detect_joints.items():
            check.blockSignals(True)
            check.setChecked(params["joints"].get(name, False))
            check.blockSignals(False)
        seams = c.flow_seams()
        total = sum(s["length_mm"] for s in seams)
        self.detect_total_label.setText(
            f"Total seam length {total:.0f} mm")
        self.detect_found_label.setText(f"{len(seams)} FOUND")
        self.detect_list.clear()
        self.detect_table.setRowCount(len(seams))
        low = [s for s in seams if s["confidence"] is not None
               and s["confidence"] < 95]
        for i, seam in enumerate(seams):
            conf = f"{seam['confidence']}%" if seam["confidence"] is not None else "—"
            self.detect_list.addItem(
                f"{seam['weld_id']} — {seam['type']} · {seam['length_mm']:.0f} mm · {conf}")
            self.detect_list.item(self.detect_list.count() - 1).setData(
                Qt.UserRole, seam["edge_id"])
            for j, text in enumerate((seam["weld_id"], seam["type"],
                                      f"{seam['length_mm']:.0f}", conf)):
                item = QTableWidgetItem(text)
                item.setData(Qt.UserRole, seam["edge_id"])
                self.detect_table.setItem(i, j, item)
        if low:
            self.detect_note.setText(
                f"{', '.join(s['weld_id'] for s in low)} have lower "
                "confidence. Review before path generation.")
        else:
            self.detect_note.setText("")

    # ==================================================================
    # Step 3 — Robot Configuration
    # ==================================================================
    def _step_robot(self) -> QWidget:
        left, ll = self._panel("ROBOT LIBRARY", 300)
        self.robot_list = QListWidget()
        for name, spec, enabled in ROBOT_MODELS:
            item = QListWidgetItem(f"{name}\n{spec}")
            if not enabled:
                item.setFlags(item.flags() & ~Qt.ItemIsSelectable)
                item.setForeground(QColor(TEXT_MUTED))
            self.robot_list.addItem(item)
        self.robot_list.setCurrentRow(0)
        ll.addWidget(self.robot_list)
        ll.addWidget(self._note(
            "Only the UR12e is supported in Part 1 — it is the robot "
            "this build targets. Other models arrive with Part 2."))
        ll.addStretch()

        centre, cl = self._panel("REACH ENVELOPE", None)
        self.robot_chip = QLabel("Universal Robots UR12e reach envelope 1300 mm")
        self.robot_chip.setProperty("seamChip", True)
        cl.addWidget(self.robot_chip)
        cl.addWidget(self._note(
            "Part 1 checks reach as a distance from the robot base — "
            "a rough check that rejects obviously impossible seams. "
            "Real reachability needs inverse kinematics, which comes "
            "with the UR driver in Part 2."))
        cl.addStretch()

        right, rl = self._panel("CONFIGURATION", 300)
        badge = QLabel("COLLABORATIVE")
        badge.setProperty("badgeBlue", True)
        rl.addWidget(badge)
        self.robot_info_label = QLabel("—")
        self.robot_info_label.setWordWrap(True)
        rl.addWidget(self.robot_info_label)
        rl.addWidget(self._section("BASE PLACEMENT"))
        self.base_x = QDoubleSpinBox()
        self.base_x.setRange(-1000, 1000)
        self.base_y = QDoubleSpinBox()
        self.base_y.setRange(-1000, 1000)
        self.base_z = QDoubleSpinBox()
        self.base_z.setRange(-1000, 1000)
        self.base_rot = QDoubleSpinBox()
        self.base_rot.setRange(-180, 180)
        self.base_rot.setSuffix(" deg")
        for name, w in (("X", self.base_x), ("Y", self.base_y),
                        ("Z", self.base_z), ("Rotation", self.base_rot)):
            rl.addWidget(QLabel(name))
            rl.addWidget(w)
            w.editingFinished.connect(self._apply_base)
        rl.addWidget(self._section("TOOL (TCP)"))
        self.tool_box = QComboBox()
        self.tool_box.addItems(["MIG-450 air-cooled", "MIG-350 water-cooled",
                                "TIG-200"])
        rl.addWidget(self.tool_box)
        rl.addWidget(QLabel("Offset Z 285 mm · Tilt 36.9°"))
        rl.addWidget(self._section("JOINT LIMITS"))
        rl.addWidget(QLabel("J1–J6: −360° / +360°"))
        rl.addStretch()
        return self._three_pane(left, centre, right)

    def _apply_base(self):
        self.controller.flow_set_base(
            self.base_x.value(), self.base_y.value(), self.base_z.value(),
            self.base_rot.value())

    def _refresh_robot(self):
        info = self.controller.flow_robot_info()
        self.robot_info_label.setText(
            f"Model {info['name']}\nPayload {info['payload_kg']} kg · "
            f"Reach {info['reach_mm']:.0f} mm · Weight {info['weight_kg']} kg")
        base = info["base"]
        for spin, value in ((self.base_x, base[0]), (self.base_y, base[1]),
                            (self.base_z, base[2]),
                            (self.base_rot, info["base_rot_deg"])):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)

    # ==================================================================
    # Step 4 — Welding Parameters
    # ==================================================================
    def _step_weld_params(self) -> QWidget:
        left, ll = self._panel("SEAMS", 260)
        self.weld_seam_list = QListWidget()
        self.weld_seam_list.itemClicked.connect(self._detect_list_clicked)
        ll.addWidget(self.weld_seam_list)
        ll.addWidget(self._section("PRESETS"))
        for preset in ("Steel 3-6 mm fillet", "Steel 6-10 mm fillet",
                       "Stainless 3 mm"):
            btn = QPushButton(preset)
            btn.setIcon(icon("flame"))
            btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
            btn.setMinimumHeight(40)
            btn.clicked.connect(
                lambda _c, p=preset: self._apply_preset(p))
            ll.addWidget(btn)
        ll.addWidget(self._note(
            "Presets are rough starting points only — a welding "
            "engineer must validate real parameters."))
        ll.addStretch()

        centre, cl = self._panel("FILLET CROSS-SECTION", None)
        self.cross_section = CrossSectionWidget()
        cl.addWidget(self.cross_section)
        tiles = QHBoxLayout()
        self.tile_heat = self._stat_tile("HEAT INPUT", "—")
        self.tile_dep = self._stat_tile("DEPOSITION RATE", "—")
        self.tile_leg = self._stat_tile("EST. LEG SIZE", "—")
        for tile in (self.tile_heat, self.tile_dep, self.tile_leg):
            tiles.addWidget(tile)
        cl.addLayout(tiles)
        cl.addWidget(self._section("CURRENT WAVEFORM, MIG/MAG"))
        self.waveform = WaveformWidget()
        cl.addWidget(self.waveform)
        cl.addStretch()

        right, rl = self._panel("PARAMETERS", 300)
        self.weld_badge = QLabel("—")
        self.weld_badge.setProperty("badgeBlue", True)
        rl.addWidget(self.weld_badge)
        self.wp_method = QComboBox()
        self.wp_method.addItems(["MIG/MAG", "Pulse MIG", "TIG", "Flux-cored"])
        self.wp_gas_flow = QDoubleSpinBox()
        self.wp_gas_flow.setRange(5, 30)
        self.wp_gas_flow.setValue(15)
        self.wp_gas_flow.setSuffix(" L/min")
        self.wp_current = QDoubleSpinBox()
        self.wp_current.setRange(20, 400)
        self.wp_voltage = QDoubleSpinBox()
        self.wp_voltage.setRange(10, 40)
        self.wp_wire = QDoubleSpinBox()
        self.wp_wire.setRange(1, 20)
        self.wp_travel = QDoubleSpinBox()
        self.wp_travel.setRange(1, 20)
        self.wp_work = QDoubleSpinBox()
        self.wp_work.setRange(0, 90)
        self.wp_push = QDoubleSpinBox()
        self.wp_push.setRange(-45, 45)
        self.wp_stickout = QDoubleSpinBox()
        self.wp_stickout.setRange(5, 30)
        for name, w in (("Method", self.wp_method),
                        ("Shielding gas", self.wp_gas_flow),
                        ("Current (A)", self.wp_current),
                        ("Voltage (V)", self.wp_voltage),
                        ("Wire feed (m/min)", self.wp_wire),
                        ("Travel (mm/s)", self.wp_travel),
                        ("Work angle (°)", self.wp_work),
                        ("Push angle (°)", self.wp_push),
                        ("Stickout (mm)", self.wp_stickout)):
            rl.addWidget(QLabel(name))
            rl.addWidget(w)
            if hasattr(w, "valueChanged"):
                w.valueChanged.connect(self._apply_weld_params_from_flow)
        self.wp_method.currentTextChanged.connect(
            self._apply_weld_params_from_flow)
        self.wp_weave = QCheckBox("Weave (off — not used in the Part 1 path preview)")
        rl.addWidget(self.wp_weave)
        rl.addWidget(QLabel("Gas preflow 0.3 s · Burnback 0.15 s"))
        rl.addStretch()
        return self._three_pane(left, centre, right)

    def _apply_preset(self, preset: str):
        self.controller.flow_apply_weld_preset(preset)
        self.refresh()

    def _apply_weld_params_from_flow(self):
        c = self.controller
        # Write through to the Workspace Welding tab — one source of truth.
        process = "TIG" if self.wp_method.currentText() == "TIG" else "MIG"
        c.process_box.blockSignals(True)
        c.process_box.setCurrentText(process)
        c.process_box.blockSignals(False)
        for spin, value in ((c.current_spin, self.wp_current.value()),
                            (c.voltage_spin, self.wp_voltage.value()),
                            (c.wire_spin, self.wp_wire.value()),
                            (c.speed_spin, self.wp_travel.value()),
                            (c.work_angle_spin, self.wp_work.value()),
                            (c.push_angle_spin, self.wp_push.value()),
                            (c.stickout_spin, self.wp_stickout.value())):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        c._refresh_weld_estimates()
        self._refresh_weld_params_tiles()

    def _refresh_weld_params_tiles(self):
        try:
            params = self.controller._weld_params()
            heat = params.heat_input_kj_mm()
            dep = params.deposition_kg_h()
            self.tile_heat.layout().itemAt(1).widget().setText(f"{heat:.2f} kJ/mm")
            self.tile_dep.layout().itemAt(1).widget().setText(f"{dep:.2f} kg/h")
            self.waveform.avg_a = params.current_a
            self.waveform.update()
        except Exception:
            pass

    def _refresh_weld_params(self):
        c = self.controller
        seams = c.flow_seams()
        self.weld_seam_list.clear()
        for seam in seams:
            item = QListWidgetItem(
                f"{seam['weld_id']} — {seam['type']}, {seam['length_mm']:.0f} mm")
            item.setData(Qt.UserRole, seam["edge_id"])
            self.weld_seam_list.addItem(item)
        selected = c.selected_edges[-1] if c.selected_edges else None
        self.weld_badge.setText(
            c._weld_id_for(selected) if selected else "—")
        params = c._weld_params()
        for spin, value in ((self.wp_current, params.current_a),
                            (self.wp_voltage, params.voltage_v),
                            (self.wp_wire, params.wire_feed_m_min),
                            (self.wp_travel, params.travel_speed_mm_s),
                            (self.wp_work, params.work_angle_deg),
                            (self.wp_push, params.push_angle_deg),
                            (self.wp_stickout, params.stickout_mm)):
            spin.blockSignals(True)
            spin.setValue(value)
            spin.blockSignals(False)
        self.wp_method.blockSignals(True)
        self.wp_method.setCurrentText(
            "TIG" if params.process == "TIG" else "MIG/MAG")
        self.wp_method.blockSignals(False)
        leg = c._leg_sizes.get(selected.id, 4.0) if selected else 4.0
        self.cross_section.leg_mm = leg
        self.cross_section.work_angle_deg = params.work_angle_deg
        self.cross_section.update()
        self.tile_leg.layout().itemAt(1).widget().setText(f"{leg:.1f} mm")
        self._refresh_weld_params_tiles()

    # ==================================================================
    # Step 5 — Path Generation
    # ==================================================================
    def _step_path(self) -> QWidget:
        left, ll = self._panel("STRATEGY", 300)
        self.path_approach = QDoubleSpinBox()
        self.path_approach.setRange(5, 200)
        self.path_approach.setValue(55)
        self.path_approach.setSuffix(" mm")
        self.path_retract = QDoubleSpinBox()
        self.path_retract.setRange(5, 200)
        self.path_retract.setValue(55)
        self.path_retract.setSuffix(" mm")
        self.path_lead_in = QDoubleSpinBox()
        self.path_lead_in.setRange(0, 50)
        self.path_lead_in.setValue(5)
        self.path_lead_in.setSuffix(" mm")
        self.path_lead_out = QDoubleSpinBox()
        self.path_lead_out.setRange(0, 50)
        self.path_lead_out.setValue(5)
        self.path_lead_out.setSuffix(" mm")
        for name, w in (("Approach", self.path_approach),
                        ("Retract", self.path_retract),
                        ("Lead in", self.path_lead_in),
                        ("Lead out", self.path_lead_out)):
            ll.addWidget(QLabel(name))
            ll.addWidget(w)
        self.path_orientation = QComboBox()
        self.path_orientation.addItems(["Follow seam normal", "Fixed",
                                        "Interpolated"])
        self.path_sequence = QComboBox()
        self.path_sequence.addItems(["Minimise travel", "Manual",
                                     "Heat balance"])
        for name, w in (("Orientation", self.path_orientation),
                        ("Sequence", self.path_sequence)):
            ll.addWidget(QLabel(name))
            ll.addWidget(w)
        self.path_avoid = QCheckBox("Avoid collisions")
        self.path_avoid.setChecked(True)
        self.path_avoid.setToolTip(
            "Collision avoidance needs the robot model — Part 2. "
            "In Part 1 this only affects the reach check.")
        ll.addWidget(self.path_avoid)
        self.path_margin = QSlider(Qt.Horizontal)
        self.path_margin.setRange(0, 30)
        self.path_margin.setValue(12)
        ll.addWidget(QLabel("Singularity margin (deg)"))
        ll.addWidget(self.path_margin)
        regen = QPushButton("Regenerate path")
        regen.setIcon(icon("rotate-ccw", color=ICON_ON_PRIMARY))
        regen.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        regen.setMinimumHeight(40)
        regen.setProperty("primary", True)
        regen.clicked.connect(self._regenerate_path)
        ll.addWidget(regen)
        ll.addStretch()

        centre, cl = self._panel("MOVES", None)
        self.moves_label = QLabel("No path yet")
        self.moves_label.setProperty("heading", True)
        cl.addWidget(self.moves_label)
        self.moves_table = QTableWidget(0, 6)
        self.moves_table.verticalHeader().setVisible(False)
        self.moves_table.setHorizontalHeaderLabels(
            ["#", "MOVE", "SEAM", "FROM X,Y,Z MM", "TO X,Y,Z MM", "DUR"])
        cl.addWidget(self.moves_table)
        cl.addStretch()

        right, rl = self._panel("WELD SEQUENCE", 300)
        self.seq_badge = QLabel("—")
        self.seq_badge.setProperty("badgeGrey", True)
        rl.addWidget(self.seq_badge)
        self.seq_list = QListWidget()
        rl.addWidget(self.seq_list)
        seq_btns = QHBoxLayout()
        up_btn = QPushButton("Up")
        up_btn.setIcon(icon("arrow-up"))
        up_btn.setIconSize(icon_qsize(SMALL_ICON_SIZE))
        up_btn.clicked.connect(lambda: self._move_sequence(-1))
        down_btn = QPushButton("Down")
        down_btn.setIcon(icon("arrow-down"))
        down_btn.setIconSize(icon_qsize(SMALL_ICON_SIZE))
        down_btn.clicked.connect(lambda: self._move_sequence(1))
        seq_btns.addWidget(up_btn)
        seq_btns.addWidget(down_btn)
        rl.addLayout(seq_btns)
        tiles = QHBoxLayout()
        self.tile_path = self._stat_tile("PATH LENGTH", "—")
        self.tile_cycle = self._stat_tile("CYCLE TIME", "—")
        tiles.addWidget(self.tile_path)
        tiles.addWidget(self.tile_cycle)
        rl.addLayout(tiles)
        tiles2 = QHBoxLayout()
        self.tile_waypoints = self._stat_tile("WAYPOINTS", "—")
        self.tile_arcon = self._stat_tile("ARC-ON", "—")
        tiles2.addWidget(self.tile_waypoints)
        tiles2.addWidget(self.tile_arcon)
        rl.addLayout(tiles2)
        rl.addStretch()
        return self._three_pane(left, centre, right)

    def _regenerate_path(self):
        self.controller.flow_set_path_strategy({
            "approach_mm": self.path_approach.value(),
            "retract_mm": self.path_retract.value(),
            "lead_in_mm": self.path_lead_in.value(),
            "lead_out_mm": self.path_lead_out.value(),
            "orientation": self.path_orientation.currentText(),
            "sequence": self.path_sequence.currentText(),
            "avoid_collisions": self.path_avoid.isChecked(),
            "singularity_margin_deg": self.path_margin.value(),
        })
        self.controller.generate_path()
        self.refresh()

    def _move_sequence(self, direction: int):
        item = self.seq_list.currentItem()
        if item is None:
            return
        weld_id = item.data(Qt.UserRole)
        self.controller.flow_move_sequence(weld_id, direction)
        self.refresh()

    @staticmethod
    def _fmt_xyz(p) -> str:
        return f"{p[0]:.0f},{p[1]:.0f},{p[2]:.0f}"

    def _refresh_path(self):
        c = self.controller
        strategy = c.flow_path_strategy()
        for spin, key in ((self.path_approach, "approach_mm"),
                          (self.path_retract, "retract_mm"),
                          (self.path_lead_in, "lead_in_mm"),
                          (self.path_lead_out, "lead_out_mm")):
            spin.blockSignals(True)
            spin.setValue(strategy[key])
            spin.blockSignals(False)
        self.path_orientation.blockSignals(True)
        self.path_orientation.setCurrentText(strategy["orientation"])
        self.path_orientation.blockSignals(False)
        self.path_sequence.blockSignals(True)
        self.path_sequence.setCurrentText(strategy["sequence"])
        self.path_sequence.blockSignals(False)
        self.path_avoid.blockSignals(True)
        self.path_avoid.setChecked(strategy["avoid_collisions"])
        self.path_avoid.blockSignals(False)
        self.path_margin.blockSignals(True)
        self.path_margin.setValue(int(strategy["singularity_margin_deg"]))
        self.path_margin.blockSignals(False)
        moves = c.flow_moves()
        totals = c.flow_totals()
        self.moves_label.setText(
            f"{len(moves)} moves · "
            f"{totals['waypoints'] if totals else 0} waypoints"
            if moves else "No path yet — select seams and Generate Path.")
        self.moves_table.setRowCount(len(moves))
        for i, m in enumerate(moves):
            for j, text in enumerate((
                    str(m["index"]), m["kind"].upper(), m["seam_id"],
                    self._fmt_xyz(m["from"]), self._fmt_xyz(m["to"]),
                    f"{m['duration_s']:.1f}s")):
                self.moves_table.setItem(i, j, QTableWidgetItem(text))
        seq = c.flow_sequence()
        self.seq_list.clear()
        for weld_id in seq:
            item = QListWidgetItem(weld_id)
            item.setData(Qt.UserRole, weld_id)
            self.seq_list.addItem(item)
        if moves and totals:
            self.seq_badge.setText("VALID")
            self._set_badge(self.seq_badge, "green")
            self.tile_path.layout().itemAt(1).widget().setText(
                f"{totals['path_length_mm']:.0f} mm")
            from ui.timeline import format_time

            self.tile_cycle.layout().itemAt(1).widget().setText(
                format_time(totals["cycle_time_s"]))
            self.tile_waypoints.layout().itemAt(1).widget().setText(
                str(totals["waypoints"]))
            self.tile_arcon.layout().itemAt(1).widget().setText(
                f"{totals['arc_on_pct']}%")
        else:
            self.seq_badge.setText("—")
            self._set_badge(self.seq_badge, "grey")

    # ==================================================================
    # Step 6 — Simulation
    # ==================================================================
    def _step_simulation(self) -> QWidget:
        centre, cl = self._panel("SIMULATION", None)
        self.sim_chip = QLabel("TCP —")
        self.sim_chip.setProperty("seamChip", True)
        cl.addWidget(self.sim_chip)
        cl.addWidget(self._note(
            "The preview plays in the Workspace viewport — the orange "
            "TCP marker follows the generated path and the timeline "
            "playhead advances. This is a path preview, not a physics "
            "simulation: no robot model, no collision checking."))
        play_row = QHBoxLayout()
        self.sim_play_btn = QPushButton("Simulate")
        self.sim_play_btn.setIcon(icon("play"))
        self.sim_play_btn.setIconSize(icon_qsize(TRANSPORT_ICON_SIZE))
        self.sim_play_btn.setMinimumHeight(44)
        self.sim_play_btn.clicked.connect(self.controller._start_playback)
        self.sim_reset_btn = QPushButton("Reset")
        self.sim_reset_btn.setIcon(icon("rotate-ccw"))
        self.sim_reset_btn.setIconSize(icon_qsize(TRANSPORT_ICON_SIZE))
        self.sim_reset_btn.setMinimumHeight(44)
        self.sim_reset_btn.clicked.connect(self.controller._reset_playback)
        play_row.addWidget(self.sim_play_btn)
        play_row.addWidget(self.sim_reset_btn)
        play_row.addStretch()
        cl.addLayout(play_row)
        cl.addStretch()

        right, rl = self._panel("LIVE DATA", 300)
        self.sim_badge = QLabel("PAUSED")
        self.sim_badge.setProperty("badgeGrey", True)
        rl.addWidget(self.sim_badge)
        tiles = QHBoxLayout()
        self.sim_elapsed = self._stat_tile("ELAPSED", "00:00.0")
        self.sim_done = self._stat_tile("WELDS DONE", "0/0")
        tiles.addWidget(self.sim_elapsed)
        tiles.addWidget(self.sim_done)
        rl.addLayout(tiles)
        tiles2 = QHBoxLayout()
        self.sim_seam = self._stat_tile("SEAM", "—")
        self.sim_move = self._stat_tile("MOVE", "—")
        tiles2.addWidget(self.sim_seam)
        tiles2.addWidget(self.sim_move)
        rl.addLayout(tiles2)
        rl.addWidget(self._section("JOINT ANGLES"))
        rl.addWidget(self._note(
            "Live joint telemetry needs the robot connection (Part 2)."))
        rl.addWidget(self._section("OPTIONS"))
        self.sim_trail = QCheckBox("Show trail")
        self.sim_trail.setChecked(True)
        self.sim_trail.toggled.connect(self.controller.set_trail_visible)
        self.sim_bead = QCheckBox("Weld bead")
        self.sim_bead.setChecked(True)
        self.sim_bead.toggled.connect(self._toggle_sim_bead)
        rl.addWidget(self.sim_trail)
        rl.addWidget(self.sim_bead)
        self.sim_camera = QComboBox()
        self.sim_camera.addItems(["Free orbit", "Follow TCP", "Top"])
        self.sim_camera.currentTextChanged.connect(self._sim_camera_changed)
        rl.addWidget(QLabel("Camera"))
        rl.addWidget(self.sim_camera)
        rl.addStretch()
        return self._two_pane(centre, right)

    def _two_pane(self, centre, right) -> QWidget:
        page = QWidget()
        layout = QHBoxLayout(page)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)
        layout.addWidget(centre, stretch=1)
        layout.addWidget(right)
        return page

    def _toggle_sim_bead(self, on: bool):
        if hasattr(self.controller, "_show_seams_action"):
            self.controller._show_seams_action.setChecked(on)
            self.controller._toggle_edge_visibility_all()

    def _sim_camera_changed(self, mode: str):
        c = self.controller
        c._camera_follow_tcp = (mode == "Follow TCP")
        if mode == "Top":
            c._view_top()

    def _refresh_simulation_live(self):
        if self._current != 5:
            return
        self._refresh_simulation()

    def _refresh_simulation(self):
        state = self.controller.flow_simulation_state()
        from ui.timeline import format_time

        self.sim_elapsed.layout().itemAt(1).widget().setText(
            format_time(state["elapsed_s"]))
        total_welds = len({m["seam_id"] for m in self.controller.flow_moves()
                           if m["kind"] == "weld"})
        self.sim_done.layout().itemAt(1).widget().setText(
            f"{state['welds_done']}/{total_welds}")
        self.sim_seam.layout().itemAt(1).widget().setText(state["seam"])
        self.sim_move.layout().itemAt(1).widget().setText(state["move"])
        tcp = state["tcp"]
        self.sim_chip.setText(
            f"TCP {tcp[0]:.1f}, {tcp[1]:.1f}, {tcp[2]:.1f} mm"
            if tcp else "TCP —")
        playing = state["playing"]
        self.sim_badge.setText("PLAYING" if playing else "PAUSED")
        self._set_badge(self.sim_badge, "green" if playing else "grey")
        self.sim_play_btn.setText("Pause" if playing else "Simulate")
        self.sim_play_btn.setIcon(icon("pause" if playing else "play"))

    # ==================================================================
    # Step 7 — Collision Detection
    # ==================================================================
    def _step_collision(self) -> QWidget:
        left, ll = self._panel("INTERFERENCE RESULTS", 300)
        rerun = QPushButton("Re-run check")
        rerun.setIcon(icon("rotate-ccw", color=ICON_ON_PRIMARY))
        rerun.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        rerun.setMinimumHeight(40)
        rerun.setProperty("primary", True)
        rerun.clicked.connect(self._refresh_collision)
        ll.addWidget(rerun)
        tiles = QHBoxLayout()
        self.col_errors = self._stat_tile("ERRORS", "0")
        self.col_warns = self._stat_tile("WARNINGS", "0")
        self.col_pass = self._stat_tile("PASSED", "0")
        for tile in (self.col_errors, self.col_warns, self.col_pass):
            tiles.addWidget(tile)
        ll.addLayout(tiles)
        self.col_table = QTableWidget(0, 3)
        self.col_table.verticalHeader().setVisible(False)
        self.col_table.setHorizontalHeaderLabels(["CHECK", "DISTANCE", "STATE"])
        ll.addWidget(self.col_table)
        ll.addWidget(self._section("SETTINGS"))
        self.col_margin = QSlider(Qt.Horizontal)
        self.col_margin.setRange(5, 200)
        self.col_margin.setValue(50)
        self.col_margin.valueChanged.connect(self._apply_col_margin)
        ll.addWidget(QLabel("Safety margin (mm)"))
        ll.addWidget(self.col_margin)
        self.col_cables = QCheckBox("Include cables")
        self.col_cables.setChecked(True)
        self.col_cables.setEnabled(False)
        self.col_cables.setToolTip("Cable checking needs the robot model — Part 2.")
        ll.addWidget(self.col_cables)
        ll.addWidget(self._note(
            "This is the Part 1 reachability check: each seam's start "
            "and end measured from the robot base. Real collision "
            "checking against fixtures and the workpiece needs the "
            "robot model and comes with Part 2."))
        ll.addStretch()

        centre, cl = self._panel("CLEARANCE", None)
        self.col_callouts = QLabel("—")
        self.col_callouts.setWordWrap(True)
        cl.addWidget(self.col_callouts)
        cl.addStretch()

        right, rl = self._panel("ISSUES", 300)
        self.col_issues = QListWidget()
        rl.addWidget(self.col_issues)
        rl.addWidget(self._section("SUGGESTED FIXES"))
        fix1 = QPushButton("Raise approach height by 20 mm")
        fix1.setIcon(icon("arrow-up"))
        fix1.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        fix1.setMinimumHeight(40)
        fix1.clicked.connect(self._fix_raise_approach)
        fix2 = QPushButton("Rotate torch work angle to 50 deg")
        fix2.setIcon(icon("angle"))
        fix2.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        fix2.setMinimumHeight(40)
        fix2.clicked.connect(self._fix_work_angle)
        fix3 = QPushButton("Insert via-point before W-05")
        fix3.setIcon(icon("map-pin"))
        fix3.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        fix3.setMinimumHeight(40)
        fix3.clicked.connect(lambda: self.controller._part2("Insert Via-Point"))
        for btn in (fix1, fix2, fix3):
            rl.addWidget(btn)
        rl.addStretch()
        return self._three_pane(left, centre, right)

    def _apply_col_margin(self, value: int):
        self.controller.set_reach_margin(value)
        self._refresh_collision()

    def _fix_raise_approach(self):
        strategy = self.controller.flow_path_strategy()
        self.controller.flow_set_path_strategy(
            {"approach_mm": strategy["approach_mm"] + 20.0})
        self.controller.generate_path(silent=True)
        self.refresh()

    def _fix_work_angle(self):
        self.controller.work_angle_spin.setValue(50.0)
        self.refresh()

    def _refresh_collision(self):
        c = self.controller
        results = c.flow_reach_results()
        errors = sum(1 for r in results if r["state"] == "FAIL")
        warns = sum(1 for r in results if r["state"] == "WARN")
        passed = sum(1 for r in results if r["state"] == "PASS")
        self.col_errors.layout().itemAt(1).widget().setText(str(errors))
        self.col_warns.layout().itemAt(1).widget().setText(str(warns))
        self.col_pass.layout().itemAt(1).widget().setText(str(passed))
        self.col_table.setRowCount(len(results))
        import math

        callouts = []
        self.col_issues.clear()
        for i, r in enumerate(results):
            edge = next((e for e in c.selected_edges if e.id == r["edge_id"]), None)
            dist = "—"
            if edge is not None:
                base = c._base
                d0 = math.dist(edge.start, base)
                d1 = math.dist(edge.end, base)
                dist = f"{min(d0, d1):.1f} mm from base"
            for j, text in enumerate((f"{r['weld_id']} reach", dist, r["state"])):
                self.col_table.setItem(i, j, QTableWidgetItem(text))
            if r["state"] != "PASS":
                self.col_issues.addItem(
                    f"{r['weld_id']} — {'start' if not r['start_reachable'] else 'end'} "
                    f"out of reach ({dist})")
                callouts.append(f"{r['weld_id']} {r['state']} — {dist}")
        self.col_callouts.setText(
            "\n".join(callouts) if callouts
            else "All selected seams are within reach of the UR12e base.")

    # ==================================================================
    # Step 8 — Robot Deployment
    # ==================================================================
    def _step_deployment(self) -> QWidget:
        left, ll = self._panel("CONTROLLER", 300)
        badge = QLabel("OFFLINE")
        badge.setProperty("badgeGrey", True)
        ll.addWidget(badge)
        ll.addWidget(self._note(
            "No controller is connected. Deployment needs the ROS 2 "
            "UR driver in Part 2."))
        self.deploy_robot = QComboBox()
        self.deploy_robot.addItems(["UR12e, Cell 02"])
        ll.addWidget(QLabel("Robot"))
        ll.addWidget(self.deploy_robot)
        ll.addWidget(QLabel("Address —"))
        self.deploy_proto = QComboBox()
        self.deploy_proto.addItems(["RTDE / Dashboard"])
        self.deploy_proto.setEnabled(False)
        ll.addWidget(QLabel("Protocol"))
        ll.addWidget(self.deploy_proto)
        ll.addWidget(QLabel("Firmware —"))
        test_btn = QPushButton("Test connection")
        test_btn.setIcon(icon("circle-dot"))
        test_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        test_btn.setMinimumHeight(40)
        test_btn.clicked.connect(lambda: self.controller._part2("Test Connection"))
        ll.addWidget(test_btn)
        ll.addWidget(self._section("PRE-FLIGHT"))
        self.preflight_label = QLabel("—")
        self.preflight_label.setWordWrap(True)
        ll.addWidget(self.preflight_label)
        ll.addStretch()

        centre, cl = self._panel("PROGRAM", None)
        self.script_editor = QPlainTextEdit()
        self.script_editor.setReadOnly(True)
        self.script_editor.setFont(QFont("Consolas", 10))
        cl.addWidget(self.script_editor, stretch=1)
        export_btn = QPushButton("Export file")
        export_btn.setIcon(icon("download"))
        export_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        export_btn.setMinimumHeight(40)
        export_btn.clicked.connect(self.controller.export_robot_program)
        cl.addWidget(export_btn)

        right, rl = self._panel("DEPLOYMENT", 300)
        for i, step in enumerate(("Post-process program",
                                  "Validate joint limits",
                                  "Safety zones check",
                                  "Transfer to controller",
                                  "Dry run (reduced speed)"), start=1):
            rl.addWidget(QLabel(f"{i}. {step} — pending"))
        self.deploy_progress = QProgressBar()
        self.deploy_progress.setRange(0, 100)
        self.deploy_progress.setValue(0)
        self.deploy_progress.setFormat("Ready")
        rl.addWidget(self.deploy_progress)
        self.deploy_confirm = QCheckBox(
            "I confirm the work cell is clear and E-stop is within reach.")
        self.deploy_confirm.toggled.connect(self._deploy_confirm_changed)
        rl.addWidget(self.deploy_confirm)
        self.deploy_button = QPushButton("Deploy to robot")
        self.deploy_button.setIcon(icon("rocket", color=ICON_ON_PRIMARY))
        self.deploy_button.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        self.deploy_button.setMinimumHeight(40)
        self.deploy_button.setProperty("primary", True)
        self.deploy_button.setEnabled(False)
        self.deploy_button.clicked.connect(
            lambda: self.controller._part2("Deploy to Robot"))
        rl.addWidget(self.deploy_button)
        rl.addStretch()
        return self._three_pane(left, centre, right)

    def _deploy_confirm_changed(self, checked: bool):
        self.controller.flow_set_operator_certified(checked)
        self.deploy_button.setEnabled(checked)
        self._refresh_deployment()

    def _refresh_deployment(self):
        state = self.controller.flow_deployment_state()
        lines = [
            f"{'Done' if state['sim_done'] else 'Pending'}: Simulation completed",
            f"{state['collision_open']} open collision issue(s)"
            if state['collision_open'] else "Done: Reach check passed",
            f"{'Done' if state['params_ok'] else 'Open'}: Weld parameters approved",
            f"{'Done' if state['operator_certified'] else 'Pending'}: Operator certified",
        ]
        self.preflight_label.setText("\n".join(lines))
        self.deploy_confirm.blockSignals(True)
        self.deploy_confirm.setChecked(state["operator_certified"])
        self.deploy_confirm.blockSignals(False)
        self.deploy_button.setEnabled(state["operator_certified"])
        try:
            self.script_editor.setPlainText(self.controller.flow_urscript())
        except Exception:
            pass
