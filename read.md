# WeldOS code guide

This guide describes the WeldOS desktop application at `3478964`. Start with the sample model, then follow the function names below in your editor. WeldOS prepares CAD geometry, previews motion, and exports files. The desktop app’s robot and welding interfaces currently resolve to simulators. The ROS CSV is the handoff to a separate ROS 2 consumer.

## 1. Run and explore

In PowerShell, from an existing Windows checkout with its environment installed:

```powershell
Set-Location C:\Users\aniru\WeldOS
.\.venv\Scripts\python.exe .\main.py
```

On a fresh clone, create a virtual environment with Python 3.11 or 3.12 and install `requirements.txt` before launching. STL is enough for the exercises. STEP needs OCP. The loader routes IGES extensions through `STEPControl_Reader`, so check actual IGES support before promising it.

1. Import `data/two_plates.stl` in CAD. Inspect the model browser and find an edge. Use **Pick Edge** for one edge or **Pick Face** to add its boundary edges. Ctrl+left drag orbits, Ctrl+right drag pans, and the wheel zooms. Measure (`M`) can report a vertex-to-vertex distance or edge length.
2. Open **Path Generation** and select **Generate Path**. One selected seam produces four preview moves. Use **Sequence** to inspect order and regenerate after changing it.
3. Play and scrub the timeline in **Simulation**. Observe the TCP marker and elapsed time. Try the simulated **Dry run** in the Robot panel to see a different execution path for the first selected edge.
4. From the viewport context menu, use **Export ROS CSV…**. Open it as text and inspect the header and integer groups. Open the regular edge CSV too and compare the point coordinates. This exercise needs no ROS installation or robot.

## 2. Master map

```mermaid
flowchart TD
    App[WeldOS desktop] --> UI[Qt screens and MainWindow state]
    App --> CAD[CAD geometry and selection]
    App --> Preview[Whole selection path preview]
    App --> Job[Single seam job]
    App --> Files[File exports]
    UI --> CAD
    CAD --> Edges[Feature edges and sampled points]
    Edges --> Preview
    Edges --> Job
    Preview --> Timeline[TCP marker and timeline]
    Preview --> Checks[Endpoint reach and CAD surface intersections]
    Job --> Runner[JobRunner]
    Runner --> Robot[SimulatedRobotDriver]
    Runner --> Torch[TorchController and simulated power source]
    Edges --> CSV[ROS CSV from selected edges]
    Files --> CSV
    Job --> JobFile[One seam JSON and summary CSV]
    Preview --> Script[URScript preview]
    CSV -. separate runtime .-> ROS[ROS 2 move_csv_path consumer]
```

## 3. Where to read

| Area | Files and entry points |
| --- | --- |
| Startup and state | [`main.py`](main.py) → `main()` → [`ui/main_window.py`](ui/main_window.py) → `MainWindow`. Follow `_build_screens`, `_build_workspace`, `_load_file`, and `_refresh_edge_views`. |
| Screens and presentation | `ui/home_screen.py`, `projects_screen.py`, `robot_library_screen.py`, `settings_screen.py`, and `icon_rail.py` implement hub screens and navigation. `flow_screen.py` delegates to `MainWindow.flow_*` helpers. `timeline.py` paints/scrubs tracks. `theme.py`, `icons.py`, and `ui/icons/` supply styles and assets. |
| Import and drawing | [`cad/loader.py`](cad/loader.py) → `load_cad`; `cad/view.py` converts mesh/shape data to triangles and builds render actors. |
| Geometry | `cad/edges.py` defines `Edge`, `EdgePoint`, extractors and `Edge.sample`; `cad/faces.py` groups faces and maps their boundaries; `cad/picking.py` handles projection and drag interpretation; `cad/measure.py` owns measurement state; `cad/geometry.py` transforms points and edges. |
| Shared job model | [`core/models.py`](core/models.py) defines `Seam`; [`core/job.py`](core/job.py) defines `WeldJob`, `JobRunner`, and `JobResult`; [`core/exporter.py`](core/exporter.py) implements exports. |
| Motion | [`robot/trajectory.py`](robot/trajectory.py) has `generate_trajectory`, `generate_job_moves`, and `job_totals`. `robot/kinematics.py` implements the rough radius test, `robot/ur12e.py` supplies the model metadata used by it, and [`robot/driver.py`](robot/driver.py) defines the motion port and simulator. |
| Welding | `weld/parameters.py` handles validation and estimates; `weld/torch.py` wraps `weld/power_source.py`; `weld/seam.py` and `weld/exporter.py` are compatibility modules. |
| Examples and verification | `data/` contains a sample model and sample exports. `tests/` contains geometry, export, job, and Qt behavior tests. `requirements.txt` lists runtime and test dependencies. |

