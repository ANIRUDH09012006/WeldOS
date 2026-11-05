"""Tests for the weld/ + robot/ split and the core/ coordinator.

Run:  python -m pytest tests/ -v   (from the WeldOS folder)
No GUI, no robot, no welder needed — everything here is simulated.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.exporter import export_job
from core.job import JobRunner, WeldJob
from core.models import Seam
from robot.driver import SimulatedRobotDriver
from robot.trajectory import generate_trajectory
from robot.ur12e import UR12e
from weld.parameters import WeldParameters
from weld.torch import TorchController


def _job():
    seam = Seam(id="Seam-01", start=[0.0, 0.0, 0.0], end=[200.0, 0.0, 0.0])
    return WeldJob(project="Plate-Joint-Test", seam=seam,
                   weld_params=WeldParameters())


def test_weld_and_robot_do_not_import_each_other():
    # The split is a rule, not just a folder name: check the source.
    weld_src = (Path(__file__).resolve().parents[1] / "weld").rglob("*.py")
    robot_src = (Path(__file__).resolve().parents[1] / "robot").rglob("*.py")
    for f in weld_src:
        assert "from robot" not in f.read_text() and "import robot" not in f.read_text(), f
    for f in robot_src:
        assert "from weld" not in f.read_text() and "import weld" not in f.read_text(), f


def test_trajectory_has_approach_weld_retract():
    seam = Seam(start=[0.0, 0.0, 0.0], end=[200.0, 0.0, 0.0])
    pts = generate_trajectory(seam, step_mm=10.0)
    assert pts[0].kind == "approach"
    assert pts[-1].kind == "retract"
    assert pts[1].kind == "weld" and pts[-2].kind == "weld"
    # 200 mm / 10 mm = 20 steps -> 21 weld points + approach + retract
    assert len(pts) == 23
    assert pts[0].position == [0.0, 0.0, 20.0]


def test_ur12e_reach():
    robot = UR12e()
    assert robot.can_reach([200.0, 0.0, 0.0])
    assert not robot.can_reach([2000.0, 0.0, 0.0])


def test_torch_needs_parameters():
    torch = TorchController()
    with pytest.raises(RuntimeError):
        torch.arc_on()
    torch.set_parameters(WeldParameters())
    torch.arc_on()
    assert torch.is_arc_on
    torch.arc_off()
    assert not torch.is_arc_on


def test_job_runner_dry_run_never_arcs():
    job = _job()
    robot = SimulatedRobotDriver()
    torch = TorchController()
    result = JobRunner(robot, torch).run(job, dry_run=True)
    assert result.success and result.dry_run
    assert not torch.is_arc_on
    assert len(robot.executed) == len(job.trajectory)


def test_job_runner_weld_sequence():
    job = _job()
    robot = SimulatedRobotDriver()
    torch = TorchController()
    result = JobRunner(robot, torch).run(job, dry_run=False)
    assert result.success
    assert not torch.is_arc_on  # arc off at the end
    assert "arc ON" in torch.power_source.log
    assert "arc OFF" in torch.power_source.log
    assert len(robot.executed) == len(job.trajectory)


def test_export_job(tmp_path):
    job = _job()
    out = export_job(job, tmp_path)
    text = Path(out["json"]).read_text()
    assert '"process": "MIG"' in text
    assert '"trajectory"' in text
    assert Path(out["csv"]).exists()
