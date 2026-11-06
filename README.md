# WeldOS — Part 1 (Fusion 360-style UI)

Desktop app (PySide6 + Python) to open a CAD model, pick weld
edges, and export their coordinates + normalised tangent every
2 mm as CSV. No real robot or welder yet — Part 1 ends at the
CSV / job export, which Part 2 (ROS 2 / UR12e) will read.

Target robot (Part 2): Universal Robots UR12e.
Develop on **Ubuntu 22.04** if you can for Part 2 — ROS 2 and
the UR driver only run properly on Linux. Part 1 runs on
Windows too, which is where it is being developed now.

## Quick start — Windows (VS Code)

```bash
cd WeldOS
git pull
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m pytest tests/ -v       # no GUI needed for most — 39 tests
python main.py
```

**Pulling code does NOT install packages.** If you see
`ModuleNotFoundError: No module named 'PySide6'`, run the
`pip install -r requirements.txt` line above first.

STEP files need OCP as well (not in requirements.txt, it is big):
```bash
python -m pip install cadquery-ocp
```
or with conda: `conda install -c conda-forge pythonocc-core`.
The app still starts without it; STEP/IGES loading is disabled
until it is installed, STL works first.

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

How to use it now (also shown in the hint bar under the viewport):

- **Move the mouse** (no buttons): the edge under the cursor
  highlights **orange**.
- **Click an edge**: it toggles selected (**red**). Click more
  edges to multi-select; click a selected edge again to
  deselect it. Clicking empty space changes nothing.
- **Ctrl + left-drag**: rotate / orbit the model.
- **Ctrl + right-drag**: move / pan the model (it follows
  the cursor).
- **Scroll**: zoom. **Right-click**: context menu (views,
  Measure, Check Reach, Select All, Clear, Preview, Export).
- **Plain left-drag** (no Ctrl): nothing — it must not orbit,
  or a click would spin the model instead of selecting.
