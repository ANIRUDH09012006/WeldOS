# WeldOS — Part 1 (Figma Make design)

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

The UI is rebuilt (2026-11-06) from Anirudh's Figma Make design:
https://www.figma.com/make/nUW7vjxI5ezYVZPuLBFUsn/WeldOS-CAD-Welding-Workspace
— a light theme with three screens: **Home**, **Workspace** and
**Flow** (an 8-step wizard). The design's colours were sampled
from the rendered prototype (the Make code view needs a Figma
sign-in, so no exact CSS tokens were available).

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
python -m pytest tests/ -v       # 60 tests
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

**Home** — greeting, search (Ctrl+K), three action cards
(New Project / Import CAD / Open Project), recent projects
(max 6, remembered between runs), cell status (UR12e simulated,
controller offline until Part 2), activity log, Learn links.

**Workspace** — the main screen:
- **Tab bar:** Home, CAD, Geometry, Weld Detection, Path
  Generation, Simulation, Optimization, Robot. Each tab has its
  own ribbon (icon + label groups, e.g. Weld Detection: Auto
  Detect / Pick Edge | Merge, Split, Flip | Seam Type / Verify /
  Labels).
- **Left — Browser tree:** CAD Models (with eye toggles per
  plate), Fixtures and Robot (Part 2), Edges (eyes + checkboxes),
  Weld Seams (W-01… in selection order) and Toolpaths (TP-01…).
  Clicking a seam selects it everywhere: right panel, viewport
  chip, timeline.
- **Centre — 3D viewport:** light grid floor, grey model, real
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
- **Bottom — Timeline:** transport (start / prev / play /
  next / end / loop), time MM:SS.t (rolls over properly —
  the design prototype showed "00:60.0"), speeds 1x–32x,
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
  ui/                # FRONTEND — light theme from the Figma design
    main_window.py   #   shell (top bar, menus, status bar),
                     #   Home/Workspace/Flow screens, ribbon,
                     #   Browser, viewport, right panel, timeline
    home_screen.py   #   Home screen: greeting, action cards,
                     #   recent projects, cell status, activity
    flow_screen.py   #   Flow wizard: 8 steps, wired to real data
    timeline.py      #   TimelineWidget (tracks, ruler, playhead)
                     #   + format_time() with proper rollover
    theme.py         #   design colours / stylesheet (light theme)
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

## Next steps, in order

1. Then Part 2: replace `SimulatedRobotDriver` with the ROS 2
   UR driver, and `SimulatedPowerSource` with the real welder
   driver — the coordinator in `core/job.py` does not change.
