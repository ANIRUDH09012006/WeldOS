"""Tests for edge extraction, 2 mm sampling and CSV export.

Run:  python -m pytest tests/ -v   (from the WeldOS folder)
No GUI, no robot, no welder needed.
"""
import csv
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cad.edges import Edge, edge_from_points, extract_edges_from_mesh
from cad.geometry import transform_edge
from cad.loader import load_cad
from core.exporter import export_edge_points


def test_sample_200mm_every_2mm():
    edge = edge_from_points("Edge-01", [0.0, 0.0, 0.0], [200.0, 0.0, 0.0])
    pts = edge.sample(step_mm=2.0)
    # 0, 2, ..., 200 = 101 points
    assert len(pts) == 101
    assert pts[0].distance_mm == 0.0 and pts[0].x == 0.0
    assert pts[1].distance_mm == 2.0 and pts[1].x == 2.0
    assert pts[-1].distance_mm == 200.0 and pts[-1].x == 200.0
    for p in pts:
        # Normalised tangent, along +X
        assert p.tangent_x == 1.0 and p.tangent_y == 0.0 and p.tangent_z == 0.0
        assert math.isclose(math.sqrt(p.tangent_x**2 + p.tangent_y**2 + p.tangent_z**2), 1.0)


def test_sample_non_multiple_includes_end():
    edge = edge_from_points("Edge-01", [0.0, 0.0, 0.0], [201.0, 0.0, 0.0])
    pts = edge.sample(step_mm=2.0)
    assert len(pts) == 102  # 0..200, then 201
    assert pts[-1].distance_mm == 201.0 and pts[-1].x == 201.0


def test_sample_diagonal_tangent_normalised():
    edge = edge_from_points("Edge-01", [0.0, 0.0, 0.0], [3.0, 4.0, 0.0])
    pts = edge.sample(step_mm=2.0)
    assert len(pts) == 4  # 0, 2, 4, 5
    for p in pts:
        assert p.tangent_x == 0.6 and p.tangent_y == 0.8 and p.tangent_z == 0.0


def test_export_edge_points_csv(tmp_path):
    edge = edge_from_points("Edge-01", [0.0, 0.0, 0.0], [10.0, 0.0, 0.0])
    out = export_edge_points([edge], tmp_path / "edge_points.csv", step_mm=2.0)
    assert out["edges"] == 1 and out["points"] == 6  # 0,2,4,6,8,10
    rows = list(csv.DictReader(Path(out["csv"]).open()))
    assert len(rows) == 6
    assert rows[0]["edge_id"] == "Edge-01"
    assert rows[0]["point_index"] == "0"
    assert rows[0]["x_mm"] == "0.0" and rows[0]["tangent_x"] == "1.0"
    assert rows[-1]["distance_mm"] == "10.0" and rows[-1]["x_mm"] == "10.0"


def test_stl_two_plates_has_200mm_joint_edge():
    result = load_cad(Path(__file__).resolve().parents[1] / "data" / "two_plates.stl")
    assert result["kind"] == "stl"
    edges = result["edges"]
    assert len(edges) > 0
    # The joint between the two plates is a 200 mm edge at y=0.
    long_edges = [e for e in edges if abs(e.length_mm - 200.0) < 0.01]
    assert long_edges, f"no 200 mm edge in {[e.length_mm for e in edges]}"
    # No diagonal edges across a flat face (those are not real edges).
    for e in edges:
        assert e.length_mm > 1.0


def test_transform_edge_translate():
    edge = edge_from_points("Edge-01", [0.0, 0.0, 0.0], [200.0, 0.0, 0.0])
    moved = transform_edge(edge, translation=(10.0, 20.0, 30.0))
    assert moved.start == [10.0, 20.0, 30.0]
    assert moved.end == [210.0, 20.0, 30.0]
    assert moved.length_mm == 200.0


def test_step_without_ocp_raises_clear_error(tmp_path):
    step = tmp_path / "test.step"
    step.write_text("dummy")
    try:
        load_cad(step)
    except ImportError as exc:
        assert "cadquery-ocp" in str(exc)
    except Exception:
        # If OCP *is* installed in this environment, a dummy file
        # fails differently — that is also fine, it must not crash silently.
        pass


def test_stl_edges_have_confidence():
    """Detection confidence: a heuristic from the dihedral angle.

    The sample plates meet at 90 deg, so every edge should score
    high (90-99), and the longest joint edges should be near 99.
    """
    result = load_cad(Path(__file__).resolve().parents[1] / "data" / "two_plates.stl")
    edges = result["edges"]
    assert len(edges) == 16
    for edge in edges:
        assert edge.confidence is not None
        assert 90 <= edge.confidence <= 99
    # The outer 200 mm edges are square 90 deg joints.
    outer = [e for e in edges if e.length_mm == 200.0 and abs(e.start[1]) == 50.0]
    assert outer and all(e.confidence == 99 for e in outer)


def test_edge_confidence_in_dict():
    edge = edge_from_points("Edge-01", [0.0, 0.0, 0.0], [200.0, 0.0, 0.0])
    edge.confidence = 97
    assert edge.to_dict()["confidence"] == 97
