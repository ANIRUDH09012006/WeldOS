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

Study order for contributors: reproduce one sample export → read the `Edge.sample` tests → step through `generate_path` → compare preview records with the dry-run job → inspect ROS CSV contract tests → review the official ROS 2 driver and planner docs for the execution side.

- [WeldOS source snapshot](https://github.com/ANIRUDH09012006/WeldOS/tree/3478964e884666b621a7283ff6abc3736f5f9e74)
- [Universal Robots ROS 2 hardware interface](https://docs.universal-robots.com/Universal_Robots_ROS_Documentation/rolling/doc/ur_robot_driver/ur_robot_driver/doc/hardware_interface.html)
- [Universal Robots trajectory controllers](https://docs.universal-robots.com/Universal_Robots_ROS_Documentation/rolling/doc/ur_robot_driver/ur_robot_driver/doc/usage/position_velocity_control.html)
