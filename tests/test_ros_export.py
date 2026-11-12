"""Tests for the Part 1 -> Part 2 CSV bridge (`export_ros_csv`).

The ROS side (`move_csv_path.py` in WeldOS-ROS2) cannot run here — no
ROS on this machine — so these tests check the contract it enforces
instead: the exact header, numeric parsing, integer Edge_IDs, and that
the values match the WeldOS CSV for the same edges. The validator below
mirrors `load_csv_edges()` in move_csv_path.py (required columns,
float parsing, `int(float(Edge_ID))`, NaN/inf rejection, Edge_ID >= 0)
without importing any ROS code.

Run:  python -m pytest tests/test_ros_export.py -v   (from WeldOS)
"""
import csv
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cad.edges import edge_from_points
from cad.loader import load_cad
from core.exporter import export_edge_points, export_ros_csv

ROS_COLUMNS = ("X_mm", "Y_mm", "Z_mm", "Tx", "Ty", "Tz", "Edge_ID")


def ros_loader_accepts(csv_path):
    """Mirror of move_csv_path.load_csv_edges() validation (no ROS)."""
    with open(csv_path, newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames is not None, "empty CSV (no header)"
        normalized = {name.strip(): name for name in reader.fieldnames}
        missing = [c for c in ROS_COLUMNS if c not in normalized]
        assert not missing, f"missing required column(s): {missing}"
        rows = 0
        for row_index, raw in enumerate(reader):
            x = float(raw[normalized["X_mm"]])
            y = float(raw[normalized["Y_mm"]])
            z = float(raw[normalized["Z_mm"]])
            tx = float(raw[normalized["Tx"]])
            ty = float(raw[normalized["Ty"]])
            tz = float(raw[normalized["Tz"]])
            edge_id = int(float(raw[normalized["Edge_ID"]]))
            for value in (x, y, z, tx, ty, tz):
                assert not (math.isnan(value) or math.isinf(value)), \
                    f"row {row_index}: NaN/inf"
            assert edge_id >= 0, f"row {row_index}: Edge_ID {edge_id} < 0"
            rows += 1
    assert rows > 0, "header but no data rows"
    return rows


def test_ros_csv_header_and_ids(tmp_path):
    e1 = edge_from_points("Edge-01", [0.0, 0.0, 0.0], [10.0, 0.0, 0.0])
    e2 = edge_from_points("Edge-02", [0.0, 10.0, 0.0], [0.0, 10.0, 10.0])
    out = export_ros_csv([e1, e2], tmp_path / "ros.csv", step_mm=2.0)
    assert out["edges"] == 2 and out["points"] == 12  # 6 + 6
    assert out["edge_map"] == {0: "Edge-01", 1: "Edge-02"}
    lines = (tmp_path / "ros.csv").read_text().splitlines()
    assert lines[0] == "X_mm,Y_mm,Z_mm,Tx,Ty,Tz,Edge_ID"
    rows = list(csv.DictReader(Path(out["csv"]).open()))
    assert len(rows) == 12
    # Selection order -> Edge_ID 0, then 1 (string ids never leak in).
    assert [r["Edge_ID"] for r in rows[:6]] == ["0"] * 6
    assert [r["Edge_ID"] for r in rows[6:]] == ["1"] * 6
    assert rows[0]["X_mm"] == "0.0" and rows[0]["Tx"] == "1.0"
    assert rows[-1]["Z_mm"] == "10.0" and rows[-1]["Tz"] == "1.0"
    assert ros_loader_accepts(out["csv"]) == 12


def test_ros_csv_matches_weldos_csv_values(tmp_path):
    """Same edges, same points: ROS file must carry identical XYZ/tangent."""
    e1 = edge_from_points("Edge-01", [0.0, 0.0, 0.0], [3.0, 4.0, 0.0])
    weldos = export_edge_points([e1], tmp_path / "weldos.csv", step_mm=2.0)
    ros = export_ros_csv([e1], tmp_path / "ros.csv", step_mm=2.0)
    assert weldos["points"] == ros["points"] == 4
    w_rows = list(csv.DictReader(Path(weldos["csv"]).open()))
    r_rows = list(csv.DictReader(Path(ros["csv"]).open()))
    for w, r in zip(w_rows, r_rows):
        assert (r["X_mm"], r["Y_mm"], r["Z_mm"]) == \
            (w["x_mm"], w["y_mm"], w["z_mm"])
        assert (r["Tx"], r["Ty"], r["Tz"]) == \
            (w["tangent_x"], w["tangent_y"], w["tangent_z"])
        assert r["Edge_ID"] == "0"


def test_ros_csv_sample_model_two_plates(tmp_path):
    """All 16 edges of the sample model, exported and ROS-validated."""
    result = load_cad(Path(__file__).resolve().parents[1]
                      / "data" / "two_plates.stl")
    edges = result["edges"]
    assert len(edges) == 16
    out = export_ros_csv(edges, tmp_path / "ros.csv", step_mm=2.0)
    assert out["edges"] == 16 and out["points"] == 846
    assert sorted(out["edge_map"]) == list(range(16))
    assert ros_loader_accepts(out["csv"]) == 846
    # Tangents stay normalised in the ROS file too.
    for row in csv.DictReader(Path(out["csv"]).open()):
        length = math.sqrt(float(row["Tx"]) ** 2 + float(row["Ty"]) ** 2
                           + float(row["Tz"]) ** 2)
        assert math.isclose(length, 1.0, rel_tol=1e-5)
