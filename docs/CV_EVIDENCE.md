# WeldOS CV evidence

WeldOS is a software prototype for turning CAD geometry into sampled weld paths and previewing a robot/torch sequence. This evidence covers offline software tests only. The robot driver and power source are simulated. No real robot, welder, or physical weld has been validated.

## Reproduce the fixture benchmark

From the repository root, install the normal project requirements and run:

```bash
python benchmarks/benchmark_fixture.py --runs 30
```

The script performs five warm-up runs, then times STL load plus edge extraction and ROS-format CSV export separately. It checks the CSV header, row count, and normalized tangent vectors on every run.

## Recorded fixture result

On the test environment, the bundled `data/two_plates.stl` produced:

| Measure | Result |
|---|---:|
| Extracted feature edges | 16 |
| ROS-format waypoint rows at 2 mm sampling | 846 |
| CSV size | 25,354 bytes |
| Median load and edge-extraction time | 1.055 ms |
| Median CSV export time | 3.586 ms |
| Median total time | 4.642 ms |

Timing environment was Python 3.12.16 on Linux x86-64 with an AMD EPYC 9V74 80-Core Processor. Treat those timings as environment-specific. Do not present them as a laptop benchmark. The geometry and waypoint counts are fixture-specific, not a general accuracy claim.

## Test evidence

- **47 focused tests passed** across edge extraction, sampling, CSV export, job sequencing, STEP geometry, viewport conversion utilities, and OCP cast compatibility.
- The focused run included the simulated failure-injection check, which verifies that the torch arc is turned off before the simulated robot stop is requested.
- The current suite collects **209 test cases**. A headless run excluding the 20 viewport-interaction tests passed **187 tests** and failed **2 VTK gesture tests** under the offscreen Qt platform. Running the viewport-interaction tests caused VTK to segfault in this environment. Run the complete UI suite on a desktop display before claiming a clean full-suite result.

The 47-test focused command is:

```bash
QT_QPA_PLATFORM=offscreen PYVISTA_OFF_SCREEN=true python -m pytest \
  tests/test_edges.py tests/test_export.py tests/test_job.py \
  tests/test_ros_export.py tests/test_faces.py tests/test_view.py \
  tests/test_ocp_compat.py -q
```

## CV bullets

- Built a CAD-to-ROS welding-path pipeline, exporting **846 waypoints from 16 feature edges** on a bundled two-plate STL at 2 mm sampling, with automated CSV-schema and normalized-tangent checks.
- Implemented simulated robot/torch job sequencing and failure handling, verifying **arc-off-before-stop ordering** with an injected motion fault and passing 47 focused geometry, export, and job tests.
- Restored STEP edge/face processing with OCP 7.8.1.1, validating box and cylinder geometry fixtures through a binding-compatible TopoDS casting layer.

Use the first bullet for a portfolio/CV only after personally rerunning the benchmark from this repository. Keep the simulation and hardware distinction in the project description.
