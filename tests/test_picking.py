"""Tests for cad/picking.py — screen-space edge picking, pan maths,
and the viewport interaction state machine.

These are the tests for the 2026-11-06 edge-selection fix. They
run without Qt or a display: the picking logic is pure geometry
and the state machine is pure logic. The projection test uses a
real offscreen PyVista plotter (skipped if pyvista is missing).
"""
import math
import os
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
    action, delta = it.move(150, 120, ctrl=True, buttons={"left"})
    assert action == "orbit" and delta == (50.0, 20.0)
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


def test_middle_button_sequence_is_let_through():
    # Middle-button drag pans in VTK (the UI never swallows it), so
    # every step reports "none" — and the UI must let VTK have the
    # release too, or the trackball is stranded in PAN (see the GUI
    # wiring tests below).
    it = ViewportInteraction()
    assert it.press(100, 100, ctrl=False, button="middle") == "none"
    assert it.move(150, 120, ctrl=False, buttons={"middle"})[0] == "none"
    action, _ = it.release(150, 120, ctrl=False, button="middle")
    assert action == "none"


def test_drag_after_unrecorded_press_returns_none():
    # A drag whose press the state machine never saw — e.g. the press
    # arrived as a double-click, which the UI swallows without
    # recording it. The move is reported as "none" (let through);
    # that is harmless because VTK never saw the press either, so
    # its trackball is idle and a bare MouseMoveEvent cannot move
    # the model.
    it = ViewportInteraction()
    action, _ = it.move(150, 120, ctrl=False, buttons={"left"})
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


# --- viewport wiring through real Qt delivery (GUI) -------------------
# The 2026-11-06 smoke tests (tests/test_gui_smoke.py) only ever called
# window.eventFilter() DIRECTLY. A filter that works when called by hand
# proves nothing about real events: on Windows a plain left-drag was
# still orbiting the model, i.e. real mouse events were reaching VTK's
# trackball despite the filter. These tests drive the REAL MainWindow
# through QApplication.sendEvent() on the plotter — the path real mouse
# events take (event filter first, then the plotter widget's own mouse
# handlers) — and read VTK's own interactor-style state to prove whether
# VTK saw the gesture: 0 is VTKIS_NONE (idle), anything else means a
# rotate / pan / spin is in progress. Since the round-2 fix (2026-11-11)
# the UI orbits Ctrl-drags ITSELF with orbit_camera and never lets them
# reach VTK, so the camera position IS asserted here too: a Ctrl drag
# must move the camera while VTK stays idle, and a plain drag must leave
# the camera exactly where it was. (The render window is 0x0 offscreen
# without a GL context, but camera SetPosition still persists, so the
# position assertion works even though nothing is visibly rendered.)
# Skipped automatically when QtGui cannot be imported (for example a
# Linux box without libEGL) — the pure-logic tests above cover the same
# state machine without Qt. They run on Windows.
def _qt():
    """Qt names for the wiring tests, imported lazily so this file
    still collects where QtGui cannot be imported."""
    from PySide6.QtCore import QEvent, QPointF, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication
    return QEvent, QPointF, Qt, QMouseEvent, QApplication


@pytest.fixture(scope="module")
def wired_window():
    pytest.importorskip("PySide6.QtGui", reason="QtGui not importable (no libEGL?)")
    pytest.importorskip("pyvistaqt", reason="pyvistaqt not installed")
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _QEvent, _QPointF, _Qt, _QMouseEvent, QApplication = _qt()
    from ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.resize(1440, 900)
    win.show()
    win._show_workspace_tab("CAD")
    app.processEvents()
    assert win.load_sample_model() is True
    app.processEvents()
    # Same stubbed projection as the smoke tests: offscreen Qt has no
    # GL context, so real projection collapses.
    def _fake_screens():
        e1, e2 = win.all_edges[0], win.all_edges[1]
        screens = [
            (e1, [(10.0, 50.0, 0.5), (210.0, 50.0, 0.5)]),
            (e2, [(10.0, 150.0, 0.5), (210.0, 150.0, 0.5)]),
        ]
        screens += [(e, []) for e in win.all_edges[2:]]
        return screens
    win._project_edges = _fake_screens
    yield win
    win.close()


def _vtk_state(win):
    """VTK trackball state: 0 is idle, non-zero is an orbit/pan/spin."""
    return win.plotter._Iren.GetInteractorStyle().GetState()


def _camera_pos(win):
    """Active camera position as a tuple (persists offscreen even
    though the 0x0 render window draws nothing)."""
    return tuple(win.plotter.renderer.GetActiveCamera().GetPosition())


