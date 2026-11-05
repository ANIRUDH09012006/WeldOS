# WeldOS — Part 1 skeleton (rebuilt with weld/ + robot/ split)

Desktop app (PySide6 + Python) to open a CAD model, pick a weld seam,
set weld parameters, generate a robot path, and export the whole job.
No real robot or welder yet — Part 1 ends at the export file, which
Part 2 (ROS 2 / UR12e) will read.

Target robot (Part 2): Universal Robots UR12e.
Develop on **Ubuntu 22.04** if you can — ROS 2 and the UR driver only
run properly on Linux. Part 1 also runs on Windows, but starting on
Ubuntu saves a rebuild later.

## Quick start

```bash
cd WeldOS
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python -m pytest tests/ -v       # no GUI needed — checks the split
python main.py
```

If `pythonocc-core` fails on pip, install it with conda instead —
see `requirements.txt`. The app still starts without it; STEP/IGES
loading is disabled until it is installed, STL works first.

## What you can do already

1. Open the app — left panel (projects/files), centre 3D view,
   right panel (seam + weld params + robot).
2. `File → Open CAD…` — load an STL file. Try the included test
   model: `data/two_plates.stl` (two plates joined at a 200 mm edge).
3. Click two points in the 3D view to mark a seam start and end
   (STEP edge-picking comes next — STL has no true edges, so we
   pick points on the mesh for now).
4. Set weld parameters in the right panel: MIG/TIG, current,
   voltage, wire feed, travel speed.
5. `Dry run — robot only, torch OFF` — the simulated UR12e
   follows the path, the arc never turns on.
6. `File → Export job…` — saves JSON + CSV to `data/exports/`.
   Example: `data/example_export.json` (seam only) and
   `data/example_job.json` (seam + weld params + trajectory).

## Project layout — the weld/ + robot/ split

```
WeldOS/
  main.py            # entry point — run this
  requirements.txt
  ui/                # FRONTEND — what you see and click
    main_window.py   #   3 panes, menus, seam + weld + robot panels
  cad/               # BACKEND — CAD loading and geometry
    loader.py        #   STL (trimesh) + STEP/IGES (OCP) loading
    geometry.py      #   seam maths: length, direction (pure Python)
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
    exporter.py      #   Export a job to JSON + CSV
  data/
    two_plates.stl   #   test model: two plates, 200 mm joint
    example_export.json / example_job.json
  tests/
    test_export.py   #   seam + export
    test_job.py      #   split rule, trajectory, torch, job runner
```

**The rule, enforced by a test:** `weld/` never imports `robot/`,
and `robot/` never imports `weld/`. See `test_job.py::
test_weld_and_robot_do_not_import_each_other`.

**The weld sequence (core/job.py):**
1. robot moves to approach
2. weld arc ON
3. robot follows the weld points
4. weld arc OFF
5. robot moves to retract

If anything fails: arc OFF first, then robot STOP. A dry run
does steps 1, 3 and 5 only — the arc never turns on.

## Next steps, in order

1. STL viewer working (rotate / zoom / pan) — this skeleton.
2. STEP loader via pythonocc-core — true faces and edges.
3. Click a real STEP edge to select a seam, instead of two points.
4. Then Part 2: replace `SimulatedRobotDriver` with the ROS 2
   UR driver, and `SimulatedPowerSource` with the real welder
   driver — the coordinator in `core/job.py` does not change.