## 4. Trace the three paths

**Desktop preview.** `MainWindow.generate_path` reads `selected_edges`, validates `WeldParameters`, builds endpoint-based `Seam` objects, and calls `generate_job_moves`. The resulting records contain `kind`, `seam_id`, `from`, `to`, `points`, `duration_s`, `distance_mm`, and `index`. `_draw_trajectory`, `_update_timeline_tracks`, and `_tcp_at_time` consume those records. The timer advances preview time and moves a marker. This path does not invoke `RobotDriver`.

**Simulated job.** `_current_job` uses the first selected edge. `WeldJob` validates the parameters and builds `TrajectoryPoint` objects with `generate_trajectory`. `dry_run` constructs a `JobRunner` with `SimulatedRobotDriver` and `TorchController`. The coordinator calls `move_to` for approach, weld and retract points. A non-dry job would wrap the weld points in arc on/off calls. Exceptions trigger best-effort arc off followed by motion stop. The simulator records state changes in memory.

**ROS file.** The context-menu handler calls `core.exporter.export_ros_csv(selected_edges, path, step_mm)`. The exporter samples `Edge` geometry directly. It does not use the generated preview moves, the simulated driver, or the job’s torch settings. The separate `move_csv_path` consumer is referenced by the desktop source as part of `ur_motion_examples` in WeldOS-ROS2.

```csv
X_mm,Y_mm,Z_mm,Tx,Ty,Tz,Edge_ID
0.0,0.0,0.0,1.0,0.0,0.0,0
2.0,0.0,0.0,1.0,0.0,0.0,0
```

`X_mm` through `Z_mm` are positions in millimetres. `Tx`, `Ty`, `Tz` are unit tangent components. `Edge_ID` is the zero-based selection order. The exporter returns `edge_map` in Python and does not write it to the file. The desktop source documents fixed tool-down orientation in the consumer even though tangent values are parsed. Verify the consumer version before integration. For real execution, the ROS side must resolve coordinate frames, TCP pose, IK, timing, planning-scene clearance, and controller state. A ROS CSV schema pass proves data compatibility only.

## 5. Boundaries and extension points

- **Curves.** Edge exports sample polylines. A `Seam` holds endpoints, so desktop preview, single-seam dry run, and script preview do not replay the full curved edge geometry.
- **Reach and collision.** `_point_reachable` subtracts base translation then compares distance to a radius minus margin. `_refresh_collision_notice` checks non-weld TCP segments against the CAD surface with VTK. The timeline’s collision-labelled marks use seam endpoint reach. These checks do not model full robot links, fixtures, orientation or singularities.
- **Settings and storage.** `MainWindow` holds session selection, strategy and generated moves. `QSettings` stores recent CAD files. Edit/Save applies the panel fields through existing handlers. Treat job export as a separate action from panel Save. Some import, planning and deploy controls are placeholders. Trace their callbacks before assuming that UI labels correspond to algorithms.
- **Motion integration.** Implement a ROS-backed `RobotDriver` if the desktop coordinator will own execution. Decide whether `move_to` blocks for a confirmed result and how to expose cancellation and faults. The current `JobRunner` uses individual `move_to` calls even though the port also defines `follow_trajectory`. Retain the file boundary if execution stays in a separate application.
- **Welder integration.** Implement the `PowerSource` interface for an approved hardware integration. Keep robot and welding packages independent. Coordinate them in `core/job.py`, including acknowledged arc state, fault reporting and interlocks before using any real cell.

