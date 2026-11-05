# WeldOS — Part 1 (Fusion 360-style UI)

Desktop app (PySide6 + Python) to open a CAD model, pick weld
edges, and export their coordinates + normalised tangent every
2 mm as CSV. No real robot or welder yet — Part 1 ends at the
CSV / job export, which Part 2 (ROS 2 / UR12e) will read.

Target robot (Part 2): Universal Robots UR12e.
Develop on **Ubuntu 22.04** if you can for Part 2 — ROS 2 and
the UR driver only run properly on Linux. Part 1 runs on
Windows too, which is where it is being developed now.

## Quick start

```bash
cd WeldOS
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest tests/ -v       # no GUI needed — 15 tests
python main.py
```

If `pythonocc-core` fails on pip, install it with conda instead —
see `requirements.txt`. The app still starts without it; STEP/IGES
loading is disabled until it is installed, STL works first.

## What you can do already — Fusion 360-style UI

The UI is laid out like Fusion 360:

- **Top toolbar (dark):** Import CAD | Select Edges | Move Model |
  Fit View | Export CSV | Export Job
- **Left — Browser tree:** Models / Bodies / Edges / Selected Edges
- **Centre — 3D viewport:** light-grey canvas, drag to orbit,
  scroll to zoom, right-drag to pan. ViewCube buttons: Top /
  Front / Right / Iso. Click an edge in the viewport to select it.
- **Right — Properties tabs:** Edges | Move | Weld | Robot
- **Bottom — Timeline:** Import CAD → Select Edges → Sample 2 mm
  → Export CSV, highlighting where you are in the workflow

Workflow:
1. `Import CAD` — load STL, STEP, STP, IGES or IGS.
   Try `data/two_plates.stl` (two plates, 200 mm joint).
   STL gives 16 sharp feature edges; STEP gives true CAD edges.
2. **Move the model** — Move tab: translate X/Y/Z, rotate X/Y/Z,
   Apply. Or just orbit / zoom / pan in the viewport.
3. **Select edges** — click an edge in the viewport, or click it
   in the Edges list / Browser tree. Select as many as you want;
   selected edges turn red, the rest stay blue.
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
    main_window.py   #   toolbar, Browser, viewport, ViewCube,
                     #   Properties tabs, Timeline
    theme.py         #   Fusion 360 colours / stylesheet
  cad/               # BACKEND — CAD loading and geometry
    loader.py        #   STL (trimesh) + STEP/IGES (OCP) loading
    edges.py         #   Edge model, sharp-edge extraction (STL),
                     #   true-edge extraction (STEP), 2 mm sampling
    geometry.py      #   seam maths, model transform (move/rotate)
  weld/              # TORCH CONTROL ONLY — no robot code
    parameters.py    #   WeldParameters: MIG/TIG, current, voltage,
                     #   wire feed, travel speed, material, thickness
    torch.py         #   TorchController: arc on / off
    power_source.py  #   PowerSource interface + SimulatedPowerSource
  robot/             # MOTION CONTROL ONLY — no weld code
    ur12e.py         #   UR12e facts: reach 1300 mm, payload 12 kg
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

## Next steps, in order

1. STEP edge-picking in the viewport (true edges are already
   extracted; clicking them in 3D is the next step).
2. STEP model transform (move/rotate) — STL transform is done.
3. Then Part 2: replace `SimulatedRobotDriver` with the ROS 2
   UR driver, and `SimulatedPowerSource` with the real welder
   driver — the coordinator in `core/job.py` does not change.
