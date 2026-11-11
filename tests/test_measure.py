"""Tests for cad/measure.py (round 2, item 2) and the measure marker
helpers in cad/view.py.

The logic tests are pure geometry — no Qt, no VTK — and run anywhere.
The marker tests use a real offscreen PyVista plotter (skipped if
pyvista is not installed).
"""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cad.edges import Edge, edge_from_points
from cad.measure import (
    MEASURE_HINT,
    VERTEX_TOLERANCE_PX,
    MeasureState,
    distance_between,
    edge_length,
    nearest_vertex_on_screen,
    pick_measure_target,
)


def _edge_200():
    # Edge-01 along y=50 on screen: (10, 50) -> (210, 50).
    return edge_from_points("Edge-01", [0.0, 0.0, 0.0], [200.0, 0.0, 0.0])


def _screens():
    e1 = _edge_200()
    e2 = edge_from_points("Edge-02", [0.0, 100.0, 0.0], [200.0, 100.0, 0.0])
    return [
        (e1, [(10.0, 50.0, 0.5), (210.0, 50.0, 0.5)]),
        (e2, [(10.0, 150.0, 0.5), (210.0, 150.0, 0.5)]),
    ]


# --- pure geometry ------------------------------------------------------
def test_distance_between_two_points():
    assert distance_between([0.0, 0.0, 0.0], [3.0, 4.0, 0.0]) == pytest.approx(5.0)
    assert distance_between([0.0, 0.0, 0.0], [200.0, 0.0, 0.0]) == pytest.approx(200.0)
    # 3D, not just planar: sqrt(3^2 + 4^2 + 12^2) = 13.
    assert distance_between([1.0, 2.0, 3.0], [4.0, 6.0, 15.0]) == pytest.approx(13.0)
    assert distance_between([5.0, 5.0, 5.0], [5.0, 5.0, 5.0]) == pytest.approx(0.0)


def test_edge_length_lookup():
    e = _edge_200()
    assert edge_length(e) == pytest.approx(200.0)
    assert e.length_mm == pytest.approx(200.0)
    # Curved / polyline edge: length is the sum of its segments.
    bent = Edge(id="Edge-bent", points=[[0.0, 0.0, 0.0], [100.0, 0.0, 0.0],
                                        [100.0, 100.0, 0.0]])
    assert edge_length(bent) == pytest.approx(200.0)
    # Duck-typed edge with points only (no length_mm).
    class _Bare:
        points = [[0.0, 0.0, 0.0], [30.0, 40.0, 0.0]]
    assert edge_length(_Bare()) == pytest.approx(50.0)


def test_nearest_vertex_near_start():
    edge, idx, point, dist = nearest_vertex_on_screen(_screens(), 12.0, 52.0)
    assert edge is not None and edge.id == "Edge-01"
    assert idx == 0
    assert point == pytest.approx([0.0, 0.0, 0.0])
    assert dist == pytest.approx(math.hypot(2.0, 2.0))


def test_nearest_vertex_near_end():
    edge, idx, point, dist = nearest_vertex_on_screen(_screens(), 208.0, 48.0)
    assert edge is not None and edge.id == "Edge-01"
    assert idx == 1
    assert point == pytest.approx([200.0, 0.0, 0.0])


def test_nearest_vertex_far_returns_none():
    # Mid-span of Edge-01 is 100 px from either end; far outside
    # the 12 px vertex tolerance, so no vertex is returned.
    edge, idx, point, dist = nearest_vertex_on_screen(_screens(), 110.0, 50.0)
    assert edge is None and idx is None and point is None
    assert dist == float("inf")


