"""Robot driver — robot/ ONLY. No weld code here.

The driver is the hardware side of motion. In Part 1 there is
no robot, so we use SimulatedRobotDriver. In Part 2 a real
driver (ROS 2 / ur_robot_driver) will implement the same
RobotDriver interface, and the coordinator in core/ will not
need to change.
"""
from abc import ABC, abstractmethod


class RobotDriver(ABC):
    """Interface every robot driver must implement."""

    @abstractmethod
    def move_to(self, point) -> None:
        raise NotImplementedError

    @abstractmethod
    def follow_trajectory(self, points) -> None:
        raise NotImplementedError

    @abstractmethod
    def stop(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def status(self) -> dict:
        raise NotImplementedError


class SimulatedRobotDriver(RobotDriver):
    """Fake UR12e for Part 1: records where it was told to go.

    Lets you test motion logic (and the coordinator in core/)
    with no robot and no danger. A dry run in the UI uses this.
    """

    def __init__(self, robot_name: str = "UR12e (simulated)"):
        self.robot_name = robot_name
        self.current_position: list | None = None
        self.executed: list[dict] = []  # every point actually "moved" to
        self.stopped = False
        self.log: list[str] = []

    def move_to(self, point) -> None:
        self._check_not_stopped()
        self.current_position = [float(v) for v in point.position]
        self.executed.append({"kind": point.kind, "position": self.current_position})
        self.log.append(f"move_to {point.kind} {self.current_position}")

    def follow_trajectory(self, points) -> None:
        for point in points:
            self.move_to(point)

    def stop(self) -> None:
        self.stopped = True
        self.log.append("STOP")

    def _check_not_stopped(self) -> None:
        if self.stopped:
            raise RuntimeError("Robot is stopped — reset before moving")

    def status(self) -> dict:
        return {
            "robot": self.robot_name,
            "current_position": self.current_position,
            "points_executed": len(self.executed),
            "stopped": self.stopped,
            "simulated": True,
        }
