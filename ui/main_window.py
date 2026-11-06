"""WeldOS main window — the FRONTEND, Fusion 360-style.

Layout, like Fusion 360 (see the screenshot Anirudh shared):
  Top     — document tab (file name, + for new) + ribbon tabs
            SOLID | SURFACE | SHEET METAL | ASSEMBLE | TOOLS, with
            ribbon groups underneath: CREATE | MODIFY | CONSTRUCT |
            INSPECT | SELECT | EXPORT
  Left    — Browser tree: Document Settings, Named Views, Origin,
            Joints, Bodies, Sketches, Construction, Edges (with a
            visibility eye per edge), Selected Edges
  Centre  — 3D viewport (PyVista), with a ViewCube (Top/Front/
            Right/Iso) top-right and a hint bar underneath
  Right   — Properties tabs: Edges | Move | Weld | Robot
  Bottom  — Timeline: transport buttons + clickable steps
            Import -> Select Edges -> Sample 2 mm -> Export CSV

HOW EDGE SELECTION WORKS (fixed 2026-11-06, see cad/picking.py):
  The old UI used plotter.enable_point_picking(callback,
  left_clicking=True, use_picker=True). With use_picker=True
  PyVista calls the callback as callback(point, picker) — two
  arguments — but our callback took one, so every click raised
  TypeError inside PyVista's try_callback, which swallows
  exceptions: clicks silently did nothing and no edge could ever
  be selected. That call is gone. Picking is now screen-space:
  edges are projected to display pixels and the nearest segment
  within 12 px wins. Hover and click use the same pick, so what
  you see highlighted is what a click selects.

  Interaction (from the user's 2026-11-06 brief):
  * Move mouse (no buttons): edge under cursor highlights orange.
  * Click an edge: toggles it selected (red). Click more edges
    to multi-select; click a selected edge again to deselect.
  * Ctrl + left-drag: orbit / rotate (VTK trackball camera).
  * Ctrl + right-drag: pan / move the model (grab-style).
  * Scroll: zoom. Right-click: context menu.
  * Plain left-drag (no Ctrl): nothing — it must not orbit,
    or a click would spin the model instead of selecting.
  A Qt event filter on the viewport decides all of this via
  cad.picking.ViewportInteraction, before VTK ever sees the
  event. Select mode can be switched off in the ribbon; then
  left-drag orbits again and clicking selects nothing.

The window never does CAD maths, weld logic, or robot motion
itself: it calls cad/ (backend), weld/ (torch), robot/ (motion).
"""
import traceback
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QComboBox, QDialog, QDoubleSpinBox, QFileDialog,
    QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMenu, QMessageBox, QPushButton,
    QSplitter, QStackedWidget, QTabWidget, QTreeWidget,
    QTreeWidgetItem, QVBoxLayout, QWidget,
)

from cad.geometry import transform_edge, transform_point
from cad.loader import load_cad
from cad.picking import (
    ViewportInteraction, pan_shift, pick_edge_on_screen,
    project_edges_to_screen,
)
from cad.view import edge_to_lines_array, vertices_faces_to_pyvista
from core.exporter import export_edge_points, export_job
from core.job import JobRunner, WeldJob
from core.models import Seam
from robot.driver import SimulatedRobotDriver
from robot.kinematics import check_edge_reachable
from ui.theme import FUSION_QSS
from weld.parameters import WeldParameters
from weld.torch import TorchController

EDGE_COLOR_NORMAL = "#0696d7"
EDGE_COLOR_SELECTED = "#d40000"
EDGE_COLOR_HOVER = "#ff8c00"
EDGE_WIDTH_NORMAL = 2
EDGE_WIDTH_SELECTED = 5
EDGE_WIDTH_HOVER = 6