def _wired_click_point(win):
    """Qt logical coords of the middle of edge 1's stubbed line."""
    sx, sy, _rh = win._display_scale()
    h = max(win.plotter.height(), 1)
    return (110.0 / sx, h - 50.0 / sy)


def _send_mouse(win, etype, x, y, button, buttons, modifiers):
    _QEvent, QPointF, _Qt, QMouseEvent, QApplication = _qt()
    pos = QPointF(x, y)
    QApplication.instance().sendEvent(
        win.plotter, QMouseEvent(etype, pos, pos, button, buttons, modifiers))


def _drag(win, x, y, button, modifiers):
    """Press + move + release through real Qt delivery, plus a hover
    move afterwards. Returns (vtk_state_during_drag,
    vtk_state_after_release)."""
    QEvent, _QPointF, Qt, _QMouseEvent, QApplication = _qt()
    _send_mouse(win, QEvent.MouseButtonPress, x, y, button, button, modifiers)
    during = _vtk_state(win)
    _send_mouse(win, QEvent.MouseMove, x + 80, y + 60,
                Qt.NoButton, button, modifiers)
    _send_mouse(win, QEvent.MouseButtonRelease, x + 80, y + 60,
                button, Qt.NoButton, modifiers)
    QApplication.instance().processEvents()
    _send_mouse(win, QEvent.MouseMove, x + 10, y + 10,
                Qt.NoButton, Qt.NoButton, modifiers)
    QApplication.instance().processEvents()
    return during, _vtk_state(win)


def test_viewport_plotter_is_gated_subclass(wired_window):
    """The plotter must be the _ViewportInteractor subclass whose own
    mouse handlers gate VTK — not a bare QtInteractor, whose only
    defence was the event filter."""
    pytest.importorskip("pyvistaqt", reason="pyvistaqt not installed")
    from pyvistaqt import QtInteractor
    win = wired_window
    assert type(win.plotter).__name__ == "_ViewportInteractor"
    for name in ("mousePressEvent", "mouseMoveEvent", "mouseReleaseEvent"):
        assert getattr(type(win.plotter), name) is not getattr(QtInteractor, name)


def test_plain_drag_via_real_delivery_never_reaches_vtk(wired_window):
    """The reported bug, end to end: a plain left-drag delivered the
    way real mouse events are delivered must leave VTK idle AND the
    camera exactly where it was."""
    _QEvent, _QPointF, Qt, _QMouseEvent, _QApplication = _qt()
    win = wired_window
    win._clear_selection()
    x, y = _wired_click_point(win)
    before = _camera_pos(win)
    during, after = _drag(win, x, y, Qt.LeftButton, Qt.NoModifier)
    assert during == 0  # VTK never saw the press
    assert after == 0
    assert _camera_pos(win) == before  # camera did not move
    assert win.selected_edges == []