## 6. Debug and test

```powershell
$env:QT_QPA_PLATFORM = 'offscreen'
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m pytest -q tests/test_ros_export.py tests/test_job.py
```

| Symptom | First code or test to inspect |
| --- | --- |
| Unsupported or empty CAD | `load_cad`, `test_view.py`. Start with the sample STL to isolate reader problems. |
| Wrong object under the pointer | `project_edges_to_screen`, `pick_edge_on_screen`, `pick_face_on_screen`; `test_picking.py`, `test_faces.py`, `test_viewport_interaction.py`. |
| Missing path or unexpected order | `selected_edges`, `generate_path`, `_path_strategy`, `flow_move_sequence`; `test_flow_screen.py`, `test_job.py`. |
| ROS import fails | Check the exact header, finite numeric values, nonnegative integer group IDs, and active file path. `test_ros_export.py` mirrors the consumer’s input checks without ROS. |
| Weld or motion sequencing | `JobRunner.run`, `TorchController`, `SimulatedRobotDriver`; `test_job.py`. Inject failures in simulators rather than a physical cell. |

## 7. Read the call chains with a debugger

Start with the active call path you are investigating. The three flows share selected geometry, then diverge:

```text
QApplication.exec → MainWindow → Qt buttons, viewport events and timers

CAD import → MainWindow._load_file → cad.loader.load_cad
  → candidate edges + source mesh/shape + display vertices/faces
  → rebuild faces → install session state → refresh model/browser/timeline

Pick Edge → project_edges_to_screen → pick_edge_on_screen
  → MainWindow._toggle_edge → selected_edges → refresh views

Generate Path → MainWindow.generate_path → WeldParameters.validate
  → one endpoint-based Seam per selected Edge → generate_job_moves
  → _trajectory_moves → _draw_trajectory + _update_timeline_tracks
  → QTimer → _playback_tick → _tcp_at_time → viewport TCP marker

Dry run → MainWindow._current_job → WeldJob.__post_init__
  → generate_trajectory → JobRunner.run(dry_run=True)
  → SimulatedRobotDriver.move_to for each point

Export ROS CSV → MainWindow.export_ros_csv → core.exporter.export_ros_csv
  → Edge.sample for each selection → CSV → separately launched ROS consumer
```

### Which state is authoritative?

| State | Used by | What changes it |
| --- | --- | --- |
| `current_file`, `current_mesh`, `current_kind` | CAD reload and extraction | `_load_file`, clear/new, and model transformation for the STL mesh |
| `display_vertices`, `display_faces` | Viewport, face representation, collision banner | Import, model movement, clear |
| `all_edges`, `selected_edges` | Picking, measurement, preview generation, and exports | Import, autodetection, selection, sequence edits, and transforms |
| `_hidden_edge_ids`, `_model_visible` | Actors and browser visibility | Layer controls and browser actions |
| `_seam_names` and related metadata | Labels and form fields | Panel editing and seam handlers |
| `_trajectory_moves` | Desktop timeline, TCP playback and script preview | Generate Path. Import, clear, and reordering can invalidate it. |
| `_play_time_s`, `_playing` | Simulation transport | Start, pause, tick, reset, and seek |

Selection, visibility, and generated motion are independent state. A click can change `selected_edges` without generating a new path. The existing preview may still describe the previous selection. Before comparing a preview against a freshly exported CSV, regenerate and verify both are using the same ordered edge set. A display weld label such as `W-01`, an internal `Edge-01`, and ROS group `0` play different roles. When investigating a mismatch, log all three.

Import validates the loader result before replacing the session geometry. Empty display arrays or no eligible edges are errors. For a valid load, the app resets selected edges, sampled points, hidden IDs, hover and moves, then refreshes views. Errors encountered while displaying the new geometry can arise after some state has been installed. If adding rollback, test the model data and the visible actors together. `QSettings` recents are separate from CAD content and job serialization.

