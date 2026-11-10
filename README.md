# WeldOS — Part 1 (dark rebuild from the Figma design)

Desktop app (PySide6 + Python) to open a CAD model, pick weld
edges, and export their coordinates + normalised tangent every
2 mm as CSV — plus weld parameters, path generation, simulation
playback and a URScript preview. No real robot or welder yet —
Part 1 ends at the CSV / job export, which Part 2 (ROS 2 / UR12e)
will read.

Target robot (Part 2): Universal Robots UR12e.
Part 1 is developed on **Windows in VS Code**. Ubuntu 22.04 comes
later, for Part 2 — ROS 2 and the UR driver only run properly
on Linux.

The UI was rebuilt dark (2026-11-10) from Anirudh's new Figma
design file:
https://www.figma.com/design/SI8eqTFZrnXSvELKkTriZd/Untitled
— a dark Fusion 360-inspired theme with four screens:
**Home** (Project Hub), **Projects**, **Robot Library** and
**Workspace**, plus the **Flow** 8-step wizard. The design's
tokens come from its build prompt (panels #2D2D2D, accent
#0E70C0, Inter, 8 px grid); Figma Dev Mode is paywalled, so
per-element tokens were not available and the colours are the
prompt tokens plus a visual read of the prototype.

Open note from that design: the **Optimization tab is kept**,
and CAD and Geometry stay separate tabs, exactly as the
shared design shows — a requested change (remove Optimization,
combine CAD+Geometry) was not applied in Figma because its AI
credits were exhausted. The Weld Detection tools live in the
CAD tab ribbon (Detect + Classify groups); there is no separate
Weld Detection tab in the dark design. The old ribbon's Edit
Seams group (Merge / Split / Flip) was dropped with it — those
are Part 2 features anyway.

Honest differences from the design (deliberate, keep them):
- Robot is the **UR12e** (design shows a UR10e demo). Greeting
  uses Anirudh, avatar "AK", top bar says "● Simulator" — the
  design's "Controller online" / "Marta" / UR10e are demo data.
- Flow step 7 is a **reachability check** (UR12e reach 1300 mm),
  labelled as such — the design's collision clearances are not
  faked.
- The URScript in Flow step 8 is a **preview marked "NOT
  validated for execution"** — do not run it on a real robot.
- Features that need Part 2 (collision check, deploy, jog,
  fixtures, face/body select, heal, optimise) say so plainly
  instead of pretending to work.

## Quick start — Windows (VS Code)

```bash
cd WeldOS
git pull
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest tests/ -v       # 73 tests
python main.py
```

**Pulling code does NOT install packages.** If you see
`ModuleNotFoundError: No module named 'PySide6'`, run the
`pip install -r requirements.txt` line above first.

STEP files need OCP as well (not in requirements.txt, it is big):
```bash
python -m pip install cadquery-ocp
```
The app still starts without it; STEP/IGES loading is disabled
until it is installed, STL works first.

## What you can do already

**Home** — the dark Project Hub: left icon rail (Home /
Projects / Robot Library / Settings), greeting, search
(Ctrl+K), three action cards (New Project / Import CAD /
Open Project), recent projects as a table (PROJECT | ROBOT |
WELDS | MODIFIED | STATUS, max 6, remembered between runs),
cell status (UR12e simulated, controller offline until Part 2),
activity log, Learn links ("01 Creating your first weld path —
6 min guide", "02 Robot cell calibration — 12 min tutorial").

**Projects** — Grid / List toggle, search, project cards
(name, format/size, robot, weld count, modified, status);
clicking a card opens it in the Workspace CAD tab.

**Robot Library** — 7 robot models with reach / payload /
repeatability and All / Cobots / Industrial filters. UR12e is
first, marked "Configured" and pre-selected — it is the WeldOS
target. The other six are library entries from the design,
listed, not claimed to be connected. Choosing another model
says plainly that Part 1 targets the UR12e.

**Settings** — placeholder screen for now.

**Workspace** — the main screen:
- **Tab bar:** Home, CAD, Geometry, Path Generation,
  Simulation, Optimization, Robot. Each tab has its own ribbon
  (icon + label groups; the CAD tab carries the Weld Detection
  tools as Detect: Auto Detect / Pick Edge / Select All /
  Clear, and Classify: Seam Type / Verify / Labels).
- **Left — Browser tree:** CAD Models (with eye toggles per
  plate), Fixtures and Robot (Part 2), Edges (eyes + checkboxes),
  Weld Seams (W-01… in selection order) and Toolpaths (TP-01…).
  Clicking a seam selects it everywhere: right panel, viewport
  chip, timeline.
- **Centre — 3D viewport:** dark background, grey model, real
  CAD edges drawn blue, selected seam orange, hover orange.
  View buttons Iso / Front / Top / Right / Fit. Hint bar:
  orbit drag, pan right-drag, zoom wheel, right-click menu.
  Live TCP chip bottom-right. Layer chips (Workpiece, Fixtures,
  Robot, Weld seams, Trajectories, Labels, Collisions).
- **Right — Properties / Welding / Robot tabs:** seam identity,
  geometry (type, length, leg size, start/end), detection
  confidence bar and status; welding parameters (MIG/MAG, wire,
  gas, current, voltage, wire feed, travel speed, work/push
  angle, weave) with live heat-input and deposition estimates;
  robot (UR12e, base placement, joint state at home pose,
  TCP, safety limits).
- **Bottom — Timeline:** dark restyled; transport (start /
  prev / play / next / end / loop), time MM:SS.t (rolls over
  properly — the design prototype showed "00:60.0"), speeds
  1x–32x,
  tracks for Robot motion, Weld seam, Arc on/gas, Collision
  check and Reach/singularity, orange playhead. Play runs the
  simulation: the TCP marker moves along the seam and the
  timeline highlights the active weld.

**Flow** — the 8-step wizard (Workflow screens menu):
1 CAD Import (file table, import settings, model statistics,
validation) · 2 Weld Detection (min angle / min length / gap,
joint types, detected seams with confidence) · 3 Robot
Configuration (UR12e, base placement, TCP, joint limits) ·
4 Welding Parameters (fillet cross-section diagram, MIG
waveform, presets) · 5 Path Generation (approach/retract 55 mm,
lead in/out 5 mm, torch orientation, planner, moves table,
weld sequence, path length / cycle time / waypoints / arc-on) ·
6 Simulation (live data, joint angles, trail/bead toggles,
camera) · 7 Collision Detection — actually a reachability
check, with suggested fixes that really apply (raise approach
+20 mm regenerates the path, work angle → 50°) · 8 Robot
Deployment (controller panel, pre-flight checks, URScript
preview, Deploy disabled until the safety checkbox is ticked —
and then it says Part 2).

Workflow:
1. `Import CAD` — load STL, STEP, STP, IGES or IGS.
   Or `Load Sample` / drag-and-drop a file onto the window.
   Try `data/two_plates.stl` (two plates, 200 mm joint).
   STL gives 16 sharp feature edges; STEP gives true CAD edges.
2. **Select edges** — hover to highlight orange, click to
   select (orange), click again to deselect. Click as many as
   you want; multi-select keeps the earlier ones. Or tick
   them in the Edges list / Browser tree. Ctrl+left-drag
   rotates, Ctrl+right-drag moves the model. Seams get IDs
   W-01, W-02… in the order you select them.
3. **Generate Path** — builds TRAVEL / APPROACH / WELD /
   RETRACT moves for the selected seams (approach/retract
   55 mm, lead in/out 5 mm), draws the trajectory, and runs
   the reach check. The timeline shows the full job.
4. **Sample / Export CSV** — set the step (default 2.0 mm),
   Preview points, `Export edge points CSV…` saves:
   `edge_id, point_index, distance_mm, x_mm, y_mm, z_mm, tangent_x, tangent_y, tangent_z`
   with the tangent normalised to length 1.
   Example: `data/example_edge_points.csv` — 202 points from the
   two 200 mm joint edges, every 2 mm.
5. **Export Job** — JSON of the moves, or the URScript preview
   from Flow step 8 (marked not validated).

Sampling rule: distances 0, 2, 4, … mm from the start, then the
end point as well if the length is not an exact multiple of 2.
So a 200 mm edge gives 101 points, a 201 mm edge gives 102.

Mouse controls (also shown in the hint bar under the viewport):
- **Move the mouse** (no buttons): the edge under the cursor
  highlights **orange**.
- **Click an edge**: it toggles selected (**orange**). Click more
  edges to multi-select; click a selected edge again to
  deselect it. Clicking empty space changes nothing.
- **Ctrl + left-drag**: rotate / orbit the model.
- **Ctrl + right-drag**: move / pan the model (it follows
  the cursor).
- **Scroll**: zoom. **Right-click**: context menu (views,
  Measure, Check Reach, Select All, Clear, Preview, Export).
- **Plain left-drag** (no Ctrl): nothing — it must not orbit,
  or a click would spin the model instead of selecting.

## What was fixed 2026-11-05 — CAD upload + edge selection

The first UI had two bugs that made it look like no CAD file
was uploaded and edges could not be selected:

1. `plotter.add_lines(edge.points)` crashed — PyVista's
   `add_lines()` needs a NumPy array, not a Python list.
   The crash happened after the mesh was cleared, so the
   viewport went blank. Fixed in `cad/view.py`
   (`edge_to_lines_array()`), with a test that calls
   `add_lines()` offscreen.
2. STEP shapes are not meshes — they are now tessellated
   first (`cad/view.py: step_shape_to_vertices_faces()`),
   so STEP files display as well as STL. STEP edge
   extraction also had a cast bug (`TopoDS_Shape` → `TopoDS_Edge`)
   and returned each edge twice — both fixed, with a test
   that loads a real STEP box (12 unique edges).

Edge selection now works three ways, and all three are
kept in sync: click an edge in the viewport (Select mode,
left-click picking), tick its checkbox in the Edges list,
or click it in the Browser tree. Plus Select All / Clear.
The viewport no longer calls `plotter.clear()` on redraw,
which used to wipe the picking callback. Errors are shown
with their full message instead of being swallowed.
If a file still will not load, use **Load Sample** in the
toolbar — if the sample model loads, the problem is the
file, not the app. You can also drag-and-drop a CAD file
onto the window.

## What was fixed 2026-11-06 — edge selection still did not work

The 2026-11-05 fix was not enough: edges still could not be
selected at all. The real cause was in the picking call
itself. `plotter.enable_point_picking(callback, left_clicking=True,
use_picker=True)` calls the callback as `callback(point, picker)`
— **two** arguments — but our callback took one (`point`). Every
click raised `TypeError` inside PyVista's `try_callback`, which
swallows exceptions, so clicks silently did nothing. Calling
`enable_point_picking` a second time also raised
`PyVistaPickingError` ("Picking is already enabled"), so toggling
Select mode or re-loading a file broke picking as well.

PyVista picking is gone. Edge selection is now done in
`cad/picking.py`, with no PyVista picking involved:

- Every edge is projected to **screen pixels** with the VTK
  renderer, and the nearest edge segment within **12 px** wins.
  Tolerance is in pixels — what you see — not in mm, which
  changes with zoom. When several edges overlap on screen, the
  one **closest to the camera** wins, so a hidden back edge
  can never steal a click from the front edge you see.
- Hover and click use the **same** pick, so the edge you see
  highlighted orange is exactly the edge a click selects.
- A small state machine (`ViewportInteraction`, unit-tested)
  decides what each mouse event means, before VTK sees it.

Verified here before pushing: 60 tests pass, including 13
picking tests (screen-space pick, front-edge-wins, pan maths,
click vs drag, Ctrl orbit/pan, hover, right-click menu) plus
a real offscreen VTK projection test, and offscreen GUI smoke
tests that drive the real main window with synthetic mouse
events — hover highlights, click selects, second click
multi-selects, Ctrl+left is let through to VTK, Ctrl+right
pans the camera. The GUI smoke tests run offscreen on Linux
only if QtGui imports (they skip without libEGL); on Windows
they run normally. The 3D viewport itself renders blank
offscreen on this Linux VM ("QOpenGLWidget: Failed to create
context") — it renders on Windows.

## Project layout — the weld/ + robot/ split

```
WeldOS/
  main.py            # entry point — run this
  requirements.txt
  ui/                # FRONTEND — dark theme from the Figma design
    main_window.py   #   shell (top bar, menus, status bar),
                     #   Home/Workspace/Flow screens, ribbon,
                     #   Browser, viewport, right panel, timeline
    icon_rail.py     #   shared left navigation rail (Home /
                     #   Projects / Robot Library / Settings)
    home_screen.py   #   Home (Project Hub): greeting, action cards,
                     #   recent projects table, cell status, activity
    projects_screen.py  # Projects screen: grid/list, search, cards
    robot_library_screen.py  # Robot Library: 7 models, filters
    settings_screen.py  # Settings placeholder
    flow_screen.py   #   Flow wizard: 8 steps, wired to real data
    timeline.py      #   TimelineWidget (tracks, ruler, playhead)
                     #   + format_time() with proper rollover
    theme.py         #   design colours / stylesheet (dark theme)
  cad/               # BACKEND — CAD loading and geometry
    loader.py        #   STL (trimesh) + STEP/IGES (OCP) loading
    edges.py         #   Edge model, sharp-edge extraction (STL),
                     #   true-edge extraction (STEP), 2 mm sampling,
                     #   confidence (90–99)
    picking.py       #   screen-space edge picking, hover/click,
                     #   Ctrl+drag orbit/pan, depth-aware (front wins)
    view.py          #   CAD -> PyVista: mesh conversion, edge lines,
                     #   STEP tessellation (fixes the upload bug)
    geometry.py      #   seam maths, model transform (move/rotate)
  weld/              # TORCH CONTROL ONLY — no robot code
    parameters.py    #   WeldParameters: MIG/TIG, current, voltage,
                     #   wire feed, travel speed, material, thickness,
                     #   heat input + deposition estimates
    torch.py         #   TorchController: arc on / off
    power_source.py  #   PowerSource interface + SimulatedPowerSource
  robot/             # MOTION CONTROL ONLY — no weld code
    ur12e.py         #   UR12e facts: reach 1300 mm, payload 12 kg
    kinematics.py    #   reachability check + RoboToolKit decision
                     #   (Robotics Toolbox is NOT used — see that file)
    trajectory.py    #   Seam -> TRAVEL/APPROACH/WELD/RETRACT moves
                     #   + job totals (path length, cycle time, ...)
    driver.py        #   RobotDriver interface + SimulatedRobotDriver
  core/              # SHARED + COORDINATOR — the only place that
                     # talks to BOTH weld/ and robot/
    models.py        #   Seam (shared data, owned by neither side)
    job.py           #   WeldJob + JobRunner: the weld sequence
    exporter.py      #   Export edge points to CSV + job to JSON/CSV
                     #   + URScript preview (marked not validated)
  data/
    two_plates.stl   #   test model: two plates, 200 mm joint
    example_edge_points.csv   # 202 points, 2 joint edges, every 2 mm
    example_export.json / example_job.json
  tests/
    test_edges.py    #   2 mm sampling, tangent, STL edges, CSV
    test_export.py   #   seam + export
    test_job.py      #   split rule, trajectory, torch, job runner,
                     #   heat input, job moves, URScript warning
    test_picking.py  #   screen pick, front-edge-wins, pan, click/drag
    test_view.py     #   mesh conversion, STEP box, kinematics
    test_gui_smoke.py  # offscreen MainWindow: hover, click-select,
                     #   multi-select, Ctrl orbit/pan, preview
    test_timeline.py #   format_time rollover, timeline tracks
    test_home_screen.py  # Home screen cards, recents, activity
    test_projects_screen.py  # Projects grid/list, search, open
    test_robot_library_screen.py  # Library models, filters, select
    test_flow_screen.py  # Flow steps, detection, moves, URScript
```

**The rule, enforced by a test:** `weld/` never imports `robot/`,
and `robot/` never imports `weld/`.

**The weld sequence (core/job.py):**
1. robot moves to approach
2. weld arc ON
3. robot follows the weld points
4. weld arc OFF
5. robot moves to retract

If anything fails: arc OFF first, then robot STOP. A dry run
does steps 1, 3 and 5 only — the arc never turns on.

## RoboToolKit — decision

**Not used.** Robotics Toolbox / RoboToolKit is for robot
kinematics, not CAD import or edge selection, so it would
not have fixed the bugs above. It also has no UR12e model
(UR3 / UR5 / UR10 only) and its UR models download URDF
files from GitHub at runtime — that download failed when
we tried it, so it is fragile offline. Real FK/IK comes
from the UR ROS 2 driver in Part 2. See `robot/kinematics.py`.

## What changed 2026-11-10 — dark rebuild

The whole app was rebuilt dark from Anirudh's new Figma design
file (see the top of this README). Backend behaviour is
unchanged: same picking, sampling, CSV columns, weld/robot
split. What moved:

- `ui/theme.py` — dark tokens (panels #2D2D2D, accent #0E70C0,
  app background #121417, cards #1A1D21, text #FFFFFF, muted
  #9AA0A6, selected seam orange #F97316) and a dark QSS for
  buttons, tables, headers, scrollbars, combo boxes, tabs.
- `ui/home_screen.py` — Home is now the dark Project Hub
  (recent projects as a table, Learn links on two lines).
- New screens: `ui/icon_rail.py`, `ui/projects_screen.py`,
  `ui/robot_library_screen.py`, `ui/settings_screen.py`.
- `ui/main_window.py` — 6 workspace tabs (no Weld Detection
  tab; its tools are Detect + Classify groups in the CAD
  ribbon), dark viewport background, hub-screen navigation.
- `ui/flow_screen.py` + `ui/timeline.py` — dark restyle only,
  no behaviour change. Flow step 1/2 tables hide the vertical
  (row-number) header and stretch the first column so all
  columns fit the narrow panels.

Verified here before committing: 73 tests pass (60 original +
13 new for Projects / Robot Library / Home), and offscreen
screenshots of Home, Projects, Robot Library, Workspace,
Flow step 1 and Flow step 5 were reviewed — the white
backgrounds the first pass showed (Robot Library scroll area,
Flow table headers) were fixed and re-checked.

## Notes for developers (Qt quirks found on 2026-11-06)

- In this environment `deleteLater()` does not take effect
  promptly offscreen — widgets being rebuilt (Home recents,
  cell status, activity) must be `hide()`n before
  `deleteLater()`, or stale cards paint on top of the new ones.
  On Windows the event loop deletes promptly, but hide-first
  is robust either way.
- A plain `addStretch()` (stretch factor 0) did **not** absorb
  extra vertical space in a QVBoxLayout here — the cards above
  it were stretched instead. Use `addStretch(1)`, and prefer
  fixed heights (`setFixedHeight`) for cards whose height is
  part of the design.
- A QTreeWidget's last column stretches by default and elides
  the first column's text. Set `setStretchLastSection(False)`,
  `setSectionResizeMode(0, Stretch)`, `setSectionResizeMode(1, Fixed)`
  then `resizeSection(1, 30)` — in that order.
- A `QHeaderView`'s own background (the area not covered by any
  section — past the last column, below the last row) defaults
  to white, so tables show a white strip or cell. Style it
  explicitly: `QHeaderView { background: #1a1d21; }` plus
  `QTableCornerButton::section { background: #1a1d21; }`.
- A `QScrollArea` viewport (and its content widget) paint
  white by default: with an app stylesheet active they get
  `WA_StyledBackground` and paint their default palette colour
  (#EFEFEF). Paint them dark through the palette instead —
  `palette.setColor(QPalette.Window, QColor("#121417"))` +
  `setAutoFillBackground(True)` on the viewport and on the
  content widget. Do **not** use a bare `setStyleSheet("background: …")`
  on an ancestor: it cascades into the children and overrides
  their own property backgrounds (it turned the robot cards
  dark-on-dark invisible — their `projectCard` background lost).
- A `QGridLayout` centres its rows vertically when its widget
  is taller than the content — pin them with
  `setAlignment(Qt.AlignTop)`. Empty grid columns collapse to
  zero width, so a lone card stretches full-width: give every
  column `setColumnStretch(col, 1)`.
- A `QTableWidget` vertical header shows row numbers and eats
  ~25 px of width — hide it with
  `verticalHeader().setVisible(False)` unless row numbers
  mean something.

## Next steps, in order

1. Then Part 2: replace `SimulatedRobotDriver` with the ROS 2
   UR driver, and `SimulatedPowerSource` with the real welder
   driver — the coordinator in `core/job.py` does not change.
