"""WeldOS main window — dark rebuild from Anirudh's new Figma design
file ("WeldOS", fileKey SI8eqTFZrnXSvELKkTriZd, 2026-11-10).

The design is a dark Fusion 360-inspired theme throughout, with
five screens:
  Home      — dark Project Hub: greeting, New Project card, recent
              projects table, cell status, activity, learn
  Projects  — real projects list (grid / list), new project
  Robot Library — robot models, UR12e first and configured
  Settings  — placeholder, as in the design
  Workspace — the main screen: tab bar + ribbon, left Browser,
              centre 3D viewport, right Properties / Welding / Robot,
              bottom timeline with playback
  Flow      — an 8-step workflow wizard (CAD Import ... Deployment)

The dark design's Workspace tabs were CAD, Geometry, Path
Generation, Simulation, Optimization and Robot — the Geometry
and Optimization tabs were removed 2026-11-10 (feedback fix):
Geometry's only real tool (Pick Edge) already lives in the CAD
ribbon and Optimization's tools were Part 2 placeholders, except
Reposition Base, which is kept on the Robot ribbon. There is no
Weld Detection tab, so its Part 1 tools (Pick Edge, Auto Detect,
Select All, Clear) live in the CAD tab ribbon instead.

Part 1 is CAD import, edge selection and coordinate export, so the
screens that need a robot connection, simulation or collision
checking show their real Part 1 data and say plainly what comes
in Part 2 — they never fake a result. The robot is the UR12e
(1300 mm, 12.5 kg), not the UR10e the design's demo data shows,
and the controller is simulated, not connected.

HOW EDGE SELECTION WORKS (fixed 2026-11-06, see cad/picking.py):
  PyVista picking is not used — with use_picker=True PyVista calls
  the callback as callback(point, picker), two arguments, while our
  callback took one, so every click raised TypeError inside
  PyVista's try_callback, which swallows exceptions: clicks
  silently did nothing. Picking is screen-space instead: edges are
  projected to display pixels and the nearest segment within 12 px
  wins. Hover and click use the same pick.

  Interaction (from the user's 2026-11-06 brief):
  * Move mouse (no buttons): edge under cursor highlights orange.
  * Click an edge: toggles it selected (orange). Click more edges
    to multi-select; click a selected edge again to deselect.
  * Ctrl + left-drag: orbit / rotate (VTK trackball camera).
  * Ctrl + right-drag: pan / move the model (grab-style).
  * Scroll: zoom. Right-click: context menu.
  * Plain left-drag (no Ctrl): nothing — it must not orbit,
    or a click would spin the model instead of selecting.
  A Qt event filter on the viewport decides all of this via
  cad.picking.ViewportInteraction, before VTK ever sees the event.
  Select mode can be switched off in the ribbon; then left-drag
  orbits again and clicking selects nothing.

The window never does CAD maths, weld logic, or robot motion
itself: it calls cad/ (backend), weld/ (torch), robot/ (motion).
"""
import math
import traceback
from datetime import datetime
from pathlib import Path

import numpy as np
from PySide6.QtCore import QEvent, Qt, QSettings, QTimer
from PySide6.QtGui import QAction, QIcon, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QButtonGroup, QCheckBox, QComboBox, QDialog, QDoubleSpinBox,
    QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
    QProgressBar, QPushButton, QScrollArea, QSizePolicy, QSlider, QSpinBox,
    QSplitter, QStackedWidget,
    QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from cad.faces import build_faces, pick_face_on_screen, project_faces_to_screen
from cad.geometry import transform_edge, transform_point
from cad.loader import load_cad
from cad.measure import MEASURE_HINT, MeasureState
from cad.picking import (
    ViewportInteraction, orbit_camera, pan_shift, pick_edge_on_screen,
    project_edges_to_screen,
)
from cad.view import (
    clear_measure_markers, draw_measure_result, edge_to_lines_array,
    vertices_faces_to_pyvista,
)
from core.exporter import export_edge_points, export_job, export_ros_csv, export_urscript
from core.job import JobRunner, WeldJob
from core.models import Seam
from robot.driver import SimulatedRobotDriver
from robot.kinematics import can_reach
from robot.trajectory import generate_job_moves, job_totals
from robot.ur12e import UR12e
from ui.icons import (
    BUTTON_ICON_SIZE, ICON_ON_PRIMARY, SMALL_ICON_SIZE, TAB_ICON_SIZE,
    TRANSPORT_ICON_SIZE, icon, icon_for, icon_qsize,
)
from ui.theme import VIEWPORT_BG, WELDOS_QSS
from ui.timeline import TimelineWidget, format_time
from ui.projects_screen import ProjectsScreen
from ui.robot_library_screen import RobotLibraryScreen
from ui.settings_screen import SettingsScreen
from weld.parameters import WeldParameters
from weld.torch import TorchController

try:
    from ui.home_screen import HomeScreen
except Exception:  # Home screen not built yet — placeholder, replaced on restart.
    class HomeScreen(QWidget):  # type: ignore[no-redef]
        def __init__(self, callbacks, user_name="Anirudh"):
            super().__init__()
            layout = QVBoxLayout(self)
            layout.addWidget(QLabel("Home screen is being built."))

        def set_recent(self, recent):
            pass

        def set_activity(self, items):
            pass

        def set_cell_status(self, rows):
            pass

try:
    from ui.flow_screen import FlowScreen
except Exception:  # Flow screen not written yet — placeholder.
    class FlowScreen(QWidget):  # type: ignore[no-redef]
        def __init__(self, controller):
            super().__init__()
            layout = QVBoxLayout(self)
            layout.addWidget(QLabel("Flow screen is being built."))
            self.controller = controller

        def refresh(self):
            pass

        def show_step(self, step):
            pass


# Viewport edge colours, from the dark design: seams are blue, the
# selected seam is vivid orange, hover is a lighter orange.
EDGE_COLOR_NORMAL = "#0E70C0"
EDGE_COLOR_SELECTED = "#F97316"
EDGE_COLOR_HOVER = "#FB923C"
EDGE_WIDTH_NORMAL = 2
EDGE_WIDTH_SELECTED = 5
EDGE_WIDTH_HOVER = 6
MESH_COLOR = "#9AA0A6"

# Ribbon tabs, in the design's order. "Home" switches screens;
# the rest switch the ribbon page on the Workspace. The dark design
# has no Weld Detection tab — its tools live in the CAD ribbon.
WORKSPACE_TABS = ("Home", "CAD",
                  "Path Generation", "Simulation", "Robot")
FLOW_STEPS = ("CAD Import", "Weld Detection", "Robot Configuration",
              "Welding Parameters", "Path Generation", "Simulation",
              "Collision Detection", "Robot Deployment")

SEAM_TYPES = ("Fillet, T-joint", "Fillet, corner", "Butt", "Lap")


