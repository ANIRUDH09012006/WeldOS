"""WeldOS main window — the FRONTEND, Fusion 360-style.

Layout, like Fusion 360:
  Top     — dark toolbar: Import | Sample Model | Select Edges | Move | View | Export
  Left    — Browser tree: Models / Bodies / Edges / Selected Edges
  Centre  — 3D viewport (PyVista), with a ViewCube (Top/Front/Right/Iso)
            Drag = orbit, scroll = zoom, right-drag = pan.
            In Select mode, left-click an edge to select it.
  Right   — Properties tabs: Edges | Move | Weld | Robot
  Bottom  — Timeline: Import -> Select Edges -> Sample 2 mm -> Export CSV

FIXES 2026-11-05 (edge selection + CAD upload):
  * add_lines() needs a NumPy array, not a Python list — the old
    code passed a list, crashed inside open_cad(), and the mesh
    had already been cleared, so the user saw nothing and thought
    no file had been uploaded. Fixed in cad/view.py.
  * STEP shapes are not meshes — they are tessellated first
    (cad/view.py: step_shape_to_vertices_faces).
  * _redraw_edges() no longer calls plotter.clear(), which wiped
    the mesh, the edges AND the point-picking callback. It now
    removes only the named model/edge/point actors.
  * Errors are shown with their full message, never swallowed
    with `except: pass`.
  * Edge selection now has three ways, all working: click an
    edge in the viewport (Select mode), tick its checkbox in
    the Edges list, or click it in the Browser tree. Plus
    Select All / Clear buttons.
"""
import traceback
from pathlib import Path

import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPushButton,
    QSplitter, QTabWidget, QToolBar, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from cad.geometry import transform_edge, transform_point
