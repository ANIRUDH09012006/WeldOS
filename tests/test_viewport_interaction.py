"""Contract tests for the round-2 Ctrl-drag fix (2026-11-11).

Two defects were proved before this fix, with simulated event
sequences — not guessed:

1. LATCHED Ctrl (``ViewportInteraction.move``): ``move()`` never
   looked at its ``ctrl`` argument at all, it only consulted the
   ``_press_ctrl`` latched in ``press()``. Pressing Ctrl mid-drag
   was ignored (gesture stayed "swallow"), and releasing Ctrl
   mid-drag was ignored (gesture kept orbiting). The tests below
   fail against the old code and pass against the new one.

2. VTK SPIN, not orbit: even with Ctrl held for the whole
   gesture, the UI handed the drag to VTK — and VTK's trackball
   camera maps ControlKey + left-press to SPIN (roll in place).
   ``test_vtk_ctrl_left_drag_is_spin_not_orbit`` proves it with a
   raw offscreen VTK interactor: the camera POSITION never moves
   under a Ctrl drag, only the view-up vector tilts. The fix is a
   true orbit implemented in ``cad/picking.py`` (``orbit_camera``)
   and applied by the UI, so a Ctrl left-drag never reaches VTK.

The pure-logic tests run anywhere. The VTK proof needs an
offscreen GL context and is skipped when one cannot be made.
The MainWindow-level check (plain drag leaves the camera
unchanged, Ctrl drag changes it, VTK stays idle throughout) is
in tests/test_picking.py, which drives the real window.
"""
import math
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from cad.picking import (
    CLICK_MAX_MOVE_PX,
    ORBIT_FACTOR_RAD_PER_PX,
    ViewportInteraction,
    orbit_camera,
)


# ----------------------------------------------------------------------
# Contract: hold Ctrl continuously + drag
# ----------------------------------------------------------------------
def test_ctrl_left_drag_orbits_whole_gesture():
    """Hold Ctrl for the entire gesture: every move orbits."""
    it = ViewportInteraction()
    assert it.press(100, 100, ctrl=True, button="left") == "orbit"
    action, delta = it.move(120, 110, ctrl=True, buttons={"left"})
    assert action == "orbit" and delta == (20.0, 10.0)
    action, delta = it.move(150, 130, ctrl=True, buttons={"left"})
    assert action == "orbit" and delta == (30.0, 20.0)  # incremental
    action, _ = it.release(150, 130, ctrl=True, button="left")
    assert action == "none"  # no click-select after an orbit


def test_ctrl_right_drag_pans_whole_gesture():
    """Hold Ctrl + right-drag: every move pans."""
    it = ViewportInteraction()
    assert it.press(100, 100, ctrl=True, button="right") == "pan"
    action, delta = it.move(110, 105, ctrl=True, buttons={"right"})
    assert action == "pan" and delta == (10.0, 5.0)
    action, delta = it.move(115, 105, ctrl=True, buttons={"right"})
    assert action == "pan" and delta == (5.0, 0.0)
    action, _ = it.release(115, 105, ctrl=True, button="right")
    assert action == "none"


# ----------------------------------------------------------------------
# Contract: plain drag / click (no Ctrl at any point)
# ----------------------------------------------------------------------
def test_plain_left_drag_swallows_and_plain_click_selects():
    """Plain left-drag (no Ctrl): swallowed, no orbit, no select;
    a plain click still selects."""
    it = ViewportInteraction()
    assert it.press(100, 100, ctrl=False, button="left") == "swallow"
    assert it.move(100 + CLICK_MAX_MOVE_PX + 10, 100,
                   ctrl=False, buttons={"left"})[0] == "swallow"
    action, _ = it.release(100 + CLICK_MAX_MOVE_PX + 10, 100,
                           ctrl=False, button="left")
    assert action == "none"  # a drag is not a click
    # And a plain click afterwards still selects.
    it.press(100, 100, ctrl=False, button="left")
    it.move(101, 101, ctrl=False, buttons={"left"})
    action, data = it.release(101, 101, ctrl=False, button="left")
    assert action == "click-select" and data == (101.0, 101.0)


