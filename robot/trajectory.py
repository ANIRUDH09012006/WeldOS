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


# ----------------------------------------------------------------------
# Whole-job moves — the table the Path Generation screen shows.
# ----------------------------------------------------------------------
def generate_job_moves(seams, travel_speed_mm_s: float = 6.0,
                       approach_mm: float = 55.0, retract_mm: float = 55.0,
                       lead_in_mm: float = 5.0, lead_out_mm: float = 5.0,
                       step_mm: float = 10.0,
                       home: list | None = None) -> list[dict]:
    """Build the full move list for a job: travel / approach / weld / retract.

    Seams are welded in the order given. The weld run starts
    lead_in_mm before the seam start and ends lead_out_mm after
    the seam end (along the seam direction), so the arc is stable
    by the time it reaches the joint. Travel / approach / retract
    move at twice the welding travel speed.

    Each move is a dict: index, kind, seam_id, from, to,
    duration_s, points (the TCP positions along the move).
    ``home`` is where the TCP starts (default [0, 0, 200] mm).
    """
    import math

    if not seams:
        return []
    if travel_speed_mm_s <= 0:
        raise ValueError("travel_speed_mm_s must be > 0")
    if step_mm <= 0:
        raise ValueError("step_mm must be > 0")
    home = [float(v) for v in (home if home is not None else [0.0, 0.0, 200.0])]

    def dist(a, b):
        return math.sqrt(sum((y - x) ** 2 for x, y in zip(a, b)))

    def move(kind, seam_id, frm, to, speed, points):
        d = dist(frm, to)
        return {"kind": kind, "seam_id": seam_id,
                "from": [float(v) for v in frm], "to": [float(v) for v in to],
                "duration_s": round(d / speed, 3) if speed else 0.0,
                "distance_mm": round(d, 3),
                "points": [[float(v) for v in p] for p in points]}

    moves: list[dict] = []
    current = home
    for seam in seams:
        if seam.length_mm == 0:
            raise ValueError(f"Cannot generate a move for zero-length seam {seam.id}")
        direction = seam.direction
        ext_start = [seam.start[j] - direction[j] * lead_in_mm for j in range(3)]
        ext_end = [seam.end[j] + direction[j] * lead_out_mm for j in range(3)]
        approach_pt = [ext_start[0], ext_start[1], ext_start[2] + approach_mm]
        retract_pt = [ext_end[0], ext_end[1], ext_end[2] + retract_mm]
        # Travel to above the seam start.
        moves.append(move("travel", seam.id, current, approach_pt,
                          travel_speed_mm_s * 2, [current, approach_pt]))
        # Approach: straight down to the weld start.
        moves.append(move("approach", seam.id, approach_pt, ext_start,
                          travel_speed_mm_s * 2, [approach_pt, ext_start]))
        # Weld: along the seam, every step_mm.
        weld_len = dist(ext_start, ext_end)
        n_steps = max(1, int(round(weld_len / step_mm)))
        weld_pts = [[ext_start[j] + (ext_end[j] - ext_start[j]) * i / n_steps
                     for j in range(3)] for i in range(n_steps + 1)]
        moves.append(move("weld", seam.id, ext_start, ext_end,
                          travel_speed_mm_s, weld_pts))
        # Retract: straight up from the weld end.
        moves.append(move("retract", seam.id, ext_end, retract_pt,
                          travel_speed_mm_s * 2, [ext_end, retract_pt]))
        current = retract_pt
    for i, m in enumerate(moves, start=1):
        m["index"] = i
    return moves


def job_totals(moves: list[dict]) -> dict:
    """Path length, cycle time, waypoint count, arc-on % for a move list."""
    path_length = sum(m["distance_mm"] for m in moves)
    cycle = sum(m["duration_s"] for m in moves)
    weld_time = sum(m["duration_s"] for m in moves if m["kind"] == "weld")
    waypoints = sum(len(m["points"]) for m in moves)
    return {"path_length_mm": round(path_length, 1),
            "cycle_time_s": round(cycle, 1),
            "waypoints": waypoints,
            "arc_on_pct": round(100.0 * weld_time / cycle, 1) if cycle else 0.0}
