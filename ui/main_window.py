"""WeldOS main window — the FRONTEND, Fusion 360-style.

Layout, like Fusion 360:
  Top     — dark toolbar: Import | Select | Move | View | Export
  Left    — Browser tree: Models / Bodies / Edges / Selected Edges
  Centre  — 3D viewport (PyVista), with a ViewCube (Top/Front/Right/Iso)
            Drag = orbit, scroll = zoom, right-drag = pan.
  Right   — Properties tabs: Edges | Move | Weld | Robot
  Bottom  — Timeline: Import -> Select Edges -> Sample 2 mm -> Export CSV

The window never does CAD maths, weld logic, or robot motion
itself: it calls cad/ (backend), weld/ (torch) and robot/
(motion) and shows the result. weld/ and robot/ never talk
to each other — only core/job.py (the coordinator) does that.
"""
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFileDialog, QFrame, QHBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPushButton,
    QSplitter, QTabWidget, QToolBar, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from cad.geometry import transform_edge, transform_point
from cad.loader import load_cad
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
        self.current_file: Path | None = None
        self.current_mesh = None
        self.current_kind = ""
        self.all_edges: list = []
        self.selected_edges: list = []
        self.sampled_points_count = 0
        self._picked_points: list = []
        self._build_top_toolbar()
        self._build_ui()
        self._build_menus()
        self._set_timeline_step(0)
        self.statusBar().showMessage("Ready — Import a CAD model to begin.")

    # -- top toolbar (Fusion-style ribbon) ------------------------------
    def _build_top_toolbar(self):
        bar = QToolBar("WeldOS")
        bar.setMovable(False)
        self.addToolBar(Qt.TopToolBarArea, bar)
        bar.addWidget(QLabel("  WeldOS  "))
        bar.addSeparator()
        bar.addAction("📂  Import CAD", self.open_cad)
        bar.addAction("⬢  Select Edges", self._focus_edges_tab)
        bar.addAction("↔  Move Model", self._focus_move_tab)
        bar.addSeparator()
        bar.addAction("⤢  Fit View", self._fit_view)
        bar.addAction("⟲  Reset View", self._fit_view)
        bar.addSeparator()
        bar.addAction("⬇  Export CSV", self.export_edge_csv)
        bar.addAction("⬇  Export Job", self.export_current_job)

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
        # PyVista plotter embedded in Qt, light-grey Fusion canvas.
        import pyvista as pv  # noqa: F401
        from pyvistaqt import QtInteractor

        self.plotter = QtInteractor(self)
        self.plotter.set_background("#e8e8e8")
        self.plotter.add_text("Import a CAD model to begin\n"
                              "Try data/two_plates.stl",
                              position="upper_left", font_size=10)
        layout.addWidget(self.plotter)
        # ViewCube — small buttons over the viewport, Fusion-style.
        cube = QFrame(panel)
        cube_layout = QHBoxLayout(cube)
        cube_layout.setContentsMargins(4, 4, 4, 4)
        for name, fn in (("Top", self._view_top), ("Front", self._view_front),
                         ("Right", self._view_right), ("Iso", self._view_iso)):
            btn = QPushButton(name)
            btn.clicked.connect(fn)
            cube_layout.addWidget(btn)
        layout.addWidget(cube)
        # Navigation hint, like Fusion's bottom navigation bar.
        hint = QLabel("Drag: orbit  •  Scroll: zoom  •  Right-drag: pan  •  Click an edge to select it")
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
        label = QLabel("Edges — click in the viewport or the list")
        label.setProperty("heading", True)
        layout.addWidget(label)
        self.edge_list = QListWidget()
        self.edge_list.itemClicked.connect(self._on_edge_list_clicked)
        layout.addWidget(self.edge_list)
        self.selected_label = QLabel("No edges selected.")
        self.selected_label.setWordWrap(True)
        layout.addWidget(self.selected_label)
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
        for i, name in enumerate(["1  Import CAD", "2  Select Edges",
                                  "3  Sample 2 mm", "4  Export CSV"]):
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

    def _refresh_edge_views(self):
        self.edge_list.clear()
        for edge in self.all_edges:
            item = QListWidgetItem(f"{edge.id} — {edge.length_mm:.1f} mm")
            item.setCheckState(Qt.Checked if edge in self.selected_edges else Qt.Unchecked)
            item.setData(Qt.UserRole, edge.id)
            self.edge_list.addItem(item)
        # Browser tree
        for tree in (self.browser_edges, self.browser_selected):
            for child in tree.takeChildren():
                pass
        for edge in self.all_edges:
            QTreeWidgetItem(self.browser_edges, [f"{edge.id} — {edge.length_mm:.1f} mm"])
        for edge in self.selected_edges:
            QTreeWidgetItem(self.browser_selected, [f"{edge.id} — {edge.length_mm:.1f} mm"])
        total = sum(e.length_mm for e in self.selected_edges)
        self.selected_label.setText(
            f"{len(self.selected_edges)} edge(s) selected, "
            f"total length {total:.1f} mm.")
        self.statusBar().showMessage(
            f"{len(self.all_edges)} edges found, {len(self.selected_edges)} selected, "
            f"{self.sampled_points_count} sample points.")
        self._set_timeline_step(2 if self.selected_edges else 1)
        self._redraw_edges()

    def _redraw_edges(self):
        if not hasattr(self, "plotter") or self.current_mesh is None:
            return
        # Redraw mesh + edges. PyVista: clear, add mesh, add edge lines.
        # Keep it simple and robust: clear the plotter and re-add.
        self.plotter.clear()
        try:
            self.plotter.add_mesh(self.current_mesh, show_edges=False)
        except Exception:
            pass
        for edge in self.all_edges:
            colour = "red" if edge in self.selected_edges else "#0696d7"
            width = 5 if edge in self.selected_edges else 2
            self.plotter.add_lines(edge.points, color=colour, width=width)
        self.plotter.reset_camera()

    def _nearest_edge(self, point, max_dist_mm: float = 15.0):
        best, best_dist = None, max_dist_mm
        for edge in self.all_edges:
            for a, b in zip(edge.points, edge.points[1:]):
                dist = _point_to_segment_dist(point, a, b)
                if dist < best_dist:
                    best, best_dist = edge, dist
        return best

    # -- actions --------------------------------------------------------
    def open_cad(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import CAD model", "data",
            "CAD files (*.stl *.step *.stp *.iges *.igs)")
        if not path:
            return
        try:
            result = load_cad(path)
        except (FileNotFoundError, ValueError, ImportError) as exc:
            QMessageBox.warning(self, "Could not open CAD", str(exc))
            return
        self.current_file = Path(path)
        self.current_kind = result["kind"]
        self.current_mesh = result["mesh_or_shape"]
        self.all_edges = result["edges"]
        self.selected_edges = []
        self.sampled_points_count = 0
        QTreeWidgetItem(self.browser_models, [self.current_file.name])
        QTreeWidgetItem(self.browser_bodies, [f"{self.current_kind.upper()} — {len(self.all_edges)} edges"])
        self._refresh_edge_views()
        self._set_timeline_step(1)
        self.statusBar().showMessage(
            f"Loaded {self.current_file.name} — {len(self.all_edges)} edges found.")
        if result["kind"] == "stl":
            self.plotter.enable_point_picking(
                callback=self._on_point_picked, show_message=False)
        else:
            QMessageBox.information(
                self, "STEP loaded",
                f"STEP file loaded with {len(self.all_edges)} true edges. "
                "Click an edge in the viewport or in the Edges list to select it.")

    def _on_point_picked(self, point):
        edge = self._nearest_edge([float(v) for v in point])
        if edge is None:
            return
        self._toggle_edge(edge)

    def _on_edge_list_clicked(self, item):
        edge_id = item.data(Qt.UserRole)
        edge = next((e for e in self.all_edges if e.id == edge_id), None)
        if edge:
            self._toggle_edge(edge)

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

    def preview_points(self):
        if not self.selected_edges:
            QMessageBox.information(self, "Nothing selected",
                                    "Select one or more edges first.")
            return
        step = self.step_spin.value()
        points = []
        for edge in self.selected_edges:
            points.extend([p for p in edge.sample(step_mm=step)])
        self.sampled_points_count = len(points)
        self.points_label.setText(
            f"{len(points)} sample points, every {step:.1f} mm, "
            f"on {len(self.selected_edges)} edge(s).")
        self._set_timeline_step(3)
        self.statusBar().showMessage(f"{len(points)} sample points ready — export to CSV.")
        # Draw the points in the viewport.
        try:
            import numpy as np
            coords = np.array([[p.x, p.y, p.z] for p in points], dtype=float)
            self.plotter.add_points(coords, color="red", point_size=6)
        except Exception:
            pass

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
        result = export_edge_points(self.selected_edges, path, step_mm=step)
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
        if self.current_kind != "stl":
            QMessageBox.information(
                self, "Move not supported yet",
                "Moving a model works for STL in this version. "
                "STEP transform is the next step.")
            return
        translation = (self.tx.value(), self.ty.value(), self.tz.value())
        rotation = (self.rx.value(), self.ry.value(), self.rz.value())
        # Transform the mesh vertices (trimesh) and the edges.
        import copy
        mesh = copy.deepcopy(self.current_mesh)
        mesh.vertices = [transform_point(v, translation, rotation)
                         for v in mesh.vertices]
        self.current_mesh = mesh
        self.all_edges = [transform_edge(e, translation, rotation)
                          for e in self.all_edges]
        self.selected_edges = [transform_edge(e, translation, rotation)
                               for e in self.selected_edges]
        self._refresh_edge_views()

    def reset_move(self):
        for spin in (self.tx, self.ty, self.tz, self.rx, self.ry, self.rz):
            spin.setValue(0.0)
        if self.current_file:
            # Reload the original file to undo the move.
            result = load_cad(self.current_file)
            self.current_mesh = result["mesh_or_shape"]
            self.all_edges = result["edges"]
            self.selected_edges = []
            self._refresh_edge_views()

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