from cad.loader import load_cad
from cad.view import edge_to_lines_array, vertices_faces_to_pyvista
from core.exporter import export_edge_points, export_job
from core.job import JobRunner, WeldJob
from core.models import Seam
from robot.driver import SimulatedRobotDriver
from ui.theme import FUSION_QSS
from weld.parameters import WeldParameters
from weld.torch import TorchController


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
        self._build_top_toolbar()
        self._build_ui()
        self._build_menus()
        self._set_timeline_step(0)
        self.statusBar().showMessage("Ready — Import a CAD model, or load the sample model.")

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

    # -- top toolbar (Fusion-style ribbon) ------------------------------
    def _build_top_toolbar(self):
        bar = QToolBar("WeldOS")
        bar.setMovable(False)
        self.addToolBar(Qt.TopToolBarArea, bar)
        bar.addWidget(QLabel("  WeldOS  "))
        bar.addSeparator()
        bar.addAction("📂  Import CAD", self.open_cad)
        bar.addAction("🧩  Load Sample", self.load_sample_model)
        self.select_action = bar.addAction("⬢  Select Edges")
        self.select_action.setCheckable(True)
        self.select_action.setChecked(True)
        self.select_action.toggled.connect(self._set_select_mode)
        bar.addAction("↔  Move Model", self._focus_move_tab)
        bar.addSeparator()
        bar.addAction("⤢  Fit View", self._fit_view)
        bar.addSeparator()
        bar.addAction("⬇  Export CSV", self.export_edge_csv)
        bar.addAction("⬇  Export Job", self.export_current_job)

    def _set_select_mode(self, on: bool):
        self._select_mode = on
        self.statusBar().showMessage(
            "Select mode ON — left-click an edge in the viewport to select it."
            if on else "Select mode OFF — left-drag orbits the model. "
                      "Use the Edges list to select.")
        if on and hasattr(self, "plotter"):
            self._enable_picking()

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
        self.browser_root = QTreeWidgetItem(self.browser, ["WeldOS"])
        self.browser_models = QTreeWidgetItem(self.browser_root, ["Models"])
        self.browser_bodies = QTreeWidgetItem(self.browser_root, ["Bodies"])
        self.browser_edges = QTreeWidgetItem(self.browser_root, ["Edges"])
        self.browser_selected = QTreeWidgetItem(self.browser_root, ["Selected Edges"])
        self.browser_root.setExpanded(True)
        self.browser.itemClicked.connect(self._on_browser_clicked)
        layout.addWidget(self.browser)
        return panel

    def _build_viewport(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        import pyvista as pv  # noqa: F401
        from pyvistaqt import QtInteractor

        self.plotter = QtInteractor(self)
        self.plotter.set_background("#e8e8e8")
        self.plotter.add_text("Import a CAD model to begin\n"
                              "Or: Load Sample (two plates, 200 mm joint)",
                              position="upper_left", font_size=10)
        layout.addWidget(self.plotter)
        cube = QFrame(panel)
        cube_layout = QHBoxLayout(cube)
        cube_layout.setContentsMargins(4, 4, 4, 4)
        for name, fn in (("Top", self._view_top), ("Front", self._view_front),
                         ("Right", self._view_right), ("Iso", self._view_iso)):
            btn = QPushButton(name)
            btn.clicked.connect(fn)
            cube_layout.addWidget(btn)
        layout.addWidget(cube)
        hint = QLabel("Select mode: left-click an edge to select it  •  Drag: orbit  •  Scroll: zoom  •  Right-drag: pan")
        hint.setStyleSheet("background:#e6e6e6; padding:4px;")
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
        label = QLabel("Edges — tick a box, or click in the viewport")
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
        frame.setStyleSheet("background:#e6e6e6;")
        layout = QHBoxLayout(frame)
        layout.addWidget(QLabel("Timeline:"))
        self.timeline_labels = []
        for name in ["1  Import CAD", "2  Select Edges",
                     "3  Sample 2 mm", "4  Export CSV"]:
            lbl = QLabel(name)
            lbl.setStyleSheet("padding:4px 10px; border:1px solid #c0c0c0; border-radius:10px; background:#ffffff;")
            layout.addWidget(lbl)
            self.timeline_labels.append(lbl)
        layout.addStretch()
        return frame

    def _set_timeline_step(self, step: int):
        for i, lbl in enumerate(self.timeline_labels):
            if i < step:
                lbl.setStyleSheet("padding:4px 10px; border:1px solid #0696d7; border-radius:10px; background:#0696d7; color:#ffffff;")
            elif i == step:
                lbl.setStyleSheet("padding:4px 10px; border:2px solid #0696d7; border-radius:10px; background:#ffffff;")
            else:
                lbl.setStyleSheet("padding:4px 10px; border:1px solid #c0c0c0; border-radius:10px; background:#ffffff;")

    def _build_menus(self):
        file_menu = self.menuBar().addMenu("File")
        file_menu.addAction("Import CAD…", self.open_cad)
        file_menu.addAction("Load Sample Model", self.load_sample_model)
        file_menu.addAction("Export edge points CSV…", self.export_edge_csv)
        file_menu.addAction("Export job…", self.export_current_job)
        file_menu.addSeparator()
        file_menu.addAction("Quit", self.close)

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

    def _enable_picking(self):
        # left_clicking=True is the key: without it, a left click
        # orbits the model instead of picking a point.
        try:
            self.plotter.enable_point_picking(
                callback=self._on_point_picked, show_message=False,
                left_clicking=True, use_picker=True)
        except TypeError:
            # Older PyVista: no left_clicking argument.
            self.plotter.enable_point_picking(
                callback=self._on_point_picked, show_message=False)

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
            self._clear_tree_children(self.browser_edges)
            self._clear_tree_children(self.browser_selected)
            for edge in self.all_edges:
                QTreeWidgetItem(self.browser_edges, [f"{edge.id} — {edge.length_mm:.1f} mm"])
            for edge in self.selected_edges:
                QTreeWidgetItem(self.browser_selected, [f"{edge.id} — {edge.length_mm:.1f} mm"])
        finally:
            self._updating_edge_list = False
        total = sum(e.length_mm for e in self.selected_edges)
        self.selected_label.setText(
            f"{len(self.selected_edges)} edge(s) selected, "
            f"total length {total:.1f} mm.")
        self.statusBar().showMessage(
            f"{len(self.all_edges)} edges found, {len(self.selected_edges)} selected, "
            f"{self.sampled_points_count} sample points.")
        self._set_timeline_step(2 if self.selected_edges else 1)
        self._redraw_edges()

    def _redraw_edges(self, reset_camera: bool = False):
        """Redraw model + edges + sample points, without clearing picking.

        Never call plotter.clear() here — it wipes the mesh, the
        edge lines AND the point-picking callback. Instead remove
        only our named actors and re-add them.
        """
        if not hasattr(self, "plotter") or self.display_vertices is None:
            return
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
        self.plotter.add_mesh(pv_mesh, name="model", show_edges=True,
                              color="#c8c8c8", edge_color="#666666")
        for edge in self.all_edges:
            colour = "red" if edge in self.selected_edges else "#0696d7"
            width = 5 if edge in self.selected_edges else 2
            lines = edge_to_lines_array(edge)
            if len(lines):
                self.plotter.add_lines(lines, name=f"edge-{edge.id}",
                                       color=colour, width=width)
        if self.sampled_points:
            coords = np.array([[p.x, p.y, p.z] for p in self.sampled_points], dtype=float)
            self.plotter.add_points(coords, name="sample-points",
                                    color="red", point_size=6)
        if reset_camera:
            self.plotter.reset_camera()

    def _nearest_edge(self, point, max_dist_mm: float = 25.0):
        best, best_dist = None, max_dist_mm
        for edge in self.all_edges:
            for a, b in zip(edge.points, edge.points[1:]):
                dist = _point_to_segment_dist(point, a, b)
                if dist < best_dist:
                    best, best_dist = edge, dist
        return best, best_dist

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
        self._load_file(sample)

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
            self.points_label.setText("0 sample points.")
            self._clear_tree_children(self.browser_models)
            self._clear_tree_children(self.browser_bodies)
            QTreeWidgetItem(self.browser_models, [self.current_file.name])
            QTreeWidgetItem(self.browser_bodies, [f"{self.current_kind.upper()} — {len(self.all_edges)} edges"])
            self._refresh_edge_views()
            self._redraw_edges(reset_camera=True)
            self._set_timeline_step(1)
            self.statusBar().showMessage(
                f"Loaded {self.current_file.name} — {len(self.all_edges)} edges found.")
            if self._select_mode:
                self._enable_picking()
        except Exception as exc:
            self._show_error("Could not display CAD", exc)
            return False
        return True

    def _on_point_picked(self, point):
        if not self._select_mode:
            return
        picked = [float(v) for v in point]
        edge, dist = self._nearest_edge(picked)
        if edge is None:
            self.pick_label.setText(
                f"Clicked at {picked} — no edge within 25 mm. "
                "Try clicking closer to a blue edge line, or tick it in the Edges list.")
            self.statusBar().showMessage("No edge near that click — try the Edges list.")
            return
        self.pick_label.setText(
            f"Clicked near {edge.id} ({dist:.1f} mm away) — "
            f"{edge.length_mm:.1f} mm long.")
        self._toggle_edge(edge)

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

    def _on_browser_clicked(self, item, _column):
        text = item.text(0)
        edge_id = text.split(" — ")[0]
        edge = next((e for e in self.all_edges if e.id == edge_id), None)
        if edge:
            self._toggle_edge(edge)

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


def _point_to_segment_dist(point, a, b) -> float:
    """Distance from a point to a line segment, in mm."""
    import math
    ax, ay, az = a
    bx, by, bz = b
    px, py, pz = point
    vx, vy, vz = bx - ax, by - ay, bz - az
    wx, wy, wz = px - ax, py - ay, pz - az
    seg_len2 = vx * vx + vy * vy + vz * vz
    t = 0.0 if seg_len2 == 0 else max(0.0, min(1.0, (wx * vx + wy * vy + wz * vz) / seg_len2))
    cx, cy, cz = ax + vx * t, ay + vy * t, az + vz * t
    return math.sqrt((px - cx) ** 2 + (py - cy) ** 2 + (pz - cz) ** 2)