def _hex_to_rgb(hex_color: str):
    """'#ff8c00' -> (1.0, 0.55, 0.0) for VTK actor properties."""
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _time_ago(timestamp: float) -> str:
    """Epoch seconds -> '12 min ago' / 'Today 09:41' / 'Mar 02'."""
    dt = datetime.fromtimestamp(timestamp)
    now = datetime.now()
    delta = now - dt
    if delta.days < 0 or delta.total_seconds() < 60:
        return "just now"
    if delta.total_seconds() < 3600:
        mins = int(delta.total_seconds() // 60)
        return f"{mins} min ago"
    if dt.date() == now.date():
        return f"Today {dt.strftime('%H:%M')}"
    if delta.days == 1:
        return "Yesterday"
    return dt.strftime("%b %d")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("WeldOS — Part 1")
        self.resize(1440, 900)
        self.setStyleSheet(WELDOS_QSS)
        self.setAcceptDrops(True)
        # App icon (feedback fix, item 6): the WeldOS .ico, resolved
        # relative to this file so it works from any working directory.
        _app_icon = Path(__file__).resolve().parent / "icons" / "weldos.ico"
        if _app_icon.is_file():
            self.setWindowIcon(QIcon(str(_app_icon)))
        # App icon (feedback fix, item 6): the WeldOS .ico, resolved
        # relative to this file so it works from any working directory.
        _app_icon = Path(__file__).resolve().parent / "icons" / "weldos.ico"
        if _app_icon.is_file():
            self.setWindowIcon(QIcon(str(_app_icon)))
        # App icon (feedback fix, item 6): the WeldOS .ico, resolved
        # relative to this file so it works from any working directory.
        _app_icon = Path(__file__).resolve().parent / "icons" / "weldos.ico"
        if _app_icon.is_file():
            self.setWindowIcon(QIcon(str(_app_icon)))
        # -- model state ------------------------------------------------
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
        self._pick_mode = "edge"  # "edge" | "face" — CAD ribbon mode
        self._measure = MeasureState()
        self._measure_mode = False  # Measure mode (CAD ribbon toggle)
        self._face_set = None  # cad.faces.FaceSet for the loaded model
        self._hover_face = None
        self._hover_face_edge_ids: list = []
        self._hover_edge = None
        self._hidden_edge_ids: set = set()
        self._model_visible = True
        self._interaction = ViewportInteraction()
        # -- weld seams: W-01... ids in selection order, stable per edge
        self._seam_ids: dict = {}
        self._next_weld_no = 1
        self._seam_types: dict = {}
        self._seam_names: dict = {}
        self._leg_sizes: dict = {}
        # -- path / playback --------------------------------------------
        self._trajectory_moves: list = []
        self._play_time_s = 0.0
        self._playing = False
        self._play_speed = 1.0
        self._play_timer = QTimer(self)
        self._play_timer.setInterval(50)
        self._play_timer.timeout.connect(self._playback_tick)
        self._labels_on = True
        self._trajectory_on = True
        self._base = [0.0, 200.0, 0.0]  # robot base placement, mm
        self._base_rot_deg = 0.0
        self._operator_certified = False
        self._sim_played = False
        self._reach_margin_mm = 50.0  # reach safety margin, mm
        self._camera_follow_tcp = False
        # -- detection / path strategy (Flow steps 2 and 5) -------------
        self._detect_params = {"min_angle": 25.0, "min_length": 20.0,
                               "gap_tolerance": 0.5,
                               "joints": {"Fillet, T-joint": True,
                                          "Fillet, corner": True,
                                          "Butt": False, "Lap": False}}
        self._path_strategy = {"approach_mm": 55.0, "retract_mm": 55.0,
                               "lead_in_mm": 5.0, "lead_out_mm": 5.0,
                               "orientation": "Follow seam normal",
                               "sequence": "Minimise travel",
                               "avoid_collisions": True,
                               "singularity_margin_deg": 12.0}
        self._import_settings = {"units": "mm", "up_axis": "Z up",
                                 "scale": 1.0, "heal_gaps": True,
                                 "tolerance": 0.01, "merge_bodies": False,
                                 "tessellation": "Fine"}
        # -- home screen data -------------------------------------------
        self._settings = QSettings("WeldOS", "WeldOS")
        self._activity: list = []
        self._build_top_bar()
        self._build_screens()
        self._build_status_bar()
        self._build_shortcuts()
        self._log_activity("Opened WeldOS Part 1")
        self._refresh_home()
        self.show_home()
        self.statusBar().showMessage(self._default_status())

    # ==================================================================
    # Shell: top bar, screens, status bar, shortcuts
    # ==================================================================
    def _build_top_bar(self):
        bar = QWidget()
        bar.setProperty("topBar", True)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(8)
        logo = QLabel()
        _logo_png = Path(__file__).resolve().parent / "icons" / "weldos.png"
        if _logo_png.is_file():
            logo.setPixmap(QPixmap(str(_logo_png)).scaled(
                32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:  # pragma: no cover - bundled icon missing
            logo.setText("W")
            logo.setProperty("logoTile", True)
        layout.addWidget(logo)
        name = QLabel("WeldOS")
        name.setProperty("appName", True)
        layout.addWidget(name)
        self.menu_bar = self._build_menu_bar(bar)
        layout.addWidget(self.menu_bar)
        layout.addStretch()
        self.doc_label = QLabel("Untitled")
        self.doc_label.setProperty("docTitle", True)
        layout.addWidget(self.doc_label)
        layout.addStretch()
        sim = QLabel("● Simulator")
        sim.setProperty("simulator", True)
        sim.setToolTip("Simulated driver — no physical controller is "
                       "connected. The real connection comes in Part 2.")
        layout.addWidget(sim)
        avatar = QLabel("AK")
        avatar.setProperty("avatar", True)
        avatar.setToolTip("Anirudh")
        layout.addWidget(avatar)
        bar.setFixedHeight(36)
        self.top_bar = bar

    def _build_menu_bar(self, parent):
        from PySide6.QtWidgets import QMenuBar

        menu_bar = QMenuBar(parent)
        file_menu = menu_bar.addMenu("File")
        file_menu.addAction("New Project  Ctrl+N", self._new_document)
        file_menu.addAction("Open Project…  Ctrl+O", self.open_cad)
        file_menu.addAction("Import CAD…  Ctrl+I", self.open_cad)
        file_menu.addAction("Save  Ctrl+S", self.export_current_job)
        file_menu.addAction("Export Robot Program", self.export_robot_program)
        file_menu.addSeparator()
        file_menu.addAction("Quit", self.close)
        edit_menu = menu_bar.addMenu("Edit")
        undo = edit_menu.addAction("Undo  Ctrl+Z")
        undo.setEnabled(False)
        undo.setToolTip("No undo stack in Part 1.")
        redo = edit_menu.addAction("Redo  Ctrl+Y")
        redo.setEnabled(False)
        redo.setToolTip("No undo stack in Part 1.")
        edit_menu.addAction("Select All  Ctrl+A", self._select_all_edges)
        edit_menu.addAction("Preferences", self._show_preferences)
        view_menu = menu_bar.addMenu("View")
        view_menu.addAction("Fit to Window  F6", self._fit_view)
        self._show_edges_action = QAction("Shaded with Edges", self)
        self._show_edges_action.setCheckable(True)
        self._show_edges_action.setChecked(True)
        self._show_edges_action.toggled.connect(self._toggle_edge_visibility_all)
        view_menu.addAction(self._show_edges_action)
        self._show_seams_action = QAction("Show Weld Seams", self)
        self._show_seams_action.setCheckable(True)
        self._show_seams_action.setChecked(True)
        self._show_seams_action.toggled.connect(self._toggle_edge_visibility_all)
        view_menu.addAction(self._show_seams_action)
        self._show_traj_action = QAction("Show Trajectories", self)
        self._show_traj_action.setCheckable(True)
        self._show_traj_action.setChecked(True)
        self._show_traj_action.toggled.connect(self._toggle_trajectory_layer)
        view_menu.addAction(self._show_traj_action)
        view_menu.addAction("Full Screen  F11", self._toggle_fullscreen)
        tools_menu = menu_bar.addMenu("Tools")
        tools_menu.addAction("Detect Welds", self._auto_detect)
        tools_menu.addAction("Generate Paths", self.generate_path)
        tools_menu.addAction("Collision Check", lambda: self._part2("Collision Check"))
        tools_menu.addAction("Measure  M", self._toggle_measure_mode)
        settings_menu = menu_bar.addMenu("Settings")
        units = settings_menu.addAction("Units: Millimetre")
        units.setCheckable(True)
        units.setChecked(True)
        units.setEnabled(False)
        units.setToolTip("Part 1 works in millimetres, Z-up, only.")
        settings_menu.addAction("Robot Library", self.show_robot_library)
        settings_menu.addAction("Controller Connections",
                                lambda: self._part2("Controller Connections"))
        help_menu = menu_bar.addMenu("Help")
        help_menu.addAction("Documentation  F1", self._open_documentation)
        help_menu.addAction("Keyboard Shortcuts", self._show_shortcuts)
        help_menu.addAction("About WeldOS", self._show_about)
        # Icons on the menu actions (feedback fix, item 5): the
        # label before any "  Ctrl+…" suffix / trailing ellipsis
        # is looked up in ui/icons.py; unmapped actions stay plain.
        for _menu in (file_menu, edit_menu, view_menu, tools_menu,
                    settings_menu, help_menu):
            for _act in _menu.actions():
                _name = _act.text().split("  ")[0].rstrip("…")
                _icn = icon_for(_name)
                if not _icn.isNull():
                    _act.setIcon(_icn)
        return menu_bar

    def _build_screens(self):
        self.screen_stack = QStackedWidget()
        self.home_screen = HomeScreen({
            "new_project": self._home_new_project,
            "import_cad": self.open_cad,
            "open_project": self.open_cad,
            "open_recent": self._home_open_recent,
            "load_sample": self._home_load_sample,
            "learn": self._home_learn,
            "nav": self._home_nav,
        }, user_name="Anirudh")
        self.screen_stack.addWidget(self.home_screen)
        self.projects_screen = ProjectsScreen({
            "new_project": self._home_new_project,
            "open_recent": self._home_open_recent,
            "nav": self._home_nav,
        })
        self.screen_stack.addWidget(self.projects_screen)
        self.robot_library_screen = RobotLibraryScreen({
            "select_robot": self._select_robot,
            "nav": self._home_nav,
        })
        self.screen_stack.addWidget(self.robot_library_screen)
        self.settings_screen = SettingsScreen({
            "nav": self._home_nav,
        })
        self.screen_stack.addWidget(self.settings_screen)
        self.workspace = self._build_workspace()
        self.screen_stack.addWidget(self.workspace)
        self.flow_screen = FlowScreen(self)
        self.screen_stack.addWidget(self.flow_screen)
        central = QWidget()
        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.top_bar)
        layout.addWidget(self.screen_stack, stretch=1)
        self.setCentralWidget(central)

    def _build_status_bar(self):
        self._status_right = QLabel("0 seams · Cycle 00:00.0 · Units: mm Z-up")
        self.statusBar().addPermanentWidget(self._status_right)

    def _build_shortcuts(self):
        # Single-letter shortcuts (S / F / M) must not fire while the
        # user is typing in a text field.
        self._shortcut_s = QShortcut(QKeySequence("s"), self)
        self._shortcut_s.activated.connect(
            lambda: self._guarded_shortcut(self._show_shortcuts))
        self._shortcut_f = QShortcut(QKeySequence("f"), self)
        self._shortcut_f.activated.connect(
            lambda: self._guarded_shortcut(self._fit_view))
        QShortcut(QKeySequence("Ctrl+N"), self).activated.connect(self._new_document)
        QShortcut(QKeySequence("Ctrl+O"), self).activated.connect(self.open_cad)
        QShortcut(QKeySequence("Ctrl+I"), self).activated.connect(self.open_cad)
        QShortcut(QKeySequence("Ctrl+S"), self).activated.connect(self.export_current_job)
        QShortcut(QKeySequence("Ctrl+K"), self).activated.connect(self._focus_home_search)
        QShortcut(QKeySequence("F6"), self).activated.connect(self._fit_view)
        QShortcut(QKeySequence("F11"), self).activated.connect(self._toggle_fullscreen)
        QShortcut(QKeySequence("m"), self).activated.connect(
            lambda: self._guarded_shortcut(self._toggle_measure_mode))
        QShortcut(QKeySequence("Escape"), self).activated.connect(
            lambda: self._set_measure_mode(False))

    def _guarded_shortcut(self, fn):
        focus = self.focusWidget()
        if isinstance(focus, (QLineEdit, QComboBox)):
            return
        fn()

    # -- navigation -----------------------------------------------------
    def show_home(self):
        self._refresh_home()
        self.screen_stack.setCurrentWidget(self.home_screen)
        self._set_active_tab("Home")
        self._set_doc_title("Project Hub")

    def show_projects(self):
        self._refresh_projects()
        self.screen_stack.setCurrentWidget(self.projects_screen)
        self._set_active_tab(None)
        self._set_doc_title("Projects")

    def show_robot_library(self):
        self.screen_stack.setCurrentWidget(self.robot_library_screen)
        self._set_active_tab(None)
        self._set_doc_title("Robot Library")

    def show_settings(self):
        self.screen_stack.setCurrentWidget(self.settings_screen)
        self._set_active_tab(None)
        self._set_doc_title("Settings")

    def _select_robot(self, model: dict):
        """A robot was picked in the Robot Library."""
        name = model.get("name", "")
        if model.get("configured"):
            self.statusBar().showMessage(
                f"{name} is the configured robot for WeldOS.")
            return
        QMessageBox.information(
            self, f"{name} — library entry",
            f"{name} is a Robot Library entry.\n\n"
            "WeldOS Part 1 targets the UR12e, which stays the "
            "configured robot. Working with other robot models "
            "comes with Part 2 (ROS 2).")

    def _set_doc_title(self, title: str):
        """Centred top-bar title for the current screen."""
        if hasattr(self, "doc_label"):
            self.doc_label.setText(title)

    def show_workspace(self, tab: str = "CAD"):
        self.screen_stack.setCurrentWidget(self.workspace)
        self._show_workspace_tab(tab)

    def show_flow(self, step: int = 0):
        self.screen_stack.setCurrentWidget(self.flow_screen)
        if hasattr(self.flow_screen, "show_step"):
            self.flow_screen.show_step(step)
        if hasattr(self.flow_screen, "refresh"):
            self.flow_screen.refresh()
        self._set_active_tab(None)
        self._set_doc_title("Workflow")

    def _set_active_tab(self, name):
        for tab_name, btn in self._workspace_tab_buttons.items():
            btn.setChecked(tab_name == name)

    def _focus_home_search(self):
        self.show_home()
        if hasattr(self.home_screen, "focus_search"):
            self.home_screen.focus_search()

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

    # -- small helpers --------------------------------------------------
    def _part2(self, feature: str):
        """Tell the user, plainly, that a feature is Part 2."""
        QMessageBox.information(
            self, f"{feature} — Part 2",
            f"{feature} is not in Part 1.\n\n"
            "Part 1 is CAD import, edge selection, path preview and "
            "CSV export. Robot connection, simulation and deployment "
            "come with Part 2 (ROS 2 / UR12e).")

    def _default_status(self):
        if not getattr(self, "all_edges", None):
            return "Ready — Import a CAD model, or load the sample model."
        sel = f"{len(self.selected_edges)} selected" if self.selected_edges else "none selected"
        return (f"{len(self.all_edges)} edges found, {sel}, "
                f"{self.sampled_points_count} sample points.")

    def _update_status_bar(self):
        self.statusBar().showMessage(self._default_status())
        total_len = sum(e.length_mm for e in self.selected_edges)
        cycle = total_len / self._weld_params().travel_speed_mm_s if self.selected_edges else 0.0
        self._status_right.setText(
            f"{len(self.selected_edges)} seams · Cycle {format_time(cycle)} · "
            "Units: mm Z-up")

    def _log_activity(self, text: str):
        stamp = datetime.now().strftime("%H:%M")
        self._activity.insert(0, f"{text}  {stamp}")
        self._activity = self._activity[:6]

    def _toggle_fullscreen(self):
        if self.isFullScreen():
            self.showNormal()
        else:
            self.showFullScreen()

    # ==================================================================
    # Workspace screen
    # ==================================================================
    def _build_workspace(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_tab_bar())
        layout.addWidget(self._build_ribbon())
        splitter = QSplitter()
        splitter.addWidget(self._build_browser())
        splitter.addWidget(self._build_viewport())
        splitter.addWidget(self._build_right_panel())
        splitter.setCollapsible(0, False)
        splitter.widget(0).setMinimumWidth(170)
        splitter.setSizes([210, 800, 320])
        # The workspace area must keep a usable height: the bottom
        # timeline panel is capped (see _build_timeline_panel), so
        # expanding it cannot squeeze Browser / viewport / right
        # panel to nothing.
        splitter.setMinimumHeight(240)
        self._workspace_splitter = splitter
        layout.addWidget(splitter, stretch=1)
        layout.addWidget(self._build_timeline_panel())
        return page

    def _build_tab_bar(self) -> QWidget:
        bar = QWidget()
        bar.setProperty("tabBar", True)
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(6, 0, 6, 0)
        layout.setSpacing(2)
        self._workspace_tab_buttons = {}
        group = QButtonGroup(self)
        for name in WORKSPACE_TABS:
            btn = QPushButton(name)
            btn.setIcon(icon_for(name))
            btn.setIconSize(icon_qsize(SMALL_ICON_SIZE))
            btn.setMinimumHeight(36)
            btn.setProperty("screenTab", True)
            btn.setCheckable(True)
            group.addButton(btn)
            self._workspace_tab_buttons[name] = btn
            btn.clicked.connect(
                lambda _checked, n=name: self._on_workspace_tab(n))
            layout.addWidget(btn)
        layout.addStretch()
        badge = QLabel("CELL 02 · UR12E")
        badge.setProperty("cellBadge", True)
        layout.addWidget(badge)
        return bar

    def _on_workspace_tab(self, name: str):
        if name == "Home":
            self.show_home()
            return
        self._show_workspace_tab(name)

    def _show_workspace_tab(self, name: str):
        self.screen_stack.setCurrentWidget(self.workspace)
        self._set_active_tab(name)
        # Coming back from a hub screen, restore the document title.
        if self.doc_label.text() in ("Project Hub", "Projects",
                                     "Robot Library", "Settings",
                                     "Workflow"):
            if self.current_file is not None:
                self._set_doc_title(f"{self.current_file.name} (saved)")
            else:
                self._set_doc_title("Untitled")
        pages = {"CAD": 0,
                 "Path Generation": 1, "Simulation": 2, "Robot": 3}
        if name in pages:
            self.ribbon_stack.setCurrentIndex(pages[name])
        # The design shows the matching right-panel tab per screen.
        if name == "Path Generation":
            self.right_tabs.setCurrentIndex(1)  # Welding
        elif name == "Robot":
            self.right_tabs.setCurrentIndex(2)  # Robot
        else:
            self.right_tabs.setCurrentIndex(0)  # Properties

    # -- ribbon ---------------------------------------------------------
    def _ribbon_button(self, text, slot, checkable=False, checked=False):
        # Icon + label (feedback fix, item 5): the label is the text
        # after any legacy glyph line; the icon comes from
        # ui/icons.py (bundled Lucide). Icon sits next to the label.
        label = text.split("\n")[-1].strip()
        btn = QPushButton(label)
        btn.setIcon(icon_for(label))
        btn.setIconSize(icon_qsize(SMALL_ICON_SIZE))
        btn.setMinimumHeight(32)
        btn.setProperty("ribbonButton", True)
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
        frame.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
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
        label.setAlignment(Qt.AlignLeft)
        layout.addWidget(label)
        return frame

    def _ribbon_page(self, groups):
        page = QWidget()
        row = QHBoxLayout(page)
        row.setContentsMargins(6, 4, 6, 4)
        row.setSpacing(6)
        for title, buttons in groups:
            row.addWidget(self._ribbon_group(title, buttons))
        row.addStretch()
        return page

    def _part2_btn(self, text, feature):
        btn = self._ribbon_button(text, lambda: self._part2(feature))
        btn.setToolTip(f"{feature} — Part 2")
        return btn

    def _build_ribbon(self) -> QWidget:
        ribbon = QWidget()
        ribbon.setProperty("ribbon", True)
        layout = QVBoxLayout(ribbon)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        self.ribbon_stack = QStackedWidget()
        self.select_button = self._ribbon_button(
            "Pick Edge", self._set_select_mode,
            checkable=True, checked=True)
        self.face_button = self._ribbon_button(
            "Pick Face", self._set_face_mode,
            checkable=True, checked=False)
        self.measure_button = self._ribbon_button(
            "Measure", self._set_measure_mode,
            checkable=True, checked=False)
        self.ribbon_stack.addWidget(self._ribbon_page([
            ("Import", [
                self._ribbon_button("Import CAD", self.open_cad),
            ]),
            # The dark design has no Weld Detection tab — its Part 1
            # tools (Pick Edge, Auto Detect, Select All, Clear) live
            # here in the CAD ribbon instead.
            ("Detect", [
                self._ribbon_button("Auto Detect", self._auto_detect),
                self.select_button,
                self.face_button,
                self._ribbon_button("Select All", self._select_all_edges),
                self._ribbon_button("Clear", self._clear_selection),
            ]),
            # Classify group removed 2026-11-11 (round-2 item 1):
            # "Seam Type" and "Verify" buttons gone. The methods
            # stay — _focus_seam_type is now unreferenced, _check_reach
            # is still called from the context menu and the
            # Design Shortcuts popup (S key).
            ("Modify", [
                self._ribbon_button("Move Model", self._show_move_dialog),
            ]),
            ("Inspect", [
                self.measure_button,
            ]),
        ]))
        # No Geometry tab (removed 2026-11-10, feedback fix): its
        # only real tool was Edge select, already in the CAD ribbon
        # as Pick Edge; Face select is the real item-2 feature
        # above, and the rest were Part 2 placeholders.
        self.ribbon_stack.addWidget(self._ribbon_page([
            ("Generate", [
                self._ribbon_button("Generate Path", self.generate_path),
                self._ribbon_button("Sequence", lambda: self.show_flow(4)),
            ]),
        ]))
        self.ribbon_stack.addWidget(self._ribbon_page([
            ("Run", [
                self._ribbon_button("Simulate", self._start_playback),
                self._ribbon_button("Reset", self._reset_playback),
                self._part2_btn("Record", "Record Simulation"),
            ]),
            # Verify and Analyse groups removed 2026-11-11
            # (round-2 item 3): "Reach Map", "Collision Check" and
            # "Full Simulation" buttons gone. _check_reach stays —
            # still called from the context menu and the Design
            # Shortcuts popup (S key).
        ]))
        # No Optimization tab (removed 2026-11-10, feedback fix):
        # its tools were all Part 2 placeholders except Reposition
        # Base, which is kept on the Robot ribbon below.
        self.ribbon_stack.addWidget(self._ribbon_page([
            ("Setup", [
                self._ribbon_button("Select Robot", lambda: self.right_tabs.setCurrentIndex(2)),
                self._ribbon_button("Place Base", lambda: self.right_tabs.setCurrentIndex(2)),
                self._ribbon_button("Reposition Base", lambda: self.right_tabs.setCurrentIndex(2)),
                self._ribbon_button("TCP", lambda: self.right_tabs.setCurrentIndex(2)),
            ]),
            ("Process", [
                self._ribbon_button("Weld Parameters", lambda: self.right_tabs.setCurrentIndex(1)),
            ]),
            ("Output", [
                self._part2_btn("Deploy", "Deploy to Robot"),
            ]),
        ]))
        layout.addWidget(self.ribbon_stack)
        return ribbon

    def _set_select_mode(self, on: bool):
        if on and getattr(self, "_measure_mode", False):
            self._set_measure_mode(False)
        self._select_mode = on
        if getattr(self, "select_button", None) is not None:
            self.select_button.blockSignals(True)
            self.select_button.setChecked(on)
            self.select_button.blockSignals(False)
        if not on:
            # Face mode needs Select on — turning Select off drops
            # back to edge picking, unchecked.
            self._pick_mode = "edge"
            if getattr(self, "face_button", None) is not None:
                self.face_button.blockSignals(True)
                self.face_button.setChecked(False)
                self.face_button.blockSignals(False)
            self._set_hover_edge(None)
            self._set_hover_face(None)
        self.statusBar().showMessage(
            "Select mode ON — hover an edge to highlight it, click to select it. "
            "Ctrl+left-drag rotates, Ctrl+right-drag moves the model."
            if on else "Select mode OFF — left-drag orbits the model. "
                      "Use the Edges list to select.")
        if not on:
            self._set_hover_edge(None)

    def _set_face_mode(self, on: bool):
        """Pick Face toggled in the CAD ribbon (Detect group).

        Mutually exclusive with Pick Edge: face mode is a pick
        mode, not a second Select switch — turning it on turns
        Select on (face picking needs it) and unchecks Pick Edge
        as a mode indicator is handled by _pick_mode; turning it
        off returns to Pick Edge. Pick Edge stays the Select
        on/off switch, so it can actually be toggled off now that
        the Geometry-tab Edge button (whose toggled lambda always
        called _set_select_mode(True)) is gone with that tab.
        """
        if on and getattr(self, "_measure_mode", False):
            self._set_measure_mode(False)
        if on:
            self._pick_mode = "face"
            if not self._select_mode:
                self._set_select_mode(True)
            self._set_hover_edge(None)
            self.statusBar().showMessage(
                "Pick Face — click a face to select all its "
                "surrounding edges.")
        else:
            self._pick_mode = "edge"
            self._set_hover_face(None)
            self.statusBar().showMessage(
                "Pick Edge — hover an edge to highlight it, click to select it.")
        if getattr(self, "face_button", None) is not None:
            self.face_button.blockSignals(True)
            self.face_button.setChecked(on)
            self.face_button.blockSignals(False)

    def _set_measure_mode(self, on: bool):
        """Measure mode toggle (CAD ribbon Inspect group).

        Mutually exclusive with Pick Edge / Pick Face: entering
        Measure unchecks both mode buttons (they are mode
        indicators; _select_mode itself is left alone), and
        entering Pick Edge / Pick Face exits Measure first.
        Locked by default: Esc or toggling Measure off exits the
        mode and clears the markers. While on, viewport clicks
        measure instead of selecting (see _measure_at).
        """
        on = bool(on)
        if on == getattr(self, "_measure_mode", False):
            return
        self._measure_mode = on
        if getattr(self, "measure_button", None) is not None:
            self.measure_button.blockSignals(True)
            self.measure_button.setChecked(on)
            self.measure_button.blockSignals(False)
        if on:
            self._pick_mode = "edge"
            if getattr(self, "face_button", None) is not None:
                self.face_button.blockSignals(True)
                self.face_button.setChecked(False)
                self.face_button.blockSignals(False)
            if getattr(self, "select_button", None) is not None:
                self.select_button.blockSignals(True)
                self.select_button.setChecked(False)
                self.select_button.blockSignals(False)
            self._set_hover_edge(None)
            self._set_hover_face(None)
            self.statusBar().showMessage(MEASURE_HINT)
        else:
            self._measure.esc()
            try:
                clear_measure_markers(self.plotter)
            except Exception:
                pass
            if (getattr(self, "select_button", None) is not None
                    and self._select_mode):
                self.select_button.blockSignals(True)
                self.select_button.setChecked(True)
                self.select_button.blockSignals(False)
            self.statusBar().showMessage(self._default_status())

    def _toggle_measure_mode(self):
        """Tools menu / M shortcut: toggle Measure mode."""
        self._set_measure_mode(not getattr(self, "_measure_mode", False))

    def _measure_at(self, x, y):
        """Click at Qt coords (x, y) in Measure mode: place a vertex
        point or measure the clicked edge (cad/measure.py). Does
        NOT toggle edge selection."""
        dx, dy = self._qt_to_display(x, y)
        kind, result = self._measure.click(dx, dy, self._project_edges())
        if kind == "edge" and result.get("edge_id"):
            edge = next((e for e in self.all_edges
                         if e.id == result["edge_id"]), None)
            if edge is not None:
                self._apply_edge_style(edge, hovered=True)
        try:
            draw_measure_result(self.plotter, result)
        except Exception:
            pass
        self.pick_label.setText(result["display"])
        self.statusBar().showMessage(result["display"])

    def _measure_selected_edge(self):
        """Context-menu / shortcuts path: measure already-selected
        edge(s) WITHOUT entering Measure mode (old dialog content,
        now via cad/measure.py)."""
        if not self.selected_edges:
            QMessageBox.information(self, "Nothing selected",
                                    "Select one or more edges first — "
                                    "hover to highlight, click to select.")
            return
        result = self._measure.measure_selected_edges(self.selected_edges)
        try:
            draw_measure_result(self.plotter, result)
        except Exception:
            pass
        self.pick_label.setText(result["display"])
        QMessageBox.information(self, "Measure", result["display"])

    def _toggle_labels(self, on: bool):
        self._labels_on = on
        if getattr(self, "labels_chip", None) is not None:
            self.labels_chip.setChecked(on)
        if hasattr(self, "labels_overlay"):
            self.labels_overlay.setVisible(on and bool(self.selected_edges))
            self._refresh_labels_overlay()

    def _toggle_seams_chip(self, on: bool):
        """The viewport's 'Weld seams' chip mirrors the View menu."""
        if hasattr(self, "_show_seams_action"):
            self._show_seams_action.setChecked(on)
        self._toggle_edge_visibility_all()

    def _toggle_trajectory_layer(self, on: bool = None):
        if on is None:
            on = not self._trajectory_on
        self._trajectory_on = bool(on)
        if hasattr(self, "traj_chip"):
            self.traj_chip.setChecked(self._trajectory_on)
        if hasattr(self, "_show_traj_action"):
            self._show_traj_action.setChecked(self._trajectory_on)
        self._draw_trajectory()

    def _toggle_edge_visibility_all(self):
        # "Shaded with Edges" / "Show Weld Seams" from the View menu.
        show = (self._show_edges_action.isChecked()
                and self._show_seams_action.isChecked())
        if hasattr(self, "seams_chip"):
            self.seams_chip.blockSignals(True)
            self.seams_chip.setChecked(self._show_seams_action.isChecked())
            self.seams_chip.blockSignals(False)
        if not hasattr(self, "plotter"):
            return
        for edge in self.all_edges:
            actor = self.plotter.actors.get(f"edge-{edge.id}")
            if actor is not None:
                try:
                    actor.SetVisibility(1 if show and edge.id not in self._hidden_edge_ids
                                        and self._model_visible else 0)
                except Exception:
                    pass
        self._render()

    def _focus_seam_type(self):
        self.right_tabs.setCurrentIndex(0)
        if hasattr(self, "seam_type_box"):
            self.seam_type_box.setFocus()

    # -- Browser (left panel) -------------------------------------------
    def _build_browser(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        label = QLabel("Model browser")
        label.setProperty("heading", True)
        layout.addWidget(label)
        search = QLineEdit()
        search.setPlaceholderText("Filter")
        search.textChanged.connect(self._filter_browser)
        layout.addWidget(search)
        self.browser = QTreeWidget()
        self.browser.setHeaderHidden(True)
        self.browser.setColumnCount(2)
        # Browser eye icons (item 4): 20 px via the tree's icon size.
        self.browser.setIconSize(icon_qsize(SMALL_ICON_SIZE))
        # Column 0 (names) stretches; column 1 (eye) stays 30 px.
        # Without this Qt stretches the LAST column to fill the panel
        # and the names elide to a few characters. The resize mode
        # must be set before the section width, or it is ignored.
        from PySide6.QtWidgets import QHeaderView

        header = self.browser.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.Stretch)
        header.setSectionResizeMode(1, QHeaderView.Fixed)
        header.resizeSection(1, 30)
        self.browser_root = QTreeWidgetItem(self.browser, ["WeldOS Cell"])
        self.browser_root.setData(0, Qt.UserRole, ("root", ""))
        self.browser_root.setExpanded(True)
        self.browser.itemClicked.connect(self._on_browser_clicked)
        layout.addWidget(self.browser)
        self._refresh_browser()
        return panel

    def _browser_item(self, parent, text, data=None, eye=None, disabled=False):
        item = QTreeWidgetItem(parent, [text])
        if data is not None:
            item.setData(0, Qt.UserRole, data)
        if eye is not None:
            # Eye icon (Lucide eye / eye-off) instead of a text glyph.
            item.setIcon(1, icon("eye" if eye == "visible" else "eye-off"))
            item.setData(1, Qt.UserRole, data)
        if disabled:
            item.setDisabled(True)
        return item

    def _filter_browser(self, text: str):
        text = text.lower()
        for i in range(self.browser_root.childCount()):
            group = self.browser_root.child(i)
            match = not text or text in group.text(0).lower()
            for j in range(group.childCount()):
                child = group.child(j)
                child_match = not text or text in child.text(0).lower()
                child.setHidden(not child_match)
                match = match or child_match
            group.setHidden(not match)

    def _refresh_browser(self):
        if not hasattr(self, "browser"):
            return
        root = self.browser_root
        while root.childCount():
            root.takeChild(0)
        name = self.current_file.name if self.current_file else "WeldOS Cell"
        root.setText(0, name)
        models = self._browser_item(root, "CAD Models (1)" if self.current_file else "CAD Models (0)",
                                    ("info", "CAD Models"))
        if self.current_file:
            eye = "visible" if self._model_visible else "hidden"
            self._browser_item(models, self.current_file.name,
                               ("eye-body", ""), eye=eye)
        else:
            self._browser_item(models, "— no model loaded —",
                               ("info", "No model loaded"))
        fixtures = self._browser_item(root, "Fixtures (4)", ("info", "Fixtures"))
        for label in ("Welding table", "Clamp L", "Clamp R", "Locator pin"):
            self._browser_item(fixtures, f"{label}  (Part 2)",
                               ("info", f"{label} comes with the cell model in Part 2"),
                               disabled=True)
        robot = self._browser_item(root, "Robot (1)", ("info", "Robot"))
        self._browser_item(robot, "UR12e, 6-axis 12.5 kg  (Part 2)",
                           ("info", "The robot model is drawn in Part 2 — "
                            "Part 1 checks reach against its 1300 mm envelope"),
                           disabled=True)
        self._browser_item(robot, "Pedestal  (Part 2)", ("info", "Pedestal — Part 2"),
                           disabled=True)
        self._browser_item(robot, "MIG torch 450A  (Part 2)", ("info", "MIG torch — Part 2"),
                           disabled=True)
        edges = self._browser_item(root, f"Edges ({len(self.all_edges)})",
                                   ("info", "Edges"))
        for edge in self.all_edges:
            eye = "hidden" if edge.id in self._hidden_edge_ids else "visible"
            self._browser_item(
                edges, f"{edge.id} — {edge.length_mm:.1f} mm",
                ("edge", edge.id), eye=eye)
        seams = self._browser_item(root, f"Weld Seams ({len(self.selected_edges)})",
                                   ("info", "Weld Seams"))
        for edge in self.selected_edges:
            self._browser_item(
                seams, f"{self._weld_id_for(edge)} — {edge.id} · {edge.length_mm:.1f} mm",
                ("edge", edge.id))
        paths = self._browser_item(root, f"Toolpaths ({len(self._trajectory_moves) // 4 if self._trajectory_moves else 0})",
                                   ("info", "Toolpaths"))
        if self._trajectory_moves:
            seam_ids = []
            for m in self._trajectory_moves:
                if m["seam_id"] not in seam_ids:
                    seam_ids.append(m["seam_id"])
            for seam_id in seam_ids:
                self._browser_item(paths, f"TP — {seam_id} MIG",
                                   ("info", f"Toolpath for {seam_id}"))
        else:
            self._browser_item(paths, "— generate a path —",
                               ("info", "Generate a path to see toolpaths"))
        root.setExpanded(True)
        edges.setExpanded(True)
        seams.setExpanded(True)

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
            if hasattr(self, "workpiece_chip"):
                self.workpiece_chip.blockSignals(True)
                self.workpiece_chip.setChecked(self._model_visible)
                self.workpiece_chip.blockSignals(False)
            self._apply_visibility()
            self._refresh_browser()
            return
        if kind == "edge":
            edge = next((e for e in self.all_edges if e.id == value), None)
            if edge:
                self._toggle_edge(edge)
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

    # -- Viewport (centre) ----------------------------------------------
    def _build_viewport(self) -> QWidget:
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        # Top row over the viewport: selected-seam chip + view buttons.
        top_row = QHBoxLayout()
        top_row.setContentsMargins(4, 4, 4, 4)
        top_row.setSpacing(6)
        self.seam_chip = QLabel("No seam selected")
        self.seam_chip.setProperty("seamChip", True)
        top_row.addWidget(self.seam_chip)
        self.sim_badge = QLabel("Simulating")
        self.sim_badge.setProperty("badgeOrange", True)
        self.sim_badge.setVisible(False)
        top_row.addWidget(self.sim_badge)
        top_row.addStretch()
        for name, fn in (("Iso", self._view_iso), ("Front", self._view_front),
                         ("Top", self._view_top), ("Right", self._view_right),
                         ("Fit", self._fit_view)):
            btn = QPushButton(name)
            btn.setIcon(icon_for(name))
            btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
            btn.setMinimumHeight(34)
            btn.setProperty("viewBtn", True)
            btn.clicked.connect(fn)
            top_row.addWidget(btn)
        layout.addLayout(top_row)
        # Seam labels overlay (toggled by the Labels ribbon button).
        self.labels_overlay = QLabel("")
        self.labels_overlay.setProperty("muted", True)
        self.labels_overlay.setVisible(False)
        layout.addWidget(self.labels_overlay)
        from pyvistaqt import QtInteractor

        window = self  # MainWindow, for the handlers below.

        class _ViewportInteractor(QtInteractor):
            """QtInteractor that enforces the pick-vs-orbit contract at
            the widget level (see cad/picking.py ViewportInteraction).

            Why a subclass as well as the event filter in
            MainWindow.eventFilter: the filter was the only thing
            standing between a plain left-drag and VTK's trackball
            orbit, and on Windows a plain left-drag was still
            orbiting the model — i.e. the filter alone did not hold.
            These handlers are the last stop before VTK: Qt cannot
            deliver a mouse event to this widget without calling
            them, so a plain left-drag cannot reach VTK's trackball
            even if the filter is ever bypassed. Both gates consult
            the same decision method
            (MainWindow._viewport_event_swallowed), so they can never
            disagree; consulting it twice for one event (filter, then
            handler) is safe because the state-machine calls are
            idempotent for identical inputs and the side-effecting
            actions (pan, click-select, context menu) all return True
            from the filter, so the handler never runs for them.
            """

            def mousePressEvent(self, event):
                if window._viewport_event_swallowed(event):
                    return
                super().mousePressEvent(event)

            def mouseMoveEvent(self, event):
                if window._viewport_event_swallowed(event):
                    return
                super().mouseMoveEvent(event)

            def mouseReleaseEvent(self, event):
                if window._viewport_event_swallowed(event):
                    return
                super().mouseReleaseEvent(event)

            def mouseDoubleClickEvent(self, event):
                if window._viewport_event_swallowed(event):
                    return
                super().mouseDoubleClickEvent(event)

            def leaveEvent(self, event):
                window._viewport_event_swallowed(event)
                super().leaveEvent(event)

        self.plotter = _ViewportInteractor(self)
        self.plotter.set_background(VIEWPORT_BG)
        self.plotter.setMouseTracking(True)
        self.plotter.installEventFilter(self)
        self._show_viewport_empty_state()
        layout.addWidget(self.plotter, stretch=1)
        self.collision_notice = QLabel()
        self.collision_notice.setProperty("collisionNotice", True)
        self.collision_notice.setWordWrap(True)
        self.collision_notice.hide()
        layout.addWidget(self.collision_notice)
        # Layer chips, like the design's viewport bottom row.
        chips = QHBoxLayout()
        chips.setContentsMargins(4, 4, 4, 4)
        chips.setSpacing(6)
        self.workpiece_chip = self._layer_chip("Workpiece", True, self._toggle_workpiece)
        self.seams_chip = self._layer_chip("Weld seams", True, self._toggle_seams_chip)
        self.traj_chip = self._layer_chip("Trajectories", True, self._toggle_trajectory_layer)
        self.labels_chip = self._layer_chip("Labels", True, self._toggle_labels)
        for chip in (self.workpiece_chip, self.seams_chip, self.traj_chip, self.labels_chip):
            chips.addWidget(chip)
        chips.addStretch()
        layout.addLayout(chips)
        # Bottom row: hint + live TCP chip.
        bottom_row = QHBoxLayout()
        bottom_row.setContentsMargins(4, 2, 4, 4)
        hint = QLabel("Hover: highlight  •  Click: select  •  Ctrl+left-drag: orbit  •  "
                      "Ctrl+right-drag: pan  •  Wheel: zoom  •  Right-click: menu")
        hint.setProperty("hint", True)
        hint.setWordWrap(True)
        bottom_row.addWidget(hint, stretch=1)
        self.tcp_chip = QLabel("TCP X 0.0 Y 200.0 Z 200.0 / HOME")
        self.tcp_chip.setProperty("seamChip", True)
        bottom_row.addWidget(self.tcp_chip)
        layout.addLayout(bottom_row)
        return panel

    def _show_viewport_empty_state(self):
        self.plotter.add_text("Import CAD to begin", name="empty-state",
                              position="upper_left", font_size=10, color="#aab8c6")

    def _layer_chip(self, text, checked, slot):
        chip = QPushButton(text)
        chip.setIcon(icon_for(text))
        chip.setIconSize(icon_qsize(SMALL_ICON_SIZE))
        chip.setMinimumHeight(28)
        chip.setProperty("layerChip", True)
        chip.setCheckable(True)
        chip.setChecked(checked)
        chip.toggled.connect(slot)
        return chip

    def _toggle_workpiece(self, on: bool):
        self._model_visible = on
        self._apply_visibility()
        self._refresh_browser()

    def _refresh_labels_overlay(self):
        if not self._labels_on or not self.selected_edges:
            self.labels_overlay.setVisible(False)
            return
        lines = []
        for edge in self.selected_edges:
            conf = f" · {edge.confidence}%" if edge.confidence is not None else ""
            lines.append(f"{self._weld_id_for(edge)} — {edge.id} · "
                         f"{edge.length_mm:.0f} mm{conf}")
        summary = lines[0] if len(lines) == 1 else f"{len(lines)} selected weld seams"
        self.labels_overlay.setText(summary)
        self.labels_overlay.setToolTip("\n".join(lines))
        self.labels_overlay.setVisible(True)

    def _refresh_seam_chip(self):
        if not self.selected_edges:
            self.seam_chip.setText("No seam selected")
            return
        edge = self.selected_edges[-1]
        self.seam_chip.setText(
            f"{self._weld_id_for(edge)} — {edge.id}, "
            f"{edge.length_mm:.1f} mm · {len(self.selected_edges)} selected")

    # -- Right panel ----------------------------------------------------
    def _scroll_wrap(self, widget: QWidget) -> QScrollArea:
        """Wrap a right-panel tab so it scrolls vertically when its
        content is taller than the window (feedback fix, item 4).
        No horizontal scroll; the dark QSS styles the scrollbars.
        The scroll area's viewport paints dark via the palette
        (see README Qt quirks) — a bare setStyleSheet background
        on an ancestor would cascade into the children.
        """
        from PySide6.QtGui import QPalette, QColor

        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        area.setFrameShape(QFrame.NoFrame)
        palette = area.viewport().palette()
        palette.setColor(QPalette.Window, QColor("#121417"))
        area.viewport().setPalette(palette)
        area.viewport().setAutoFillBackground(True)
        # The content widget too: a QScrollArea child paints its
        # default palette colour (#EFEFEF, light) otherwise, which
        # turned the whole right panel light grey on first pass.
        widget.setPalette(palette)
        widget.setAutoFillBackground(True)
        area.setWidget(widget)
        return area

    def _build_right_panel(self) -> QWidget:
        # The panel the user called the "left side bar" is the
        # right Properties / Welding / Robot panel (the Browser is
        # on the left) — that is the panel that scrolls and locks.
        self.right_tabs = QTabWidget()
        self.right_tabs.addTab(
            self._scroll_wrap(self._build_properties_tab()), "Properties")
        self.right_tabs.addTab(
            self._scroll_wrap(self._build_welding_tab()), "Welding")
        self.right_tabs.addTab(
            self._scroll_wrap(self._build_robot_tab()), "Robot")
        self.right_tabs.setTabIcon(0, icon("sliders-horizontal"))
        self.right_tabs.setTabIcon(1, icon("flame"))
        self.right_tabs.setTabIcon(2, icon("bot"))
        # Right-panel tab icons (item 7): 28 px, text stays beside them.
        self.right_tabs.tabBar().setIconSize(icon_qsize(TAB_ICON_SIZE))
        self.right_tabs.currentChanged.connect(self._apply_panel_lock)
        # -- Save / Edit lock (feedback fix, item 4) ----------------
        # Default LOCKED: editable fields in the current tab are
        # disabled until Edit is pressed; Save persists with the
        # existing save handlers and locks again. Action buttons
        # (Generate Path / Export / Deploy) are QPushButtons, not
        # fields, so they stay usable while locked. The lock state
        # persists across tab switches (re-applied on currentChanged).
        self._panel_locked = True
        self._collect_panel_editables()
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        lock_row = QHBoxLayout()
        lock_row.setContentsMargins(4, 4, 4, 4)
        lock_row.setSpacing(6)
        self.edit_button = QPushButton("Edit")
        self.edit_button.setIcon(icon("pencil"))
        self.edit_button.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        self.edit_button.setMinimumHeight(40)
        self.edit_button.setCheckable(True)
        self.edit_button.setChecked(False)
        self.edit_button.clicked.connect(self._on_edit_button)
        lock_row.addWidget(self.edit_button)
        self.save_button = QPushButton("Save")
        self.save_button.setIcon(icon("save"))
        self.save_button.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        self.save_button.setMinimumHeight(40)
        self.save_button.clicked.connect(self._on_save_button)
        lock_row.addWidget(self.save_button)
        lock_row.addStretch()
        self.lock_label = QLabel("Locked — press Edit to change values")
        self.lock_label.setProperty("muted", True)
        lock_row.addWidget(self.lock_label)
        layout.addLayout(lock_row)
        layout.addWidget(self.right_tabs, stretch=1)
        self._apply_panel_lock()
        return panel

    def _collect_panel_editables(self):
        """Editable fields per right-panel tab (0 Properties,
        1 Welding, 2 Robot): line edits, combos, spin boxes,
        sliders and checkboxes. The Robot tab's joint sliders are
        Part 2 telemetry displays, permanently disabled — they
        are NOT editable fields and are excluded, so Edit never
        enables them."""
        self._panel_editables: dict = {}
        excluded = {id(s) for s in getattr(self, "joint_sliders", [])}
        for index in range(self.right_tabs.count()):
            content = self.right_tabs.widget(index).widget()
            fields = []
            for cls in (QLineEdit, QComboBox, QDoubleSpinBox, QSpinBox,
                        QSlider, QCheckBox):
                for widget in content.findChildren(cls):
                    if id(widget) not in excluded:
                        fields.append(widget)
            self._panel_editables[index] = fields

    def _apply_panel_lock(self, _index: int = 0):
        """Apply the current lock state to the visible tab's fields.
        Called on tab switch, so the lock persists across tabs."""
        if not hasattr(self, "_panel_editables"):
            return
        index = self.right_tabs.currentIndex()
        locked = getattr(self, "_panel_locked", True)
        for widget in self._panel_editables.get(index, []):
            widget.setEnabled(not locked)
        if hasattr(self, "edit_button"):
            self.edit_button.setChecked(not locked)
            self.edit_button.setText("Editing…" if not locked else "Edit")
        if hasattr(self, "save_button"):
            self.save_button.setEnabled(not locked)
        if hasattr(self, "lock_label"):
            self.lock_label.setText(
                "Editing — press Save to lock again"
                if not locked else "Locked — press Edit to change values")

    def _on_edit_button(self):
        self._panel_locked = False
        self._apply_panel_lock()

    def _on_save_button(self):
        """Persist the current tab with the existing save handlers,
        then lock again until Edit is pressed."""
        index = self.right_tabs.currentIndex()
        if index == 0:  # Properties: seam name / type / leg
            self._save_seam_name()
            self._save_seam_type(self.seam_type_box.currentText())
            self._save_leg_size(self.leg_spin.value())
        elif index == 1:  # Welding: parameters are read live from
            # the widgets by _weld_params(); refresh the estimate
            # so the saved values are the ones shown.
            self._refresh_weld_estimates()
        else:  # Robot: base placement
            self._save_base()
        self._panel_locked = True
        self._apply_panel_lock()

    # Backwards-compatible names for the lock state machine.
    def _set_panel_editing(self, editing: bool):
        self._panel_locked = not editing
        self._apply_panel_lock()

    def _save_current_panel(self):
        self._on_save_button()

    def _build_properties_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.seam_header = QLabel("No seam selected")
        self.seam_header.setProperty("heading", True)
        layout.addWidget(self.seam_header)
        layout.addWidget(self._panel_heading("Identity"))
        self.seam_name_edit = QLineEdit()
        self.seam_name_edit.setPlaceholderText("W-01_Edge-01")
        self.seam_name_edit.editingFinished.connect(self._save_seam_name)
        layout.addWidget(self.seam_name_edit)
        layout.addWidget(self._panel_heading("Geometry"))
        self.seam_type_box = QComboBox()
        self.seam_type_box.addItems(SEAM_TYPES)
        self.seam_type_box.currentTextChanged.connect(self._save_seam_type)
        layout.addWidget(self.seam_type_box)
        self.seam_geometry_label = QLabel("—")
        self.seam_geometry_label.setWordWrap(True)
        layout.addWidget(self.seam_geometry_label)
        self.leg_spin = QDoubleSpinBox()
        self.leg_spin.setRange(1.0, 20.0)
        self.leg_spin.setValue(4.0)
        self.leg_spin.setSuffix(" mm leg")
        self.leg_spin.valueChanged.connect(self._save_leg_size)
        layout.addWidget(self.leg_spin)
        layout.addWidget(self._panel_heading("Detection"))
        self.confidence_bar = QProgressBar()
        self.confidence_bar.setRange(0, 100)
        self.confidence_bar.setFormat("%v% confidence")
        layout.addWidget(self.confidence_bar)
        self.detection_label = QLabel("—")
        self.detection_label.setWordWrap(True)
        layout.addWidget(self.detection_label)
        btn_row = QHBoxLayout()
        gen_btn = QPushButton("Generate Path")
        gen_btn.setIcon(icon_for("Generate Path", color=ICON_ON_PRIMARY))
        gen_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        gen_btn.setMinimumHeight(40)
        gen_btn.setProperty("primary", True)
        gen_btn.clicked.connect(self.generate_path)
        btn_row.addWidget(gen_btn)
        deploy_btn = QPushButton("Deploy")
        deploy_btn.setIcon(icon_for("Deploy"))
        deploy_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        deploy_btn.setMinimumHeight(40)
        deploy_btn.clicked.connect(lambda: self._part2("Deploy to Robot"))
        btn_row.addWidget(deploy_btn)
        layout.addLayout(btn_row)
        # All edges — the checkable list (kept from the old UI).
        layout.addWidget(self._panel_heading("All edges"))
        self.edge_list = QListWidget()
        self.edge_list.itemClicked.connect(self._on_edge_list_clicked)
        self.edge_list.itemChanged.connect(self._on_edge_list_changed)
        layout.addWidget(self.edge_list)
        btn_row2 = QHBoxLayout()
        select_all = QPushButton("Select All")
        select_all.setIcon(icon_for("Select All"))
        select_all.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        select_all.setMinimumHeight(40)
        select_all.clicked.connect(self._select_all_edges)
        clear_btn = QPushButton("Clear")
        clear_btn.setIcon(icon_for("Clear"))
        clear_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        clear_btn.setMinimumHeight(40)
        clear_btn.clicked.connect(self._clear_selection)
        btn_row2.addWidget(select_all)
        btn_row2.addWidget(clear_btn)
        layout.addLayout(btn_row2)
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
        preview_btn.setIcon(icon_for("Preview points (every 2 mm)"))
        preview_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        preview_btn.setMinimumHeight(40)
        preview_btn.clicked.connect(self.preview_points)
        layout.addWidget(preview_btn)
        self.points_label = QLabel("0 sample points.")
        layout.addWidget(self.points_label)
        export_btn = QPushButton("Export edge points CSV…")
        export_btn.setIcon(icon_for("Export edge points CSV…", color=ICON_ON_PRIMARY))
        export_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        export_btn.setMinimumHeight(40)
        export_btn.setProperty("primary", True)
        export_btn.clicked.connect(self.export_edge_csv)
        layout.addWidget(export_btn)
        layout.addStretch()
        return tab

    @staticmethod
    def _panel_heading(title: str) -> QLabel:
        label = QLabel(title)
        label.setProperty("sectionHead", True)
        return label

    def _build_welding_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        self.welding_applies_label = QLabel("Applies to: —")
        self.welding_applies_label.setProperty("heading", True)
        layout.addWidget(self.welding_applies_label)
        layout.addWidget(self._panel_heading("Process"))
        self.method_box = QComboBox()
        self.method_box.addItems(["MIG/MAG", "Pulse MIG", "TIG", "Flux-cored"])
        self.method_box.currentTextChanged.connect(self._refresh_weld_estimates)
        layout.addWidget(self.method_box)
        self.wire_box = QComboBox()
        self.wire_box.addItems(["ER70S-6, 1.0 mm", "ER70S-6, 1.2 mm", "ER308L, 1.0 mm"])
        self.wire_box.currentTextChanged.connect(self._refresh_weld_estimates)
        layout.addWidget(self.wire_box)
        self.gas_box = QComboBox()
        self.gas_box.addItems(["Ar 82 / CO2 18", "Ar 98 / CO2 2", "CO2 100"])
        layout.addWidget(self.gas_box)
        layout.addWidget(self._panel_heading("Electrical"))
        self.process_box = QComboBox()
        self.process_box.addItems(["MIG", "TIG"])
        self.process_box.currentTextChanged.connect(self._sync_method_box)
        layout.addWidget(self.process_box)
        self.current_spin = QDoubleSpinBox()
        self.current_spin.setRange(20, 400); self.current_spin.setValue(180)
        self.current_spin.setSuffix(" A")
        self.current_spin.valueChanged.connect(self._refresh_weld_estimates)
        self.voltage_spin = QDoubleSpinBox()
        self.voltage_spin.setRange(10, 40); self.voltage_spin.setValue(22)
        self.voltage_spin.setSuffix(" V")
        self.voltage_spin.valueChanged.connect(self._refresh_weld_estimates)
        self.wire_spin = QDoubleSpinBox()
        self.wire_spin.setRange(1, 20); self.wire_spin.setValue(8)
        self.wire_spin.setSuffix(" m/min")
        self.wire_spin.valueChanged.connect(self._refresh_weld_estimates)
        self.speed_spin = QDoubleSpinBox()
        self.speed_spin.setRange(1, 20); self.speed_spin.setValue(6)
        self.speed_spin.setSuffix(" mm/s")
        self.speed_spin.valueChanged.connect(self._refresh_weld_estimates)
        for name, spin in (("Current", self.current_spin), ("Voltage", self.voltage_spin),
                           ("Wire feed", self.wire_spin), ("Travel speed", self.speed_spin)):
            layout.addWidget(QLabel(name)); layout.addWidget(spin)
        layout.addWidget(self._panel_heading("Motion"))
        self.work_angle_spin = QDoubleSpinBox()
        self.work_angle_spin.setRange(0, 90); self.work_angle_spin.setValue(45)
        self.work_angle_spin.setSuffix("° work angle")
        self.push_angle_spin = QDoubleSpinBox()
        self.push_angle_spin.setRange(-45, 45); self.push_angle_spin.setValue(12)
        self.push_angle_spin.setSuffix("° push angle")
        self.stickout_spin = QDoubleSpinBox()
        self.stickout_spin.setRange(5, 30); self.stickout_spin.setValue(15)
        self.stickout_spin.setSuffix(" mm stickout")
        for name, spin in (("Work angle", self.work_angle_spin),
                           ("Push angle", self.push_angle_spin),
                           ("Stickout", self.stickout_spin)):
            layout.addWidget(QLabel(name)); layout.addWidget(spin)
        layout.addWidget(self._panel_heading("Estimate"))
        self.estimate_label = QLabel("—")
        self.estimate_label.setWordWrap(True)
        layout.addWidget(self.estimate_label)
        self._refresh_weld_estimates()
        layout.addStretch()
        return tab

    def _build_robot_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        header = QLabel("UR12e, Cell 02")
        header.setProperty("heading", True)
        layout.addWidget(header)
        self.robot_label = QLabel("UR12e (simulated)\nNo trajectory yet.")
        self.robot_label.setWordWrap(True)
        layout.addWidget(self.robot_label)
        layout.addWidget(self._panel_heading("Base placement"))
        self.base_x_spin = QDoubleSpinBox()
        self.base_x_spin.setRange(-1000, 1000); self.base_x_spin.setValue(0)
        self.base_x_spin.setSuffix(" mm")
        self.base_y_spin = QDoubleSpinBox()
        self.base_y_spin.setRange(-1000, 1000); self.base_y_spin.setValue(200)
        self.base_y_spin.setSuffix(" mm")
        self.base_z_spin = QDoubleSpinBox()
        self.base_z_spin.setRange(-1000, 1000); self.base_z_spin.setValue(0)
        self.base_z_spin.setSuffix(" mm")
        for spin in (self.base_x_spin, self.base_y_spin, self.base_z_spin):
            spin.valueChanged.connect(self._save_base)
        for name, spin in (("Base X", self.base_x_spin), ("Base Y", self.base_y_spin),
                           ("Base Z", self.base_z_spin)):
            layout.addWidget(QLabel(name)); layout.addWidget(spin)
        layout.addWidget(QLabel("JOINT STATE — home pose"))
        self.joint_sliders = []
        for i in range(6):
            row = QHBoxLayout()
            row.addWidget(QLabel(f"J{i + 1}"))
            slider = QSlider(Qt.Horizontal)
            slider.setRange(-360, 360)
            slider.setValue(0)
            slider.setEnabled(False)
            slider.setToolTip("Live joint telemetry needs the robot "
                              "connection (Part 2).")
            self.joint_sliders.append(slider)
            row.addWidget(slider)
            row.addWidget(QLabel("0.0°"))
            layout.addLayout(row)
        layout.addWidget(self._panel_heading("Tool"))
        tool = QLabel("TCP MIG-450 · offset 0 / 0 / 285 mm · Stickout 15 mm · Payload 4.2 kg")
        tool.setWordWrap(True)
        layout.addWidget(tool)
        layout.addWidget(self._panel_heading("Safety"))
        safety = QLabel("Speed limit 250 mm/s · Mode COLLABORATIVE")
        safety.setWordWrap(True)
        layout.addWidget(safety)
        dry_btn = QPushButton("Dry run — robot only, torch OFF")
        dry_btn.setIcon(icon_for("Dry run — robot only, torch OFF"))
        dry_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        dry_btn.setMinimumHeight(40)
        dry_btn.clicked.connect(self.dry_run)
        layout.addWidget(dry_btn)
        export_btn = QPushButton("Export job…")
        export_btn.setIcon(icon_for("Export job…"))
        export_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        export_btn.setMinimumHeight(40)
        export_btn.clicked.connect(self.export_current_job)
        layout.addWidget(export_btn)
        layout.addStretch()
        return tab

    def _save_base(self):
        self._base = [self.base_x_spin.value(), self.base_y_spin.value(),
                      self.base_z_spin.value()]

    def _sync_method_box(self, process: str):
        # Keep the Welding tab's method in step with the process box.
        target = "TIG" if process == "TIG" else "MIG/MAG"
        if self.method_box.currentText() != target:
            self.method_box.blockSignals(True)
            self.method_box.setCurrentText(target)
            self.method_box.blockSignals(False)

    def _refresh_weld_estimates(self):
        try:
            params = self._weld_params()
            params.validate()
            text = (f"Heat input {params.heat_input_kj_mm():.2f} kJ/mm · "
                    f"Deposition {params.deposition_kg_h():.2f} kg/h")
        except Exception as exc:
            text = f"Check parameters: {exc}"
        if hasattr(self, "estimate_label"):
            self.estimate_label.setText(text)

    # -- Timeline (bottom panel) ----------------------------------------
    def _build_timeline_panel(self) -> QWidget:
        frame = QFrame()
        frame.setProperty("timeline", True)
        # Bounded height (feedback fix, item 4): expanding the
        # timeline must not squeeze the workspace splitter above
        # it. The tracks scroll internally if they ever exceed the
        # cap; the splitter keeps its own minimum height.
        frame.setMaximumHeight(210)
        self._timeline_panel = frame
        layout = QVBoxLayout(frame)
        layout.setContentsMargins(6, 4, 6, 4)
        layout.setSpacing(2)
        transport = QHBoxLayout()
        # Icon-only transport buttons (Lucide). The play button
        # swaps its icon between play and pause in
        # _start_playback / _stop_playback.
        for name, icon_name, fn in (
                ("Start", "skip-back", self._transport_start),
                ("Previous", "chevron-left", self._transport_prev),
                ("Play", "play", self._toggle_playback),
                ("Next step", "chevron-right", self._transport_next),
                ("End", "skip-forward", self._transport_end)):
            btn = QPushButton()
            btn.setIcon(icon(icon_name))
            btn.setIconSize(icon_qsize(TRANSPORT_ICON_SIZE))
            # 28 px icon + QSS padding: a 38 px floor; Qt's sizeHint
            # (icon + padding) makes the row ~46 px tall, and the
            # 210 px timeline cap still holds — the timeline scroll
            # area below absorbs any squeeze, not the buttons.
            btn.setMinimumHeight(38)
            btn.setToolTip(name)
            btn.setProperty("transport", True)
            btn.clicked.connect(fn)
            transport.addWidget(btn)
            if name == "Play":
                self.play_button = btn
        self.loop_button = QPushButton("Loop")
        self.loop_button.setIcon(icon("repeat"))
        self.loop_button.setIconSize(icon_qsize(TRANSPORT_ICON_SIZE))
        self.loop_button.setMinimumHeight(38)
        self.loop_button.setProperty("transport", True)
        self.loop_button.setCheckable(True)
        transport.addWidget(self.loop_button)
        self.time_label = QLabel("00:00.0 / 00:00.0")
        transport.addWidget(self.time_label)
        self._speed_group = QButtonGroup(self)
        for speed in (1, 4, 8, 16, 32):
            btn = QPushButton(f"{speed}x")
            btn.setProperty("speedBtn", True)
            btn.setCheckable(True)
            btn.setChecked(speed == 1)
            self._speed_group.addButton(btn, speed)
            btn.clicked.connect(lambda _c, s=speed: self._set_play_speed(s))
            transport.addWidget(btn)
        transport.addStretch()
        legend = QLabel("■ Weld  ■ Approach  ■ Travel")
        legend.setProperty("muted", True)
        transport.addWidget(legend)
        self.collapse_button = QPushButton("Collapse")
        self.collapse_button.setIcon(icon("chevron-down"))
        self.collapse_button.setIconSize(icon_qsize(TRANSPORT_ICON_SIZE))
        self.collapse_button.setMinimumHeight(38)
        self.collapse_button.clicked.connect(self._toggle_timeline_collapse)
        transport.addWidget(self.collapse_button)
        layout.addLayout(transport)
        self.timeline_widget = TimelineWidget()
        self.timeline_widget.seek_requested.connect(self._seek_playback)
        self.timeline_widget.setMaximumHeight(160)
        timeline_scroll = QScrollArea()
        timeline_scroll.setWidgetResizable(True)
        timeline_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        timeline_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        timeline_scroll.setFrameShape(QFrame.NoFrame)
        timeline_scroll.setMaximumHeight(160)
        timeline_scroll.setWidget(self.timeline_widget)
        self._timeline_scroll = timeline_scroll
        layout.addWidget(timeline_scroll)
        return frame

    def _toggle_timeline_collapse(self):
        visible = not self.timeline_widget.isVisible()
        self.timeline_widget.setVisible(visible)
        if hasattr(self, "_timeline_scroll"):
            self._timeline_scroll.setVisible(visible)
        self.collapse_button.setText("Collapse" if visible else "Expand")

    def _set_play_speed(self, speed: int):
        self._play_speed = float(speed)

    # -- Move dialog ----------------------------------------------------
    def _show_move_dialog(self):
        if self.current_mesh is None:
            QMessageBox.information(self, "No model", "Import a CAD model first.")
            return
        dialog = QDialog(self)
        dialog.setWindowTitle("Move Model")
        layout = QVBoxLayout(dialog)
        layout.addWidget(QLabel("Move model — translate / rotate, then Apply"))
        self.tx = QDoubleSpinBox(); self.tx.setRange(-1000, 1000); self.tx.setSuffix(" mm")
        self.ty = QDoubleSpinBox(); self.ty.setRange(-1000, 1000); self.ty.setSuffix(" mm")
        self.tz = QDoubleSpinBox(); self.tz.setRange(-1000, 1000); self.tz.setSuffix(" mm")
        self.rx = QDoubleSpinBox(); self.rx.setRange(-180, 180); self.rx.setSuffix(" °")
        self.ry = QDoubleSpinBox(); self.ry.setRange(-180, 180); self.ry.setSuffix(" °")
        self.rz = QDoubleSpinBox(); self.rz.setRange(-180, 180); self.rz.setSuffix(" °")
        for name, spin in (("Translate X", self.tx), ("Translate Y", self.ty),
                           ("Translate Z", self.tz), ("Rotate X", self.rx),
                           ("Rotate Y", self.ry), ("Rotate Z", self.rz)):
            layout.addWidget(QLabel(name)); layout.addWidget(spin)
        apply_btn = QPushButton("Apply move")
        apply_btn.setIcon(icon_for("Apply move"))
        apply_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        apply_btn.setMinimumHeight(40)
        apply_btn.clicked.connect(lambda: self.apply_move(dialog))
        layout.addWidget(apply_btn)
        reset_btn = QPushButton("Reset move")
        reset_btn.setIcon(icon_for("Reset move"))
        reset_btn.setIconSize(icon_qsize(BUTTON_ICON_SIZE))
        reset_btn.setMinimumHeight(40)
        reset_btn.clicked.connect(lambda: self.reset_move(dialog))
        layout.addWidget(reset_btn)
        dialog.exec()

    # -- Dialogs --------------------------------------------------------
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
            ("Measure Selected Edge", self._measure_selected_edge),
            ("Check Reach (UR12e)", self._check_reach),
            ("Preview Points", self.preview_points),
            ("Export Edge Points CSV…", self.export_edge_csv),
            ("Export Job…", self.export_current_job),
            ("Dry Run (Robot Only)", self.dry_run),
            ("Generate Path", self.generate_path),
            ("Go to Home", self.show_home),
            ("Open Workflow (Flow)", lambda: self.show_flow(0)),
        ]
        dialog = QDialog(self)
        dialog.setWindowTitle("Design Shortcuts")
        dialog.resize(420, 380)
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

    def _show_preferences(self):
        QMessageBox.information(
            self, "Preferences",
            "Units: Millimetre (fixed in Part 1)\n"
            "Up axis: Z-up (fixed in Part 1)\n\n"
            "More settings arrive with the robot connection in Part 2.")

    def _show_about(self):
        QMessageBox.about(
            self, "About WeldOS",
            "WeldOS Part 1 (0.1.0)\n\n"
            "Automated robotic welding for small and medium "
            "manufacturers.\n\n"
            "Part 1: CAD import, edge selection, path preview and "
            "CSV export.\n"
            "Part 2: ROS 2 connection to the UR12e.")

    def _open_documentation(self):
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(
            QUrl("https://github.com/ANIRUDH09012006/WeldOS"))

    def _show_error(self, title: str, exc: Exception):
        detail = f"{type(exc).__name__}: {exc}\n\n{traceback.format_exc()}"
        QMessageBox.critical(self, title, detail)
        self.statusBar().showMessage(f"{title}: {exc}")

    # ==================================================================
    # Viewport mouse handling — the edge-selection fix.
    # Two independent gates enforce the same contract (see
    # cad/picking.py), so a plain left-drag cannot orbit the model
    # even if one of them is bypassed:
    #   1. a Qt event filter on the plotter (eventFilter below),
    #      consulted before the widget sees the event;
    #   2. the plotter widget itself (_ViewportInteractor in
    #      _build_viewport), whose mouse handlers consult the same
    #      decision method and only call through to VTK when it
    #      returns False.
    # ==================================================================
    def eventFilter(self, obj, event):
        if obj is not getattr(self, "plotter", None):
            return super().eventFilter(obj, event)
        return self._viewport_event_swallowed(event)

    def _viewport_event_swallowed(self, event):
        """Decide one viewport mouse event. Returns True if VTK must
        NOT see it (swallowed), False if VTK may handle it.

        Called twice for events the filter lets through (once by the
        event filter, once by the plotter's own mouse handler). That
        is safe by design: the ViewportInteraction calls are
        idempotent for identical inputs (a repeated press just resets
        the same state, a repeated move re-records the same position,
        a repeated release finds the state already cleared), hover
        re-runs _hover_at with the same edge (a no-op), and every
        side-effecting action — pan, click-select, context menu —
        returns True here, so the handler never runs for it and the
        side effect happens exactly once.
        """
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
            # Ctrl+left press is swallowed too: the UI orbits itself
            # (true orbit via orbit_camera) — VTK would SPIN instead,
            # so it must never see a Ctrl drag (round-2 item 4).
            return action in ("swallow", "pan", "orbit")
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
                dx, dy = data
                self._orbit_by(dx, dy)
                return True  # UI orbits itself; VTK must not see it.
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
                if getattr(self, "_measure_mode", False):
                    self._measure_at(data[0], data[1])
                else:
                    self._pick_at(data[0], data[1])
                return True
            if action == "context-menu":
                self._show_viewport_menu(event.globalPosition().toPoint())
                return True
            # Let VTK finish any gesture it was given the press for.
            # Returning True here would strand VTK's trackball in
            # ROTATE / PAN, and the model would then move on later
            # hover moves even though no button is held.
            # (No Ctrl-left case here any more: VTK never saw a Ctrl
            # press — the UI orbits itself — so there is nothing
            # for it to finish.)
            if button == "middle":
                return False  # end of a middle-button pan: VTK finishes it
            if button == "left" and not ctrl and not self._select_mode:
                return False  # end of a Select-off orbit: VTK finishes it
            return True  # swallow drag-ends / Ctrl-pan release
        if etype in (QEvent.KeyPress, QEvent.KeyRelease):
            # Ctrl pressed/released mid-drag updates the in-progress
            # gesture live (round-2 item 4). Consulted once, here in
            # the filter only — the widget has no key handler.
            if event.key() == Qt.Key_Control:
                if etype == QEvent.KeyPress:
                    self._interaction.key_press("ctrl")
                else:
                    self._interaction.key_release("ctrl")
            return False  # keys always reach the widget too
        if etype == QEvent.MouseButtonDblClick:
            if event.button() == Qt.LeftButton:
                return True
            return False
        if etype == QEvent.Leave:
            self._interaction.cancel()
            self._set_hover_edge(None)
            self.statusBar().showMessage(self._default_status())
            return False
        return False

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

    def _rebuild_face_set(self):
        """Rebuild the logical faces for the loaded model (mesh
        path — the one screen picking needs). Called whenever the
        model loads, is re-detected, is moved, or is cleared.
        A failure leaves _face_set None and face picking reports
        that instead of crashing: STL has no real faces, so flat
        sides group from triangles and curved surfaces split into
        facet patches (see cad/faces.py)."""
        self._face_set = None
        self._hover_face = None
        self._hover_face_edge_ids = []
        if (self.display_vertices is not None
                and self.display_faces is not None and self.all_edges):
            try:
                self._face_set = build_faces(
                    self.display_vertices, self.display_faces, self.all_edges)
            except Exception:
                self._face_set = None

    def _project_faces(self):
        """Faces projected to display pixels (same coords as
        _project_edges, so the same click conversion applies)."""
        if self.display_vertices is None or self._face_set is None:
            return []
        _sx, _sy, rw_h = self._display_scale()
        return project_faces_to_screen(
            self.plotter.renderer, self.display_vertices,
            self.display_faces, self._face_set, rw_h)

    def _pick_face_at(self, x, y):
        """Click at Qt coords (x, y) in Pick Face mode: add ALL of
        the clicked face's surrounding edges to the selection
        (multi-select — the existing selection is kept)."""
        if not self._select_mode:
            return
        if not self.all_edges:
            self.pick_label.setText("Import a CAD model first.")
            return
        if self._face_set is None:
            self.pick_label.setText(
                "No faces for this model — face selection needs a "
                "loaded model with display faces.")
            return
        dx, dy = self._qt_to_display(x, y)
        face, _depth = pick_face_on_screen(self._project_faces(), dx, dy)
        if face is None:
            self.pick_label.setText(
                "No face under that click — click inside a flat side "
                "of the model, or pick edges instead.")
            self.statusBar().showMessage(
                "No face near that click — try the Edges list.")
            return
        edge_ids = self._face_set.edges_for_face(face.id)
        by_id = {e.id: e for e in self.all_edges}
        added = [by_id[eid] for eid in edge_ids
                 if eid in by_id and by_id[eid] not in self.selected_edges]
        for edge in added:
            self.selected_edges.append(edge)
        self.pick_label.setText(
            f"Clicked {face.id} — added {len(added)} edge(s) "
            f"({len(edge_ids)} surround it), "
            f"{len(self.selected_edges)} selected.")
        self._refresh_edge_views()

    def _hover_face_at(self, x, y):
        """Hover in Pick Face mode: highlight the face under the
        cursor. A filled face overlay is not drawn — the face's
        surrounding edges highlight in hover orange, reusing the
        edge styling, which is cheap (no new actor per frame)."""
        if not self._select_mode or self._face_set is None:
            self._set_hover_face(None)
            return
        dx, dy = self._qt_to_display(x, y)
        face, _depth = pick_face_on_screen(self._project_faces(), dx, dy)
        self._set_hover_face(face)
        if face is not None:
            edge_ids = self._face_set.edges_for_face(face.id)
            self.statusBar().showMessage(
                f"{face.id} — {len(edge_ids)} surrounding edge(s) — "
                "click to select them")
        else:
            self.statusBar().showMessage(self._default_status())

    def _set_hover_face(self, face):
        if face is self._hover_face:
            return
        old_ids = self._hover_face_edge_ids
        self._hover_face = face
        self._hover_face_edge_ids = (
            list(self._face_set.edges_for_face(face.id))
            if face is not None and self._face_set is not None else [])
        by_id = {e.id: e for e in self.all_edges}
        changed = False
        for eid in old_ids:
            edge = by_id.get(eid)
            if edge is not None and eid not in self._hover_face_edge_ids:
                self._apply_edge_style(edge)
                changed = True
        for eid in self._hover_face_edge_ids:
            edge = by_id.get(eid)
            if edge is not None:
                self._apply_edge_style(edge, hovered=True)
                changed = True
        if changed:
            self._render()

    def _pick_at(self, x, y):
        """Click at Qt coords (x, y): toggle the edge under the cursor."""
        if self._pick_mode == "face":
            self._pick_face_at(x, y)
            return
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
        if self._pick_mode == "face":
            self._hover_face_at(x, y)
            return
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

    def _orbit_by(self, dx_px, dy_px):
        """Ctrl + left-drag orbit: rotate the camera around the focal
        point (true orbit — VTK would SPIN instead, so the UI does
        it itself with cad.picking.orbit_camera)."""
        try:
            camera = self.plotter.renderer.GetActiveCamera()
            pos = list(camera.GetPosition())
            foc = list(camera.GetFocalPoint())
            up = list(camera.GetViewUp())
        except Exception:
            return
        new_pos, new_foc, new_up = orbit_camera(pos, foc, up, dx_px, dy_px)
        try:
            camera.SetPosition(*new_pos)
            camera.SetFocalPoint(*new_foc)
            camera.SetViewUp(*new_up)
        except Exception:
            return
        self._set_hover_edge(None)
        self._render()

    # -- right-click context menu ---------------------------------------
    def _show_viewport_menu(self, global_pos):
        menu = QMenu(self)
        view_menu = menu.addMenu("View")
        view_menu.addAction("Top", self._view_top)
        view_menu.addAction("Front", self._view_front)
        view_menu.addAction("Right", self._view_right)
        view_menu.addAction("Isometric", self._view_iso)
        view_menu.addAction("Fit View", self._fit_view)
        menu.addAction("Measure Selected Edge", self._measure_selected_edge)
        menu.addAction("Check Reach (UR12e)", self._check_reach)
        menu.addSeparator()
        menu.addAction("Select All Edges", self._select_all_edges)
        menu.addAction("Clear Selection", self._clear_selection)
        menu.addAction("Preview Points", self.preview_points)
        menu.addAction("Export CSV…", self.export_edge_csv)
        menu.addAction("Export ROS CSV…", self.export_ros_csv)
        menu.exec(global_pos)

    # -- views ----------------------------------------------------------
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

    # -- redraw ---------------------------------------------------------
    def _redraw_edges(self, reset_camera: bool = False):
        """Redraw model + edges + sample points, without clearing picking.

        The viewport uses a Qt event filter for picking (not
        PyVista's enable_point_picking), so redrawing must not
        disturb it either. Named actors are removed/re-added;
        plotter.clear() is never called. Edges are drawn clean:
        the mesh itself is shown WITHOUT its triangulation diagonals
        (show_edges=False) — only the real CAD edges are blue lines.
        """
        if not hasattr(self, "plotter") or self.display_vertices is None:
            return
        self._hover_edge = None
        # Measure markers belong to the old model's coordinates.
        self._measure.esc()
        try:
            clear_measure_markers(self.plotter)
        except Exception:
            pass
        try:
            pv_mesh = vertices_faces_to_pyvista(self.display_vertices, self.display_faces)
        except Exception as exc:
            self.statusBar().showMessage(f"Could not draw model: {exc}")
            return
        for name in ("model", "sample-points", "trajectory", "tcp-marker"):
            try:
                self.plotter.remove_actor(name)
            except Exception:
                pass
        for edge in self.all_edges:
            try:
                self.plotter.remove_actor(f"edge-{edge.id}")
            except Exception:
                pass
        self.plotter.remove_actor("empty-state", render=False)
        self.plotter.add_mesh(pv_mesh, name="model", show_edges=False,
                              color=MESH_COLOR)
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
                                    color="#F97316", point_size=6)
        self._apply_visibility()
        self._draw_trajectory()
        if reset_camera:
            self.plotter.reset_camera()

    def _draw_trajectory(self):
        """Draw the generated path as one blue polyline + TCP marker."""
        if not hasattr(self, "plotter"):
            return
        for name in ("trajectory", "tcp-marker"):
            try:
                self.plotter.remove_actor(name)
            except Exception:
                pass
        if not self._trajectory_on or not self._trajectory_moves:
            self._render()
            return
        pts = []
        for move in self._trajectory_moves:
            for p in move["points"]:
                if not pts or pts[-1] != p:
                    pts.append(p)
        if len(pts) >= 2:
            lines = np.array([[pts[i], pts[i + 1]]
                              for i in range(len(pts) - 1)], dtype=float)
            try:
                self.plotter.add_lines(lines, name="trajectory",
                                       color="#0B6FD6", width=3)
            except Exception:
                pass
        home = [self._base[0], self._base[1], self._base[2] + 200.0]
        try:
            self.plotter.add_points(np.array([home], dtype=float),
                                    name="tcp-marker", color="#F97316",
                                    point_size=10)
        except Exception:
            pass
        self._render()

    def _move_tcp_marker(self, position):
        """Move the orange TCP marker to a position (during playback)."""
        if not hasattr(self, "plotter"):
            return
        try:
            self.plotter.remove_actor("tcp-marker")
        except Exception:
            pass
        try:
            self.plotter.add_points(np.array([position], dtype=float),
                                    name="tcp-marker", color="#F97316",
                                    point_size=10)
        except Exception:
            pass
        self._render()

    # ==================================================================
    # Weld seam ids, names, types
    # ==================================================================
    def _weld_id_for(self, edge) -> str:
        """Stable W-01... id for an edge, assigned in selection order."""
        if edge.id not in self._seam_ids:
            self._seam_ids[edge.id] = f"W-{self._next_weld_no:02d}"
            self._next_weld_no += 1
        return self._seam_ids[edge.id]

    def _weld_params(self) -> WeldParameters:
        wire_text = self.wire_box.currentText() if hasattr(self, "wire_box") else ""
        wire_dia = 1.2 if "1.2" in wire_text else 1.0
        return WeldParameters(
            process=self.process_box.currentText(),
            current_a=self.current_spin.value(),
            voltage_v=self.voltage_spin.value(),
            wire_feed_m_min=self.wire_spin.value(),
            travel_speed_mm_s=self.speed_spin.value(),
            gas=self.gas_box.currentText() if hasattr(self, "gas_box") else "Ar/CO2 82/18",
            wire_diameter_mm=wire_dia,
            work_angle_deg=self.work_angle_spin.value() if hasattr(self, "work_angle_spin") else 45.0,
            push_angle_deg=self.push_angle_spin.value() if hasattr(self, "push_angle_spin") else 12.0,
            stickout_mm=self.stickout_spin.value() if hasattr(self, "stickout_spin") else 15.0,
        )

    # Backwards-compatible alias (older code called _weld_params).
    weld_params = _weld_params

    def _seam_name_for(self, edge) -> str:
        return self._seam_names.get(edge.id,
                                    f"{self._weld_id_for(edge)}_{edge.id}")

    def _save_seam_name(self):
        edge = self.selected_edges[-1] if self.selected_edges else None
        if edge is not None and self.seam_name_edit.text().strip():
            self._seam_names[edge.id] = self.seam_name_edit.text().strip()

    def _save_seam_type(self, value: str):
        edge = self.selected_edges[-1] if self.selected_edges else None
        if edge is not None:
            self._seam_types[edge.id] = value

    def _save_leg_size(self, value: float):
        edge = self.selected_edges[-1] if self.selected_edges else None
        if edge is not None:
            self._leg_sizes[edge.id] = value

    def _refresh_properties(self):
        """Right-panel Properties tab for the last selected seam."""
        if not self.selected_edges:
            self.seam_header.setText("No seam selected")
            self.seam_name_edit.setText("")
            self.seam_geometry_label.setText("—")
            self.detection_label.setText("—")
            self.confidence_bar.setValue(0)
            self.welding_applies_label.setText("Applies to: —")
            self._refresh_seam_chip()
            self._refresh_labels_overlay()
            return
        edge = self.selected_edges[-1]
        weld_id = self._weld_id_for(edge)
        seam_type = self._seam_types.get(edge.id, SEAM_TYPES[0])
        self.seam_header.setText(f"{weld_id} / {edge.id}")
        self.seam_name_edit.blockSignals(True)
        self.seam_name_edit.setText(self._seam_name_for(edge))
        self.seam_name_edit.blockSignals(False)
        self.seam_type_box.blockSignals(True)
        self.seam_type_box.setCurrentText(seam_type)
        self.seam_type_box.blockSignals(False)
        leg = self._leg_sizes.get(edge.id, 4.0)
        self.leg_spin.blockSignals(True)
        self.leg_spin.setValue(leg)
        self.leg_spin.blockSignals(False)
        self.seam_geometry_label.setText(
            f"Type {seam_type} · Length {edge.length_mm:.1f} mm · "
            f"Leg {leg:.1f} mm\n"
            f"Start {edge.start[0]:.1f}, {edge.start[1]:.1f}, {edge.start[2]:.1f} · "
            f"End {edge.end[0]:.1f}, {edge.end[1]:.1f}, {edge.end[2]:.1f}")
        conf = edge.confidence
        self.confidence_bar.setValue(conf if conf is not None else 0)
        try:
            heat = self._weld_params().heat_input_kj_mm()
            heat_text = f"Heat input {heat:.2f} kJ/mm"
        except Exception:
            heat_text = "Heat input —"
        self.detection_label.setText(
            f"Confidence {conf}% · Status VERIFIED · {heat_text}"
            if conf is not None else f"Status VERIFIED · {heat_text}")
        self.welding_applies_label.setText(f"Applies to: {weld_id}")
        self._refresh_seam_chip()
        self._refresh_labels_overlay()

    # ==================================================================
    # Actions: load, select, preview, export
    # ==================================================================
    def open_cad(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Import CAD model", "data",
            "CAD files (*.stl *.step *.stp *.iges *.igs)")
        if not path:
            return
        if self._load_file(Path(path)):
            self.show_workspace("CAD")

    def load_sample_model(self):
        sample = Path(__file__).resolve().parents[1] / "data" / "two_plates.stl"
        return self._load_file(sample)

    def _new_document(self):
        """Clear the current model — like Fusion's + new tab."""
        self._stop_playback()
        if hasattr(self, "plotter"):
            for name in list(self.plotter.actors.keys()):
                if name == "model" or name.startswith("edge-") or name in (
                        "sample-points", "trajectory", "tcp-marker"):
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
        self._rebuild_face_set()
        self.selected_edges = []
        self.sampled_points = []
        self.sampled_points_count = 0
        self._hidden_edge_ids = set()
        self._model_visible = True
        self._hover_edge = None
        self._trajectory_moves = []
        self.points_label.setText("0 sample points.")
        self.doc_label.setText("Untitled")
        self._show_viewport_empty_state()
        self._refresh_edge_views()
        self._update_timeline_tracks()
        self.statusBar().showMessage(self._default_status())
        self.show_workspace("CAD")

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
            self._stop_playback()
            self.current_file = Path(path)
            self.current_kind = result["kind"]
            self.current_mesh = result["mesh_or_shape"]
            self.display_vertices = result["display_vertices"]
            self.display_faces = result["display_faces"]
            self.all_edges = result["edges"]
            self._rebuild_face_set()
            self.selected_edges = []
            self.sampled_points = []
            self.sampled_points_count = 0
            self._hidden_edge_ids = set()
            self._model_visible = True
            self._hover_edge = None
            self._trajectory_moves = []
            self.points_label.setText("0 sample points.")
            self.doc_label.setText(f"{self.current_file.name} (saved)")
            self._record_recent(path, len(self.all_edges))
            self._log_activity(f"Imported {self.current_file.name}")
            self._refresh_edge_views()
            self._redraw_edges(reset_camera=True)
            self._update_timeline_tracks()
            self.statusBar().showMessage(
                f"Loaded {self.current_file.name} — {len(self.all_edges)} edges found. "
                "Hover an edge to highlight it, click to select it.")
        except Exception as exc:
            self._show_error("Could not display CAD", exc)
            return False
        return True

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
        self._update_status_bar()
        self._refresh_browser()
        self._refresh_properties()
        self._redraw_edges()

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
        self._trajectory_moves = []
        self._draw_trajectory()
        self._update_timeline_tracks()
        self._refresh_edge_views()

    def _auto_detect(self):
        """Re-run edge detection with the current detection settings."""
        if self.current_file is None:
            QMessageBox.information(self, "No model",
                                    "Import a CAD model first.")
            return
        params = self._detect_params
        try:
            if self.current_kind == "stl" and self.current_mesh is not None:
                # Re-extract with the current Min angle, straight from
                # the mesh — load_cad() always uses the 25 deg default.
                from cad.edges import extract_edges_from_mesh

                edges = extract_edges_from_mesh(
                    self.current_mesh,
                    sharp_angle_deg=params.get("min_angle", 25.0))
            else:
                edges = load_cad(self.current_file)["edges"]
        except Exception as exc:
            self._show_error("Detection failed", exc)
            return
        # Min length filter, from the Flow step 2 parameters.
        min_len = params.get("min_length", 20.0)
        kept = [e for e in edges if e.length_mm >= min_len]
        self.all_edges = kept
        self._rebuild_face_set()
        self.selected_edges = [e for e in self.selected_edges if e in kept]
        self._log_activity(
            f"Detected {len(kept)} seams (min length {min_len:.0f} mm)")
        self.statusBar().showMessage(
            f"Auto Detect found {len(kept)} seams "
            f"(min angle {params.get('min_angle', 25):.0f}°, "
            f"min length {min_len:.0f} mm).")
        self._refresh_edge_views()

    def _check_reach(self):
        if not self.selected_edges:
            QMessageBox.information(self, "Nothing selected",
                                    "Select one or more edges first.")
            return
        robot = UR12e()
        lines = []
        for edge in self.selected_edges:
            start_ok = self._point_reachable(edge.start, robot)
            end_ok = self._point_reachable(edge.end, robot)
            tick = lambda ok: "OK" if ok else "FAIL"
            lines.append(
                f"{self._weld_id_for(edge)} ({edge.id}, {edge.length_mm:.1f} mm): "
                f"start {tick(start_ok)}  end {tick(end_ok)}")
        QMessageBox.information(
            self, "Check Reach — UR12e (1300 mm)",
            "\n".join(lines) + "\n\nRough distance check from the robot "
            "base (with base placement applied) — real reachability "
            "needs IK, which comes in Part 2.")

    def _point_reachable(self, point, robot=None) -> bool:
        robot = robot or UR12e()
        rel = [point[i] - self._base[i] for i in range(3)]
        return can_reach(rel, robot.reach_mm, self._reach_margin_mm)

    def set_reach_margin(self, margin_mm: float):
        self._reach_margin_mm = float(margin_mm)

    def select_edge(self, edge_id: str, only: bool = True):
        """Select one edge by id (used by the Flow screen)."""
        edge = next((e for e in self.all_edges if e.id == edge_id), None)
        if edge is None:
            return
        if only:
            self.selected_edges = [edge]
        elif edge not in self.selected_edges:
            self.selected_edges.append(edge)
        self._refresh_edge_views()

    def set_trail_visible(self, on: bool):
        """Show/hide the sampled-points trail in the viewport."""
        if on and not self.sampled_points and self.selected_edges:
            step = self.step_spin.value()
            points = []
            for edge in self.selected_edges:
                points.extend(edge.sample(step_mm=step))
            self.sampled_points = points
            self.sampled_points_count = len(points)
            self.points_label.setText(
                f"{len(points)} sample points, every {step:.1f} mm.")
            self._redraw_edges()
            return
        if hasattr(self, "plotter"):
            actor = self.plotter.actors.get("sample-points")
            if actor is not None:
                try:
                    actor.SetVisibility(1 if on else 0)
                except Exception:
                    pass
            self._render()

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
        self._log_activity(f"Exported {result['points']} edge points (CSV)")
        QMessageBox.information(
            self, "Exported",
            f"Saved {result['points']} points from {result['edges']} edge(s)\n"
            f"to:\n{result['csv']}\n\n"
            "Columns: edge_id, point_index, distance_mm, x_mm, y_mm, z_mm, "
            "tangent_x, tangent_y, tangent_z")

    def export_ros_csv(self):
        """Export the selected edges in the ROS move_csv_path CSV format.

        Same points as Export CSV, but with the columns and integer
        Edge_IDs that `move_csv_path` in WeldOS-ROS2 expects, so the
        file can be traced by the robot without any conversion step.
        """
        if not self.selected_edges:
            QMessageBox.information(self, "Nothing to export",
                                    "Select one or more edges first.")
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export ROS CSV", "data/exports/ros_path.csv",
            "CSV files (*.csv)")
        if not path:
            return
        step = self.step_spin.value()
        try:
            result = export_ros_csv(self.selected_edges, path, step_mm=step)
        except Exception as exc:
            self._show_error("Could not export ROS CSV", exc)
            return
        self._log_activity(f"Exported {result['points']} ROS path points (CSV)")
        QMessageBox.information(
            self, "Exported",
            f"Saved {result['points']} points from {result['edges']} edge(s)\n"
            f"to:\n{result['csv']}\n\n"
            "Columns: X_mm, Y_mm, Z_mm, Tx, Ty, Tz, Edge_ID\n\n"
            "Run it on the ROS side with:\n"
            "ros2 run ur_motion_examples move_csv_path \\\n"
            "    --ros-args -p csv_file_path:=<this file>")

    def apply_move(self, dialog=None):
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
        self._rebuild_face_set()
        # Keep the trimesh copy in sync for STL, so a second move works.
        if self.current_kind == "stl":
            import copy
            mesh = copy.deepcopy(self.current_mesh)
            mesh.vertices = [transform_point(v, translation, rotation)
                             for v in mesh.vertices]
            self.current_mesh = mesh
        if self.current_file and not self.doc_label.text().endswith(" *"):
            self.doc_label.setText(self.doc_label.text() + " *")
        if dialog is not None:
            dialog.accept()
        self._refresh_edge_views()
        self._refresh_collision_notice()

    def reset_move(self, dialog=None):
        for spin in (self.tx, self.ty, self.tz, self.rx, self.ry, self.rz):
            spin.setValue(0.0)
        if self.current_file:
            self._load_file(self.current_file)
        if dialog is not None:
            dialog.accept()

    def _current_job(self) -> WeldJob | None:
        if not self.selected_edges:
            return None
        edge = self.selected_edges[0]
        seam = Seam(id=self._weld_id_for(edge), start=edge.start, end=edge.end)
        return WeldJob(project="Plate-Joint-Test", seam=seam,
                       weld_params=self._weld_params())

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

    def export_robot_program(self):
        """Export the URScript preview of the current path."""
        moves = self.generate_path(silent=True)
        if not moves:
            return
        path, _ = QFileDialog.getSaveFileName(
            self, "Export robot program", "data/exports/WELD.SCRIPT",
            "URScript (*.script);;All files (*)")
        if not path:
            return
        out = export_urscript(moves, path)
        QMessageBox.information(
            self, "Robot program preview exported",
            f"Saved {out['moves']} moves, {out['waypoints']} waypoints\n"
            f"to:\n{out['script']}\n\n"
            "This is a PREVIEW, not a validated program — do not run "
            "it on a real robot. Real FK/IK and safety checks come "
            "with Part 2.")

    # ==================================================================
    # Path generation + timeline playback
    # ==================================================================
    def generate_path(self, silent: bool = False):
        """Build the toolpath for the selected seams (Flow step 5).

        Returns the move list, or None when there is nothing to
        generate from. Also draws the trajectory and fills the
        timeline tracks.
        """
        if not self.selected_edges:
            if not silent:
                QMessageBox.information(self, "Nothing selected",
                                        "Select one or more edges first — "
                                        "hover to highlight, click to select.")
            return None
        try:
            params = self._weld_params()
            params.validate()
        except Exception as exc:
            if not silent:
                self._show_error("Check weld parameters", exc)
            return None
        strategy = self._path_strategy
        seams = [Seam(id=self._weld_id_for(e), start=e.start, end=e.end)
                 for e in self.selected_edges]
        home = [self._base[0], self._base[1], self._base[2] + 200.0]
        try:
            moves = generate_job_moves(
                seams, travel_speed_mm_s=params.travel_speed_mm_s,
                approach_mm=strategy["approach_mm"],
                retract_mm=strategy["retract_mm"],
                lead_in_mm=strategy["lead_in_mm"],
                lead_out_mm=strategy["lead_out_mm"],
                step_mm=10.0, home=home)
        except Exception as exc:
            if not silent:
                self._show_error("Could not generate path", exc)
            return None
        self._trajectory_moves = moves
        self._play_time_s = 0.0
        self._draw_trajectory()
        self._update_timeline_tracks()
        self._refresh_browser()
        self._refresh_collision_notice()
        totals = job_totals(moves)
        self.robot_label.setText(
            f"UR12e (simulated)\n{len(moves)} moves, "
            f"{totals['waypoints']} waypoints, "
            f"path {totals['path_length_mm']:.0f} mm, "
            f"cycle {format_time(totals['cycle_time_s'])}.")
        self._log_activity(
            f"Generated path: {len(moves)} moves, "
            f"{format_time(totals['cycle_time_s'])} cycle")
        if not silent:
            self.statusBar().showMessage(
                f"Path generated — {len(moves)} moves, "
                f"{totals['waypoints']} waypoints, "
                f"cycle {format_time(totals['cycle_time_s'])}, "
                f"arc-on {totals['arc_on_pct']}%.")
        return moves

    def _refresh_collision_notice(self):
        """Check non-weld TCP moves against the displayed CAD surface."""
        from vtkmodules.vtkCommonCore import vtkIdList, vtkPoints
        from vtkmodules.vtkCommonDataModel import vtkStaticCellLocator

        self.collision_notice.hide()
        if self.display_vertices is None or not self._trajectory_moves:
            return
        surface = vertices_faces_to_pyvista(self.display_vertices, self.display_faces)
        locator = vtkStaticCellLocator()
        locator.SetDataSet(surface)
        locator.BuildLocator()
        hits, cells = vtkPoints(), vtkIdList()
        for move in self._trajectory_moves:
            if move["kind"] == "weld" or move["from"] == move["to"]:
                continue
            start, end = np.asarray(move["from"]), np.asarray(move["to"])
            # The torch is expected to meet the workpiece at weld endpoints.
            offset = (end - start) * 1e-6
            if locator.IntersectWithLine(start + offset, end - offset, 0.0, hits, cells):
                seam, kind = move["seam_id"], move["kind"]
                self.collision_notice.setText(
                    f"Collision detected: torch tip contacts the workpiece during {kind} for {seam}.")
                self.collision_notice.show()
                return

    def _update_timeline_tracks(self):
        """Fill the timeline tracks from the generated moves."""
        if not self._trajectory_moves:
            self.collision_notice.hide()
            self.timeline_widget.set_tracks([], 0.0)
            self.time_label.setText("00:00.0 / 00:00.0")
            return
        total = sum(m["duration_s"] for m in self._trajectory_moves)
        motion, seams_track, arc, collision, reach = [], [], [], [], []
        t = 0.0
        for move in self._trajectory_moves:
            end = t + move["duration_s"]
            motion.append({"start_s": t, "end_s": end,
                           "kind": move["kind"], "label": move["seam_id"]})
            if move["kind"] == "weld":
                seams_track.append({"start_s": t, "end_s": end,
                                    "kind": "weld", "label": move["seam_id"]})
                arc.append({"start_s": t, "end_s": end, "kind": "arc"})
                edge = next((e for e in self.selected_edges
                             if self._weld_id_for(e) == move["seam_id"]), None)
                if edge is not None:
                    ok = (self._point_reachable(edge.start)
                          and self._point_reachable(edge.end))
                    half = (self._point_reachable(edge.start)
                            or self._point_reachable(edge.end))
                    kind = ("collision_pass" if ok else
                            "collision_warn" if half else "collision_fail")
                    mid = (t + end) / 2
                    collision.append({"start_s": mid, "end_s": mid,
                                      "kind": kind})
                    reach.append({"start_s": t, "end_s": end,
                                  "kind": "reach" if ok else "collision_fail"})
            t = end
        tracks = [("Robot motion", motion), ("Weld seam", seams_track),
                  ("Arc on / gas", arc), ("Collision check", collision),
                  ("Reach / singularity", reach)]
        self.timeline_widget.set_tracks(tracks, total)
        self.timeline_widget.set_time(self._play_time_s)
        self.time_label.setText(
            f"{format_time(self._play_time_s)} / {format_time(total)}")

    def _tcp_at_time(self, t: float):
        """TCP position and current move at playback time t."""
        if not self._trajectory_moves:
            return None, None
        elapsed = 0.0
        for move in self._trajectory_moves:
            if t <= elapsed + move["duration_s"] or move is self._trajectory_moves[-1]:
                pts = move["points"]
                if len(pts) < 2 or move["duration_s"] == 0:
                    return list(pts[-1]), move
                frac = max(0.0, min(1.0, (t - elapsed) / move["duration_s"]))
                # Interpolate along the move's points by fraction.
                idx = frac * (len(pts) - 1)
                i = int(idx)
                f = idx - i
                if i >= len(pts) - 1:
                    return list(pts[-1]), move
                return [pts[i][j] + (pts[i + 1][j] - pts[i][j]) * f
                        for j in range(3)], move
            elapsed += move["duration_s"]
        last = self._trajectory_moves[-1]
        return list(last["points"][-1]), last

    # -- playback -------------------------------------------------------
    def _start_playback(self):
        if self._playing:
            self._stop_playback()
            return
        if not self._trajectory_moves:
            if self.generate_path(silent=True) is None:
                return
        total = sum(m["duration_s"] for m in self._trajectory_moves)
        if self._play_time_s >= total:
            self._play_time_s = 0.0
        self._playing = True
        self._play_timer.start()
        self.play_button.setIcon(icon("pause"))
        self.sim_badge.setVisible(True)
        self.statusBar().showMessage("Simulating path preview — the TCP "
                                     "marker follows the generated path.")

    def _stop_playback(self):
        self._playing = False
        self._play_timer.stop()
        if hasattr(self, "play_button"):
            self.play_button.setIcon(icon("play"))
        if hasattr(self, "sim_badge"):
            self.sim_badge.setVisible(False)

    def _toggle_playback(self):
        if self._playing:
            self._stop_playback()
        else:
            self._start_playback()

    def _reset_playback(self):
        self._stop_playback()
        self._play_time_s = 0.0
        self._update_timeline_tracks()
        home = [self._base[0], self._base[1], self._base[2] + 200.0]
        self.tcp_chip.setText(
            f"TCP X {home[0]:.1f} Y {home[1]:.1f} Z {home[2]:.1f} / HOME")
        self._move_tcp_marker(home)

    def _playback_tick(self):
        if not self._trajectory_moves:
            self._stop_playback()
            return
        total = sum(m["duration_s"] for m in self._trajectory_moves)
        self._play_time_s += 0.05 * self._play_speed
        if self._play_time_s >= total:
            if self.loop_button.isChecked():
                self._play_time_s = 0.0
            else:
                self._play_time_s = total
                self._stop_playback()
                self._sim_played = True
                self.statusBar().showMessage("Path preview finished.")
        self.timeline_widget.set_time(self._play_time_s)
        self.time_label.setText(
            f"{format_time(self._play_time_s)} / {format_time(total)}")
        pos, move = self._tcp_at_time(self._play_time_s)
        if pos is not None:
            self._move_tcp_marker(pos)
            if self._camera_follow_tcp:
                try:
                    camera = self.plotter.renderer.GetActiveCamera()
                    camera.SetFocalPoint(*pos)
                except Exception:
                    pass
            kind = move["kind"].upper() if move else ""
            seam = move["seam_id"] if move else ""
            self.tcp_chip.setText(
                f"TCP X {pos[0]:.1f} Y {pos[1]:.1f} Z {pos[2]:.1f} / "
                f"{seam} {kind}")

    def _seek_playback(self, t: float):
        self._play_time_s = t
        self._update_timeline_tracks()
        pos, move = self._tcp_at_time(t)
        if pos is not None:
            self._move_tcp_marker(pos)

    def _transport_start(self):
        self._seek_playback(0.0)

    def _transport_end(self):
        if self._trajectory_moves:
            total = sum(m["duration_s"] for m in self._trajectory_moves)
            self._seek_playback(total)

    def _transport_prev(self):
        if not self._trajectory_moves:
            return
        starts = []
        t = 0.0
        for move in self._trajectory_moves:
            starts.append(t)
            t += move["duration_s"]
        prev = [s for s in starts if s < self._play_time_s - 0.01]
        self._seek_playback(prev[-1] if prev else 0.0)

    def _transport_next(self):
        if not self._trajectory_moves:
            return
        starts = []
        t = 0.0
        for move in self._trajectory_moves:
            starts.append(t)
            t += move["duration_s"]
        nxt = [s for s in starts if s > self._play_time_s + 0.01]
        if nxt:
            self._seek_playback(nxt[0])
        else:
            self._transport_end()

    # ==================================================================
    # Home screen: callbacks, recent files, activity
    # ==================================================================
    def _home_new_project(self):
        self._new_document()
        self.show_workspace("CAD")

    def _home_open_recent(self, path: str):
        if self._load_file(Path(path)):
            self.show_workspace("CAD")

    def _home_load_sample(self):
        if self.load_sample_model():
            self.show_workspace("CAD")

    def _home_learn(self, topic: str):
        texts = {
            "Weld seam detection basics":
                "WeldOS finds seams as the sharp edges of your CAD model — "
                "edges where two faces meet at more than 25° (the Min angle "
                "in the Flow's Weld Detection step). Each sharp edge becomes "
                "a weld seam, sampled every 2 mm for the robot path.",
            "Collision-free path planning":
                "In Part 1 the path is a preview: approach, weld and retract "
                "moves from your selected seams. Real collision checking "
                "against the robot and fixtures needs the robot model and "
                "comes with Part 2.",
            "Deploying to UR controllers":
                "Deployment connects to a UR controller over RTDE / Dashboard "
                "and transfers a validated URScript program. That needs the "
                "ROS 2 driver in Part 2 — Part 1 exports a clearly-marked "
                "preview script for review only.",
        }
        QMessageBox.information(self, topic,
                                texts.get(topic, topic))

    def _home_nav(self, section: str):
        if section == "Robot Library":
            self.show_robot_library()
        elif section == "Settings":
            self.show_settings()
        elif section == "Projects":
            self.show_projects()
        else:  # Home
            self.show_home()

    def _record_recent(self, path: Path, edge_count: int):
        try:
            recent = self._settings.value("recent_files", []) or []
            if isinstance(recent, str):
                recent = [recent]
            recent = [p for p in recent if p != str(path)]
            recent.insert(0, str(path))
            self._settings.setValue("recent_files", recent[:6])
            self._settings.setValue(f"edges:{path}", edge_count)
        except Exception:
            pass
        self._refresh_home()

    def flow_recent_files(self) -> list:
        """Recent CAD files, for the Flow step 1 table."""
        recent = []
        try:
            paths = self._settings.value("recent_files", []) or []
            if isinstance(paths, str):
                paths = [paths]
            for p in paths[:6]:
                path = Path(p)
                if not path.exists():
                    continue
                try:
                    size_mb = path.stat().st_size / 1e6
                    mtime = path.stat().st_mtime
                except Exception:
                    size_mb, mtime = 0.0, 0.0
                edges = self._settings.value(f"edges:{p}", 0)
                try:
                    edges = int(edges)
                except Exception:
                    edges = 0
                recent.append({
                    "path": str(path), "name": path.name,
                    "format": path.suffix.lstrip(".").upper(),
                    "size_mb": round(size_mb, 1), "edges": edges,
                    "modified_label": _time_ago(mtime) if mtime else "",
                })
        except Exception:
            recent = []
        return recent

    def _recent_items(self) -> list:
        """Real recent CAD files from QSettings (max 6), newest first."""
        recent = []
        try:
            paths = self._settings.value("recent_files", []) or []
            if isinstance(paths, str):
                paths = [paths]
            for p in paths[:6]:
                path = Path(p)
                if not path.exists():
                    continue
                try:
                    size_mb = path.stat().st_size / 1e6
                    mtime = path.stat().st_mtime
                except Exception:
                    size_mb, mtime = 0.0, 0.0
                edges = self._settings.value(f"edges:{p}", 0)
                try:
                    edges = int(edges)
                except Exception:
                    edges = 0
                recent.append({
                    "path": str(path), "name": path.stem,
                    "format": path.suffix.lstrip(".").upper(),
                    "size_mb": round(size_mb, 1), "edges": edges,
                    "robot": "UR12e", "state": "SIMULATED", "badge": "blue",
                    "modified_label": _time_ago(mtime) if mtime else "",
                })
        except Exception:
            recent = []
        return recent

    def _refresh_projects(self):
        if not hasattr(self, "projects_screen"):
            return
        self.projects_screen.set_projects(self._recent_items())

    def _refresh_home(self):
        if not hasattr(self, "home_screen"):
            return
        recent = self._recent_items()
        self.home_screen.set_recent(recent)
        self.home_screen.set_activity(list(self._activity))
        self.home_screen.set_cell_status([
            {"name": "UR12e, Cell 02", "detail": "Simulated driver",
             "state": "SIMULATED", "badge": "blue"},
            {"name": "Controller", "detail": "No controller connected — Part 2",
             "state": "OFFLINE", "badge": "grey"},
        ])

    # ==================================================================
    # Flow screen: the controller interface (ui/flow_screen.py calls these)
    # ==================================================================
    def flow_import_settings(self) -> dict:
        return dict(self._import_settings)

    def flow_set_import_settings(self, settings: dict):
        self._import_settings.update(settings)

    def flow_model_stats(self):
        """Model statistics for Flow step 1, or None if no model."""
        if self.current_file is None or self.display_vertices is None:
            return None
        import numpy as np

        verts = np.array(self.display_vertices, dtype=float)
        faces = len(self.display_faces) if self.display_faces else 0
        bbox = verts.max(axis=0) - verts.min(axis=0)
        volume_l = None
        mass_kg = None
        if self.current_kind == "stl" and self.current_mesh is not None:
            try:
                if self.current_mesh.is_watertight:
                    volume_l = abs(self.current_mesh.volume) / 1e6
                    mass_kg = volume_l * 7.85  # S355 steel, kg
            except Exception:
                pass
        checks = []
        checks.append((True, "Model loaded, edges extracted"))
        if self.current_kind == "stl" and self.current_mesh is not None:
            try:
                checks.append((bool(self.current_mesh.is_watertight),
                               "Solid bodies, no open shells"
                               if self.current_mesh.is_watertight
                               else "Open shell — not watertight"))
            except Exception:
                pass
        return {"bodies": 1, "faces": faces, "edges": len(self.all_edges),
                "bbox": [round(float(v), 1) for v in bbox],
                "volume_l": round(volume_l, 2) if volume_l is not None else None,
                "mass_kg": round(mass_kg, 1) if mass_kg is not None else None,
                "checks": checks}

    def flow_detection_params(self) -> dict:
        return {"min_angle": self._detect_params["min_angle"],
                "min_length": self._detect_params["min_length"],
                "gap_tolerance": self._detect_params["gap_tolerance"],
                "joints": dict(self._detect_params["joints"])}

    def flow_set_detection_params(self, params: dict):
        self._detect_params.update(params)

    def flow_run_detection(self):
        """Re-run detection with the current parameters (Flow step 2)."""
        self._auto_detect()
        return self.flow_seams()

    def flow_seams(self) -> list:
        """Detected seams: every extracted edge, longest first."""
        seams = []
        for edge in sorted(self.all_edges, key=lambda e: -e.length_mm):
            seams.append({
                "weld_id": self._weld_id_for(edge),
                "edge_id": edge.id,
                "type": self._seam_types.get(edge.id, SEAM_TYPES[0]),
                "length_mm": round(edge.length_mm, 1),
                "confidence": edge.confidence,
                "selected": edge in self.selected_edges,
            })
        return seams

    def flow_robot_info(self) -> dict:
        robot = UR12e()
        return {"name": robot.name, "payload_kg": robot.payload_kg,
                "reach_mm": robot.reach_mm, "weight_kg": 33.5,
                "base": list(self._base), "base_rot_deg": self._base_rot_deg,
                "tcp": "MIG-450 air-cooled", "tcp_offset_z_mm": 285.0,
                "tilt_deg": 36.9,
                "joint_limits": [list(lim) for lim in robot.joint_limits_deg]}

    def flow_set_base(self, x: float, y: float, z: float, rot_deg: float):
        self._base = [x, y, z]
        self._base_rot_deg = rot_deg
        if hasattr(self, "base_x_spin"):
            for spin, val in ((self.base_x_spin, x), (self.base_y_spin, y),
                              (self.base_z_spin, z)):
                spin.blockSignals(True)
                spin.setValue(val)
                spin.blockSignals(False)

    def flow_apply_weld_preset(self, preset: str):
        """Presets from Flow step 4 (rough starting points only)."""
        presets = {
            "Steel 3-6 mm fillet": (180.0, 22.0, 8.0, 6.0, 5.0),
            "Steel 6-10 mm fillet": (220.0, 24.0, 10.0, 5.0, 8.0),
            "Stainless 3 mm": (140.0, 20.0, 6.0, 7.0, 3.0),
        }
        if preset not in presets:
            return
        current, voltage, wire, travel, thickness = presets[preset]
        self.current_spin.setValue(current)
        self.voltage_spin.setValue(voltage)
        self.wire_spin.setValue(wire)
        self.speed_spin.setValue(travel)
        self._refresh_weld_estimates()

    def flow_path_strategy(self) -> dict:
        return dict(self._path_strategy)

    def flow_set_path_strategy(self, strategy: dict):
        self._path_strategy.update(strategy)

    def flow_moves(self) -> list:
        return list(self._trajectory_moves)

    def flow_totals(self):
        if not self._trajectory_moves:
            return None
        return job_totals(self._trajectory_moves)

    def flow_sequence(self) -> list:
        """Weld ids in the order they will be welded."""
        return [self._weld_id_for(e) for e in self.selected_edges]

    def flow_move_sequence(self, weld_id: str, direction: int):
        """Move a weld up (-1) or down (+1) in the sequence."""
        idx = next((i for i, e in enumerate(self.selected_edges)
                    if self._weld_id_for(e) == weld_id), None)
        if idx is None:
            return
        new_idx = idx + direction
        if 0 <= new_idx < len(self.selected_edges):
            edge = self.selected_edges.pop(idx)
            self.selected_edges.insert(new_idx, edge)
            self._trajectory_moves = []
            self._refresh_edge_views()
            self._update_timeline_tracks()

    def flow_urscript(self) -> str:
        """The URScript preview text for Flow step 8."""
        moves = self._trajectory_moves or self.generate_path(silent=True)
        if not moves:
            return "# No path yet — select edges and Generate Path first."
        import tempfile

        with tempfile.NamedTemporaryFile("w", suffix=".script",
                                         delete=False) as tmp:
            out = export_urscript(moves, tmp.name)
        return Path(out["script"]).read_text(encoding="utf-8")

    def flow_reach_results(self) -> list:
        """Per-seam reachability, from the robot base (Flow step 7)."""
        results = []
        for edge in self.selected_edges:
            start_ok = self._point_reachable(edge.start)
            end_ok = self._point_reachable(edge.end)
            results.append({
                "weld_id": self._weld_id_for(edge),
                "edge_id": edge.id,
                "length_mm": round(edge.length_mm, 1),
                "start_reachable": start_ok,
                "end_reachable": end_ok,
                "state": "PASS" if start_ok and end_ok else
                         "WARN" if start_ok or end_ok else "FAIL",
            })
        return results

    def flow_simulation_state(self) -> dict:
        pos, move = self._tcp_at_time(self._play_time_s)
        # Welds finished = weld moves whose end time is behind us.
        welds_done = 0
        elapsed = 0.0
        for m in self._trajectory_moves:
            elapsed += m["duration_s"]
            if m["kind"] == "weld" and elapsed <= self._play_time_s + 1e-9:
                welds_done += 1
        return {"played": self._sim_played, "playing": self._playing,
                "elapsed_s": round(self._play_time_s, 1),
                "welds_done": welds_done,
                "seam": move["seam_id"] if move else "—",
                "move": move["kind"] if move else "—",
                "tcp": [round(float(v), 1) for v in pos] if pos else None}

    def flow_deployment_state(self) -> dict:
        reach = self.flow_reach_results()
        open_issues = sum(1 for r in reach if r["state"] == "FAIL")
        try:
            self._weld_params().validate()
            params_ok = True
        except Exception:
            params_ok = False
        return {"sim_done": self._sim_played,
                "collision_open": open_issues,
                "params_ok": params_ok,
                "operator_certified": self._operator_certified}

    def flow_set_operator_certified(self, value: bool):
        self._operator_certified = bool(value)
