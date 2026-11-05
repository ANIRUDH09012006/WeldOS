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
