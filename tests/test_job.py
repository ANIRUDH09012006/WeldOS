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


def test_job_runner_failure_arcs_off_before_stopping_robot():
    """A simulated motion failure shuts the arc down before stop is issued."""
    events = []

    class FailingRobot(SimulatedRobotDriver):
        def move_to(self, point):
            if point.kind == "weld":
                raise RuntimeError("injected simulated motion failure")
            super().move_to(point)

        def stop(self):
            events.append("robot_stop")
            super().stop()

    robot = FailingRobot()
    torch = TorchController()
    original_arc_off = torch.power_source.arc_off

    def record_arc_off():
        events.append("arc_off")
        original_arc_off()

    torch.power_source.arc_off = record_arc_off
    result = JobRunner(robot, torch).run(_job(), dry_run=False)

    assert not result.success
    assert not torch.is_arc_on
    assert robot.stopped
    assert events == ["arc_off", "robot_stop"]


def test_export_job(tmp_path):
    job = _job()
    out = export_job(job, tmp_path)
    text = Path(out["json"]).read_text()
    assert '"process": "MIG"' in text
    assert '"trajectory"' in text
    assert Path(out["csv"]).exists()


def test_heat_input_and_deposition():
    """Heat input / deposition are computed from the weld settings.

    Defaults: 180 A, 22 V, 6 mm/s, 0.8 arc efficiency ->
    22*180*0.8/6000 = 0.528 kJ/mm; at the design's 22.5 V it is
    0.54 kJ/mm (matches the design's figure).
    Deposition: 8 m/min of 1.0 mm wire, steel 7.85 g/cm3.
    """
    params = WeldParameters()
    assert params.heat_input_kj_mm() == pytest.approx(0.528, abs=0.005)
    assert WeldParameters(voltage_v=22.5).heat_input_kj_mm() == pytest.approx(0.54, abs=0.005)
    # 8 m/min * 0.785 mm2 * 7.85 g/cm3 -> ~2.96 kg/h
    assert params.deposition_kg_h() == pytest.approx(2.96, abs=0.05)
    # TIG deposits no wire.
    assert WeldParameters(process="TIG").deposition_kg_h() == 0.0


def test_job_moves_two_seams():
    """Whole-job move list: travel/approach/weld/retract per seam."""
    from robot.trajectory import generate_job_moves, job_totals

    seams = [
        Seam(id="S-1", start=[0.0, 0.0, 0.0], end=[200.0, 0.0, 0.0]),
        Seam(id="S-2", start=[0.0, 50.0, 0.0], end=[0.0, 50.0, 100.0]),
    ]
    moves = generate_job_moves(seams, travel_speed_mm_s=6.0,
                               approach_mm=55.0, retract_mm=55.0,
                               lead_in_mm=5.0, lead_out_mm=5.0, step_mm=10.0)
    # 4 moves per seam, in order, indexed from 1.
    assert [m["index"] for m in moves] == list(range(1, 9))
    assert [m["kind"] for m in moves] == (
        ["travel", "approach", "weld", "retract"] * 2)
    assert [m["seam_id"] for m in moves] == ["S-1"] * 4 + ["S-2"] * 4
    # The weld run starts 5 mm before the seam and ends 5 mm after.
    weld = moves[2]
    assert weld["from"] == [-5.0, 0.0, 0.0]
    assert weld["to"] == [205.0, 0.0, 0.0]
    # Weld time: 210 mm at 6 mm/s = 35 s.
    assert weld["duration_s"] == pytest.approx(35.0, abs=0.01)
    # Travel goes from home to above the first seam start.
    assert moves[0]["from"] == [0.0, 0.0, 200.0]
    assert moves[0]["to"] == [-5.0, 0.0, 55.0]
    # The second travel starts where the first retract ended.
    assert moves[4]["from"] == moves[3]["to"]
    totals = job_totals(moves)
    assert totals["waypoints"] > 0
    assert totals["cycle_time_s"] > 0
    assert 0 < totals["arc_on_pct"] < 100


def test_job_moves_empty_and_zero_length():
    from robot.trajectory import generate_job_moves

    assert generate_job_moves([]) == []
    with pytest.raises(ValueError):
        generate_job_moves([Seam(id="S-0", start=[1.0, 1.0, 1.0],
                                 end=[1.0, 1.0, 1.0])])


def test_urscript_preview_is_marked_not_for_execution(tmp_path):
    """The .script preview must say it is not validated to run."""
    from core.exporter import export_urscript
    from robot.trajectory import generate_job_moves

    seams = [Seam(id="S-1", start=[0.0, 0.0, 0.0], end=[200.0, 0.0, 0.0])]
    moves = generate_job_moves(seams)
    out = export_urscript(moves, tmp_path / "WELD.SCRIPT")
    text = Path(out["script"]).read_text()
    assert "NOT validated for execution" in text
    assert "Do not run this on a real robot" in text
    assert "def WELDOS_WELD():" in text
    assert text.count("movel(") >= len(moves)
    assert "# arc on" in text and "# arc off" in text
    # Positions are in metres for URScript.
    assert "p[0.2000" in text or "p[-0.0050" in text