def _hex_to_rgb(hex_color: str):
    """'#ff8c00' -> (1.0, 0.55, 0.0) for VTK actor properties."""
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("WeldOS — Part 1  (Fusion-style UI)")
        self.resize(1400, 900)
        self.setStyleSheet(FUSION_QSS)
        self.setAcceptDrops(True)
        self.current_file: Path | None = None
        self.current_mesh = None
        self.current_kind = ""
        self.display_vertices = None
        self.display_faces = None
        self.all_edges: list = []
        self.selected_edges: list = []
        self.sampled_points: list = []
        self.sampled_points_count = 0
        self._updating_edge_list = False
        self._select_mode = True
        self._hover_edge = None
        self._hidden_edge_ids: set = set()
        self._model_visible = True
        self._interaction = ViewportInteraction()
        self._build_ribbon()
        self._build_ui()
        self._build_menus()
        self._set_timeline_step(0)
        self.statusBar().showMessage(self._default_status())
        self._shortcut_s = QShortcut(QKeySequence("s"), self)
        self._shortcut_s.activated.connect(self._show_shortcuts)
        self._shortcut_f = QShortcut(QKeySequence("f"), self)
        self._shortcut_f.activated.connect(self._fit_view)

    # -- drag and drop --------------------------------------------------
    def dragEnterEvent(self, event):
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event):
        for url in event.mimeData().urls():
            path = Path(url.toLocalFile())
            if path.suffix.lower() in (".stl", ".step", ".stp", ".iges", ".igs"):
                self._load_file(path)
                return
        QMessageBox.warning(self, "Not a CAD file",
                            "Drop an STL, STEP or IGES file.")

    # ==================================================================
    # Viewport mouse handling — the edge-selection fix.
    # A Qt event filter on the plotter decides what every mouse
    # event means BEFORE VTK sees it (see cad/picking.py).
    # ==================================================================
    def eventFilter(self, obj, event):
        if obj is not getattr(self, "plotter", None):
            return super().eventFilter(obj, event)
        etype = event.type()
        if etype == QEvent.MouseButtonPress:
            self._set_hover_edge(None)
            button = self._qt_button(event.button())
            if button is None:
                return False
            ctrl = bool(event.modifiers() & Qt.ControlModifier)
            if button == "left" and not ctrl and not self._select_mode:
                return False  # Select off: let VTK orbit.
            action = self._interaction.press(
                event.position().x(), event.position().y(), ctrl, button)
            return action in ("swallow", "pan")
        if etype == QEvent.MouseMove:
            buttons = set()
            held = event.buttons()
            if held & Qt.LeftButton:
                buttons.add("left")
            if held & Qt.RightButton:
                buttons.add("right")
            if held & Qt.MiddleButton:
                buttons.add("middle")
            ctrl = bool(event.modifiers() & Qt.ControlModifier)
            action, data = self._interaction.move(
                event.position().x(), event.position().y(), ctrl, buttons)
            if action == "orbit":
                return False  # VTK orbits on Ctrl+left-drag.
            if action == "pan":
                dx, dy = data
                self._pan_by(dx, dy)
                return True
            if action == "hover":
                self._hover_at(data[0], data[1])
                return False
            if action == "swallow":
                return True  # Plain left-drag: do NOT orbit.
            return False
        if etype == QEvent.MouseButtonRelease:
            button = self._qt_button(event.button())
            if button is None:
                return False
            ctrl = bool(event.modifiers() & Qt.ControlModifier)
            action, data = self._interaction.release(
                event.position().x(), event.position().y(), ctrl, button)
            if action == "click-select":
                self._pick_at(data[0], data[1])
                return True
            if action == "context-menu":
                self._show_viewport_menu(event.globalPosition().toPoint())
                return True
            if button == "left" and ctrl:
                return False  # end of a Ctrl orbit: VTK finishes it
            return True  # swallow drag-ends / Ctrl-pan release
        if etype == QEvent.MouseButtonDblClick:
            if event.button() == Qt.LeftButton:
                return True
            return False
        if etype == QEvent.Leave:
            self._interaction.cancel()
            self._set_hover_edge(None)
            self.statusBar().showMessage(self._default_status())
            return False
        return super().eventFilter(obj, event)

    @staticmethod
    def _qt_button(button):
        if button == Qt.LeftButton:
            return "left"
        if button == Qt.RightButton:
            return "right"
        if button == Qt.MiddleButton:
            return "middle"
        return None

    # -- screen-space picking ------------------------------------------
    def _display_scale(self):
        """Qt logical px -> VTK display px (handles HiDPI scaling)."""
        try:
            rw_w, rw_h = self.plotter.render_window.GetSize()
            w, h = max(self.plotter.width(), 1), max(self.plotter.height(), 1)
            if rw_w > 0 and rw_h > 0:
                return rw_w / w, rw_h / h, rw_h
        except Exception:
            pass
        return 1.0, 1.0, max(self.plotter.height(), 1)

    def _qt_to_display(self, x, y):
        sx, sy, _rh = self._display_scale()
        h = max(self.plotter.height(), 1)
        return (x * sx, (h - y) * sy)

    def _project_edges(self):
        """Visible edges projected to display pixels (Qt-style coords)."""
        if self.display_vertices is None or not self.all_edges:
            return []
        _sx, _sy, rw_h = self._display_scale()
        visible = [e for e in self.all_edges
                   if e.id not in self._hidden_edge_ids and self._model_visible]
        return project_edges_to_screen(self.plotter.renderer, visible, rw_h)

    def _pick_at(self, x, y):
        """Click at Qt coords (x, y): toggle the edge under the cursor."""
        if not self._select_mode:
            return
        if not self.all_edges:
            self.pick_label.setText("Import a CAD model first.")
            return
        dx, dy = self._qt_to_display(x, y)
        sx, _sy, _rh = self._display_scale()
        tolerance = 12.0 * max(sx, 1.0)
        edge, dist, _pt = pick_edge_on_screen(
            self._project_edges(), dx, dy, tolerance_px=tolerance)
        if edge is None:
            self.pick_label.setText(
                "No edge under that click — move closer to a blue edge "
                "line, or tick it in the Edges list.")
            self.statusBar().showMessage(
                "No edge near that click — try the Edges list.")
            return
        self.pick_label.setText(
            f"Clicked {edge.id} ({dist:.0f} px away) — "
            f"{edge.length_mm:.1f} mm long.")
        self._toggle_edge(edge)

    def _hover_at(self, x, y):
        """Mouse move with no buttons: highlight the edge under it."""
        if not self._select_mode or not self.all_edges:
            self._set_hover_edge(None)
            return
        dx, dy = self._qt_to_display(x, y)
        sx, _sy, _rh = self._display_scale()
        tolerance = 12.0 * max(sx, 1.0)
        edge, _dist, _pt = pick_edge_on_screen(
            self._project_edges(), dx, dy, tolerance_px=tolerance)
        self._set_hover_edge(edge)
        if edge is not None:
            self.statusBar().showMessage(
                f"{edge.id} — {edge.length_mm:.1f} mm — click to select")
        else:
            self.statusBar().showMessage(self._default_status())

    def _set_hover_edge(self, edge):
        if edge is self._hover_edge:
            return
        old = self._hover_edge
        self._hover_edge = edge
        if old is not None:
            self._apply_edge_style(old)
        if edge is not None:
            self._apply_edge_style(edge, hovered=True)
        if old is not None or edge is not None:
            self._render()

    def _apply_edge_style(self, edge, hovered=False):
        """Colour/width one edge actor in place — no full redraw."""
        colour = EDGE_COLOR_HOVER if hovered else (
            EDGE_COLOR_SELECTED if edge in self.selected_edges
            else EDGE_COLOR_NORMAL)
        width = EDGE_WIDTH_HOVER if hovered else (
            EDGE_WIDTH_SELECTED if edge in self.selected_edges
            else EDGE_WIDTH_NORMAL)
        actor = None
        try:
            actor = self.plotter.actors.get(f"edge-{edge.id}")
        except Exception:
            actor = None
        if actor is not None:
            try:
                actor.GetProperty().SetColor(*_hex_to_rgb(colour))
                actor.GetProperty().SetLineWidth(width)
                return
            except Exception:
                pass
        # Fallback: re-add just this edge's lines with the new style.
        try:
            self.plotter.remove_actor(f"edge-{edge.id}")
        except Exception:
            pass
        lines = edge_to_lines_array(edge)
        if len(lines):
            self.plotter.add_lines(lines, name=f"edge-{edge.id}",
                                   color=colour, width=width)

    def _render(self):
        try:
            self.plotter.render()
        except Exception:
            pass

    def _pan_by(self, dx_px, dy_px):
        """Ctrl + right-drag pan: move camera so model follows cursor."""
        try:
            camera = self.plotter.renderer.GetActiveCamera()
            pos = list(camera.GetPosition())
            foc = list(camera.GetFocalPoint())
            up = list(camera.GetViewUp())
            distance = camera.GetDistance()
        except Exception:
            return
        new_pos, new_foc = pan_shift(pos, foc, up, dx_px, dy_px, distance)
        try:
            camera.SetPosition(*new_pos)
            camera.SetFocalPoint(*new_foc)
        except Exception:
            return
        self._set_hover_edge(None)
        self._render()

    # -- ribbon (Fusion-style, top) -------------------------------------
    def _ribbon_button(self, text, slot, checkable=False, checked=False):
        btn = QPushButton(text)
        btn.setProperty("ribbonButton", True)
        btn.setMinimumWidth(64)
        btn.setMinimumHeight(52)
        if checkable:
            btn.setCheckable(True)
            btn.setChecked(checked)
            btn.toggled.connect(slot)
        else:
            btn.clicked.connect(slot)
        return btn

    def _ribbon_group(self, title, buttons):
        frame = QFrame()
        frame.setProperty("ribbonGroup", True)
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(4, 4, 4, 2)
        layout.setSpacing(2)
        row = QHBoxLayout()
        row.setSpacing(4)
        for btn in buttons:
            row.addWidget(btn)
        row.addStretch()
        layout.addLayout(row)
        label = QLabel(title)
        label.setProperty("ribbonGroupLabel", True)
        label.setAlignment(Qt.AlignCenter)
        layout.addWidget(label)
        return frame

    def _build_ribbon(self):
        ribbon = QWidget()
        ribbon.setProperty("ribbon", True)
        layout = QVBoxLayout(ribbon)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        # Document tab bar — like Fusion's file tab row.
        doc_bar = QHBoxLayout()
        doc_bar.setContentsMargins(6, 4, 6, 2)
        doc_bar.setSpacing(6)
        doc_bar.addWidget(QLabel("📄"))
        self.doc_label = QLabel("Untitled")
        self.doc_label.setProperty("docTab", True)
        doc_bar.addWidget(self.doc_label)
        new_btn = QPushButton("＋")
        new_btn.setToolTip("New document — clear the current model")
        new_btn.clicked.connect(self._new_document)
        doc_bar.addWidget(new_btn)
        doc_bar.addStretch()
        doc_bar.addWidget(QLabel("Anirudh"))
        doc_bar.addWidget(QLabel("WeldOS Part 1"))
        layout.addLayout(doc_bar)
        # Ribbon tabs: SOLID | SURFACE | SHEET METAL | ASSEMBLE | TOOLS
        tab_row = QHBoxLayout()
        tab_row.setContentsMargins(6, 0, 6, 0)
        tab_row.setSpacing(2)
        design = QLabel("DESIGN ▾")
        design.setProperty("designLabel", True)
        tab_row.addWidget(design)
        self._ribbon_tabs = QButtonGroup(self)
        self._ribbon_tab_buttons = {}
        self.ribbon_stack = QStackedWidget()
        for i, name in enumerate(("SOLID", "SURFACE", "SHEET METAL",
                                  "ASSEMBLE", "TOOLS")):
            btn = QPushButton(name)
            btn.setProperty("ribbonTab", True)
            btn.setCheckable(True)
            btn.setChecked(i == 0)
            self._ribbon_tabs.addButton(btn, i)
            self._ribbon_tab_buttons[name] = btn
            btn.clicked.connect(
                lambda _checked, n=name: self._show_ribbon_tab(n))
            tab_row.addWidget(btn)
        tab_row.addStretch()
        layout.addLayout(tab_row)
        # Ribbon groups (SOLID page has the real tools).
        solid = QWidget()
        solid_row = QHBoxLayout(solid)
        solid_row.setContentsMargins(6, 4, 6, 4)
        solid_row.setSpacing(6)
        solid_row.addWidget(self._ribbon_group("CREATE", [
            self._ribbon_button("📂\nImport CAD", self.open_cad),
            self._ribbon_button("🧩\nLoad Sample", self.load_sample_model),
            self._ribbon_button("⌨\nShortcuts", self._show_shortcuts),
        ]))
        solid_row.addWidget(self._ribbon_group("MODIFY", [
            self._ribbon_button("↔\nMove Model", self._focus_move_tab),
            self._ribbon_button("📏\nMeasure", self._measure_selected),
        ]))
        solid_row.addWidget(self._ribbon_group("CONSTRUCT", [
            self._ribbon_button("⤢\nFit View", self._fit_view),
            self._ribbon_button("🧊\nIso View", self._view_iso),
        ]))
        solid_row.addWidget(self._ribbon_group("INSPECT", [
            self._ribbon_button("📏\nMeasure", self._measure_selected),
            self._ribbon_button("🤖\nCheck Reach", self._check_reach),
        ]))
        self.select_button = self._ribbon_button(
            "⬢\nSelect Edges", self._set_select_mode,
            checkable=True, checked=True)
        solid_row.addWidget(self._ribbon_group("SELECT", [
            self.select_button,
            self._ribbon_button("☑\nSelect All", self._select_all_edges),
            self._ribbon_button("✕\nClear", self._clear_selection),
        ]))
        solid_row.addWidget(self._ribbon_group("EXPORT", [
            self._ribbon_button("⬇\nExport CSV", self.export_edge_csv),
            self._ribbon_button("⬇\nExport Job", self.export_current_job),
        ]))
        solid_row.addStretch()
        self.ribbon_stack.addWidget(solid)
        for name in ("SURFACE", "SHEET METAL", "ASSEMBLE", "TOOLS"):
            page = QLabel(
                f"{name} tools are not part of WeldOS Part 1.\n"
                "Part 1 is CAD import, edge selection and CSV export.\n"
                "Surfacing and robot tools come with Part 2 (ROS 2 / UR12e).")
            page.setAlignment(Qt.AlignCenter)
            page.setProperty("ribbonPlaceholder", True)
            self.ribbon_stack.addWidget(page)
        layout.addWidget(self.ribbon_stack)
        self.ribbon = ribbon

    def _show_ribbon_tab(self, name):
        order = ("SOLID", "SURFACE", "SHEET METAL", "ASSEMBLE", "TOOLS")
        self.ribbon_stack.setCurrentIndex(order.index(name))
        if name != "SOLID":
            self.statusBar().showMessage(
                f"{name} tools are not in Part 1 — staying on the SOLID tools.")

    def _set_select_mode(self, on: bool):
        self._select_mode = on
        if getattr(self, "select_button", None) is not None:
            self.select_button.setChecked(on)
        self.statusBar().showMessage(
            "Select mode ON — hover an edge to highlight it, click to select it. "
            "Ctrl+left-drag rotates, Ctrl+right-drag moves the model."
            if on else "Select mode OFF — left-drag orbits the model. "
                      "Use the Edges list to select.")
        if not on:
            self._set_hover_edge(None)

    # -- main layout ----------------------------------------------------
    def _build_ui(self):
        splitter = QSplitter()
        splitter.addWidget(self._build_browser())
        splitter.addWidget(self._build_viewport())
        splitter.addWidget(self._build_properties())
        splitter.setSizes([260, 800, 340])
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.ribbon)
        layout.addWidget(splitter)
        layout.addWidget(self._build_timeline())
        self.setCentralWidget(central)

    def _build_browser(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        label = QLabel("Browser")
        label.setProperty("heading", True)
        layout.addWidget(label)
        self.browser = QTreeWidget()
        self.browser.setHeaderHidden(True)
        self.browser.setColumnCount(2)
        self.browser.setColumnWidth(1, 30)
        self.browser_root = QTreeWidgetItem(self.browser, ["WeldOS"])
        self.browser_root.setData(0, Qt.UserRole, ("root", ""))
        self.browser_root.setExpanded(True)
        self.browser.itemClicked.connect(self._on_browser_clicked)
        layout.addWidget(self.browser)
        self._refresh_browser()
        return panel

    def _browser_item(self, parent, text, data=None, eye=None):
        item = QTreeWidgetItem(parent, [text])
        if data is not None:
            item.setData(0, Qt.UserRole, data)
        if eye is not None:
            item.setText(1, eye)
            item.setData(1, Qt.UserRole, data)
        return item

    def _refresh_browser(self):
        if not hasattr(self, "browser"):
            return
        root = self.browser_root
        while root.childCount():
            root.takeChild(0)
        name = self.current_file.name if self.current_file else "WeldOS"
        root.setText(0, name)
        self._browser_item(root, "Document Settings", ("info", "Document Settings"))
        views = self._browser_item(root, "Named Views", ("info", "Named Views"))
        for view_name, view in (("Top", "top"), ("Front", "front"),
                                ("Right", "right"), ("Isometric", "iso")):
            self._browser_item(views, view_name, ("view", view))
        origin = self._browser_item(root, "Origin", ("info", "Origin"))
        for label, view in (("X Axis", "right"), ("Y Axis", "front"),
                            ("Z Axis", "top"), ("XY Plane", "top"),
                            ("XZ Plane", "front"), ("YZ Plane", "right")):
            self._browser_item(origin, label, ("view", view))
        self._browser_item(root, "Joints", ("info", "Joints — none in Part 1"))
        bodies = self._browser_item(root, "Bodies", ("info", "Bodies"))
        if self.current_file:
            eye = "👁" if self._model_visible else "—"
            self._browser_item(bodies, self.current_file.name,
                               ("eye-body", ""), eye=eye)
        else:
            self._browser_item(bodies, "— no model loaded —",
                               ("info", "No model loaded"))
        self._browser_item(root, "Sketches", ("info", "Sketches — none yet"))
        self._browser_item(root, "Construction",
                           ("info", "Construction — none yet"))
        edges = self._browser_item(root, "Edges", ("info", "Edges"))
        for edge in self.all_edges:
            eye = "—" if edge.id in self._hidden_edge_ids else "👁"
            self._browser_item(
                edges, f"{edge.id} — {edge.length_mm:.1f} mm",
                ("edge", edge.id), eye=eye)
        selected = self._browser_item(root, "Selected Edges",
                                      ("info", "Selected Edges"))
        for edge in self.selected_edges:
            self._browser_item(
                selected, f"{edge.id} — {edge.length_mm:.1f} mm",
                ("edge", edge.id))
        root.setExpanded(True)
        edges.setExpanded(True)
        selected.setExpanded(True)

    def _on_browser_clicked(self, item, column):
        data = item.data(column, Qt.UserRole) or item.data(0, Qt.UserRole)
        if not data:
            return
        kind, value = data
        if column == 1 and kind == "edge":
            self._toggle_edge_visibility(value)
            return
        if kind == "eye-body":
            self._model_visible = not self._model_visible
            self._apply_visibility()
            self._refresh_browser()
            return
        if kind == "edge":
            edge = next((e for e in self.all_edges if e.id == value), None)
            if edge:
                self._toggle_edge(edge)
            return
        if kind == "view":
            {"top": self._view_top, "front": self._view_front,
             "right": self._view_right, "iso": self._view_iso}[value]()
            return
        if kind == "info":
            self.statusBar().showMessage(value)

    def _toggle_edge_visibility(self, edge_id):
        if edge_id in self._hidden_edge_ids:
            self._hidden_edge_ids.discard(edge_id)
        else:
            self._hidden_edge_ids.add(edge_id)
            if self._hover_edge is not None and self._hover_edge.id == edge_id:
                self._set_hover_edge(None)
        self._apply_visibility()
        self._refresh_browser()

    def _apply_visibility(self):
        if not hasattr(self, "plotter"):
            return
        try:
            actors = self.plotter.actors
        except Exception:
            return
        model = actors.get("model") if hasattr(actors, "get") else None
        if model is not None:
            try:
                model.SetVisibility(1 if self._model_visible else 0)
            except Exception:
                pass
        for edge in self.all_edges:
            actor = actors.get(f"edge-{edge.id}") if hasattr(actors, "get") else None
            if actor is not None:
                try:
                    visible = (edge.id not in self._hidden_edge_ids
                               and self._model_visible)
                    actor.SetVisibility(1 if visible else 0)
                except Exception:
                    pass
        self._render()

    def _build_viewport(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        # ViewCube — top-right, like Fusion's cube.
        cube_row = QHBoxLayout()
        cube_row.setContentsMargins(0, 2, 2, 2)
        cube_row.addStretch()
        cube = QFrame()
        cube.setProperty("viewCube", True)
        cube_layout = QGridLayout(cube)
        cube_layout.setContentsMargins(6, 4, 6, 4)
        cube_layout.setSpacing(2)
        cube_layout.addWidget(QLabel("ViewCube"), 0, 0, 1, 2,
                              alignment=Qt.AlignCenter)
        for (row, col), (name, fn) in {
                (1, 0): ("Top", self._view_top),
                (1, 1): ("Front", self._view_front),
                (2, 0): ("Right", self._view_right),
                (2, 1): ("Iso", self._view_iso),
        }.items():
            btn = QPushButton(name)
            btn.clicked.connect(fn)
            cube_layout.addWidget(btn, row, col)
        cube_row.addWidget(cube)
        layout.addLayout(cube_row)
        from pyvistaqt import QtInteractor

        self.plotter = QtInteractor(self)
        self.plotter.set_background("#e8e8e8")
        self.plotter.setMouseTracking(True)
        self.plotter.installEventFilter(self)
        self.plotter.add_text("Import a CAD model to begin\n"
                              "Or: Load Sample (two plates, 200 mm joint)",
                              position="upper_left", font_size=10)
        layout.addWidget(self.plotter, stretch=1)
        hint = QLabel("Hover an edge to highlight it  •  Click to select (click again to deselect)  •  "
                      "Ctrl+left-drag: rotate  •  Ctrl+right-drag: move  •  Scroll: zoom  •  "
                      "Right-click: menu")
        hint.setProperty("hint", True)
        hint.setWordWrap(True)
        layout.addWidget(hint)
        return panel

    def _build_properties(self) -> QWidget:
        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_edges_tab(), "Edges")
        self.tabs.addTab(self._build_move_tab(), "Move")
        self.tabs.addTab(self._build_weld_tab(), "Weld")
        self.tabs.addTab(self._build_robot_tab(), "Robot")
        return self.tabs

    def _build_edges_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        label = QLabel("Edges — hover in the viewport, or tick a box")
        label.setProperty("heading", True)
        layout.addWidget(label)
        self.edge_list = QListWidget()
        self.edge_list.itemClicked.connect(self._on_edge_list_clicked)
        self.edge_list.itemChanged.connect(self._on_edge_list_changed)
        layout.addWidget(self.edge_list)
        btn_row = QHBoxLayout()
        select_all = QPushButton("Select All")
        select_all.clicked.connect(self._select_all_edges)
        clear_btn = QPushButton("Clear")
        clear_btn.clicked.connect(self._clear_selection)
        btn_row.addWidget(select_all)
        btn_row.addWidget(clear_btn)
        layout.addLayout(btn_row)
        self.selected_label = QLabel("No edges selected.")
        self.selected_label.setWordWrap(True)
        layout.addWidget(self.selected_label)
        self.pick_label = QLabel("")
        self.pick_label.setWordWrap(True)
        layout.addWidget(self.pick_label)
        layout.addWidget(QLabel("Sample step"))
        self.step_spin = QDoubleSpinBox()
        self.step_spin.setRange(0.5, 20.0)
        self.step_spin.setValue(2.0)
        self.step_spin.setSuffix(" mm")
        layout.addWidget(self.step_spin)
        preview_btn = QPushButton("Preview points (every 2 mm)")
        preview_btn.clicked.connect(self.preview_points)
        layout.addWidget(preview_btn)
        self.points_label = QLabel("0 sample points.")
        layout.addWidget(self.points_label)
        export_btn = QPushButton("Export edge points CSV…")
        export_btn.setProperty("primary", True)
        export_btn.clicked.connect(self.export_edge_csv)
        layout.addWidget(export_btn)
        layout.addStretch()
        return tab

    def _build_move_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        label = QLabel("Move model — translate / rotate, then Apply")
        label.setProperty("heading", True)
        layout.addWidget(label)
        self.tx = QDoubleSpinBox(); self.tx.setRange(-1000, 1000); self.tx.setSuffix(" mm")
        self.ty = QDoubleSpinBox(); self.ty.setRange(-1000, 1000); self.ty.setSuffix(" mm")
        self.tz = QDoubleSpinBox(); self.tz.setRange(-1000, 1000); self.tz.setSuffix(" mm")
        for name, spin in (("Translate X", self.tx), ("Translate Y", self.ty),
                           ("Translate Z", self.tz)):
            layout.addWidget(QLabel(name)); layout.addWidget(spin)
        self.rx = QDoubleSpinBox(); self.rx.setRange(-180, 180); self.rx.setSuffix(" °")
        self.ry = QDoubleSpinBox(); self.ry.setRange(-180, 180); self.ry.setSuffix(" °")
        self.rz = QDoubleSpinBox(); self.rz.setRange(-180, 180); self.rz.setSuffix(" °")
        for name, spin in (("Rotate X", self.rx), ("Rotate Y", self.ry),
                           ("Rotate Z", self.rz)):
            layout.addWidget(QLabel(name)); layout.addWidget(spin)
        apply_btn = QPushButton("Apply move")
        apply_btn.clicked.connect(self.apply_move)
        layout.addWidget(apply_btn)
        reset_btn = QPushButton("Reset move")
        reset_btn.clicked.connect(self.reset_move)
        layout.addWidget(reset_btn)
        layout.addStretch()
        return tab

    def _build_weld_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        label = QLabel("Weld — torch (weld/)")
        label.setProperty("heading", True)
        layout.addWidget(label)
        self.process_box = QComboBox()
        self.process_box.addItems(["MIG", "TIG"])
        layout.addWidget(self.process_box)
        self.current_spin = QDoubleSpinBox()
        self.current_spin.setRange(20, 400); self.current_spin.setValue(180)
        self.current_spin.setSuffix(" A")
        self.voltage_spin = QDoubleSpinBox()
        self.voltage_spin.setRange(10, 40); self.voltage_spin.setValue(22)
        self.voltage_spin.setSuffix(" V")
        self.wire_spin = QDoubleSpinBox()
        self.wire_spin.setRange(1, 20); self.wire_spin.setValue(8)
        self.wire_spin.setSuffix(" m/min")
        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(1, 20); self.speed_spin.setValue(6)
        self.speed_spin.setSuffix(" mm/s")
        for name, spin in (("Current", self.current_spin), ("Voltage", self.voltage_spin),
                           ("Wire feed", self.wire_spin), ("Travel speed", self.speed_spin)):
            layout.addWidget(QLabel(name)); layout.addWidget(spin)
        layout.addStretch()
        return tab

    def _build_robot_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        label = QLabel("Robot — motion (robot/)")
        label.setProperty("heading", True)
        layout.addWidget(label)
        self.robot_label = QLabel("UR12e (simulated)\nNo trajectory yet.")
        self.robot_label.setWordWrap(True)
        layout.addWidget(self.robot_label)
        dry_btn = QPushButton("Dry run — robot only, torch OFF")
        dry_btn.clicked.connect(self.dry_run)
        layout.addWidget(dry_btn)
        export_btn = QPushButton("Export job…")
        export_btn.clicked.connect(self.export_current_job)
        layout.addWidget(export_btn)
        layout.addStretch()
        return tab

    def _build_timeline(self) -> QWidget:
        frame = QFrame()
        frame.setProperty("timeline", True)
        layout = QHBoxLayout(frame)
        layout.setContentsMargins(6, 4, 6, 4)
        for text, fn in (("⏮", self._timeline_first), ("◀", self._timeline_prev),
                         ("▶", self._timeline_next), ("⏭", self._timeline_last)):
            btn = QPushButton(text)
            btn.setProperty("transport", True)
            btn.clicked.connect(fn)
            layout.addWidget(btn)
        self.timeline_buttons = []
        for i, name in enumerate(["1  Import CAD", "2  Select Edges",
                                  "3  Sample 2 mm", "4  Export CSV"]):
            btn = QPushButton(name)
            btn.setProperty("timelineStep", True)
            btn.clicked.connect(lambda _c, step=i: self._timeline_goto(step))
            layout.addWidget(btn)
            self.timeline_buttons.append(btn)
        layout.addStretch()
        gear = QPushButton("⚙")
        gear.setToolTip("Timeline settings")
        gear.clicked.connect(lambda: QMessageBox.information(
            self, "Timeline", "Timeline settings — nothing to configure in Part 1."))
        layout.addWidget(gear)
        return frame

    def _set_timeline_step(self, step: int):
        for i, btn in enumerate(self.timeline_buttons):
            base = ["1  Import CAD", "2  Select Edges",
                    "3  Sample 2 mm", "4  Export CSV"][i]
            if i < step:
                btn.setText("✓  " + base)
                btn.setStyleSheet("padding:4px 10px; border:1px solid #0696d7; border-radius:10px; background:#0696d7; color:#ffffff;")
            elif i == step:
                btn.setText(base)
                btn.setStyleSheet("padding:4px 10px; border:2px solid #0696d7; border-radius:10px; background:#ffffff;")
            else:
                btn.setText(base)
                btn.setStyleSheet("padding:4px 10px; border:1px solid #c0c0c0; border-radius:10px; background:#ffffff;")

    def _timeline_goto(self, step: int):
        if step == 0:
            self.open_cad()
        elif step == 1:
            self._focus_edges_tab()
        elif step == 2:
            self.preview_points()
        elif step == 3:
            self.export_edge_csv()

    def _timeline_first(self):
        self._set_timeline_step(0)
        self._focus_edges_tab()

    def _timeline_prev(self):
        current = 1 if self.selected_edges else 0
        self._set_timeline_step(max(0, current - 1))
        self._focus_edges_tab()

    def _timeline_next(self):
        if self.current_file is None:
            self.open_cad()
        elif not self.selected_edges:
            self._focus_edges_tab()
            self.statusBar().showMessage(
                "Select one or more edges — hover to highlight, click to select.")
        elif not self.sampled_points:
            self.preview_points()
        else:
            self.export_edge_csv()

    def _timeline_last(self):
        self.export_edge_csv()

    def _build_menus(self):
        file_menu = self.menuBar().addMenu("File")
        file_menu.addAction("Import CAD…", self.open_cad)
        file_menu.addAction("Load Sample Model", self.load_sample_model)
        file_menu.addAction("Export edge points CSV…", self.export_edge_csv)
        file_menu.addAction("Export job…", self.export_current_job)
        file_menu.addSeparator()
        file_menu.addAction("Quit", self.close)
        view_menu = self.menuBar().addMenu("View")
        view_menu.addAction("Top", self._view_top)
        view_menu.addAction("Front", self._view_front)
        view_menu.addAction("Right", self._view_right)
        view_menu.addAction("Isometric", self._view_iso)
        view_menu.addAction("Fit View", self._fit_view)
        select_menu = self.menuBar().addMenu("Select")
        select_menu.addAction("Select All Edges", self._select_all_edges)
        select_menu.addAction("Clear Selection", self._clear_selection)
        select_menu.addAction("Design Shortcuts…  (S)", self._show_shortcuts)

    # -- right-click context menu (Fusion-style) ------------------------
    def _show_viewport_menu(self, global_pos):
        menu = QMenu(self)
        view_menu = menu.addMenu("View")
        view_menu.addAction("Top", self._view_top)
        view_menu.addAction("Front", self._view_front)
        view_menu.addAction("Right", self._view_right)
        view_menu.addAction("Isometric", self._view_iso)
        view_menu.addAction("Fit View", self._fit_view)
        menu.addAction("Measure Selected Edge", self._measure_selected)
        menu.addAction("Check Reach (UR12e)", self._check_reach)
        menu.addSeparator()
        menu.addAction("Select All Edges", self._select_all_edges)
        menu.addAction("Clear Selection", self._clear_selection)
        menu.addAction("Preview Points", self.preview_points)
        menu.addAction("Export CSV…", self.export_edge_csv)
        menu.exec(global_pos)

    # -- Design Shortcuts popup (Fusion's search box) -------------------
    def _show_shortcuts(self):
        commands = [
            ("Import CAD…", self.open_cad),
            ("Load Sample Model", self.load_sample_model),
            ("Select All Edges", self._select_all_edges),
            ("Clear Selection", self._clear_selection),
            ("Fit View", self._fit_view),
            ("Top View", self._view_top),
            ("Front View", self._view_front),
            ("Right View", self._view_right),
            ("Isometric View", self._view_iso),
            ("Measure Selected Edge", self._measure_selected),
            ("Check Reach (UR12e)", self._check_reach),
            ("Preview Points", self.preview_points),
            ("Export Edge Points CSV…", self.export_edge_csv),
            ("Export Job…", self.export_current_job),
            ("Dry Run (Robot Only)", self.dry_run),
        ]
        dialog = QDialog(self)
        dialog.setWindowTitle("Design Shortcuts")
        dialog.resize(420, 320)
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Design Shortcuts"))
        search = QLineEdit()
        search.setPlaceholderText("Search")
        layout.addWidget(search)
        cmd_list = QListWidget()
        layout.addWidget(cmd_list)

        def refill(text=""):
            cmd_list.clear()
            for name, _fn in commands:
                if text.lower() in name.lower():
                    cmd_list.addItem(name)
            if cmd_list.count():
                cmd_list.setCurrentRow(0)

        def run_current():
            item = cmd_list.currentItem()
            if item is None:
                return
            fn = dict(commands)[item.text()]
            dialog.accept()
            fn()

        search.textChanged.connect(refill)
        search.returnPressed.connect(run_current)
        cmd_list.itemDoubleClicked.connect(lambda _i: run_current())
        refill()
        search.setFocus()
        dialog.exec()

    # -- helpers --------------------------------------------------------
    def _focus_edges_tab(self):
        self.tabs.setCurrentIndex(0)

    def _focus_move_tab(self):
        self.tabs.setCurrentIndex(1)

    def _fit_view(self):
        if hasattr(self, "plotter"):
            self.plotter.reset_camera()

    def _view_top(self):
        self.plotter.view_xy()

    def _view_front(self):
        self.plotter.view_xz()

    def _view_right(self):
        self.plotter.view_yz()

    def _view_iso(self):
        self.plotter.view_isometric()

    def _default_status(self):
        if not getattr(self, "all_edges", None):
            return "Ready — Import a CAD model, or load the sample model."
        return (f"{len(self.all_edges)} edges found, "
                f"{len(self.selected_edges)} selected, "
                f"{self.sampled_points_count} sample points.")

    def _weld_params(self) -> WeldParameters:
        return WeldParameters(
            process=self.process_box.currentText(),
            current_a=self.current_spin.value(),
            voltage_v=self.voltage_spin.value(),
            wire_feed_m_min=self.wire_spin.value(),
            travel_speed_mm_s=self.speed_spin.value(),
        )

    def _current_job(self) -> WeldJob | None:
        if not self.selected_edges:
            return None
        edge = self.selected_edges[0]
        seam = Seam(id=edge.id, start=edge.start, end=edge.end)
        return WeldJob(project="Plate-Joint-Test", seam=seam,
                       weld_params=self._weld_params())

    def _clear_tree_children(self, item):
        while item.childCount():
            item.takeChild(0)

    def _refresh_edge_views(self):
        self._updating_edge_list = True
        try:
            self.edge_list.clear()
            for edge in self.all_edges:
                item = QListWidgetItem(f"{edge.id} — {edge.length_mm:.1f} mm")
                item.setCheckState(Qt.Checked if edge in self.selected_edges else Qt.Unchecked)
                item.setData(Qt.UserRole, edge.id)
                self.edge_list.addItem(item)
        finally:
            self._updating_edge_list = False
        total = sum(e.length_mm for e in self.selected_edges)
        self.selected_label.setText(
            f"{len(self.selected_edges)} edge(s) selected, "
            f"total length {total:.1f} mm.")
        self.statusBar().showMessage(self._default_status())
        self._set_timeline_step(2 if self.selected_edges else 1)
        self._refresh_browser()
        self._redraw_edges()

    def _redraw_edges(self, reset_camera: bool = False):
        """Redraw model + edges + sample points, without clearing picking.

        The viewport now uses a Qt event filter for picking (not
        PyVista's enable_point_picking), so redrawing must not
        disturb it either. Named actors are removed/re-added;
        plotter.clear() is never called. Edges are drawn clean:
        the mesh itself is shown WITHOUT its triangulation diagonals
        (show_edges=False) — only the real CAD edges are blue lines,
        like Fusion 360.
        """
        if not hasattr(self, "plotter") or self.display_vertices is None:
            return
        self._hover_edge = None
        try:
            pv_mesh = vertices_faces_to_pyvista(self.display_vertices, self.display_faces)
        except Exception as exc:
            self.statusBar().showMessage(f"Could not draw model: {exc}")
            return
        for name in ("model", "sample-points"):
            try:
                self.plotter.remove_actor(name)
            except Exception:
                pass
        for edge in self.all_edges:
            try:
                self.plotter.remove_actor(f"edge-{edge.id}")
            except Exception:
                pass
        self.plotter.add_mesh(pv_mesh, name="model", show_edges=False,
                              color="#c8c8c8")
        for edge in self.all_edges:
            colour = (EDGE_COLOR_SELECTED if edge in self.selected_edges
                      else EDGE_COLOR_NORMAL)
            width = (EDGE_WIDTH_SELECTED if edge in self.selected_edges
                     else EDGE_WIDTH_NORMAL)
            lines = edge_to_lines_array(edge)
            if len(lines):
                self.plotter.add_lines(lines, name=f"edge-{edge.id}",
                                       color=colour, width=width)
        if self.sampled_points:
            coords = np.array([[p.x, p.y, p.z] for p in self.sampled_points], dtype=float)
            self.plotter.add_points(coords, name="sample-points",
                                    color="red", point_size=6)
        self._apply_visibility()
        if reset_camera:
            self.plotter.reset_camera()

    def _show_error(self, title: str, exc: Exception):
        detail = f"{type(exc).__name__}: {exc}\n\n{traceback.format_exc()}"
        QMessageBox.critical(self, title, detail)
        self.statusBar().showMessage(f"{title}: {exc}")

    # -- actions --------------------------------------------------------
    def open_cad(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import CAD model", "data",
            "CAD files (*.stl *.step *.stp *.iges *.igs)")
        if not path:
            return
        self._load_file(Path(path))

    def load_sample_model(self):
        sample = Path(__file__).resolve().parents[1] / "data" / "two_plates.stl"
        return self._load_file(sample)

    def _new_document(self):
        """Clear the current model — like Fusion's + new tab."""
        if hasattr(self, "plotter"):
            for name in list(self.plotter.actors.keys()):
                if name == "model" or name.startswith("edge-") or name == "sample-points":
                    try:
                        self.plotter.remove_actor(name)
                    except Exception:
                        pass
        self.current_file = None
        self.current_mesh = None
        self.current_kind = ""
        self.display_vertices = None
        self.display_faces = None
        self.all_edges = []
        self.selected_edges = []
        self.sampled_points = []
        self.sampled_points_count = 0
        self._hidden_edge_ids = set()
        self._model_visible = True
        self._hover_edge = None
        self.points_label.setText("0 sample points.")
        self.doc_label.setText("Untitled")
        self._refresh_edge_views()
        self._set_timeline_step(0)
        self.statusBar().showMessage(self._default_status())

    def _load_file(self, path: Path) -> bool:
        """Load a CAD file and show it. Returns True on success.

        All errors are shown to the user with their full message —
        nothing is swallowed, so a failed import can actually be
        diagnosed instead of looking like 'no file uploaded'.
        """
        try:
            result = load_cad(path)
            if not result.get("display_vertices") or not result.get("display_faces"):
                raise ValueError(f"No display mesh in {path} — file may be empty or corrupt")
            if not result["edges"]:
                raise ValueError(f"No edges found in {path}")
        except Exception as exc:
            self._show_error("Could not open CAD", exc)
            return False
        try:
            self.current_file = Path(path)
            self.current_kind = result["kind"]
            self.current_mesh = result["mesh_or_shape"]
            self.display_vertices = result["display_vertices"]
            self.display_faces = result["display_faces"]
            self.all_edges = result["edges"]
            self.selected_edges = []
            self.sampled_points = []
            self.sampled_points_count = 0
            self._hidden_edge_ids = set()
            self._model_visible = True
            self._hover_edge = None
            self.points_label.setText("0 sample points.")
            self.doc_label.setText(self.current_file.name)
            self._refresh_edge_views()
            self._redraw_edges(reset_camera=True)
            self._set_timeline_step(1)
            self.statusBar().showMessage(
                f"Loaded {self.current_file.name} — {len(self.all_edges)} edges found. "
                "Hover an edge to highlight it, click to select it.")
        except Exception as exc:
            self._show_error("Could not display CAD", exc)
            return False
        return True

    def _on_edge_list_clicked(self, item):
        if self._updating_edge_list:
            return
        edge_id = item.data(Qt.UserRole)
        edge = next((e for e in self.all_edges if e.id == edge_id), None)
        if edge:
            self._toggle_edge(edge)

    def _on_edge_list_changed(self, item):
        if self._updating_edge_list:
            return
        edge_id = item.data(Qt.UserRole)
        edge = next((e for e in self.all_edges if e.id == edge_id), None)
        if not edge:
            return
        checked = item.checkState() == Qt.Checked
        if checked and edge not in self.selected_edges:
            self.selected_edges.append(edge)
            self._refresh_edge_views()
        elif not checked and edge in self.selected_edges:
            self.selected_edges.remove(edge)
            self._refresh_edge_views()

    def _toggle_edge(self, edge):
        if edge in self.selected_edges:
            self.selected_edges.remove(edge)
        else:
            self.selected_edges.append(edge)
        self._refresh_edge_views()

    def _select_all_edges(self):
        self.selected_edges = list(self.all_edges)
        self._refresh_edge_views()

    def _clear_selection(self):
        self.selected_edges = []
        self.sampled_points = []
        self.sampled_points_count = 0
        self._refresh_edge_views()

    def _measure_selected(self):
        if not self.selected_edges:
            QMessageBox.information(self, "Nothing selected",
                                    "Select one or more edges first — "
                                    "hover to highlight, click to select.")
            return
        lines = [f"{e.id}: {e.length_mm:.1f} mm" for e in self.selected_edges]
        total = sum(e.length_mm for e in self.selected_edges)
        QMessageBox.information(
            self, "Measure",
            "\n".join(lines) + f"\n\nTotal: {total:.1f} mm "
            f"on {len(self.selected_edges)} edge(s).")

    def _check_reach(self):
        if not self.selected_edges:
            QMessageBox.information(self, "Nothing selected",
                                    "Select one or more edges first.")
            return
        lines = []
        for edge in self.selected_edges:
            result = check_edge_reachable(edge)
            tick = lambda ok: "✓" if ok else "✗"
            lines.append(
                f"{result['edge_id']} ({result['length_mm']:.1f} mm): "
                f"start {tick(result['start_reachable'])}  "
                f"end {tick(result['end_reachable'])}")
        QMessageBox.information(
            self, "Check Reach — UR12e (1300 mm)",
            "\n".join(lines) + "\n\nRough distance check only — real "
            "reachability needs IK, which comes in Part 2.")

    def preview_points(self):
        if not self.selected_edges:
            QMessageBox.information(self, "Nothing selected",
                                    "Select one or more edges first.")
            return
        step = self.step_spin.value()
        points = []
        for edge in self.selected_edges:
            points.extend(edge.sample(step_mm=step))
        self.sampled_points = points
        self.sampled_points_count = len(points)
        self.points_label.setText(
            f"{len(points)} sample points, every {step:.1f} mm, "
            f"on {len(self.selected_edges)} edge(s).")
        self._set_timeline_step(3)
        self.statusBar().showMessage(f"{len(points)} sample points ready — export to CSV.")
        self._redraw_edges()

    def export_edge_csv(self):
        if not self.selected_edges:
            QMessageBox.information(self, "Nothing to export",
                                    "Select one or more edges first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export edge points CSV", "data/exports/edge_points.csv",
            "CSV files (*.csv)")
        if not path:
            return
        step = self.step_spin.value()
        try:
            result = export_edge_points(self.selected_edges, path, step_mm=step)
        except Exception as exc:
            self._show_error("Could not export CSV", exc)
            return
        self._set_timeline_step(4)
        QMessageBox.information(
            self, "Exported",
            f"Saved {result['points']} points from {result['edges']} edge(s)\n"
            f"to:\n{result['csv']}\n\n"
            "Columns: edge_id, point_index, distance_mm, x_mm, y_mm, z_mm, "
            "tangent_x, tangent_y, tangent_z")

    def apply_move(self):
        if self.current_mesh is None:
            QMessageBox.information(self, "No model", "Import a CAD model first.")
            return
        translation = (self.tx.value(), self.ty.value(), self.tz.value())
        rotation = (self.rx.value(), self.ry.value(), self.rz.value())
        self.display_vertices = [transform_point(v, translation, rotation)
                                 for v in self.display_vertices]
        self.all_edges = [transform_edge(e, translation, rotation)
                          for e in self.all_edges]
        self.selected_edges = [transform_edge(e, translation, rotation)
                               for e in self.selected_edges]
        # Keep the trimesh copy in sync for STL, so a second move works.
        if self.current_kind == "stl":
            import copy
            mesh = copy.deepcopy(self.current_mesh)
            mesh.vertices = [transform_point(v, translation, rotation)
                             for v in mesh.vertices]
            self.current_mesh = mesh
        if self.current_file and not self.doc_label.text().endswith(" *"):
            self.doc_label.setText(self.doc_label.text() + " *")
        self._refresh_edge_views()

    def reset_move(self):
        for spin in (self.tx, self.ty, self.tz, self.rx, self.ry, self.rz):
            spin.setValue(0.0)
        if self.current_file:
            self._load_file(self.current_file)

    def dry_run(self):
        job = self._current_job()
        if not job:
            QMessageBox.information(self, "Nothing to run",
                                    "Select an edge first.")
            return
        runner = JobRunner(SimulatedRobotDriver(), TorchController())
        result = runner.run(job, dry_run=True)
        QMessageBox.information(self, "Dry run", "\n".join(result.steps))

    def export_current_job(self):
        job = self._current_job()
        if not job:
            QMessageBox.information(self, "Nothing to export",
                                    "Select an edge first.")
            return
        out = export_job(job, "data/exports")
        QMessageBox.information(
            self, "Exported",
            f"Saved:\n{out['json']}\n{out['csv']}\n\n"
            "This job file (seam + weld params + robot trajectory) "
            "is what Part 2 (ROS 2 / UR12e) will read.")