# ----------------------------------------------------------------------
# Contract: Ctrl changes MID-DRAG (the latched-Ctrl defect)
# ----------------------------------------------------------------------
def test_press_ctrl_mid_drag_starts_moving():
    """Press without Ctrl, drag a bit, then press Ctrl mid-drag:
    the model must start moving from the next move on.

    FAILS on the old code: move() ignored its ctrl argument and
    consulted only the latched press-time Ctrl, so this stayed
    "swallow" for the whole gesture.
    """
    it = ViewportInteraction()
    it.press(100, 100, ctrl=False, button="left")
    assert it.move(120, 100, ctrl=False, buttons={"left"})[0] == "swallow"
    action, delta = it.move(140, 100, ctrl=True, buttons={"left"})
    assert action == "orbit" and delta == (20.0, 0.0)
    action, delta = it.move(160, 100, ctrl=True, buttons={"left"})
    assert action == "orbit" and delta == (20.0, 0.0)
    action, _ = it.release(160, 100, ctrl=True, button="left")
    assert action == "none"


def test_release_ctrl_mid_drag_stops_moving():
    """Press with Ctrl, orbit, then release Ctrl mid-drag: the
    model must stop moving from the next move on, and the release
    must not turn into a click-select.

    FAILS on the old code: the latched press-time Ctrl kept the
    gesture orbiting after Ctrl was released.
    """
    it = ViewportInteraction()
    it.press(100, 100, ctrl=True, button="left")
    assert it.move(120, 100, ctrl=True, buttons={"left"})[0] == "orbit"
    action, _ = it.move(140, 100, ctrl=False, buttons={"left"})
    assert action == "swallow"
    assert it.move(160, 100, ctrl=False, buttons={"left"})[0] == "swallow"
    action, _ = it.release(160, 100, ctrl=False, button="left")
    assert action == "none"  # an orbit attempt, never a click


def test_ctrl_right_drag_release_ctrl_mid_drag_stops_panning():
    """Same, for the Ctrl+right-drag pan gesture."""
    it = ViewportInteraction()
    it.press(100, 100, ctrl=True, button="right")
    assert it.move(110, 105, ctrl=True, buttons={"right"})[0] == "pan"
    action, _ = it.move(120, 110, ctrl=False, buttons={"right"})
    assert action == "swallow"
    action, _ = it.release(120, 110, ctrl=False, button="right")
    assert action == "none"  # no context menu after a pan attempt


def test_ctrl_pressed_and_released_mid_click_is_not_a_select():
    """Press plain, tap Ctrl mid-gesture without moving far, then
    release: Ctrl was held during the gesture, so it was an orbit
    attempt, not a click — no accidental edge selection."""
    it = ViewportInteraction()
    it.press(100, 100, ctrl=False, button="left")
    it.move(101, 100, ctrl=False, buttons={"left"})
    action, delta = it.key_press("ctrl")
    assert action == "orbit" and delta == (0.0, 0.0)
    action, _data = it.key_release("ctrl")
    assert action == "swallow"
    action, _ = it.release(101, 100, ctrl=False, button="left")
    assert action == "none"


# ----------------------------------------------------------------------
# Contract: key press/release updates the gesture live
# ----------------------------------------------------------------------
def test_key_press_ctrl_mid_drag_starts_orbit():
    """Ctrl key-down during a plain left-drag flips the gesture to
    orbit immediately (before any further mouse move)."""
    it = ViewportInteraction()
    it.press(100, 100, ctrl=False, button="left")
    it.move(120, 100, ctrl=False, buttons={"left"})
    action, delta = it.key_press("ctrl")
    assert action == "orbit" and delta == (0.0, 0.0)
    # The next move (with Ctrl now held) orbits, with its delta
    # measured from the last mouse position.
    action, delta = it.move(140, 100, ctrl=True, buttons={"left"})
    assert action == "orbit" and delta == (20.0, 0.0)


def test_key_release_ctrl_mid_drag_stops_orbit():
    """Ctrl key-up during a Ctrl orbit flips the gesture to a plain
    (swallowed) drag immediately."""
    it = ViewportInteraction()
    it.press(100, 100, ctrl=True, button="left")
    it.move(120, 100, ctrl=True, buttons={"left"})
    action, _ = it.key_release("ctrl")
    assert action == "swallow"
    assert it.move(140, 100, ctrl=False, buttons={"left"})[0] == "swallow"


def test_key_events_outside_a_gesture_do_nothing():
    """Ctrl pressed/released with no button held changes nothing."""
    it = ViewportInteraction()
    assert it.key_press("ctrl") == ("none", None)
    assert it.key_release("ctrl") == ("none", None)
    assert it.key_press("shift") == ("none", None)
    # Hover still works after that.
    assert it.move(200, 50, ctrl=False, buttons=set())[0] == "hover"