def test_nearest_vertex_prefers_front_vertex():
    # Two edges share the same screen corner; the back one is
    # exactly under the cursor, the front one 2 px away. The user
    # sees the front vertex, so it must win (same rule as edge
    # picking in cad/picking.py).
    back = edge_from_points("Edge-back", [0.0, 0.0, 0.0], [200.0, 0.0, 0.0])
    front = edge_from_points("Edge-front", [0.0, 0.0, 10.0], [200.0, 0.0, 10.0])
    screens = [
        (back, [(10.0, 50.0, 0.8), (210.0, 50.0, 0.8)]),
        (front, [(10.0, 52.0, 0.2), (210.0, 52.0, 0.2)]),
    ]
    edge, idx, point, _d = nearest_vertex_on_screen(screens, 10.0, 50.0)
    assert edge is not None and edge.id == "Edge-front"
    assert point == pytest.approx([0.0, 0.0, 10.0])


def test_nearest_vertex_at_tolerance_boundary():
    # Exactly at the tolerance: counts. One pixel beyond: does not.
    assert VERTEX_TOLERANCE_PX == pytest.approx(12.0)
    edge, _i, _p, _d = nearest_vertex_on_screen(
        _screens(), 10.0 + VERTEX_TOLERANCE_PX, 50.0)
    assert edge is not None
    edge, _i, _p, _d = nearest_vertex_on_screen(
        _screens(), 10.0 + VERTEX_TOLERANCE_PX + 1.0, 50.0)
    assert edge is None


def test_nearest_vertex_skips_mismatched_projection():
    # A projected list shorter than edge.points (a point behind the
    # camera was dropped by project_edges_to_screen) cannot be
    # mapped onto 3D points safely, so no vertex is offered — a
    # wrong 3D point would be worse than none.
    e = _edge_200()
    edge, _i, _p, _d = nearest_vertex_on_screen([(e, [(10.0, 50.0, 0.5)])],
                                                10.0, 50.0)
    assert edge is None


def test_nearest_vertex_empty_and_no_model():
    assert nearest_vertex_on_screen([], 100.0, 100.0)[0] is None
    assert nearest_vertex_on_screen(None, 100.0, 100.0)[0] is None


def test_pick_mid_span_returns_edge_not_vertex():
    # The brief's core case: clicking the middle of an edge (not
    # near a vertex) measures the edge, it does not invent a vertex.
    kind, edge, idx, point = pick_measure_target(_screens(), 110.0, 50.0)
    assert kind == "edge"
    assert edge is not None and edge.id == "Edge-01"
    assert idx is None and point is None


def test_pick_near_vertex_returns_vertex_not_edge():
    kind, edge, idx, point = pick_measure_target(_screens(), 12.0, 52.0)
    assert kind == "vertex"
    assert edge.id == "Edge-01" and idx == 0
    assert point == pytest.approx([0.0, 0.0, 0.0])


def test_pick_empty_space_returns_none():
    kind, edge, _i, _p = pick_measure_target(_screens(), 110.0, 100.0)
    assert kind == "none" and edge is None


# --- MeasureState: two-point flow ---------------------------------------
def test_two_point_measurement():
    state = MeasureState()
    assert not state.has_pending_point
    kind, result = state.click(12.0, 52.0, _screens())  # near Edge-01 start
    assert kind == "vertex1"
    assert result["kind"] == "vertex1"
    assert result["points_3d"] == [[0.0, 0.0, 0.0]]
    assert result["distance_mm"] is None
    assert state.has_pending_point
    assert state.point1 == [0.0, 0.0, 0.0]

    kind, result = state.click(208.0, 48.0, _screens())  # near Edge-01 end
    assert kind == "vertex2"
    assert result["kind"] == "vertex2"
    assert result["distance_mm"] == pytest.approx(200.0)
    assert result["points_3d"] == [[0.0, 0.0, 0.0], [200.0, 0.0, 0.0]]
    assert "200.0 mm" in result["display"]
    assert not state.has_pending_point
    assert state.is_complete


def test_two_point_measurement_across_edges():
    # Point 1 on Edge-01, point 2 on Edge-02: the distance is the
    # 3D distance between the two corners, 100 mm apart in Y.
    state = MeasureState()
    state.click(12.0, 52.0, _screens())
    kind, result = state.click(12.0, 152.0, _screens())
    assert kind == "vertex2"
    assert result["distance_mm"] == pytest.approx(100.0)
    assert result["points_3d"] == [[0.0, 0.0, 0.0], [0.0, 100.0, 0.0]]