## 8. Understand CAD and sampling algorithms

### STL detection

The loader creates a trimesh mesh. `extract_edges_from_mesh` calculates triangle normals using cross products and indexes sorted vertex pairs by incident faces. One incident face gives a boundary and more than two gives a non-manifold edge. Both are retained. For two incident faces, the candidate passes when the normal dot product is lower than `cos(sharp_angle_deg)`. With consistent normals, a coplanar face diagonal gives a dot product near 1 and is filtered. A square corner gives a dot product near 0 and passes a 25° cutoff. Normals, winding, topology, and geometry quality therefore influence detection.

`_merge_collinear` canonicalizes the direction sign, groups by rounded direction and line offset, and joins contiguous pieces. The resulting edge uses the weakest merged confidence. Auto Detect applies a minimum length filter after extraction. This finds geometric features. Compare the displayed candidates with the intended joint before selecting them.

### STEP extraction and rendering

The OCP STEP reader transfers file roots to a shape. An edge explorer and curve adaptor evaluate line endpoints or parameter samples. The current curved branches use 32 subdivisions for circles and 16 for other curves, removing near-duplicate consecutive coordinates. The resulting polyline is the edge geometry exported by `Edge.sample`. The numeric CSV sample step does not change how finely OCP originally approximated the curve. The display mesh is tessellated separately and supplies triangles for drawing and the collision banner.

### Screen-space hit tests

Edge picking projects 3D line segments to screen coordinates, finds the closest 2D point on each segment, and ignores candidates outside the pixel tolerance. It interpolates depth at the closest point and ranks surviving candidates by `(depth, pixel distance)`. A nearer edge can win over a background edge closer in pixels. Face picking uses a frontmost projected triangle hit and maps the logical face to boundary edge IDs. The mouse gesture layer distinguishes a click from a drag and handles modifier-driven camera movement. Camera orbit changes the view. Move Model changes coordinates.

### Piecewise interpolation worked example

An `Edge` stores ordered points. With `[[0,0,0], [3,0,0], [3,4,0]]`, the length is 7 mm. A 2 mm sampling interval yields five rows:

| Distance in mm | XYZ in mm | Tangent |
| ---: | --- | --- |
| 0 | `(0,0,0)` | `(1,0,0)` |
| 2 | `(2,0,0)` | `(1,0,0)` |
| 4 | `(3,1,0)` | `(0,1,0)` |
| 6 | `(3,3,0)` | `(0,1,0)` |
| 7 | `(3,4,0)` | `(0,1,0)` |

`Edge.sample` calculates cumulative lengths, walks them monotonically, and interpolates within the current segment. The endpoint is always appended for nonzero-length valid geometry. At a target exactly on an interior vertex, the incoming segment supplies the tangent within tolerance. A nonpositive interval raises `ValueError`. An input with less than two points or zero total length returns an empty sample. A zero-length constituent segment can yield a zero tangent. Consumers that rely on valid directions should check the export.

`Seam(start=edge.start, end=edge.end)` collapses these three points to the endpoint chord. Here the seam is 5 mm with direction `(0.6,0.8,0)`. A closed curve can have a valid export polyline and a zero-length endpoint-based seam. That explains why the desktop planner can reject geometry the exporter can sample.

## 9. Run a reproducible code trace

From the repository root, paste this into PowerShell. It uses the existing Python environment and writes the CSV to a temporary directory that is removed automatically.

