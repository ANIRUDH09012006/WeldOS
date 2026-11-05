"""Weld job + coordinator — core/ ONLY.

This is the ONLY place that talks to both weld/ and robot/.
weld/ and robot/ never import each other, and neither knows
the other exists. The coordinator sequences them:

  1. robot moves to approach
  2. weld arc ON
  3. robot follows the weld points
  4. weld arc OFF
  5. robot moves to retract

If anything fails, the arc is turned OFF and the robot is
stopped, in that order. Safety sync lives here, nowhere else.
"""
from dataclasses import dataclass, field

from core.models import Seam
from robot.trajectory import TrajectoryPoint, generate_trajectory
from weld.parameters import WeldParameters


@dataclass
class WeldJob:
    """One seam + its weld settings + the robot path for it."""
    project: str
    seam: Seam
    weld_params: WeldParameters
    trajectory: list[TrajectoryPoint] = field(default_factory=list)

    def __post_init__(self):
        self.weld_params.validate()
        if not self.trajectory:
            self.trajectory = generate_trajectory(
                self.seam, travel_speed_mm_s=self.weld_params.travel_speed_mm_s)

    def to_dict(self) -> dict:
        return {
            "project": self.project,
            "seam": self.seam.to_dict(),
            "weld_parameters": self.weld_params.to_dict(),
            "trajectory": [p.to_dict() for p in self.trajectory],
        }


@dataclass
class JobResult:
    success: bool
    steps: list[str]
    dry_run: bool


class JobRunner:
    """Runs a WeldJob with a robot driver and a torch controller.

    In Part 1 both are simulated. In Part 2, pass the real
    ROS 2 driver and the real power-source torch — the sequence
    below does not change.
    """

    def __init__(self, robot_driver, torch_controller):
        self.robot = robot_driver
        self.torch = torch_controller

    def run(self, job: WeldJob, dry_run: bool = False) -> JobResult:
        steps: list[str] = []
        try:
            # Separate the trajectory into approach / weld / retract.
            approach = [p for p in job.trajectory if p.kind == "approach"]
            weld_pts = [p for p in job.trajectory if p.kind == "weld"]
            retract = [p for p in job.trajectory if p.kind == "retract"]

            for p in approach:
                self.robot.move_to(p)
            steps.append(f"robot: approach ({len(approach)} point)")

            if dry_run:
                # Robot only — arc NEVER turns on in a dry run.
                steps.append("dry run: torch stays OFF")
            else:
                self.torch.set_parameters(job.weld_params)
                self.torch.arc_on()
                steps.append(f"weld: arc ON ({job.weld_params.process} "
                             f"{job.weld_params.current_a}A)")

            for p in weld_pts:
                self.robot.move_to(p)
            steps.append(f"robot: weld path ({len(weld_pts)} points)")

            if not dry_run:
                self.torch.arc_off()
                steps.append("weld: arc OFF")

            for p in retract:
                self.robot.move_to(p)
            steps.append(f"robot: retract ({len(retract)} point)")
            return JobResult(success=True, steps=steps, dry_run=dry_run)

        except Exception as exc:
            # Fail safe: arc off first, then stop the robot.
            try:
                self.torch.arc_off()
            except Exception:
                pass
            try:
                self.robot.stop()
            except Exception:
                pass
            steps.append(f"FAILED: {exc} — arc off, robot stopped")
            return JobResult(success=False, steps=steps, dry_run=dry_run)
