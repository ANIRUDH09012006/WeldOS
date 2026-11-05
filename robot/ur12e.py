"""UR12e robot definition — robot/ ONLY. No weld code here.

Facts from Universal Robots for the UR12e (check the datasheet
for your exact unit before running a real job):
  reach 1300 mm, payload 12 kg, 6 joints.
This file holds robot facts, not motion logic.
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class UR12e:
    name: str = "UR12e"
    reach_mm: float = 1300.0
    payload_kg: float = 12.0
    joints: int = 6
    # Joint limits in degrees, from the UR datasheet (approx.).
    joint_limits_deg: list = field(default_factory=lambda: [
        (-360, 360), (-360, 360), (-360, 360),
        (-360, 360), (-360, 360), (-360, 360),
    ])

    def can_reach(self, point) -> bool:
        """Very rough check: is the point within reach of the base (0,0,0)?

        Real reachability needs inverse kinematics — that comes
        in Part 2 / simulation. This stops obviously impossible
        points (e.g. a seam 2 metres away) early.
        """
        import math
        dist = math.sqrt(sum(v * v for v in point))
        return dist <= self.reach_mm