```powershell
@'
from pathlib import Path
from tempfile import TemporaryDirectory

from cad.edges import edge_from_points
from core.exporter import export_ros_csv
from core.job import JobRunner, WeldJob
from core.models import Seam
from robot.driver import SimulatedRobotDriver
from robot.trajectory import generate_job_moves, job_totals
from weld.parameters import WeldParameters
from weld.torch import TorchController

edge = edge_from_points("Edge-01", [0, 0, 0], [200, 0, 0])
seam = Seam("W-01", edge.start, edge.end)
params = WeldParameters(travel_speed_mm_s=6.0)
moves = generate_job_moves([seam], travel_speed_mm_s=params.travel_speed_mm_s,
                           home=[0, 0, 200])
for move in moves:
    print(move["kind"], move["from"], move["to"], move["duration_s"])
print(job_totals(moves))

driver, torch = SimulatedRobotDriver(), TorchController()
result = JobRunner(driver, torch).run(WeldJob("Demo", seam, params), dry_run=True)
assert result.success and not torch.is_arc_on
print(driver.status())

with TemporaryDirectory() as directory:
    path = Path(directory) / "seam.csv"
    stats = export_ros_csv([edge], path, step_mm=2)
    rows = path.read_text().splitlines()
    print(stats["points"], stats["edge_map"])
    print(rows[0], rows[1], rows[-1], sep="\n")
'@ | .\.venv\Scripts\python.exe -
```

| Move | Destination in mm | Duration in s | Entries in `points` |
| --- | --- | ---: | ---: |
| Travel | `[-5, 0, 55]` | 12.091 | 2 |
| Approach | `[-5, 0, 0]` | 4.583 | 2 |
| Weld | `[205, 0, 0]` | 35.000 | 22 |
| Retract | `[205, 0, 55]` | 4.583 | 2 |

The preview counts the 210 mm extended seam, computes transit at twice the weld speed, and reports 465.1 mm total, 56.3 s, 28 waypoint entries and 62.2% arc-on. The dry run makes 23 simulated point calls and ends at `[200, 0, 20]`. The ROS export writes 101 points on the original, unextended line and maps group `0` to `Edge-01`. These counts differ because each path has its own representation and purpose.

### How time becomes a TCP position

The first two moves occupy `12.091 + 4.583 = 16.674` seconds. At `34.174` seconds, the active weld has elapsed for 17.5 seconds, half of its 35-second duration. `_tcp_at_time` converts 0.5 to an index `0.5 × (22 − 1) = 10.5` and interpolates between weld points 10 and 11. The answer is `[100, 0, 0]`. The 50 ms timer advances the preview clock by `0.05 × _play_speed` each tick. Looping changes whether the clock wraps. The renderer does not query controller feedback.

## 10. Read the checks and failure paths as separate contracts

### Reach versus actual geometry

`_point_reachable` computes distance after subtracting the base translation. It does not solve joint angles. With a 1,300 mm radius and a 50 mm margin, the scalar threshold is 1,250 mm. Checking start/end can flag obvious distance failures. It provides no orientation, singularity, or path continuity result. The timeline marker labelled Collision check uses that endpoint result, while the separate banner uses VTK surface intersection. Add assertions for each representation independently when changing them.

`_refresh_collision_notice` builds `vtkStaticCellLocator` from the display triangles, skips weld and zero-length moves, and slightly shortens each tested segment at both ends. It reports the first intersecting non-weld move. The tested object is a point moving along the recorded segment. The locator has no robot link, tool body, fixture, or cable model. It is also not an inside/outside check. A segment entirely inside a mesh can have no detected surface crossing.

### Dry run and real command completion

The runner collects approach, weld, and retract points by kind. It commands approach first. For a normal simulated job it validates and sets parameters, enables the arc, iterates weld points, disables the arc, then retracts. Dry run skips setting the torch parameters and enabling the arc. If an exception escapes a step, it attempts `arc_off` followed by `stop`. Both cleanup failures are caught separately. The failure message describes the requested cleanup. It cannot attest to physical shutdown.

When designing a real adapter, define what `move_to` returning means. It needs to be clear whether the command was accepted, queued or completed, because the runner’s next action could be arc-on. Unit-test the order of calls with fakes, including a failure inside `arc_off`, and keep acknowledgement, timeout, cancellation, transport loss, and stop confirmation distinct. The controller’s hardware safety and interlocks remain independent of this Python coordination layer.