- **S** opens Design Shortcuts (search box, like Fusion's),
  **F** fits the view. Switch Select mode off in the ribbon
  and left-drag orbits again.

Verified here before pushing: 39 tests pass, including 13
picking tests (screen-space pick, front-edge-wins, pan maths,
click vs drag, Ctrl orbit/pan, hover, right-click menu) plus
a real offscreen VTK projection test, and 5 offscreen GUI
smoke tests that drive the real main window with synthetic
mouse events — hover highlights, click selects, second click
multi-selects, Ctrl+left is let through to VTK, Ctrl+right
pans the camera. The GUI smoke tests run offscreen on Linux
only if QtGui imports (they skip without libEGL); on Windows
they run normally.

## What you can do already — Fusion 360-style UI

The UI is laid out like Fusion 360 (from the screenshot):

- **Top — document tab + ribbon:** file tab (with ＋ for a new
  document), ribbon tabs SOLID | SURFACE | SHEET METAL |
  ASSEMBLE | TOOLS. SOLID has the real groups: CREATE (Import
  CAD, Load Sample, Shortcuts) | MODIFY (Move Model, Measure) |
  CONSTRUCT (Fit View, Iso View) | INSPECT (Measure, Check
  Reach — UR12e) | SELECT (Select Edges, Select All, Clear) |
  EXPORT (Export CSV, Export Job). The other tabs say plainly
  they are Part 2, not fake tools.
- **Left — Browser tree:** Document Settings, Named Views
  (Top / Front / Right / Isometric), Origin (axes and planes —
  click one to set that view), Joints, Bodies, Sketches,
  Construction, Edges, Selected Edges. Every edge and the
  model has an eye (👁) — click it to hide / show that edge
  or the model.
- **Centre — 3D viewport:** light-grey canvas, clean model
  (no triangulation diagonals — only the real CAD edges are
  drawn, blue). ViewCube panel top-right: Top / Front / Right
  / Iso. Hint bar underneath explains the mouse controls.
- **Right — Properties tabs:** Edges | Move | Weld | Robot
- **Bottom — Timeline:** transport buttons (⏮ ◀ ▶ ⏭) and
  clickable steps Import CAD → Select Edges → Sample 2 mm
  → Export CSV, highlighting where you are in the workflow

Workflow:
1. `Import CAD` — load STL, STEP, STP, IGES or IGS.
   Or `Load Sample` / drag-and-drop a file onto the window.
   Try `data/two_plates.stl` (two plates, 200 mm joint).
   STL gives 16 sharp feature edges; STEP gives true CAD edges.
2. **Move the model** — Move tab: translate X/Y/Z, rotate X/Y/Z,
   Apply. Or just orbit / zoom / pan in the viewport.
3. **Select edges** — hover to highlight orange, click to
   select (red), click again to deselect. Click as many as
   you want; multi-select keeps the earlier ones. Or tick
   them in the Edges list / Browser tree. Ctrl+left-drag
   rotates, Ctrl+right-drag moves the model.
4. **Sample** — set the step (default 2.0 mm), Preview points.
5. **Export CSV** — `Export edge points CSV…` saves:
   `edge_id, point_index, distance_mm, x_mm, y_mm, z_mm, tangent_x, tangent_y, tangent_z`
   with the tangent normalised to length 1.
   Example: `data/example_edge_points.csv` — 202 points from the
   two 200 mm joint edges, every 2 mm.

Sampling rule: distances 0, 2, 4, … mm from the start, then the
end point as well if the length is not an exact multiple of 2.
So a 200 mm edge gives 101 points, a 201 mm edge gives 102.

## Project layout — the weld/ + robot/ split

```
WeldOS/
  main.py            # entry point — run this
  requirements.txt
  ui/                # FRONTEND — Fusion-style, what you see and click
    main_window.py   #   ribbon, Browser, viewport, ViewCube,
                     #   Properties tabs, Timeline, mouse handling
    theme.py         #   Fusion 360 colours / stylesheet
  cad/               # BACKEND — CAD loading and geometry
    loader.py        #   STL (trimesh) + STEP/IGES (OCP) loading
    edges.py         #   Edge model, sharp-edge extraction (STL),
                     #   true-edge extraction (STEP), 2 mm sampling
    picking.py       #   screen-space edge picking, hover/click,
                     #   Ctrl+drag orbit/pan, depth-aware (front wins)
    view.py          #   CAD -> PyVista: mesh conversion, edge lines,
                     #   STEP tessellation (fixes the upload bug)
    geometry.py      #   seam maths, model transform (move/rotate)
  weld/              # TORCH CONTROL ONLY — no robot code
    parameters.py    #   WeldParameters: MIG/TIG, current, voltage,
                     #   wire feed, travel speed, material, thickness
    torch.py         #   TorchController: arc on / off
    power_source.py  #   PowerSource interface + SimulatedPowerSource
  robot/             # MOTION CONTROL ONLY — no weld code
    ur12e.py         #   UR12e facts: reach 1300 mm, payload 12 kg
    kinematics.py    #   reachability check + RoboToolKit decision
                     #   (Robotics Toolbox is NOT used — see that file)
    trajectory.py    #   Seam -> approach + weld points + retract
    driver.py        #   RobotDriver interface + SimulatedRobotDriver
  core/              # SHARED + COORDINATOR — the only place that
                     # talks to BOTH weld/ and robot/
    models.py        #   Seam (shared data, owned by neither side)
    job.py           #   WeldJob + JobRunner: the weld sequence
    exporter.py      #   Export edge points to CSV + job to JSON/CSV
  data/
    two_plates.stl   #   test model: two plates, 200 mm joint
    example_edge_points.csv   # 202 points, 2 joint edges, every 2 mm
    example_export.json / example_job.json
  tests/
    test_edges.py    #   2 mm sampling, tangent, STL edges, CSV
    test_export.py   #   seam + export
    test_job.py      #   split rule, trajectory, torch, job runner
    test_picking.py  #   screen pick, front-edge-wins, pan, click/drag
    test_view.py     #   mesh conversion, STEP box, kinematics
    test_gui_smoke.py  # offscreen MainWindow: hover, click-select,
                     #   multi-select, Ctrl orbit/pan, preview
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

## Next steps, in order

1. Then Part 2: replace `SimulatedRobotDriver` with the ROS 2
   UR driver, and `SimulatedPowerSource` with the real welder
   driver — the coordinator in `core/job.py` does not change.
