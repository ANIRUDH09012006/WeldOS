"""Robot kinematics — decision on RoboToolKit / Robotics Toolbox.

DECISION (2026-11-05, made by Jarvis at Anirudh's request):
  Do NOT use RoboToolKit / Robotics Toolbox for WeldOS now.

Why not:
  * It is for robot kinematics/simulation, not CAD import or
    edge selection — it would not fix the CAD upload / edge
    selection bugs in the UI.
  * Its built-in UR models are UR3 / UR5 / UR10 only — there
    is no UR12e model in it.
  * Its UR models download URDF files from GitHub at runtime.
    We tried it: the download failed with a git TLS error,
    so it is fragile offline and on Windows.
  * It is a heavy dependency (numpy, scipy, spatialmath,
    robot-descriptions, git cloning) for a problem we can
    solve with a small, self-contained check now, and with
    the real UR ROS 2 driver in Part 2.

What we do instead:
  * robot/ur12e.py already holds the UR12e facts (reach 1300 mm).
  * can_reach() below is the reachability check used in Part 1:
    distance from the robot base + a safety margin.
  * In Part 2, real FK/IK comes from the UR ROS 2 driver /
    MoveIt, not from a third-party toolbox. If we ever need
    offline IK in Python, we will add a DH model taken from
    the official UR12e URDF and verified against the robot —
    not invented here, and not downloaded at runtime.

If roboticstoolbox is installed, try_robotics_toolbox() returns
its module for experiments; otherwise it returns None. Nothing
in WeldOS depends on it.
"""


def try_robotics_toolbox():
    """Return the roboticstoolbox module if installed, else None."""
    try:
        import roboticstoolbox as rtb  # type: ignore
        return rtb
    except ImportError:
        return None


def can_reach(point, reach_mm: float = 1300.0, margin_mm: float = 50.0) -> bool:
    """Rough reachability: is the point within reach of the base?

    This is a distance check only — real reachability needs
    inverse kinematics, which comes in Part 2 with the UR driver.
    Use it to reject obviously impossible points early.
    """
    import math
    dist = math.sqrt(sum(float(v) * float(v) for v in point))
    return dist <= (reach_mm - margin_mm)


def check_edge_reachable(edge, reach_mm: float = 1300.0) -> dict:
    """Check an edge's start/end against UR12e reach."""
    return {
        "edge_id": edge.id,
        "start_reachable": can_reach(edge.start, reach_mm),
        "end_reachable": can_reach(edge.end, reach_mm),
        "length_mm": round(edge.length_mm, 3),
    }