# ----------------------------------------------------------------------
# Contract: no drift after a Ctrl drag; select works right after
# ----------------------------------------------------------------------
def test_hover_after_ctrl_drag_does_not_drift():
    """After a Ctrl orbit ends, hover moves are plain hover — the
    state machine reports no orbit/pan, so the UI cannot keep
    moving the model."""
    it = ViewportInteraction()
    it.press(100, 100, ctrl=True, button="left")
    it.move(150, 120, ctrl=True, buttons={"left"})
    it.release(150, 120, ctrl=True, button="left")
    assert it.move(160, 130, ctrl=False, buttons=set())[0] == "hover"
    assert it.move(170, 140, ctrl=False, buttons=set())[0] == "hover"


def test_click_select_works_immediately_after_ctrl_drag():
    """Click-select works on the very next gesture after a Ctrl
    drag — the orbit must not leave the state machine stuck."""
    it = ViewportInteraction()
    it.press(100, 100, ctrl=True, button="left")
    it.move(150, 120, ctrl=True, buttons={"left"})
    it.release(150, 120, ctrl=True, button="left")
    it.press(200, 200, ctrl=False, button="left")
    it.move(201, 201, ctrl=False, buttons={"left"})
    action, data = it.release(201, 201, ctrl=False, button="left")
    assert action == "click-select" and data == (201.0, 201.0)


def test_repress_ctrl_during_one_drag():
    """Release Ctrl mid-drag, then press it again during the SAME
    drag: orbiting resumes. (The old latched code could never do
    this — the gesture was decided once at press time.)"""
    it = ViewportInteraction()
    it.press(100, 100, ctrl=True, button="left")
    assert it.move(120, 100, ctrl=True, buttons={"left"})[0] == "orbit"
    assert it.move(140, 100, ctrl=False, buttons={"left"})[0] == "swallow"
    action, delta = it.move(160, 100, ctrl=True, buttons={"left"})
    assert action == "orbit" and delta == (20.0, 0.0)


# ----------------------------------------------------------------------
# True orbit maths (orbit_camera)
# ----------------------------------------------------------------------
def test_orbit_camera_drag_right_matches_vtk_rotate_direction():
    """Drag right swings the camera towards -X, the direction VTK's
    own ROTATE moves it (measured 2026-11-11). Focal point and
    camera distance are unchanged."""
    pos, foc, up = orbit_camera([0, 0, 10], [0, 0, 0], [0, 1, 0],
                                dx_px=120, dy_px=0)
    assert pos[0] < 0
    assert foc == [0.0, 0.0, 0.0]
    assert math.dist(pos, foc) == pytest.approx(10.0)
    assert up == pytest.approx([0.0, 1.0, 0.0])


def test_orbit_camera_drag_down_raises_camera():
    """Drag down (Qt y-down) raises the camera, as VTK's ROTATE
    does; the view-up tilts with it, so there is no roll."""
    pos, foc, up = orbit_camera([0, 0, 10], [0, 0, 0], [0, 1, 0],
                                dx_px=0, dy_px=20)
    assert pos[1] > 0
    assert math.dist(pos, foc) == pytest.approx(10.0)
    assert math.sqrt(sum(v * v for v in up)) == pytest.approx(1.0)
    # View-up stays perpendicular to the view direction.
    view_dir = [f - p for f, p in zip(foc, pos)]
    assert sum(v * u for v, u in zip(view_dir, up)) == pytest.approx(0.0)


def test_orbit_camera_is_pure_orbit_no_roll_no_zoom():
    """A diagonal drag moves the camera but never changes the
    focal point or the camera distance, and never rolls the
    view-up away from perpendicular."""
    pos, foc, up = orbit_camera([50, 30, 120], [100, 0, 5], [0, 1, 0],
                                dx_px=80, dy_px=60)
    assert foc == [100.0, 0.0, 5.0]
    assert math.dist(pos, foc) == pytest.approx(
        math.dist([50, 30, 120], [100, 0, 5]))
    assert pos != [50.0, 30.0, 120.0]
    view_dir = [f - p for f, p in zip(foc, pos)]
    assert sum(v * u for v, u in zip(view_dir, up)) == pytest.approx(0.0)


def test_orbit_camera_zero_drag_is_identity():
    pos, foc, up = orbit_camera([1, 2, 3], [0, 0, 0], [0, 1, 0], 0, 0)
    assert pos == [1.0, 2.0, 3.0] and foc == [0, 0, 0]


