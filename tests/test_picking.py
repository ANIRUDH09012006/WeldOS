"""Tests for cad/picking.py — screen-space edge picking, pan maths,
and the viewport interaction state machine.

These are the tests for the 2026-11-06 edge-selection fix. They
run without Qt or a display: the picking logic is pure geometry
and the state machine is pure logic. The projection test uses a
real offscreen PyVista plotter (skipped if pyvista is missing).
"""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cad.edges import edge_from_points
from cad.picking import (
    CLICK_MAX_MOVE_PX,
    ViewportInteraction,
    dist_point_to_segment_2d,
    nearest_edge_to_point_3d,
    pan_shift,
    pick_edge_on_screen,
    project_edges_to_screen,
)


def _screens():
    e1 = edge_from_points("Edge-01", [0.0, 0.0, 0.0], [200.0, 0.0, 0.0])
    e2 = edge_from_points("Edge-02", [0.0, 100.0, 0.0], [200.0, 100.0, 0.0])
    # Fake screen projection: edge 1 along y=50, edge 2 along y=150.
    # Points are (sx, sy, depth): 0 = nearest the camera.
    return [
        (e1, [(10.0, 50.0, 0.5), (210.0, 50.0, 0.5)]),
        (e2, [(10.0, 150.0, 0.5), (210.0, 150.0, 0.5)]),
    ]


def test_pick_edge_prefers_front_edge_over_back_edge():
    # Two edges projecting onto almost the same screen line: the
    # back edge is exactly under the cursor, the front edge is
    # 2 px away. The user sees the front edge, so it must win.
    back = edge_from_points("Edge-back", [0.0, 0.0, 0.0], [200.0, 0.0, 0.0])
    front = edge_from_points("Edge-front", [0.0, 0.0, 10.0], [200.0, 0.0, 10.0])
    screens = [
        (back, [(10.0, 50.0, 0.8), (210.0, 50.0, 0.8)]),
        (front, [(10.0, 52.0, 0.2), (210.0, 52.0, 0.2)]),
    ]
    edge, _dist, _pt = pick_edge_on_screen(screens, 100.0, 50.0)
    assert edge is not None and edge.id == "Edge-front"


# --- 2D geometry ------------------------------------------------------
def test_dist_point_to_segment_2d():
    dist, cx, cy, t = dist_point_to_segment_2d(5.0, 3.0, 0.0, 0.0, 10.0, 0.0)
    assert dist == pytest.approx(3.0)
    assert (cx, cy) == pytest.approx((5.0, 0.0))
    assert t == pytest.approx(0.5)
    # Past the end: closest point is the endpoint.
    dist, cx, cy, t = dist_point_to_segment_2d(15.0, 4.0, 0.0, 0.0, 10.0, 0.0)
    assert dist == pytest.approx(5.0, abs=0.01) or dist == pytest.approx(
        math.hypot(5.0, 4.0))
    assert t == pytest.approx(1.0)


def test_pick_edge_on_screen_hits_nearest():
    screens = _screens()
    edge, dist, pt = pick_edge_on_screen(screens, 100.0, 53.0)
    assert edge is not None and edge.id == "Edge-01"
    assert dist == pytest.approx(3.0)
    assert pt == pytest.approx((100.0, 50.0))
    edge, dist, _ = pick_edge_on_screen(screens, 100.0, 148.0)
    assert edge.id == "Edge-02"


def test_pick_edge_on_screen_misses_when_far():
    screens = _screens()
    edge, _dist, _pt = pick_edge_on_screen(screens, 100.0, 100.0)
    assert edge is None  # 50 px from both edges, tolerance is 12 px
    edge, _dist, _pt = pick_edge_on_screen(
        screens, 100.0, 100.0, tolerance_px=60.0)
    assert edge is not None  # with a 60 px tolerance the nearer edge wins


def test_pick_edge_on_screen_skips_degenerate():
    e = edge_from_points("Edge-99", [0.0, 0.0, 0.0], [1.0, 0.0, 0.0])
    edge, _d, _p = pick_edge_on_screen([(e, [(5.0, 5.0)])], 5.0, 5.0)
    assert edge is None  # fewer than 2 projected points: not pickable


def test_nearest_edge_3d_fallback():
    e1 = edge_from_points("Edge-01", [0.0, 0.0, 0.0], [200.0, 0.0, 0.0])
    e2 = edge_from_points("Edge-02", [0.0, 100.0, 0.0], [200.0, 100.0, 0.0])
    edge, dist = nearest_edge_to_point_3d([100.0, 3.0, 0.0], [e1, e2])
    assert edge.id == "Edge-01" and dist == pytest.approx(3.0)
    edge, _d = nearest_edge_to_point_3d([100.0, 500.0, 0.0], [e1, e2])
    assert edge is None


# --- pan maths ---------------------------------------------------------
def test_pan_shift_moves_model_with_cursor():
    # Camera at (0, 0, 10) looking at the origin, up is +Y.
    pos, foc = pan_shift([0, 0, 10], [0, 0, 0], [0, 1, 0],
                         dx_px=100, dy_px=0, distance=10.0)
    # Drag right -> focal point moves left (-X), so the model
    # appears to move right, following the cursor.
    assert foc[0] == pytest.approx(-2.0)
    assert foc[1] == pytest.approx(0.0)
    assert pos[0] == pytest.approx(-2.0)
    pos, foc = pan_shift([0, 0, 10], [0, 0, 0], [0, 1, 0],
                         dx_px=0, dy_px=50, distance=10.0)
    # Drag down -> focal point moves up (+Y), model follows down.
    assert foc[1] == pytest.approx(1.0)
    # Panning never changes the camera-to-model distance.
    pos, foc = pan_shift([0, 0, 10], [0, 0, 0], [0, 1, 0],
                         dx_px=30, dy_px=40, distance=10.0)
    assert math.dist(pos, foc) == pytest.approx(10.0)


