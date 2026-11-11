"""Offscreen GUI tests for the Measure-mode *wiring* (round-2 item 2).

The pure logic lives in cad/measure.py and is covered by
test_measure.py. These tests drive the real MainWindow: the ribbon
toggle, mutual exclusion with Pick Edge / Pick Face, click routing
(measure instead of select), Esc, and the context-menu path that
measures already-selected edges without entering the mode.

Skipped automatically when QtGui cannot be imported (for example a
Linux box without libEGL) — same pattern as test_gui_smoke.py.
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
from PySide6.QtGui import QMouseEvent, QShortcut
from PySide6.QtWidgets import QApplication, QMessageBox

from cad.measure import MEASURE_HINT
from ui.main_window import MainWindow


@pytest.fixture()
def window():
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.show()
    app.processEvents()
    assert win.load_sample_model() is True
    app.processEvents()
    assert len(win.all_edges) == 16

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
    sx, sy, _rh = win._display_scale()
    h = max(win.plotter.height(), 1)
    return (display_x / sx, h - display_y / sy)


def _mouse_event(etype, x, y, button, buttons, modifiers=Qt.NoModifier):
    pos = QPointF(x, y)
    return QMouseEvent(etype, pos, pos, button, buttons, modifiers)


def _click_at(window, x, y):
    """Drive a plain click through the real event filter."""
    press = _mouse_event(QEvent.MouseButtonPress, x, y,
                         Qt.LeftButton, Qt.LeftButton)
    assert window.eventFilter(window.plotter, press) is True
    release = _mouse_event(QEvent.MouseButtonRelease, x, y,
                           Qt.LeftButton, Qt.NoButton)
    assert window.eventFilter(window.plotter, release) is True


def test_measure_button_toggles_mode(window):
    assert window._measure_mode is False
    assert window.measure_button.isChecked() is False
    window._set_measure_mode(True)
    assert window._measure_mode is True
    assert window.measure_button.isChecked() is True
    assert window.select_button.isChecked() is False
    assert window.face_button.isChecked() is False
    assert MEASURE_HINT in window.statusBar().currentMessage()
    window._set_measure_mode(False)
    assert window._measure_mode is False
    assert window.measure_button.isChecked() is False
    assert window.select_button.isChecked() is True


def test_pick_edge_exits_measure_mode(window):
    window._set_measure_mode(True)
    assert window._measure_mode is True
    window._set_select_mode(True)
    assert window._measure_mode is False
    assert window.measure_button.isChecked() is False


def test_measure_click_measures_edge_not_select(window):
    window._set_measure_mode(True)
    x, y = _qt_pos(110.0, 50.0, window)  # mid-span of edge 1
    _click_at(window, x, y)
    assert window.selected_edges == []  # no selection happened
    assert "200.0 mm" in window.pick_label.text()
    assert window._measure.last_result["kind"] == "edge"


def test_measure_two_vertices_distance(window):
    window._set_measure_mode(True)
    x1, y1 = _qt_pos(10.0, 50.0, window)  # vertex of edge 1
    _click_at(window, x1, y1)
    assert "Point 1 placed" in window.pick_label.text()
    x2, y2 = _qt_pos(210.0, 50.0, window)  # other end of edge 1
    _click_at(window, x2, y2)
    assert window.pick_label.text() == "Distance: 200.0 mm"
    assert window.selected_edges == []


def test_escape_shortcut_exists_and_exits_measure(window):
    keys = [s.key().toString() for s in window.findChildren(QShortcut)]
    assert "Escape" in keys or "Esc" in keys
    window._set_measure_mode(True)
    window._set_measure_mode(False)  # what the Esc shortcut calls
    assert window._measure_mode is False
    assert window._measure.last_result is None


def test_context_menu_measures_without_entering_mode(window, monkeypatch):
    window._pick_at(*_qt_pos(110.0, 50.0, window))
    assert len(window.selected_edges) == 1
    seen = []
    monkeypatch.setattr(
        QMessageBox, "information",
        lambda *args: seen.append(args[2] if len(args) > 2 else ""))
    window._measure_selected_edge()
    assert window._measure_mode is False
    assert seen and "200.0 mm" in seen[0]