def test_third_vertex_starts_new_measurement():
    state = MeasureState()
    state.click(12.0, 52.0, _screens())
    state.click(208.0, 48.0, _screens())
    assert state.is_complete
    # Third click: a new measurement, this vertex is point 1 again.
    kind, result = state.click(12.0, 152.0, _screens())
    assert kind == "vertex1"
    assert result["points_3d"] == [[0.0, 100.0, 0.0]]
    assert state.has_pending_point
    kind, result = state.click(208.0, 148.0, _screens())
    assert kind == "vertex2"
    assert result["distance_mm"] == pytest.approx(200.0)


def test_same_vertex_twice_is_not_a_measurement():
    state = MeasureState()
    state.click(12.0, 52.0, _screens())
    kind, result = state.click(11.0, 51.0, _screens())  # same corner
    assert kind == "vertex1"  # still waiting for a different point 2
    assert state.has_pending_point
    assert "Same vertex" in result["display"]


def test_missed_click_keeps_pending_point1():
    state = MeasureState()
    state.click(12.0, 52.0, _screens())
    kind, result = state.click(110.0, 100.0, _screens())  # empty space
    assert kind == "none"
    assert state.has_pending_point  # point 1 is not lost
    assert state.point1 == [0.0, 0.0, 0.0]
    kind, result = state.click(208.0, 48.0, _screens())
    assert kind == "vertex2"
    assert result["distance_mm"] == pytest.approx(200.0)


def test_click_edge_measures_length():
    state = MeasureState()
    kind, result = state.click(110.0, 50.0, _screens())  # mid-span
    assert kind == "edge"
    assert result["kind"] == "edge"
    assert result["edge_id"] == "Edge-01"
    assert result["length_mm"] == pytest.approx(200.0)
    assert result["points_3d"] == [[0.0, 0.0, 0.0], [200.0, 0.0, 0.0]]
    assert "Edge-01" in result["display"] and "200.0 mm" in result["display"]
    assert state.is_complete


def test_click_edge_clears_pending_point1():
    state = MeasureState()
    state.click(12.0, 52.0, _screens())  # point 1 placed
    assert state.has_pending_point
    kind, _result = state.click(110.0, 150.0, _screens())  # Edge-02 mid-span
    assert kind == "edge"
    assert not state.has_pending_point  # edge replaces the pending vertex


def test_click_with_no_model():
    state = MeasureState()
    kind, result = state.click(100.0, 100.0, [])
    assert kind == "none"
    assert "No model" in result["display"]
    kind, result = state.click(100.0, 100.0, None)
    assert kind == "none"


def test_esc_clears_state():
    state = MeasureState()
    state.click(12.0, 52.0, _screens())
    assert state.has_pending_point
    state.esc()
    assert state.point1 is None and state.point2 is None
    assert state.last_result is None
    assert not state.has_pending_point and not state.is_complete
    # After Esc the next click starts fresh.
    kind, result = state.click(208.0, 48.0, _screens())
    assert kind == "vertex1"
    assert result["points_3d"] == [[200.0, 0.0, 0.0]]


def test_esc_after_complete_measurement():
    state = MeasureState()
    state.click(12.0, 52.0, _screens())
    state.click(208.0, 48.0, _screens())
    assert state.is_complete
    state.esc()
    assert not state.is_complete


# --- already-selected edge (context menu) -------------------------------
def test_measure_edge_for_selected_edge():
    state = MeasureState()
    state.click(12.0, 52.0, _screens())  # pending point 1, to be cleared
    result = state.measure_edge(_edge_200())
    assert result["kind"] == "edge"
    assert result["edge_id"] == "Edge-01"
    assert result["length_mm"] == pytest.approx(200.0)
    assert "200.0 mm" in result["display"]
    assert not state.has_pending_point  # next click starts fresh
    assert state.measure_edge(None)["kind"] == "none"