def test_orbit_camera_cannot_flip_over_the_pole():
    """A huge vertical drag parks the camera near the pole instead
    of flipping it to the other side."""
    pos, _foc, _up = orbit_camera([0, 0, 10], [0, 0, 0], [0, 1, 0],
                                  dx_px=0, dy_px=100000)
    assert math.dist(pos, [0, 0, 0]) == pytest.approx(10.0)
    assert pos[1] > 0 and pos[2] > 0  # near the top pole, not flipped
    pos, _foc, _up = orbit_camera([0, 0, 10], [0, 0, 0], [0, 1, 0],
                                  dx_px=0, dy_px=-100000)
    assert math.dist(pos, [0, 0, 0]) == pytest.approx(10.0)
    assert pos[1] < 0 and pos[2] > 0  # near the bottom pole


def test_orbit_factor_is_sane():
    """120 px at the default factor is ~35 deg — a usable orbit
    speed, comparable to VTK's ROTATE."""
    assert ORBIT_FACTOR_RAD_PER_PX == pytest.approx(0.005)
    pos, _f, _u = orbit_camera([0, 0, 10], [0, 0, 0], [0, 1, 0],
                               dx_px=120, dy_px=0)
    angle = math.atan2(-pos[0], pos[2])
    assert angle == pytest.approx(120 * ORBIT_FACTOR_RAD_PER_PX)


# ----------------------------------------------------------------------
# VTK-level proof: Ctrl + left-drag in VTK is SPIN, not orbit
# ----------------------------------------------------------------------
def test_vtk_ctrl_left_drag_is_spin_not_orbit():
    """Raw offscreen VTK: the same left-drag with ControlKey set
    puts vtkInteractorStyleTrackballCamera in SPIN (state 3) and
    the camera POSITION does not move — only the view-up tilts.
    Without Ctrl the same drag is ROTATE (state 1) and the camera
    position moves around the model. This is why handing a Ctrl
    drag to VTK can never satisfy "hold Ctrl and move the model".

    Skipped where no offscreen GL context can be made.
    """
    vtk = pytest.importorskip("vtk", reason="vtk not installed")
    try:
        rw = vtk.vtkRenderWindow()
        rw.SetOffScreenRendering(1)
        rw.SetSize(400, 400)
        ren = vtk.vtkRenderer()
        rw.AddRenderer(ren)
        cone = vtk.vtkConeSource()
        mapper = vtk.vtkPolyDataMapper()
        mapper.SetInputConnection(cone.GetOutputPort())
        actor = vtk.vtkActor()
        actor.SetMapper(mapper)
        ren.AddActor(actor)
        ren.ResetCamera()
        iren = vtk.vtkRenderWindowInteractor()
        iren.SetRenderWindow(rw)
        style = vtk.vtkInteractorStyleTrackballCamera()
        iren.SetInteractorStyle(style)
        iren.Initialize()
        rw.Render()
    except Exception as exc:  # no GL context (e.g. no EGL)
        pytest.skip(f"offscreen VTK render window unavailable: {exc}")

    def camera_state():
        cam = ren.GetActiveCamera()
        return (tuple(cam.GetPosition()), tuple(cam.GetViewUp()))

    def drag(ctrl):
        iren.SetEventInformation(200, 200, 1 if ctrl else 0, 0,
                                 chr(0), 0, None)
        iren.LeftButtonPressEvent()
        state_at_press = style.GetState()
        for x in (230, 260, 290, 320):
            iren.SetEventInformation(x, 180, 1 if ctrl else 0, 0,
                                     chr(0), 0, None)
            iren.MouseMoveEvent()
        after = camera_state()
        iren.SetEventInformation(320, 180, 1 if ctrl else 0, 0,
                                 chr(0), 0, None)
        iren.LeftButtonReleaseEvent()
        return state_at_press, after

    before = camera_state()
    state, after = drag(ctrl=False)
    assert state == vtk.VTKIS_ROTATE
    assert after[0] != before[0]  # camera POSITION moved: true orbit

    # Reset and repeat with Ctrl held.
    ren.ResetCamera()
    rw.Render()
    before = camera_state()
    state, after = drag(ctrl=True)
    assert state == vtk.VTKIS_SPIN
    assert after[0] == pytest.approx(before[0])  # position FROZEN
    assert after[1] != pytest.approx(before[1])  # only the view rolls
    # And no drift after release: the state is idle and a hover
    # move changes nothing.
    assert style.GetState() == vtk.VTKIS_NONE
    iren.SetEventInformation(330, 190, 0, 0, chr(0), 0, None)
    iren.MouseMoveEvent()
    assert camera_state()[0] == pytest.approx(after[0])
