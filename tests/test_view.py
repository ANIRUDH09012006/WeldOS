"""Tests for the CAD-upload / edge-selection fixes (2026-11-05).

Run:  python -m pytest tests/ -v
Requires pyvista for the PolyData tests — those are skipped if
pyvista is not installed, so `pytest` still works on a plain venv.
"""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cad.edges import edge_from_points
from cad.loader import load_cad
from cad.view import edge_to_lines_array
from robot.kinematics import can_reach, check_edge_reachable, try_robotics_toolbox

pv = pytest.importorskip("pyvista", reason="pyvista not installed")


def test_edge_to_lines_array_is_numpy_even():
    edge = edge_from_points("Edge-01", [0.0, 0.0, 0.0], [200.0, 0.0, 0.0])
    arr = edge_to_lines_array(edge)
    assert arr.shape == (2, 3)
    # This is the exact call that used to crash with a Python list:
    #   plotter.add_lines(edge.points)  -> TypeError
    #   plotter.add_lines(edge_to_lines_array(edge))  -> works
    import pyvista as pv2
    plotter = pv2.Plotter(off_screen=True)
    try:
        plotter.add_lines(arr, color="red", width=5)
    finally:
        plotter.close()


def test_trimesh_to_pyvista_and_add_mesh():
    from cad.view import trimesh_to_pyvista
    import trimesh

    mesh = trimesh.load(
        str(Path(__file__).resolve().parents[1] / "data" / "two_plates.stl"),
        force="mesh")
    poly = trimesh_to_pyvista(mesh)
    assert poly.n_points == 12 and poly.n_cells == 24
    import pyvista as pv2
    plotter = pv2.Plotter(off_screen=True)
    try:
        plotter.add_mesh(poly, show_edges=True)
    finally:
        plotter.close()


def test_loader_returns_display_mesh():
    result = load_cad(Path(__file__).resolve().parents[1] / "data" / "two_plates.stl")
    assert result["display_vertices"] and result["display_faces"]
    assert len(result["display_vertices"]) == 12
    assert len(result["display_faces"]) == 24
    assert len(result["edges"]) == 16


def test_step_box_loads_edges_and_display_mesh(tmp_path):
    """A real STEP file: 12 unique edges, 8 vertices, 12 triangles."""
    pytest.importorskip("OCP", reason="OCP / cadquery-ocp not installed")
    from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox
    from OCP.STEPControl import STEPControl_AsIs, STEPControl_Writer

    box = BRepPrimAPI_MakeBox(200.0, 50.0, 10.0).Shape()
    writer = STEPControl_Writer()
    writer.Transfer(box, STEPControl_AsIs)
    step_path = tmp_path / "box.step"
    writer.Write(str(step_path))
    result = load_cad(step_path)
    assert result["kind"] == "step"
    assert len(result["edges"]) == 12
    assert len(result["display_vertices"]) == 8
    assert len(result["display_faces"]) == 12
    assert max(e.length_mm for e in result["edges"]) == 200.0


def test_kinematics_reach():
    assert can_reach([200.0, 0.0, 0.0])
    assert not can_reach([2000.0, 0.0, 0.0])
    edge = edge_from_points("Edge-01", [0.0, 0.0, 0.0], [200.0, 0.0, 0.0])
    assert check_edge_reachable(edge)["start_reachable"] is True
    # try_robotics_toolbox must never raise — it returns None if absent.
    assert try_robotics_toolbox() is None or hasattr(try_robotics_toolbox(), "__name__")