def test_plain_click_via_real_delivery_selects_once(wired_window):
    """A plain click through real delivery selects the edge — exactly
    once, even though the decision is consulted twice (filter, then
    the widget's own handler)."""
    QEvent, _QPointF, Qt, _QMouseEvent, QApplication = _qt()
    win = wired_window
    win._clear_selection()
    x, y = _wired_click_point(win)
    _send_mouse(win, QEvent.MouseButtonPress, x, y,
                Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    _send_mouse(win, QEvent.MouseButtonRelease, x, y,
                Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
    QApplication.instance().processEvents()
    assert [e.id for e in win.selected_edges] == ["Edge-01"]


def test_ctrl_drag_via_real_delivery_orbits_without_vtk(wired_window):
    """Round-2 contract (2026-11-11): a Ctrl+left-drag orbits the
    model — the camera MUST move — but VTK must never see it. The
    old wiring let it through to VTK, where the trackball put it
    in SPIN (roll in place): the camera position never moved, so
    holding Ctrl and dragging did not move the model. Now the UI
    applies orbit_camera itself and swallows the gesture, so VTK
    stays idle throughout and nothing is selected."""
    _QEvent, _QPointF, Qt, _QMouseEvent, _QApplication = _qt()
    win = wired_window
    win._clear_selection()
    x, y = _wired_click_point(win)
    before = _camera_pos(win)
    during, after = _drag(win, x, y, Qt.LeftButton, Qt.ControlModifier)
    assert during == 0  # VTK never saw the press: no SPIN
    assert after == 0  # ...and nothing is stranded afterwards
    assert _camera_pos(win) != before  # the camera DID orbit
    assert win.selected_edges == []


def test_ctrl_change_mid_drag_via_real_delivery(wired_window):
    """Dynamic Ctrl through real delivery: pressing Ctrl mid-drag
    starts the orbit, releasing it mid-drag stops it. The camera
    moves only on the moves whose modifiers include Ctrl."""
    QEvent, _QPointF, Qt, _QMouseEvent, QApplication = _qt()
    win = wired_window
    win._clear_selection()
    x, y = _wired_click_point(win)
    app = QApplication.instance()

    # Press plain, drag a little (camera still), then hold Ctrl
    # mid-drag: the camera must start moving.
    _send_mouse(win, QEvent.MouseButtonPress, x, y,
                Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    _send_mouse(win, QEvent.MouseMove, x + 20, y,
                Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
    mid_plain = _camera_pos(win)
    _send_mouse(win, QEvent.MouseMove, x + 40, y,
                Qt.NoButton, Qt.LeftButton, Qt.ControlModifier)
    _send_mouse(win, QEvent.MouseMove, x + 60, y,
                Qt.NoButton, Qt.LeftButton, Qt.ControlModifier)
    assert _camera_pos(win) != mid_plain  # orbit started mid-drag
    _send_mouse(win, QEvent.MouseButtonRelease, x + 60, y,
                Qt.LeftButton, Qt.NoButton, Qt.ControlModifier)
    app.processEvents()
    assert _vtk_state(win) == 0
    assert win.selected_edges == []

    # And the other way: Ctrl orbit, release Ctrl mid-drag, keep
    # dragging — the camera must stop moving.
    _send_mouse(win, QEvent.MouseButtonPress, x, y,
                Qt.LeftButton, Qt.LeftButton, Qt.ControlModifier)
    _send_mouse(win, QEvent.MouseMove, x + 20, y,
                Qt.NoButton, Qt.LeftButton, Qt.ControlModifier)
    mid_ctrl = _camera_pos(win)
    _send_mouse(win, QEvent.MouseMove, x + 40, y,
                Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
    _send_mouse(win, QEvent.MouseMove, x + 60, y,
                Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
    assert _camera_pos(win) == mid_ctrl  # orbit stopped mid-drag
    _send_mouse(win, QEvent.MouseButtonRelease, x + 60, y,
                Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
    app.processEvents()
    assert _vtk_state(win) == 0
    assert win.selected_edges == []


def test_middle_release_via_real_delivery_finishes_vtk_gesture(wired_window):
    """Regression: the old release path swallowed a middle-button
    release, stranding VTK's trackball in PAN so later hover moves
    moved the model. The release must reach VTK now."""
    _QEvent, _QPointF, Qt, _QMouseEvent, _QApplication = _qt()
    win = wired_window
    x, y = _wired_click_point(win)
    during, after = _drag(win, x, y, Qt.MiddleButton, Qt.NoModifier)
    assert during != 0  # VTK took the middle-button pan
    assert after == 0  # ...and finished it on release


def test_select_off_drag_via_real_delivery_finishes_vtk_gesture(wired_window):
    """With Select off, a plain left-drag must orbit in VTK — and the
    release must reach VTK, or the trackball is stranded in ROTATE.
    (Select mode is set directly here: _set_select_mode(False) snaps
    back on because the Geometry-tab Edge button's toggled lambda
    always calls _set_select_mode(True) — a separate wiring bug,
    out of scope for this fix.)"""
    _QEvent, _QPointF, Qt, _QMouseEvent, _QApplication = _qt()
    win = wired_window
    win._select_mode = False
    try:
        x, y = _wired_click_point(win)
        during, after = _drag(win, x, y, Qt.LeftButton, Qt.NoModifier)
        assert during != 0  # VTK took the orbit gesture
        assert after == 0  # ...and finished it on release
    finally:
        win._select_mode = True


def test_drag_starting_from_double_click_never_reaches_vtk(wired_window):
    """The second press of a double-click arrives as DblClick, not
    Press, so the state machine never records it. A drag starting
    there must still leave VTK idle (VTK never saw a press either)."""
    QEvent, _QPointF, Qt, _QMouseEvent, QApplication = _qt()
    win = wired_window
    win._clear_selection()
    x, y = _wired_click_point(win)
    _send_mouse(win, QEvent.MouseButtonDblClick, x, y,
                Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    assert win._interaction._press_button is None  # not recorded
    _send_mouse(win, QEvent.MouseMove, x + 80, y + 60,
                Qt.NoButton, Qt.LeftButton, Qt.NoModifier)
    assert _vtk_state(win) == 0
    _send_mouse(win, QEvent.MouseButtonRelease, x + 80, y + 60,
                Qt.LeftButton, Qt.NoButton, Qt.NoModifier)
    QApplication.instance().processEvents()
    assert _vtk_state(win) == 0
    assert win.selected_edges == []
