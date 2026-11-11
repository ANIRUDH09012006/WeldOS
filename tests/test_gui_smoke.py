"""Offscreen GUI smoke test for the 2026-11-06 edge-selection fix.

Runs the real MainWindow (offscreen platform), loads the sample
model, and drives the actual viewport event filter with synthetic
mouse events: hover highlights an edge, a click selects it, a
second click on another edge multi-selects, clicking again
deselects, Ctrl+left-drag is orbited by the UI itself (VTK would
SPIN — roll in place — instead of orbiting) instead of selecting,
and Ctrl+right pans the camera.

Skipped automatically when QtGui cannot be imported (for
example a Linux box without libEGL) — the pure-logic tests in
test_picking.py cover the same behaviour without Qt.
"""
import os
import sys
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

pytest.importorskip("PySide6.QtGui", reason="QtGui not importable (no libEGL?)")
pytest.importorskip("pyvistaqt", reason="pyvistaqt not installed")

from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow


@pytest.fixture(scope="module")
def window():
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.show()
    app.processEvents()
    assert win.load_sample_model() is True
    app.processEvents()
    assert len(win.all_edges) == 16
    # Offscreen Qt has no GL context, so the widget's render
    # window is degenerate and real projection collapses to a
    # point. Stub the projection with a controlled layout (edge 1
    # along y=50, edge 2 along y=150 in display pixels) so these
    # tests drive the real event-filter wiring. The real VTK
    # projection itself is covered by test_picking.py, which uses
    # a genuine offscreen PyVista plotter.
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


def _qt_pos(display_x, display_y, win):
    """Display px (Qt-style, origin top-left) -> Qt logical coords."""
    sx, sy, _rh = win._display_scale()
    h = max(win.plotter.height(), 1)
    return (display_x / sx, h - display_y / sy)


def _qt_pos_of_edge_midpoint(win, edge):
    """Qt logical coords of the middle of an edge's stubbed line."""
    mid_display = (110.0, 50.0) if edge is win.all_edges[0] else (110.0, 150.0)
    return _qt_pos(mid_display[0], mid_display[1], win)


def _mouse_event(etype, x, y, button, buttons, modifiers=Qt.NoModifier):
    pos = QPointF(x, y)
    return QMouseEvent(etype, pos, pos, button, buttons, modifiers)


def test_hover_highlights_and_click_selects(window):
    app = QApplication.instance()
    edge = window.all_edges[0]
    x, y = _qt_pos_of_edge_midpoint(window, edge)
    # Hover (no buttons): the edge highlights orange.
    window._hover_at(x, y)
    assert window._hover_edge is edge
    # Click: press + release with no movement selects it.
    ev = _mouse_event(QEvent.MouseButtonPress, x, y,
                      Qt.LeftButton, Qt.LeftButton)
    assert window.eventFilter(window.plotter, ev) is True  # swallowed
    ev = _mouse_event(QEvent.MouseButtonRelease, x, y,
                      Qt.LeftButton, Qt.NoButton)
    assert window.eventFilter(window.plotter, ev) is True
    assert edge in window.selected_edges
    app.processEvents()


def test_click_second_edge_multi_selects_then_deselects(window):
    window._clear_selection()
    edge1, edge2 = window.all_edges[0], window.all_edges[1]
    x1, y1 = _qt_pos_of_edge_midpoint(window, edge1)
    window._pick_at(x1, y1)
    assert edge1 in window.selected_edges
    x, y = _qt_pos_of_edge_midpoint(window, edge2)
    window._pick_at(x, y)
    assert edge1 in window.selected_edges
    assert edge2 in window.selected_edges  # multi-select kept the first
    window._pick_at(x, y)
    assert edge2 not in window.selected_edges
    assert edge1 in window.selected_edges
    window._clear_selection()
    assert window.selected_edges == []


def test_ctrl_left_press_is_swallowed_and_ui_orbits(window):
    # Round-2 item 4: Ctrl+left-drag is a true orbit done by the UI —
    # VTK would SPIN (roll in place) instead, so the press is
    # swallowed and the camera moves through _orbit_by, while no
    # edge is selected.
    edge = window.all_edges[0]
    camera = window.plotter.renderer.GetActiveCamera()
    before = list(camera.GetPosition())
    x, y = _qt_pos_of_edge_midpoint(window, edge)
    ev = _mouse_event(QEvent.MouseButtonPress, x, y,
                      Qt.LeftButton, Qt.LeftButton, Qt.ControlModifier)
    assert window.eventFilter(window.plotter, ev) is True  # swallowed
    ev = _mouse_event(QEvent.MouseMove, x + 60, y,
                      Qt.NoButton, Qt.LeftButton, Qt.ControlModifier)
    assert window.eventFilter(window.plotter, ev) is True
    ev = _mouse_event(QEvent.MouseButtonRelease, x + 60, y,
                      Qt.LeftButton, Qt.NoButton, Qt.ControlModifier)
    window.eventFilter(window.plotter, ev)
    assert list(camera.GetPosition()) != before  # camera orbited
    assert edge not in window.selected_edges  # no selection happened


def test_ctrl_right_drag_pans_camera(window):
    camera = window.plotter.renderer.GetActiveCamera()
    before = (list(camera.GetPosition()), list(camera.GetFocalPoint()))
    ev = _mouse_event(QEvent.MouseButtonPress, 200, 200,
                      Qt.RightButton, Qt.RightButton, Qt.ControlModifier)
    assert window.eventFilter(window.plotter, ev) is True  # UI handles pan
    ev = _mouse_event(QEvent.MouseMove, 230, 210,
                      Qt.NoButton, Qt.RightButton, Qt.ControlModifier)
    assert window.eventFilter(window.plotter, ev) is True
    ev = _mouse_event(QEvent.MouseButtonRelease, 230, 210,
                      Qt.RightButton, Qt.NoButton, Qt.ControlModifier)
    window.eventFilter(window.plotter, ev)
    after = (list(camera.GetPosition()), list(camera.GetFocalPoint()))
    assert before != after  # the camera actually moved


def test_preview_points_after_selecting_two_edges(window):
    window._select_all_edges()
    assert len(window.selected_edges) == 16
    window.preview_points()
    assert window.sampled_points_count > 0
    # 16 edges: 6x200 + 4x100 + 6x10 mm at 2 mm steps.
    expected = (6 * 101) + (4 * 51) + (6 * 6)
    assert window.sampled_points_count == expected
    window._clear_selection()
