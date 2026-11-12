"""Export a WeldJob (or just seams) to JSON + CSV.

This is the Part 1 -> Part 2 handover file. Keep the format
stable: do not rename fields without updating Part 2.
"""
import csv
import json
from pathlib import Path


def export_job(job, out_dir: str | Path) -> dict:
    """Write <project>.json and <project>.csv for a WeldJob."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = job.to_dict()
    json_path = out_dir / f"{job.project}.json"
    json_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    csv_path = out_dir / f"{job.project}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "start_x", "start_y", "start_z",
                         "end_x", "end_y", "end_z", "length_mm"])
        s = job.seam
        writer.writerow([s.id, *s.start, *s.end, round(s.length_mm, 3)])
    return {"json": str(json_path), "csv": str(csv_path)}


def export_edge_points(edges, out_path: str | Path, step_mm: float = 2.0) -> dict:
    """Export sampled points for selected edges to one CSV.

    One row per sampled point, every step_mm along each edge:
      edge_id, point_index, distance_mm,
      x_mm, y_mm, z_mm,
      tangent_x, tangent_y, tangent_z   (normalised, length 1)

    Returns {"csv": path, "edges": n, "points": n}.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total_points = 0
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["edge_id", "point_index", "distance_mm",
                         "x_mm", "y_mm", "z_mm",
                         "tangent_x", "tangent_y", "tangent_z"])
        for edge in edges:
            for i, point in enumerate(edge.sample(step_mm=step_mm)):
                writer.writerow(point.to_row(edge.id, i))
                total_points += 1
    return {"csv": str(out_path), "edges": len(edges), "points": total_points}


def export_ros_csv(edges, out_path: str | Path, step_mm: float = 2.0) -> dict:
    """Export sampled points in the ROS `move_csv_path` CSV format.

    This is the Part 1 -> Part 2 CSV bridge (CSV only for now; a JSON
    handover comes later). It writes exactly the columns that
    `move_csv_path.py` in WeldOS-ROS2 requires — no more, no less::

        X_mm, Y_mm, Z_mm, Tx, Ty, Tz, Edge_ID

    Mapping from the WeldOS edge CSV (`export_edge_points`):
      * X/Y/Z_mm are the same sampled points, in mm, same rounding.
      * Tx/Ty/Tz are the same normalised tangents, copied verbatim.
      * Edge_ID is an integer: the edge's index in selection order
        (0, 1, 2, ...). WeldOS edge ids are strings like "Edge-01",
        which the ROS loader cannot parse (`int(float(Edge_ID))`),
        so the original id is NOT written to the file — it is returned
        in ``edge_map`` (``{Edge_ID: edge.id}``) for traceability.

    Known limitation, unchanged on purpose: `move_csv_path` reads
    Tx/Ty/Tz but currently drives every waypoint with a fixed
    tool-down orientation, so the tangents travel with the file but
    do not steer the torch yet. The WeldOS CSV from
    `export_edge_points` is untouched by this function.

    Returns {"csv": path, "edges": n, "points": n, "edge_map": {...}}.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    total_points = 0
    edge_map = {}
    with out_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["X_mm", "Y_mm", "Z_mm", "Tx", "Ty", "Tz", "Edge_ID"])
        for edge_id, edge in enumerate(edges):
            edge_map[edge_id] = edge.id
            for point in edge.sample(step_mm=step_mm):
                writer.writerow([round(point.x, 3), round(point.y, 3),
                                 round(point.z, 3),
                                 round(point.tangent_x, 6),
                                 round(point.tangent_y, 6),
                                 round(point.tangent_z, 6),
                                 edge_id])
                total_points += 1
    return {"csv": str(out_path), "edges": len(edges),
            "points": total_points, "edge_map": edge_map}


def export_urscript(moves, out_path: str | Path,
                    program_name: str = "WELDOS_WELD") -> dict:
    """Write a URScript preview of a job's moves.

    This is a PREVIEW for review only — it is not validated for
    execution. The tool orientation is fixed (torch pointing down),
    arc on/off is shown as comments (the welder IO mapping is a
    Part 2 decision), and the program must be checked against the
    real cell before any robot runs it. The file says so in its
    header. Positions are in metres, as URScript expects.

    Returns {"script": path, "moves": n, "waypoints": n}.
    """
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# WeldOS Part 1 preview — NOT validated for execution.",
        "# Do not run this on a real robot. Tool orientation is fixed",
        "# (torch down) and arc on/off is a comment, not welder IO.",
        "# Real FK/IK, safety checks and IO mapping come in Part 2.",
        f"def {program_name}():",
        "  # home: move to the first approach point",
    ]
    waypoints = 0
    for m in moves:
        kind = m["kind"]
        to = m["to"]
        x, y, z = (v / 1000.0 for v in to)
        if kind == "weld":
            lines.append(f"  # arc on  — weld {m['seam_id']}")
            for p in m["points"]:
                px, py, pz = (v / 1000.0 for v in p)
                lines.append(
                    f"  movel(p[{px:.4f}, {py:.4f}, {pz:.4f}, 3.14159, 0, 0], "
                    f"a=0.5, v=0.006)")
                waypoints += 1
            lines.append(f"  # arc off — weld {m['seam_id']} done")
        else:
            lines.append(
                f"  # {kind} {m['seam_id']}: "
                f"{m['from'][0]:.0f},{m['from'][1]:.0f},{m['from'][2]:.0f} -> "
                f"{to[0]:.0f},{to[1]:.0f},{to[2]:.0f} mm")
            lines.append(
                f"  movel(p[{x:.4f}, {y:.4f}, {z:.4f}, 3.14159, 0, 0], "
                f"a=1.0, v=0.25)")
            waypoints += 1
    lines.append(f"end  # {program_name}")
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return {"script": str(out_path), "moves": len(moves),
            "waypoints": waypoints}


def export_seams(project: str, seams, out_dir: str | Path) -> dict:
    """Write <project>.json and <project>.csv for seams only (legacy)."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    data = {"project": project, "units": "mm", "seams": [s.to_dict() for s in seams]}
    json_path = out_dir / f"{project}.json"
    json_path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    csv_path = out_dir / f"{project}.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["id", "start_x", "start_y", "start_z",
                         "end_x", "end_y", "end_z", "length_mm"])
        for s in seams:
            writer.writerow([s.id, *s.start, *s.end, round(s.length_mm, 3)])
    return {"json": str(json_path), "csv": str(csv_path)}
