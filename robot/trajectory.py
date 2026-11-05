"""Robot trajectory generation — robot/ ONLY. No weld code here.

Turns a Seam (geometry from core/) into a list of robot TCP
points: approach -> weld points along the seam -> retract.
It does NOT turn the arc on, set current, or know anything
about welding. It only knows where the torch tip should go.

Assumption for Part 1: Z is up, torch comes down from above.
Approach / retract are straight up from start / end by that
many mm. Torch orientation is handled in Part 2 (IK / UR driver).
"""
from dataclasses import dataclass, field


@dataclass
class TrajectoryPoint:
    position: list  # [x, y, z] in mm
    kind: str       # "approach" | "weld" | "retract"
    speed_mm_s: float = 6.0

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "position": [float(v) for v in self.position],
            "speed_mm_s": self.speed_mm_s,
        }


def generate_trajectory(seam, travel_speed_mm_s: float = 6.0,
                        approach_mm: float = 20.0, retract_mm: float = 20.0,
                        step_mm: float = 10.0) -> list[TrajectoryPoint]:
    """Build approach + weld + retract points for one seam."""
    if seam.length_mm == 0:
        raise ValueError("Cannot generate a trajectory for a zero-length seam")
    if step_mm <= 0:
        raise ValueError("step_mm must be > 0")

    start, end = seam.start, seam.end
    direction = seam.direction

    points: list[TrajectoryPoint] = []
    # 1. Approach: above the seam start.
    approach = [start[0], start[1], start[2] + approach_mm]
    points.append(TrajectoryPoint(approach, "approach", travel_speed_mm_s * 2))
    # 2. Weld: interpolate along the seam, every step_mm.
    n_steps = max(1, int(round(seam.length_mm / step_mm)))
    for i in range(n_steps + 1):
        t = i / n_steps
        pos = [start[j] + (end[j] - start[j]) * t for j in range(3)]
        points.append(TrajectoryPoint(pos, "weld", travel_speed_mm_s))
    # 3. Retract: up from the seam end.
    retract = [end[0], end[1], end[2] + retract_mm]
    points.append(TrajectoryPoint(retract, "retract", travel_speed_mm_s * 2))
    return points