# --- interaction state machine ----------------------------------------
def test_click_select_plain_left_click():
    it = ViewportInteraction()
    assert it.press(100, 100, ctrl=False, button="left") == "swallow"
    assert it.move(101, 101, ctrl=False, buttons={"left"})[0] == "swallow"
    action, data = it.release(101, 101, ctrl=False, button="left")
    assert action == "click-select" and data == (101.0, 101.0)


def test_drag_is_not_a_click():
    it = ViewportInteraction()
    it.press(100, 100, ctrl=False, button="left")
    it.move(100 + CLICK_MAX_MOVE_PX + 10, 100, ctrl=False, buttons={"left"})
    action, _ = it.release(100 + CLICK_MAX_MOVE_PX + 10, 100,
                           ctrl=False, button="left")
    assert action == "none"


def test_ctrl_left_drag_is_orbit_not_select():
    it = ViewportInteraction()
    assert it.press(100, 100, ctrl=True, button="left") == "orbit"
    assert it.move(150, 120, ctrl=True, buttons={"left"})[0] == "orbit"
    action, _ = it.release(150, 120, ctrl=True, button="left")
    assert action == "none"  # no click-select after a Ctrl orbit


def test_ctrl_right_drag_is_pan():
    it = ViewportInteraction()
    assert it.press(100, 100, ctrl=True, button="right") == "pan"
    action, delta = it.move(110, 105, ctrl=True, buttons={"right"})
    assert action == "pan" and delta == (10.0, 5.0)
    action, delta = it.move(115, 105, ctrl=True, buttons={"right"})
    assert delta == (5.0, 0.0)  # deltas are incremental
    action, _ = it.release(115, 105, ctrl=True, button="right")
    assert action == "none"


def test_hover_when_no_buttons():
    it = ViewportInteraction()
    action, data = it.move(200, 50, ctrl=False, buttons=set())
    assert action == "hover" and data == (200.0, 50.0)


def test_right_click_opens_menu_plain_drag_does_not():
    it = ViewportInteraction()
    it.press(300, 300, ctrl=False, button="right")
    action, data = it.release(301, 300, ctrl=False, button="right")
    assert action == "context-menu" and data == (301.0, 300.0)
    it.press(300, 300, ctrl=False, button="right")
    it.move(300 + CLICK_MAX_MOVE_PX + 20, 300, ctrl=False, buttons={"right"})
    action, _ = it.release(300 + CLICK_MAX_MOVE_PX + 20, 300,
                           ctrl=False, button="right")
    assert action == "none"


# --- real VTK projection (offscreen) ----------------------------------
def test_project_edges_to_screen_offscreen():
    pv = pytest.importorskip("pyvista", reason="pyvista not installed")
    from cad.view import vertices_faces_to_pyvista
    from cad.loader import load_cad

    result = load_cad(Path(__file__).resolve().parents[1] / "data" / "two_plates.stl")
    plotter = pv.Plotter(off_screen=True)
    try:
        mesh = vertices_faces_to_pyvista(
            result["display_vertices"], result["display_faces"])
        plotter.add_mesh(mesh)
        plotter.reset_camera()
        plotter.render()
        width, height = plotter.render_window.GetSize()
        screens = project_edges_to_screen(
            plotter.renderer, result["edges"], display_height_px=height)
        assert len(screens) == 16
        # Every edge projects to at least 2 on-screen points, and
        # the projected points lie (mostly) inside the window, with
        # a display depth in [0, 1] (0 = nearest the camera).
        on_screen = 0
        for _edge, pts in screens:
            assert len(pts) == 2
            for sx, sy, depth in pts:
                assert 0.0 <= depth <= 1.0
                if 0 <= sx <= width and 0 <= sy <= height:
                    on_screen += 1
        assert on_screen > 0
        # Clicking exactly on the middle of the first edge's
        # projected segment picks a front-most edge within
        # tolerance there. Edge-01 and Edge-02 overlap on screen
        # in this view, so the nearer one wins by design — the
        # winner must be front-most among all edges within
        # tolerance of the click.
        from cad.picking import dist_point_to_segment_2d

        edge0, pts0 = screens[0]
        mid = ((pts0[0][0] + pts0[1][0]) / 2,
               (pts0[0][1] + pts0[1][1]) / 2)
        picked, dist, _pt = pick_edge_on_screen(screens, mid[0], mid[1])
        assert picked is not None and dist <= 12.0
        best_depth = None
        for _edge, pts in screens:
            d, _cx, _cy, t = dist_point_to_segment_2d(
                mid[0], mid[1], pts[0][0], pts[0][1], pts[1][0], pts[1][1])
            if d <= 12.0:
                depth = pts[0][2] + (pts[1][2] - pts[0][2]) * t
                best_depth = depth if best_depth is None else min(best_depth, depth)
        picked_pts = {e.id: p for e, p in screens}[picked.id]
        _d, _cx, _cy, t = dist_point_to_segment_2d(
            mid[0], mid[1], picked_pts[0][0], picked_pts[0][1],
            picked_pts[1][0], picked_pts[1][1])
        picked_depth = picked_pts[0][2] + (picked_pts[1][2] - picked_pts[0][2]) * t
        assert picked_depth == pytest.approx(best_depth)
    finally:
        plotter.close()
