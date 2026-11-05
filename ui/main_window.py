"""WeldOS main window — the FRONTEND.

Three panes:
  left   — projects / files
  centre — 3D view (PyVista)
  right  — seam + WELD parameters + ROBOT dry-run

The window never does CAD maths, weld logic, or robot motion
itself: it calls cad/ (backend), weld/ (torch) and robot/
(motion) and shows the result. weld/ and robot/ never talk
to each other — only core/job.py (the coordinator) does that,
and the UI calls the coordinator for a dry run.
"""
from pathlib import Path

from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFileDialog, QLabel, QListWidget,
    QMainWindow, QMessageBox, QPushButton, QSplitter, QVBoxLayout, QWidget,
)

from cad.loader import load_cad
from core.exporter import export_job
from core.job import JobRunner, WeldJob
from core.models import Seam
from robot.driver import SimulatedRobotDriver
from weld.parameters import WeldParameters
from weld.torch import TorchController


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("WeldOS — Part 1  (weld/ + robot/ split)")
        self.resize(1200, 800)
        self.current_file: Path | None = None
        self.seams: list[Seam] = []
        self._picked_points: list = []
        self._build_ui()
        self._build_menus()

    # -- layout ---------------------------------------------------------
    def _build_ui(self):
        splitter = QSplitter()

        # Left: projects / files
        left = QWidget()
        left_layout = QVBoxLayout(left)
        left_layout.addWidget(QLabel("Projects"))
        self.file_list = QListWidget()
        self.file_list.addItem("Plate-Joint-Test  (data/two_plates.stl)")
        left_layout.addWidget(self.file_list)
        open_btn = QPushButton("Open CAD…")
        open_btn.clicked.connect(self.open_cad)
        left_layout.addWidget(open_btn)

        # Centre: 3D view (PyVista plotter embedded in Qt)
        import pyvista as pv  # noqa: F401  (needed by pyvistaqt)
        from pyvistaqt import QtInteractor

        self.plotter = QtInteractor(self)
        self.plotter.add_text("Open an STL to begin — try data/two_plates.stl",
                              position="upper_left", font_size=10)

        # Right: seam + weld params + robot
        right = QWidget()
        right_layout = QVBoxLayout(right)

        right_layout.addWidget(QLabel("Seam"))
        self.seam_label = QLabel(
            "No seam selected yet.\n\nClick two points on the model:\n"
            "1st click = seam start\n2nd click = seam end")
        self.seam_label.setWordWrap(True)
        right_layout.addWidget(self.seam_label)

        right_layout.addWidget(QLabel("Weld — torch (weld/)"))
        self.process_box = QComboBox()
        self.process_box.addItems(["MIG", "TIG"])
        right_layout.addWidget(self.process_box)

        self.current_spin = QDoubleSpinBox()
        self.current_spin.setRange(20, 400); self.current_spin.setValue(180)
        self.current_spin.setSuffix(" A")
        right_layout.addWidget(QLabel("Current")); right_layout.addWidget(self.current_spin)

        self.voltage_spin = QDoubleSpinBox()
        self.voltage_spin.setRange(10, 40); self.voltage_spin.setValue(22)
        self.voltage_spin.setSuffix(" V")
        right_layout.addWidget(QLabel("Voltage")); right_layout.addWidget(self.voltage_spin)

        self.wire_spin = QDoubleSpinBox()
        self.wire_spin.setRange(1, 20); self.wire_spin.setValue(8)
        self.wire_spin.setSuffix(" m/min")
        right_layout.addWidget(QLabel("Wire feed")); right_layout.addWidget(self.wire_spin)

        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(1, 20); self.speed_spin.setValue(6)
        self.speed_spin.setSuffix(" mm/s")
        right_layout.addWidget(QLabel("Travel speed")); right_layout.addWidget(self.speed_spin)

        right_layout.addWidget(QLabel("Robot — motion (robot/)"))
        self.robot_label = QLabel("UR12e (simulated)\nNo trajectory yet.")
        self.robot_label.setWordWrap(True)
        right_layout.addWidget(self.robot_label)

        dry_btn = QPushButton("Dry run — robot only, torch OFF")
        dry_btn.clicked.connect(self.dry_run)
        right_layout.addWidget(dry_btn)

        export_btn = QPushButton("Export job…")
        export_btn.clicked.connect(self.export_current_job)
        right_layout.addWidget(export_btn)
        right_layout.addStretch()

        splitter.addWidget(left)
        splitter.addWidget(self.plotter)
        splitter.addWidget(right)
        splitter.setSizes([220, 700, 280])
        self.setCentralWidget(splitter)

    def _build_menus(self):
        file_menu = self.menuBar().addMenu("File")
        file_menu.addAction("Open CAD…", self.open_cad)
        file_menu.addAction("Export job…", self.export_current_job)
        file_menu.addSeparator()
        file_menu.addAction("Quit", self.close)

    # -- helpers --------------------------------------------------------
    def _weld_params(self) -> WeldParameters:
        return WeldParameters(
            process=self.process_box.currentText(),
            current_a=self.current_spin.value(),
            voltage_v=self.voltage_spin.value(),
            wire_feed_m_min=self.wire_spin.value(),
            travel_speed_mm_s=self.speed_spin.value(),
        )

    def _current_job(self) -> WeldJob | None:
        if not self.seams:
            return None
        return WeldJob(project="Plate-Joint-Test", seam=self.seams[-1],
                       weld_params=self._weld_params())

    # -- actions --------------------------------------------------------
    def open_cad(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Open CAD model", "data",
            "CAD files (*.stl *.step *.stp *.iges *.igs)")
        if not path:
            return
        try:
            result = load_cad(path)
        except (FileNotFoundError, ValueError, ImportError) as exc:
            QMessageBox.warning(self, "Could not open CAD", str(exc))
            return
        self.current_file = Path(path)
        self.file_list.addItem(self.current_file.name)
        if result["kind"] == "stl":
            self.plotter.clear()
            self.plotter.add_mesh(result["mesh_or_shape"], show_edges=True)
            self.plotter.reset_camera()
            self.plotter.enable_point_picking(
                callback=self._on_point_picked, show_message=False)
        else:
            QMessageBox.information(
                self, "STEP loaded",
                "STEP file loaded. True edge-picking is the next step — "
                "for now, use STL for point-picking.")

    def _on_point_picked(self, point):
        self._picked_points.append([float(v) for v in point])
        if len(self._picked_points) == 2:
            seam = Seam(id=f"Seam-{len(self.seams) + 1:02d}",
                        start=self._picked_points[0],
                        end=self._picked_points[1])
            self.seams.append(seam)
            self._picked_points = []
            self.seam_label.setText(
                f"{seam.id}\nStart: {seam.start}\nEnd: {seam.end}\n"
                f"Length: {seam.length_mm:.1f} mm\nDirection: {seam.direction}")
            self.plotter.add_lines([seam.start, seam.end], color="red", width=4)
            job = self._current_job()
            if job:
                self.robot_label.setText(
                    f"UR12e (simulated)\nTrajectory: {len(job.trajectory)} points\n"
                    f"approach + {len(job.trajectory) - 2} weld + retract")
        else:
            self.seam_label.setText(
                f"Start picked: {self._picked_points[0]}\nClick the seam end.")

    def dry_run(self):
        """Robot moves (simulated), torch NEVER turns on.

        This is the coordinator in core/job.py doing its job:
        it calls robot/ and weld/ in the right order.
        """
        job = self._current_job()
        if not job:
            QMessageBox.information(self, "Nothing to run",
                                    "Pick a seam first (two clicks on the model).")
            return
        runner = JobRunner(SimulatedRobotDriver(), TorchController())
        result = runner.run(job, dry_run=True)
        QMessageBox.information(self, "Dry run", "\n".join(result.steps))

    def export_current_job(self):
        job = self._current_job()
        if not job:
            QMessageBox.information(self, "Nothing to export",
                                    "Pick a seam first (two clicks on the model).")
            return
        out = export_job(job, "data/exports")
        QMessageBox.information(
            self, "Exported",
            f"Saved:\n{out['json']}\n{out['csv']}\n\n"
            "This job file (seam + weld params + robot trajectory) "
            "is what Part 2 (ROS 2 / UR12e) will read.")