def test_measure_selected_edges_total():
    state = MeasureState()
    e1, e2 = _screens()[0][0], _screens()[1][0]
    result = state.measure_selected_edges([e1, e2])
    assert result["kind"] == "edges"
    assert result["length_mm"] == pytest.approx(400.0)
    assert result["lengths"] == [
        {"edge_id": "Edge-01", "length_mm": pytest.approx(200.0)},
        {"edge_id": "Edge-02", "length_mm": pytest.approx(200.0)},
    ]
    assert "Total: 400.0 mm" in result["display"]
    assert state.measure_selected_edges([])["kind"] == "none"


def test_measure_hint_text():
    assert "two vertices" in MEASURE_HINT
    assert "Esc" in MEASURE_HINT


# --- view.py marker helpers (offscreen PyVista) -------------------------
def test_draw_measure_markers_offscreen():
    pv = pytest.importorskip("pyvista", reason="pyvista not installed")
    from cad.view import (
        MEASURE_LINE,
        MEASURE_MARKER_1,
        MEASURE_MARKER_2,
        clear_measure_markers,
        draw_measure_line,
        draw_measure_marker,
        draw_measure_result,
    )

    plotter = pv.Plotter(off_screen=True)
    try:
        # Marker 1, then marker 2 + line: all three named actors exist.
        draw_measure_marker(plotter, [0.0, 0.0, 0.0], name=MEASURE_MARKER_1)
        draw_measure_marker(plotter, [200.0, 0.0, 0.0], name=MEASURE_MARKER_2)
        draw_measure_line(plotter, [0.0, 0.0, 0.0], [200.0, 0.0, 0.0])
        assert MEASURE_MARKER_1 in plotter.actors
        assert MEASURE_MARKER_2 in plotter.actors
        assert MEASURE_LINE in plotter.actors
        # Re-drawing marker 1 moves it instead of stacking actors.
        draw_measure_marker(plotter, [50.0, 0.0, 0.0], name=MEASURE_MARKER_1)
        assert MEASURE_MARKER_1 in plotter.actors
        assert len([n for n in plotter.actors if n.startswith("measure-")]) == 3
        # Clearing removes all three, and clearing again is harmless.
        clear_measure_markers(plotter)
        assert MEASURE_MARKER_1 not in plotter.actors
        assert MEASURE_MARKER_2 not in plotter.actors
        assert MEASURE_LINE not in plotter.actors
        clear_measure_markers(plotter)
        # A degenerate line (same point twice) draws nothing.
        draw_measure_line(plotter, [1.0, 1.0, 1.0], [1.0, 1.0, 1.0])
        assert MEASURE_LINE not in plotter.actors
    finally:
        plotter.close()


def test_draw_measure_result_offscreen():
    pv = pytest.importorskip("pyvista", reason="pyvista not installed")
    from cad.view import (
        MEASURE_LINE,
        MEASURE_MARKER_1,
        MEASURE_MARKER_2,
        draw_measure_result,
    )

    plotter = pv.Plotter(off_screen=True)
    try:
        state = MeasureState()
        _kind, result = state.click(110.0, 50.0, _screens())  # edge
        draw_measure_result(plotter, result)
        assert MEASURE_LINE in plotter.actors
        assert MEASURE_MARKER_1 not in plotter.actors  # edge: line only

        state.esc()
        _kind, result = state.click(12.0, 52.0, _screens())  # vertex 1
        draw_measure_result(plotter, result)
        assert MEASURE_MARKER_1 in plotter.actors
        assert MEASURE_MARKER_2 not in plotter.actors
        assert MEASURE_LINE not in plotter.actors

        _kind, result = state.click(208.0, 48.0, _screens())  # vertex 2
        draw_measure_result(plotter, result)
        assert MEASURE_MARKER_1 in plotter.actors
        assert MEASURE_MARKER_2 in plotter.actors
        assert MEASURE_LINE in plotter.actors

        # A "none" result clears everything.
        draw_measure_result(plotter, {"kind": "none", "points_3d": []})
        assert MEASURE_MARKER_1 not in plotter.actors
        assert MEASURE_LINE not in plotter.actors
    finally:
        plotter.close()