## 11. Go deeper on the ROS boundary

**The verified desktop contract** ends when `export_ros_csv` closes the file. The public source names the receiver as `move_csv_path` in `ur_motion_examples` and documents its `csv_file_path` parameter. The bridge test mirrors field names, finite float parsing and the `int(float(...))` group parser. It does not start the node. The exact companion ROS implementation and its running configuration were outside the reviewed source.

1. **Parse and group.** Preserve group order and sample order. Interpret empty exports and invalid tangents explicitly. Use a synthetic seam with known coordinates as the first integration fixture.
2. **Register frames.** Define the file’s source frame and units. Change millimetres to metres where the receiving stack expects metres. Apply a calibrated rigid transform `p_base = R p_part + t`. For a tangent, apply `d_base = R d_part`, with no translation. For example, +90° around Z and translation `(0.4, 0.1, 0.2)` m maps local `(0.2, 0, 0)` m to `(0.4, 0.3, 0.2)` m and +X tangent to +Y.
3. **Construct a pose and plan.** Position, tangent, selected tool orientation, and TCP definition are separate inputs. A tangent alone does not determine torch orientation. A frame registration and a robot-specific kinematic calibration solve different problems. Solve IK with continuity and joint limits, check the full planning scene, and assign timing. Plan approach and inter-edge travel explicitly because the CSV contains seam samples only.
4. **Execute and observe.** In the documented UR architecture, a planner such as MoveIt can provide timed joint trajectories to a ROS 2 trajectory controller via `FollowJointTrajectory`. A `ros2_control` hardware interface communicates with the robot controller and receives state. Acceptance, interpolation, progress and the final result are separate observations. Confirm the actual node, action, controller and launch configuration in the deployment.
5. **Coordinate process feedback.** CSV has no arc, gas, power, coordinate transform or job timing fields. Process commands need an independent welder interface and acknowledged state. Connect that logic to the approved safety design and prove it in simulation before commissioning.

For debugging, capture the export group count, per-group XYZ bounds, source/target frames, applied calibration, planned joint trajectory length, and action outcome. A 1,000× scale discrepancy is a likely unit problem. A consistent rotation or offset suggests frame registration or TCP. A pose that is in the reach radius can still fail IK, joint continuity, or collision checks.

## 12. Make and verify a code change

| If you change… | Start here | Check these downstream effects |
| --- | --- | --- |
| CAD support | `load_cad`, `cad/view.py`, `cad/edges.py` | Shape conversion, identifier stability, face grouping, source geometry and display triangles |
| Selection or transform | `cad/picking.py`, `cad/geometry.py`, `_refresh_edge_views` | Hover vs. selection, browser and panels, cached move invalidation, export coordinates |
| Path planning | `robot/trajectory.py`, `MainWindow.generate_path` | Times, playback interpolation, collision notice, URScript, and single-seam planner differences |
| ROS CSV | `core/exporter.py`, `tests/test_ros_export.py` | Exact header, accepted values, grouping and downstream parser compatibility |
| Driver adapters | `robot/driver.py`, `weld/power_source.py`, `core/job.py` | Completion semantics, cancellation, failure order, and simulated tests for each adapter |

Use pure tests for geometry and timing first, then offscreen Qt tests for wiring. A change to visualization can pass math tests while breaking UI state. A change to the planner can pass Qt tests while altering timings or exports. Review both the source structures and the observable result.

### Source references

- [WeldOS source snapshot](https://github.com/ANIRUDH09012006/WeldOS/tree/3478964e884666b621a7283ff6abc3736f5f9e74)
- [Universal Robots ROS 2 hardware interface](https://docs.universal-robots.com/Universal_Robots_ROS_Documentation/rolling/doc/ur_robot_driver/ur_robot_driver/doc/hardware_interface.html)
- [Universal Robots trajectory controllers](https://docs.universal-robots.com/Universal_Robots_ROS_Documentation/rolling/doc/ur_robot_driver/ur_robot_driver/doc/usage/position_velocity_control.html)
